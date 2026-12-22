"""eKursy (Moodle) calendar and upcoming deadlines service.

Data Source Strategy:
- Uses Moodle's core AJAX timeline service (``core_calendar_get_action_events_by_timesort``)
  at ``/lib/ajax/service.php?sesskey=<sesskey>&info=core_calendar_get_action_events_by_timesort``.
- This is the official JSON API backing Moodle's Dashboard Timeline block and provides structured
  event metadata (title, UTC timestamp, module name, direct activity URL, and parent course
  name/ID) without depending on brittle theme-specific HTML selectors.
- Intentionally has NO HTML scraping fallback for ``/calendar/view.php?view=upcoming`` because
  both rely on the same authenticated session and ``sesskey``; failing loudly with a clear error
  is cleaner and more maintainable than duplicating a fragile HTML parser.
- Single-event lookups use ``core_calendar_get_calendar_event_by_id`` (with a fallback scan over
  upcoming events when given an activity ID or URL).
"""

import re
import time
from datetime import datetime, timezone
from typing import List, Optional, Tuple

import requests
from bs4 import BeautifulSoup

from put_esys.models.calendar import CalendarEvent

BASE_URL = "https://ekursy.put.poznan.pl"
DEFAULT_TIMEOUT = 30
PAGE_LIMIT = 50


