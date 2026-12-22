import json
import time
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from put_esys.cli import app
from put_esys.models.assignment import AssignmentInfo
from put_esys.models.calendar import CalendarEvent
from put_esys.services.ekursy.assignments import AssignmentService
from put_esys.services.ekursy.calendar import CalendarService

runner = CliRunner()


def _make_response(text="", url="https://ekursy.put.poznan.pl/my/", json_data=None):
    resp = MagicMock()
    resp.text = text
    resp.url = url
    resp.raise_for_status = MagicMock()
    if json_data is not None:
        resp.json.return_value = json_data
    return resp


def test_get_upcoming_events_sorts_normalizes_and_filters():
    now = int(time.time())
    session = MagicMock()
    session.get.return_value = _make_response(
        text='<script>M.cfg = {"sesskey":"abc123"};</script>'
    )
    session.post.return_value = _make_response(
        json_data=[
            {
                "error": False,
                "data": {
                    "events": [
                        {
                            "id": 2,
                            "name": "Quiz 1",
                            "timesort": now + 3600 * 5,
                            "modulename": "quiz",
                            "url": "https://ekursy.put.poznan.pl/mod/quiz/view.php?id=200",
                            "course": {"id": 10, "fullname": "Algorithms"},
                        },
                        {
                            "id": 1,
                            "name": "Projects done at home by absentees is due",
                            "timesort": now + 3600 * 2,
                            "modulename": "assign",
                            "url": "https://ekursy.put.poznan.pl/mod/assign/view.php?id=100",
                            "course": {"id": 20, "fullname": "Distributed Systems"},
                        },
                        {
                            "id": 3,
                            "name": "Forum post",
                            "timesort": now + 3600 * 8,
                            "modulename": "forum",
                            "url": "https://ekursy.put.poznan.pl/mod/forum/view.php?id=300",
                            "course": {"id": 30, "fullname": "Ethics"},
                        },
                        {
                            "id": 4,
                            "name": "Far future assignment",
                            "timesort": now + 86400 * 30,
                            "modulename": "assign",
                            "url": "https://ekursy.put.poznan.pl/mod/assign/view.php?id=400",
                            "course": {"id": 40, "fullname": "Future Course"},
                        },
                    ]
                },
            }
        ]
    )

    service = CalendarService(session)
    events = service.get_upcoming_events(days=14)

    assert [e.id for e in events] == ["1", "2", "3"]
    assert events[0].event_type == "assignment"
    assert events[0].course_id == "20"
    assert events[0].course_name == "Distributed Systems"
    assert events[1].event_type == "quiz"
    assert events[2].event_type == "other"


def test_get_upcoming_events_missing_sesskey_raises():
    session = MagicMock()
    session.get.return_value = _make_response(text="<html><body>No key</body></html>")

    service = CalendarService(session)
    with pytest.raises(RuntimeError, match="sesskey"):
        service.get_upcoming_events(days=14)


def test_get_upcoming_events_ajax_error_raises():
    session = MagicMock()
    session.get.return_value = _make_response(
        text='<script>M.cfg = {"sesskey":"abc123"};</script>'
    )
    session.post.return_value = _make_response(
        json_data=[
            {
                "error": True,
                "exception": {"message": "Invalid session key"},
            }
        ]
    )

    service = CalendarService(session)
    with pytest.raises(RuntimeError, match="Invalid session key"):
        service.get_upcoming_events(days=14)


def test_get_event_details_by_event_id():
    now = int(time.time())
    session = MagicMock()
    session.get.return_value = _make_response(
        text='<script>M.cfg = {"sesskey":"abc123"};</script>'
    )
    session.post.return_value = _make_response(
        json_data=[
            {
                "error": False,
                "data": {
                    "event": {
                        "id": 77,
                        "name": "Lab 3 due",
                        "timestart": now + 7200,
                        "modulename": "assign",
                        "url": "https://ekursy.put.poznan.pl/mod/assign/view.php?id=777",
                        "description": "<p>Submit PDF</p>",
                        "course": {"id": 55, "fullname": "Operating Systems"},
                    }
                },
            }
        ]
    )

    service = CalendarService(session)
    event, error = service.get_event_details("77")

    assert error is None
    assert event is not None
    assert event.id == "77"
    assert event.course_id == "55"
    assert event.course_name == "Operating Systems"
    assert event.event_type == "assignment"
    assert event.description == "<p>Submit PDF</p>"


