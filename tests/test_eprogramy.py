import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from put_esys.cli import app
from put_esys.services.eprogramy.client import EProgramyClient

runner = CliRunner()

SAMPLE_DOWNLOAD_HTML = """
<html><body>
<h1>CheckPoint Endpoint VPN</h1>
<table class="table-list non-striped">
  <thead><tr><th>Akcje</th><th>Nazwa</th><th>Platforma</th><th>OS</th><th>MB</th></tr></thead>
  <tbody>
    <tr>
      <td><a href="#" onclick="downloadFile( 3709 , 7051 ); return false;">dl</a></td>
      <td>E88.70 Endpoint Security VPN Clients for Windows</td>
      <td></td>
      <td>Windows</td>
      <td>34.93</td>
    </tr>
    <tr>
      <td><a href="#" onclick="downloadFile( 3709 , 7052 ); return false;">dl</a></td>
      <td>E88.70 Endpoint Security VPN Clients for macOS</td>
      <td></td>
      <td>MacOS</td>
      <td>55.55</td>
    </tr>
  </tbody>
</table>
</body></html>
"""


def _mock_session():
    sess = MagicMock()
    post_resp = MagicMock()
    post_resp.json.return_value = {
        "recordsTotal": 2,
        "data": [
            {
                "id": 3709,
                "program_name": "CheckPoint Endpoint VPN",
                "program_group_name": "CheckPoint VPN",
            },
            {"id": 3573, "program_name": "AuthentIC WebPack", "program_group_name": "SmartCard"},
        ],
    }
    sess.post.return_value = post_resp
    return sess


def test_list_software_and_filter():
    client = EProgramyClient(session=_mock_session())
    all_items = client.list_software()
    assert len(all_items) == 2
    filtered = client.list_software(query="checkpoint")
    assert len(filtered) == 1
    assert filtered[0]["id"] == 3709


def test_get_program_parses_files():
    sess = _mock_session()
    get_resp = MagicMock()
    get_resp.text = SAMPLE_DOWNLOAD_HTML
    sess.get.return_value = get_resp

    client = EProgramyClient(session=sess)
    details = client.get_program("CheckPoint")
    assert details["id"] == 3709
    assert len(details["files"]) == 2
    assert details["files"][0]["file_id"] == 7051
    assert details["files"][0]["os"] == "Windows"


def test_download_requires_accept_license_flag():
    sess = _mock_session()
    lic_resp = MagicMock()
    lic_resp.json.return_value = {"data": {"accepted_license": False, "license_text": "Agree"}}
    sess.get.return_value = lic_resp

    client = EProgramyClient(session=sess)
    with pytest.raises(RuntimeError, match="--accept-license"):
        client.download_file(3709, 7051, accept_license=False)


def test_download_accepts_license_and_streams_to_dir():
    sess = _mock_session()
    lic_resp = MagicMock()
    lic_resp.json.return_value = {"data": {"accepted_license": False}}
    accept_resp = MagicMock()
    accept_resp.json.return_value = {"_messages": {"notices": ["Accepted"]}}
    dl_resp = MagicMock()
    dl_resp.headers = {"Content-Disposition": 'attachment; filename="CheckPointVPN.msi"'}
    dl_resp.url = "https://eprogramy.put.poznan.pl/?do=DownloadAccessibleProgramFile&file_id=7051"
    dl_resp.iter_content.return_value = [b"MSI_BYTES"]

    sess.get.side_effect = [lic_resp, accept_resp, dl_resp]

    client = EProgramyClient(session=sess)
    with tempfile.TemporaryDirectory() as tmp:
        res = client.download_file(3709, 7051, output_path=tmp, accept_license=True)
        out_file = Path(res["path"])
        assert out_file.name == "CheckPointVPN.msi"
        assert out_file.read_bytes() == b"MSI_BYTES"
        assert res["bytes_written"] == 9


def test_cli_list_json(monkeypatch):
    monkeypatch.setattr(
        "put_esys.cli.eprogramy.EProgramyClient",
        lambda: EProgramyClient(session=_mock_session()),
    )
    result = runner.invoke(app, ["eprogramy", "list", "--json"])
    assert result.exit_code == 0
    assert "CheckPoint Endpoint VPN" in result.stdout
