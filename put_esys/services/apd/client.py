from typing import Callable, Dict, List, Optional

import requests

from put_esys.models.apd import APDTopicBrowseResult, APDTopicDetails, APDTopicSummary
from put_esys.services.apd.auth import ensure_authenticated_apd_session
from put_esys.services.apd.topics import (
    clear_topic_filters,
    fetch_all_topics,
    fetch_all_topics_detailed,
    fetch_topic_details,
    fetch_topics_page,
    query_departments,
    query_study_fields,
    set_topic_filters,
)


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

    def ensure_auth(self) -> requests.Session:
        if not self.session:
            raise RuntimeError("USOS APD session is not authenticated. Run 'put-esys apd login'.")
        return self.session

    def query_study_fields(self, query: str) -> List[Dict[str, str]]:
        return query_study_fields(self.ensure_auth(), query)

    def query_departments(self, query: str) -> List[Dict[str, str]]:
        return query_departments(self.ensure_auth(), query)

    def set_filters(
        self,
        thesis_type: Optional[str] = None,
        study_field: Optional[str] = None,
        status: Optional[str] = None,
        department: Optional[str] = None,
        query: Optional[str] = None,
    ) -> None:
        set_topic_filters(
            self.ensure_auth(),
            thesis_type=thesis_type,
            study_field=study_field,
            status=status,
            department=department,
            query=query,
        )

    def clear_filters(self) -> None:
        clear_topic_filters(self.ensure_auth())

    def list_topics(self, page: int = 1) -> APDTopicBrowseResult:
        return fetch_topics_page(self.ensure_auth(), page=page)

    def get_all_topics(self) -> List[APDTopicSummary]:
        return fetch_all_topics(self.ensure_auth())

    def get_all_topics_detailed(
        self,
        progress_callback: Optional[Callable[[int, int, APDTopicSummary], None]] = None,
    ) -> List[APDTopicDetails]:
        return fetch_all_topics_detailed(self.ensure_auth(), progress_callback=progress_callback)

    def get_topic(self, topic_id_or_url: str) -> APDTopicDetails:
        return fetch_topic_details(self.ensure_auth(), topic_id_or_url)
