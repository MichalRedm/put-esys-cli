from types import SimpleNamespace
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from put_esys.cli import app
from put_esys.services import vpn as vpn_service

runner = CliRunner()


def test_status_when_trac_missing():
    with patch("put_esys.services.vpn.find_trac_executable", return_value=None):
        status = vpn_service.get_status()
    assert status["installed"] is False
    assert status["connected"] is False
    assert "not found" in status["error"]


def test_status_connected():
    mock_proc = SimpleNamespace(
        returncode=0,
        stdout=(
            "Connection Status: Connected\n"
            "Site: hellfire.put.poznan.pl\n"
            "Office Mode IP: 150.254.10.25\n"
        ),
        stderr="",
    )
    with (
        patch("put_esys.services.vpn.find_trac_executable", return_value="C:\\trac.exe"),
        patch("put_esys.services.vpn.subprocess.run", return_value=mock_proc),
    ):
        status = vpn_service.get_status()

    assert status["installed"] is True
    assert status["connected"] is True
    assert status["site"] == "hellfire.put.poznan.pl"
    assert status["vpn_ip"] == "150.254.10.25"


def test_status_disconnected():
    mock_proc = SimpleNamespace(
        returncode=0,
        stdout="Connection Status: Disconnected\n",
        stderr="",
    )
    with (
        patch("put_esys.services.vpn.find_trac_executable", return_value="C:\\trac.exe"),
        patch("put_esys.services.vpn.subprocess.run", return_value=mock_proc),
    ):
        status = vpn_service.get_status()

    assert status["installed"] is True
    assert status["connected"] is False


def test_connect_masks_password_on_error():
    mock_proc = SimpleNamespace(
        returncode=1,
        stdout="",
        stderr="Authentication failed for password SuperSecret123",
    )
    with (
        patch("put_esys.services.vpn.find_trac_executable", return_value="C:\\trac.exe"),
        patch("put_esys.services.vpn.subprocess.run", return_value=mock_proc),
    ):
        with pytest.raises(RuntimeError) as exc_info:
            vpn_service.connect("jan@student.put.poznan.pl", "SuperSecret123")

    assert "SuperSecret123" not in str(exc_info.value)
    assert "***" in str(exc_info.value)


def test_disconnect_success():
    mock_proc = SimpleNamespace(returncode=0, stdout="Disconnected.", stderr="")
    with (
        patch("put_esys.services.vpn.find_trac_executable", return_value="C:\\trac.exe"),
        patch("put_esys.services.vpn.subprocess.run", return_value=mock_proc),
    ):
        res = vpn_service.disconnect()
    assert res["connected"] is False


def test_check_public_ip_put_vs_external():
    with patch("put_esys.services.vpn.requests.get") as mock_get:
        mock_get.return_value.json.return_value = {"ip": "150.254.1.10"}
        mock_get.return_value.raise_for_status.return_value = None
        put_res = vpn_service.check_public_ip()

        mock_get.return_value.json.return_value = {"ip": "83.1.2.3"}
        ext_res = vpn_service.check_public_ip()

    assert put_res["is_put_network"] is True
    assert put_res["routing"] == "full-tunnel"
    assert ext_res["is_put_network"] is False
    assert ext_res["routing"] == "split-or-direct"


def test_cli_connect_uses_stored_credentials():
    mock_proc = SimpleNamespace(returncode=0, stdout="Connected", stderr="")
    with (
        patch(
            "put_esys.cli.vpn.load_credentials",
            return_value={"username": "u@student.put.poznan.pl", "password": "pw"},
        ),
        patch("put_esys.services.vpn.find_trac_executable", return_value="C:\\trac.exe"),
        patch("put_esys.services.vpn.subprocess.run", return_value=mock_proc),
    ):
        result = runner.invoke(app, ["vpn", "connect", "--json"])

    assert result.exit_code == 0
    assert '"connected": true' in result.stdout
    assert "pw" not in result.stdout
