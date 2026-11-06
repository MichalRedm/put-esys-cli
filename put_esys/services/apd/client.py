from typing import Optional

import requests

from put_esys.services.apd.auth import ensure_authenticated_apd_session


class APDClient:
    """
    Client for interacting with Poznan University of Technology APD
    (Archiwum Prac Dyplomowych) system at https://usosapd.put.poznan.pl/
    """

    def __init__(self, session: Optional[requests.Session] = None):
        self.session = session
        if not self.session:
            self.session = ensure_authenticated_apd_session()

    @property
    def is_authenticated(self) -> bool:
        return self.session is not None
