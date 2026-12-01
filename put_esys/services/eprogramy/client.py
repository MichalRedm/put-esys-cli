import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup

from put_esys.utils.http import download_stream_to_file, extract_filename_from_response

from .auth import EPROGRAMY_BASE_URL, ensure_authenticated_eprogramy_session

_ONCLICK_RE = re.compile(
    r"(downloadFile|downloadManual|downloadAttachment)\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)"
)


class EProgramyClient:
    """Client for PUT eProgramy software portal."""

    def __init__(self, session=None):
        self.session = session or ensure_authenticated_eprogramy_session()

    @property
    def is_authenticated(self) -> bool:
        return self.session is not None

    def _require_session(self):
        if not self.session:
            raise RuntimeError(
                "Not authenticated with PUT eProgramy. Run 'put-esys eprogramy login' first."
            )

    def list_software(self, query: Optional[str] = None) -> List[Dict[str, Any]]:
        """List available software packages from eProgramy DataTables endpoint."""
        self._require_session()
        resp = self.session.post(
            f"{EPROGRAMY_BASE_URL}/?do=AvailableSoftwareGet",
            data={"draw": 1, "start": 0, "length": 500},
            headers={
                "X-Requested-With": "XMLHttpRequest",
                "Referer": f"{EPROGRAMY_BASE_URL}/?do=AvailableSoftware",
            },
            timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()
        items = [
            {
                "id": item.get("id"),
                "program_name": item.get("program_name", ""),
                "program_group_name": item.get("program_group_name", ""),
            }
            for item in payload.get("data", [])
        ]
        if query:
            q = query.strip().lower()
            items = [
                it
                for it in items
                if q in str(it.get("program_name", "")).lower()
                or q in str(it.get("program_group_name", "")).lower()
            ]
        return items

    def _resolve_program_id(self, program_id_or_name: str) -> int:
        if str(program_id_or_name).isdigit():
            return int(program_id_or_name)
        matches = self.list_software(query=str(program_id_or_name))
        if not matches:
            raise LookupError(f"No software matching '{program_id_or_name}' found in eProgramy.")
        if len(matches) > 1:
            exact = [
                m for m in matches
                if m["program_name"].strip().lower() == str(program_id_or_name).strip().lower()
            ]
            if len(exact) == 1:
                return int(exact[0]["id"])
            names = ", ".join(f"{m['id']}: {m['program_name']}" for m in matches[:5])
            raise ValueError(
                f"Multiple software packages match '{program_id_or_name}': {names}. "
                "Please specify a more specific name or numeric ID."
            )
        return int(matches[0]["id"])

    def get_program(self, program_id_or_name: str) -> Dict[str, Any]:
        """Fetch program details and parse downloadable files from DownloadProgram."""
        self._require_session()
        program_id = self._resolve_program_id(program_id_or_name)
        resp = self.session.get(
            f"{EPROGRAMY_BASE_URL}/?do=DownloadProgram&program_id={program_id}",
            timeout=30,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        title_el = soup.find("h1") or soup.find("h2")
        program_name = title_el.get_text(" ", strip=True) if title_el else f"Program {program_id}"

        files: List[Dict[str, Any]] = []
        for table in soup.find_all("table"):
            for tr in table.find_all("tr"):
                tds = tr.find_all("td")
                if not tds:
                    continue
                link = tr.find("a", onclick=True)
                if not link:
                    continue
                match = _ONCLICK_RE.search(link.get("onclick", ""))
                if not match:
                    continue
                fn_name, pid_str, fid_str = match.groups()
                kind_map = {
                    "downloadFile": "file",
                    "downloadManual": "manual",
                    "downloadAttachment": "attachment",
                }
                files.append({
                    "program_id": int(pid_str),
                    "file_id": int(fid_str),
                    "kind": kind_map.get(fn_name, "file"),
                    "name": tds[1].get_text(" ", strip=True) if len(tds) > 1 else "",
                    "platform": tds[2].get_text(" ", strip=True) if len(tds) > 2 else "",
                    "os": tds[3].get_text(" ", strip=True) if len(tds) > 3 else "",
                    "size_mb": tds[4].get_text(" ", strip=True) if len(tds) > 4 else "",
                })

        return {
            "id": program_id,
            "name": program_name,
            "files": files,
        }

    def get_license_status(self, program_id: int) -> Dict[str, Any]:
        """Check whether the user has accepted the license for program_id."""
        self._require_session()
        resp = self.session.get(
            f"{EPROGRAMY_BASE_URL}/?do=GetProgrammeLicenseAndLicenseStatus",
            params={"program_id": program_id},
            headers={"X-Requested-With": "XMLHttpRequest"},
            timeout=20,
        )
        resp.raise_for_status()
        return resp.json().get("data", {})

    def accept_license(self, program_id: int) -> Dict[str, Any]:
        """Accept the license for program_id."""
        self._require_session()
        resp = self.session.get(
            f"{EPROGRAMY_BASE_URL}/?do=PostAcceptLicense",
            params={"program_id": program_id},
            headers={"X-Requested-With": "XMLHttpRequest"},
            timeout=20,
        )
        resp.raise_for_status()
        return resp.json()

    def download_file(
        self,
        program_id: int,
        file_id: int,
        output_path: Optional[str] = None,
        accept_license: bool = False,
        kind: str = "file",
    ) -> Dict[str, Any]:
        """Download a program file, manual, or attachment from eProgramy."""
        self._require_session()

        lic = self.get_license_status(program_id)
        if lic.get("accepted_license") is False:
            if not accept_license:
                raise RuntimeError(
                    f"Program {program_id} requires license acceptance before downloading. "
                    "Re-run with --accept-license to accept and download."
                )
            self.accept_license(program_id)

        endpoint_map = {
            "file": ("DownloadAccessibleProgramFile", "file_id"),
            "manual": ("DownloadAccessibleManual", "file_id"),
            "attachment": ("DownloadAccessibleAttachment", "attachment_id"),
        }
        action, param_name = endpoint_map.get(kind, ("DownloadAccessibleProgramFile", "file_id"))

        resp = self.session.get(
            f"{EPROGRAMY_BASE_URL}/?do={action}&{param_name}={file_id}",
            stream=True,
            timeout=120,
        )
        resp.raise_for_status()

        server_filename = extract_filename_from_response(
            resp, fallback_default=f"eprogramy_{program_id}_{file_id}.bin"
        )
        if output_path:
            out_p = Path(output_path)
            if out_p.is_dir() or str(output_path).endswith(("/", "\\")):
                out_p.mkdir(parents=True, exist_ok=True)
                dest_path = str(out_p / server_filename)
            else:
                dest_path = str(out_p)
        else:
            dest_path = os.path.abspath(server_filename)

        bytes_written = download_stream_to_file(resp, dest_path, chunk_size=65536)
        return {
            "program_id": program_id,
            "file_id": file_id,
            "path": dest_path,
            "bytes_written": bytes_written,
        }