class CalendarService:
    def __init__(self, session: requests.Session):
        self.session = session

    @staticmethod
    def _normalize_event_type(
        module_name: Optional[str], url: Optional[str] = None
    ) -> str:
        """Map Moodle module name or URL to 'assignment', 'quiz', or 'other'."""
        mod = (module_name or "").strip().lower()
        href = (url or "").strip().lower()
        if mod == "assign" or "/mod/assign/" in href:
            return "assignment"
        if mod == "quiz" or "/mod/quiz/" in href:
            return "quiz"
        return "other"

    @staticmethod
    def _extract_sesskey(html: str) -> Optional[str]:
        """Extract Moodle sesskey from M.cfg JSON, query params, or hidden inputs."""
        match = re.search(r'"sesskey"\s*:\s*"([^"]+)"', html)
        if match:
            return match.group(1)
        match = re.search(r"sesskey=([a-zA-Z0-9]+)", html)
        if match:
            return match.group(1)
        soup = BeautifulSoup(html, "html.parser")
        inp = soup.find("input", attrs={"name": "sesskey"})
        if inp and inp.get("value"):
            return inp["value"]
        return None

    @staticmethod
    def _format_due_date(timestamp: int) -> str:
        """Convert a Unix timestamp (seconds, UTC) to an ISO-8601 local string."""
        dt = datetime.fromtimestamp(timestamp, tz=timezone.utc).astimezone()
        return dt.isoformat(timespec="seconds")

    @classmethod
    def _parse_event(cls, raw: dict) -> Optional[CalendarEvent]:
        """Convert a raw Moodle AJAX calendar event dict into a CalendarEvent."""
        ts = raw.get("timesort")
        if ts is None:
            ts = raw.get("timestart")
        if ts is None:
            return None

        due_timestamp = int(ts)
        course = raw.get("course") or {}
        course_id = str(course["id"]) if course.get("id") is not None else None
        course_name = course.get("fullname") or course.get("shortname") or None

        module_name = raw.get("modulename") or None
        url = raw.get("url") or (raw.get("action") or {}).get("url") or None
        event_type = cls._normalize_event_type(module_name, url)
        description = raw.get("description") or None

        return CalendarEvent(
            id=str(raw.get("id", "")),
            title=str(raw.get("name", "")).strip(),
            due_timestamp=due_timestamp,
            due_date=cls._format_due_date(due_timestamp),
            course_id=course_id,
            course_name=course_name,
            event_type=event_type,
            module_name=module_name,
            url=url,
            description=description,
        )

    def _fetch_sesskey(self) -> str:
        """Fetch /my/ and extract the active Moodle sesskey."""
        resp = self.session.get(f"{BASE_URL}/my/", timeout=DEFAULT_TIMEOUT)
        resp.raise_for_status()
        if "elogin.put.poznan.pl" in resp.url:
            raise RuntimeError("eKursy session expired while fetching calendar.")
        sesskey = self._extract_sesskey(resp.text)
        if not sesskey:
            raise RuntimeError("Could not extract Moodle sesskey from dashboard page.")
        return sesskey

    def _call_ajax(self, sesskey: str, methodname: str, args: dict) -> dict:
        """Invoke a single Moodle AJAX service method and return its 'data' payload."""
        endpoint = f"{BASE_URL}/lib/ajax/service.php"
        params = {"sesskey": sesskey, "info": methodname}
        payload = [{"index": 0, "methodname": methodname, "args": args}]
        resp = self.session.post(
            endpoint, params=params, json=payload, timeout=DEFAULT_TIMEOUT
        )
        resp.raise_for_status()

        result = resp.json()
        if not isinstance(result, list) or not result:
            raise RuntimeError(f"Unexpected AJAX response format for {methodname}.")
        entry = result[0]
        if entry.get("error"):
            exc = entry.get("exception") or {}
            message = exc.get("message") or str(entry.get("error"))
            raise RuntimeError(f"Moodle AJAX error ({methodname}): {message}")
        return entry.get("data") or {}

    def get_upcoming_events(self, days: int = 14) -> List[CalendarEvent]:
        """Fetch upcoming eKursy deadlines within the next ``days`` days, sorted by due date."""
        sesskey = self._fetch_sesskey()
        now = int(time.time())
        end_ts = now + max(days, 0) * 86400

        events: List[CalendarEvent] = []
        seen_ids = set()
        after_event_id: Optional[int] = None

        while True:
            args = {
                "limitnum": PAGE_LIMIT,
                "timesortfrom": now,
                "timesortto": end_ts,
            }
            if after_event_id is not None:
                args["aftereventid"] = after_event_id

            data = self._call_ajax(
                sesskey, "core_calendar_get_action_events_by_timesort", args
            )
            raw_events = data.get("events") or []
            if not raw_events:
                break

            for raw in raw_events:
                event = self._parse_event(raw)
                if not event or event.id in seen_ids:
                    continue
                if now <= event.due_timestamp <= end_ts:
                    seen_ids.add(event.id)
                    events.append(event)

            if len(raw_events) < PAGE_LIMIT:
                break

            last_id = data.get("lastid")
            if last_id is None or last_id == after_event_id:
                break
            after_event_id = last_id

        events.sort(key=lambda e: (e.due_timestamp, e.title.lower()))
        return events

    def get_event_details(
        self, event_or_activity_id_or_url: str
    ) -> Tuple[Optional[CalendarEvent], Optional[str]]:
        """Look up a single calendar event by event ID, activity ID, or URL."""
        target = event_or_activity_id_or_url.strip()
        try:
            sesskey = self._fetch_sesskey()
        except Exception as e:
            return None, str(e)

        # 1. If numeric, try direct lookup by calendar event ID first.
        if target.isdigit():
            try:
                data = self._call_ajax(
                    sesskey,
                    "core_calendar_get_calendar_event_by_id",
                    {"eventid": int(target)},
                )
                raw_event = data.get("event")
                if raw_event:
                    parsed = self._parse_event(raw_event)
                    if parsed:
                        return parsed, None
            except Exception:
                pass

        # 2. Match against upcoming events (next 365 days) by ID or URL.
        try:
            events = self.get_upcoming_events(days=365)
        except Exception as e:
            return None, str(e)

        for event in events:
            if event.id == target:
                return event, None
            if event.url and target in event.url:
                return event, None
            if target.isdigit() and event.url and f"id={target}" in event.url:
                return event, None

        return None, f"No calendar event found matching '{target}'."
