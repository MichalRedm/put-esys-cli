import json
from typing import Dict, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from put_esys.services.auth import USER_AGENT, AuthError, SessionExpiredError
from put_esys.services.config import (
    _write_secure_json,
    ensure_app_dir,
    get_app_dir,
    load_credentials,
)

EPROGRAMY_SESSION_FILE = get_app_dir() / "eprogramy_session.json"
EPROGRAMY_BASE_URL = "https://eprogramy.put.poznan.pl"
EPROGRAMY_AUTH_URL = (
    "https://elogin.put.poznan.pl/app/authorize?system=eprogramy.esys.put.poznan.pl"
)


def save_eprogramy_session(cookies_dict: dict) -> None:
    _write_secure_json(EPROGRAMY_SESSION_FILE, cookies_dict)


def load_eprogramy_session() -> Optional[Dict[str, str]]:
    if not EPROGRAMY_SESSION_FILE.exists():
        return None
    try:
        with open(EPROGRAMY_SESSION_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def delete_eprogramy_session() -> None:
    if EPROGRAMY_SESSION_FILE.exists():
        EPROGRAMY_SESSION_FILE.unlink()


def authenticate_eprogramy(username: str, password: str) -> bool:
    """Authenticate against PUT eProgramy via PUT eLogin SSO."""
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    resp = session.get(EPROGRAMY_AUTH_URL, timeout=30)
    soup = BeautifulSoup(resp.text, "html.parser")

    csrf_input = soup.find("input", {"name": "csrf_token"})
    if not csrf_input or not csrf_input.get("value"):
        raise AuthError("Could not locate CSRF token on eProgramy eLogin page.")
    csrf_token = csrf_input["value"]

    resp = session.post(
        resp.url,
        data={
            "login": username,
            "password": password,
            "csrf_token": csrf_token,
            "send": "",
        },
        headers={"Referer": resp.url},
        timeout=30,
    )

    for _ in range(5):
        soup = BeautifulSoup(resp.text, "html.parser")
        form = (
            soup.find("form", {"id": "redirectForm"})
            or soup.find("form", {"name": "frm"})
            or soup.find("form")
        )
        if form and form.get("action"):
            action_url = urljoin(resp.url, form.get("action"))
            form_data = {
                inp.get("name"): inp.get("value", "")
                for inp in form.find_all("input")
                if inp.get("name")
            }
            resp = session.post(
                action_url,
                data=form_data,
                headers={"Referer": resp.url},
                timeout=30,
            )
        else:
            break

    all_cookies = {cookie.name: cookie.value for cookie in session.cookies}
    if "elogin.put.poznan.pl" in resp.url:
        soup = BeautifulSoup(resp.text, "html.parser")
        error_msg = soup.find(class_=lambda x: x and ("alert" in x or "error" in x))
        error_text = error_msg.get_text(strip=True) if error_msg else "Authentication failed"
        raise AuthError(f"eProgramy authentication failed: {error_text}. Final URL: {resp.url}")

    if "eprogramy.put.poznan.pl" in resp.url or "eprogramyesys" in all_cookies:
        ensure_app_dir()
        save_eprogramy_session(all_cookies)
        return True

    raise AuthError(f"Unexpected response state during eProgramy auth. Final URL: {resp.url}")


def get_authenticated_eprogramy_session() -> Optional[requests.Session]:
    cookies = load_eprogramy_session()
    if not cookies:
        return None

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    session.cookies.update(cookies)

    def check_session_hook(response, *args, **kwargs):
        if "elogin.put.poznan.pl" in response.url:
            raise SessionExpiredError(
                "eProgramy session expired. Please run 'put-esys eprogramy login'."
            )

    session.hooks["response"].append(check_session_hook)
    return session


def ensure_authenticated_eprogramy_session() -> Optional[requests.Session]:
    session = get_authenticated_eprogramy_session()
    if session:
        try:
            resp = session.get(f"{EPROGRAMY_BASE_URL}/?do=Main", timeout=10)
            if resp.status_code == 200 and "elogin.put.poznan.pl" not in resp.url:
                return session
        except Exception:
            pass

    creds = load_credentials()
    if not creds:
        return None

    try:
        if authenticate_eprogramy(creds["username"], creds["password"]):
            return get_authenticated_eprogramy_session()
    except Exception:
        pass

    return None
