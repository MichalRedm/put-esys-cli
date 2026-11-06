from typing import Dict, Optional

import requests
from bs4 import BeautifulSoup

from put_esys.services.auth import USER_AGENT, AuthError, SessionExpiredError
from put_esys.services.config import (
    _write_secure_json,
    ensure_app_dir,
    get_app_dir,
    load_credentials,
)

APD_SESSION_FILE = get_app_dir() / "apd_session.json"
APD_BASE_URL = "https://usosapd.put.poznan.pl"
APD_LOGIN_URL = f"{APD_BASE_URL}/auth/cas/login/"


def save_apd_session(cookies_dict: dict) -> None:
    _write_secure_json(APD_SESSION_FILE, cookies_dict)


def load_apd_session() -> Optional[Dict[str, str]]:
    if not APD_SESSION_FILE.exists():
        return None
    try:
        import json

        with open(APD_SESSION_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def delete_apd_session() -> None:
    if APD_SESSION_FILE.exists():
        APD_SESSION_FILE.unlink()


def authenticate_apd(username: str, password: str) -> bool:
    """
    Authenticate against USOS APD via PUT eLogin CAS/SSO.
    """
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    # 1. Initiate login flow via APD CAS login endpoint
    resp = session.get(APD_LOGIN_URL, timeout=30)
    soup = BeautifulSoup(resp.text, "html.parser")

    csrf_input = soup.find("input", {"name": "csrf_token"})
    if not csrf_input or not csrf_input.get("value"):
        raise AuthError("Could not locate CSRF token on APD eLogin page.")
    csrf_token = csrf_input["value"]

    # 2. Post credentials to eLogin
    login_url = resp.url
    resp = session.post(
        login_url,
        data={
            "login": username,
            "password": password,
            "csrf_token": csrf_token,
            "send": "",
        },
        headers={"Referer": resp.url},
        timeout=30,
    )

    # 3. Follow any SAML / CAS / redirect forms if present
    for _ in range(5):
        soup = BeautifulSoup(resp.text, "html.parser")
        form = (
            soup.find("form", {"id": "redirectForm"})
            or soup.find("form", {"name": "frm"})
            or soup.find("form")
        )

        if form and form.get("action"):
            from urllib.parse import urljoin

            action_url = urljoin(resp.url, form.get("action"))
            form_data = {
                inp.get("name"): inp.get("value", "")
                for inp in form.find_all("input")
                if inp.get("name")
            }
            resp = session.post(
                action_url, data=form_data, headers={"Referer": resp.url}, timeout=30
            )
        else:
            break

    # 4. Check for success in APD domain
    all_cookies = {cookie.name: cookie.value for cookie in session.cookies}
    is_in_apd = "usosapd.put.poznan.pl" in resp.url
    has_session_cookie = "sessionid" in all_cookies or "APD-CSRFTOKEN" in all_cookies

    # If login failed, eLogin stays on elogin domain with error message
    if "elogin.put.poznan.pl" in resp.url:
        soup = BeautifulSoup(resp.text, "html.parser")
        error_msg = soup.find(class_=lambda x: x and ("alert" in x or "error" in x))
        error_text = error_msg.get_text(strip=True) if error_msg else "Authentication failed"
        raise AuthError(f"APD authentication failed: {error_text}. Final URL: {resp.url}")

    if is_in_apd and has_session_cookie:
        ensure_app_dir()
        save_apd_session(all_cookies)
        return True

    raise AuthError(f"Unexpected response state during APD authentication. Final URL: {resp.url}")


def get_authenticated_apd_session() -> Optional[requests.Session]:
    cookies = load_apd_session()
    if not cookies:
        return None

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    session.cookies.update(cookies)

    def check_session_hook(response, *args, **kwargs):
        if "elogin.put.poznan.pl" in response.url or "/auth/cas/login" in response.url:
            raise SessionExpiredError(
                "APD session expired. Please re-authenticate using stored credentials."
            )

    session.hooks["response"].append(check_session_hook)
    return session


def ensure_authenticated_apd_session() -> Optional[requests.Session]:
    session = get_authenticated_apd_session()
    is_valid = False

    if session:
        try:
            resp = session.get(f"{APD_BASE_URL}/my-apd/", timeout=10)
            if resp.status_code == 200 and "elogin.put.poznan.pl" not in resp.url:
                is_valid = True
        except Exception:
            pass

    if is_valid:
        return session

    creds = load_credentials()
    if not creds:
        return None

    try:
        if authenticate_apd(creds["username"], creds["password"]):
            return get_authenticated_apd_session()
    except Exception:
        pass

    return None
