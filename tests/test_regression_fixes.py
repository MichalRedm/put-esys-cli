from unittest.mock import MagicMock, patch

from requests.adapters import HTTPAdapter
from typer.testing import CliRunner

from put_esys.main import app
from put_esys.models.assignment import AssignmentInfo
from put_esys.services.auth import create_http_session


def test_create_http_session_mounts_retry_adapter():
    session = create_http_session()

    for scheme in ("http://", "https://"):
        adapter = session.get_adapter(scheme)
        assert isinstance(adapter, HTTPAdapter)
        retries = adapter.max_retries
        assert retries.total == 5
        assert retries.connect == 5
        assert retries.read == 5
        assert retries.backoff_factor == 1.0
        assert retries.allowed_methods is None


def test_assignment_show_non_json_does_not_raise_err_kwarg():
    runner = CliRunner()
    fake_info = AssignmentInfo(
        id="12345",
        title="Test Assignment",
        url="https://ekursy.put.poznan.pl/mod/assign/view.php?id=12345",
        intro="",
        tables=[],
    )

    mock_client = MagicMock()
    mock_client.session = MagicMock()
    mock_service = MagicMock()
    mock_service.get_assignment_info.return_value = (fake_info, None)

    with (
        patch("put_esys.cli.assignment.EKursyClient", return_value=mock_client),
        patch("put_esys.cli.assignment.AssignmentService", return_value=mock_service),
    ):
        result = runner.invoke(app, ["assignment", "show", "12345"])

    assert result.exit_code == 0, result.output
    assert "unexpected keyword argument 'err'" not in result.output
