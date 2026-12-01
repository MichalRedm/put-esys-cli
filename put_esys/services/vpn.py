import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional

import requests

DEFAULT_SITE = "hellfire.put.poznan.pl"
PUT_IP_PREFIX = "150.254."
_TRAC_CANDIDATES = [
    r"C:\Program Files (x86)\CheckPoint\Endpoint Connect\trac.exe",
    r"C:\Program Files\CheckPoint\Endpoint Connect\trac.exe",
]


class VpnNotInstalledError(RuntimeError):
    """Raised when Check Point Endpoint Connect (trac.exe) is not found."""


def find_trac_executable() -> Optional[str]:
    """Locate Check Point Endpoint Connect's trac.exe CLI."""
    for candidate in _TRAC_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    return shutil.which("trac") or shutil.which("trac.exe")


def _mask_secret(text: str, secret: str) -> str:
    """Ensure a password never appears in error messages or logs."""
    if secret and text:
        return text.replace(secret, "***")
    return text


def _parse_trac_info(raw_output: str) -> Dict[str, Any]:
    """Parse `trac.exe info` stdout into structured fields."""
    lower = raw_output.lower()
    connected = (
        "status: connected" in lower
        or "connection status: connected" in lower
        or ("connected" in lower and "disconnected" not in lower and "not connected" not in lower)
    )

    site_match = re.search(r"(?:site|gateway)\s*:\s*(.+)", raw_output, re.IGNORECASE)
    ip_match = re.search(
        r"(?:office mode ip|ip address|assigned ip)\s*:\s*([0-9.]+)",
        raw_output,
        re.IGNORECASE,
    )

    return {
        "installed": True,
        "connected": connected,
        "site": site_match.group(1).strip() if site_match else None,
        "vpn_ip": ip_match.group(1).strip() if ip_match else None,
        "raw": raw_output.strip(),
    }


def get_status(trac_path: Optional[str] = None) -> Dict[str, Any]:
    """Return current Check Point VPN connection status."""
    exe = trac_path or find_trac_executable()
    if not exe:
        return {
            "installed": False,
            "connected": False,
            "site": None,
            "vpn_ip": None,
            "error": (
                "Check Point Endpoint Connect (trac.exe) not found. "
                "Install from eLogin -> eProgramy -> Oprogramowanie."
            ),
        }

    proc = subprocess.run(
        [exe, "info"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    parsed = _parse_trac_info(output)
    parsed["returncode"] = proc.returncode
    return parsed


def connect(
    username: str,
    password: str,
    site: str = DEFAULT_SITE,
    trac_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Connect to the PUT Campus VPN using Check Point trac.exe."""
    exe = trac_path or find_trac_executable()
    if not exe:
        raise VpnNotInstalledError(
            "Check Point Endpoint Connect (trac.exe) not found. "
            "Install from eLogin -> eProgramy -> Oprogramowanie."
        )

    proc = subprocess.run(
        [exe, "connect", "-s", site, "-u", username, "-p", password],
        capture_output=True,
        text=True,
        timeout=60,
    )
    stdout = _mask_secret(proc.stdout or "", password).strip()
    stderr = _mask_secret(proc.stderr or "", password).strip()

    if proc.returncode != 0:
        detail = stderr or stdout or f"trac.exe exited with code {proc.returncode}"
        raise RuntimeError(f"VPN connection failed: {detail}")

    return {
        "connected": True,
        "site": site,
        "username": username,
        "output": stdout,
    }


def disconnect(trac_path: Optional[str] = None) -> Dict[str, Any]:
    """Disconnect from the active Check Point VPN session."""
    exe = trac_path or find_trac_executable()
    if not exe:
        raise VpnNotInstalledError(
            "Check Point Endpoint Connect (trac.exe) not found. "
            "Install from eLogin -> eProgramy -> Oprogramowanie."
        )

    proc = subprocess.run(
        [exe, "disconnect"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    stdout = (proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()

    if proc.returncode != 0:
        detail = stderr or stdout or f"trac.exe exited with code {proc.returncode}"
        raise RuntimeError(f"VPN disconnect failed: {detail}")

    return {
        "connected": False,
        "output": stdout,
    }


def check_public_ip(timeout: int = 10) -> Dict[str, Any]:
    """Check public egress IP and detect PUT full-tunnel vs split/direct routing."""
    resp = requests.get("https://api.ipify.org?format=json", timeout=timeout)
    resp.raise_for_status()
    ip = resp.json().get("ip", "")
    is_put = ip.startswith(PUT_IP_PREFIX)
    return {
        "ip": ip,
        "is_put_network": is_put,
        "routing": "full-tunnel" if is_put else "split-or-direct",
    }