def test_assignment_info_extracts_course_from_breadcrumb():
    html = """
    <html><body>
      <div id="page-navbar">
        <nav aria-label="Navigation bar">
          <ol class="breadcrumb">
            <li><a href="https://ekursy.put.poznan.pl/my/">Dashboard</a></li>
            <li>
              <a href="https://ekursy.put.poznan.pl/course/view.php?id=1234"
                 title="Distributed Systems 2026">DS26</a>
            </li>
            <li>Lab 1</li>
          </ol>
        </nav>
      </div>
      <h1>Lab 1</h1>
    </body></html>
    """
    session = MagicMock()
    session.get.return_value = _make_response(
        text=html, url="https://ekursy.put.poznan.pl/mod/assign/view.php?id=999"
    )

    service = AssignmentService(session)
    info, error = service.get_assignment_info("999")

    assert error is None
    assert info is not None
    assert info.id == "999"
    assert info.title == "Lab 1"
    assert info.course_id == "1234"
    assert info.course_name == "Distributed Systems 2026"


def test_assignment_info_without_breadcrumb_keeps_backward_compat():
    html = "<html><body><h1>Standalone Assignment</h1></body></html>"
    session = MagicMock()
    session.get.return_value = _make_response(
        text=html, url="https://ekursy.put.poznan.pl/mod/assign/view.php?id=888"
    )

    service = AssignmentService(session)
    info, error = service.get_assignment_info("888")

    assert error is None
    assert info is not None
    assert info.id == "888"
    assert info.title == "Standalone Assignment"
    assert info.course_id is None
    assert info.course_name is None


def test_cli_calendar_upcoming_json_and_output(tmp_path):
    sample = [
        CalendarEvent(
            id="1",
            title="Homework 1",
            due_timestamp=1800000000,
            due_date="2027-01-15T09:00:00+01:00",
            course_id="42",
            course_name="Math",
            event_type="assignment",
            module_name="assign",
            url="https://ekursy.put.poznan.pl/mod/assign/view.php?id=101",
        )
    ]

    with (
        patch("put_esys.cli.calendar.EKursyClient") as mock_client,
        patch("put_esys.cli.calendar.CalendarService") as mock_svc,
    ):
        mock_client.return_value.is_authenticated = True
        mock_svc.return_value.get_upcoming_events.return_value = sample

        result = runner.invoke(app, ["calendar", "upcoming", "--days", "7", "--json"])
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        assert len(payload) == 1
        assert payload[0]["course_name"] == "Math"
        assert payload[0]["course_id"] == "42"

        out_file = tmp_path / "deadlines.json"
        result_file = runner.invoke(
            app, ["calendar", "upcoming", "--json", "-o", str(out_file)]
        )
        assert result_file.exit_code == 0
        saved = json.loads(out_file.read_text(encoding="utf-8"))
        assert saved[0]["title"] == "Homework 1"


def test_cli_assignment_show_json_includes_course_fields():
    sample = AssignmentInfo(
        id="555",
        title="Lab 2",
        intro="",
        tables=[],
        course_id="99",
        course_name="Databases",
    )

    with (
        patch("put_esys.cli.assignment.EKursyClient") as mock_client,
        patch("put_esys.cli.assignment.AssignmentService") as mock_svc,
    ):
        mock_client.return_value.is_authenticated = True
        mock_svc.return_value.get_assignment_info.return_value = (sample, None)

        result = runner.invoke(app, ["assignment", "show", "555", "--json"])
        assert result.exit_code == 0
        payload = json.loads(result.stdout)
        assert payload["id"] == "555"
        assert payload["title"] == "Lab 2"
        assert payload["course_id"] == "99"
        assert payload["course_name"] == "Databases"
