import re
from typing import Callable, Dict, List, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from put_esys.models.apd import APDTopicBrowseResult, APDTopicDetails, APDTopicSummary
from put_esys.services.apd.auth import APD_BASE_URL


def query_study_fields(
    session: requests.Session, query: str
) -> List[Dict[str, str]]:
    """
    Query autocomplete study fields endpoint.
    Returns list of {'id': code, 'name': name}.
    """
    url = f"{APD_BASE_URL}/topics/selector/study-fields/"
    resp = session.get(url, params={"query": query.lower()}, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    return [
        {"id": item["id"], "name": item["name"]}
        for item in data.get("items", [])
        if "id" in item
    ]


def query_departments(
    session: requests.Session, query: str
) -> List[Dict[str, str]]:
    """
    Query autocomplete departments endpoint.
    Returns list of {'id': code, 'name': name}.
    """
    url = f"{APD_BASE_URL}/topics/selector/visible-depts/"
    resp = session.get(url, params={"query": query.lower()}, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    return [
        {"id": item["id"], "name": item["name"]}
        for item in data.get("items", [])
        if "id" in item
    ]


def set_topic_filters(
    session: requests.Session,
    thesis_type: Optional[str] = None,
    study_field: Optional[str] = None,
    status: Optional[str] = None,
    department: Optional[str] = None,
    query: Optional[str] = None,
) -> None:
    """
    Applies search filters via POST to /topics/browse/filter/set/.
    """
    browse_url = f"{APD_BASE_URL}/topics/browse/"
    resp = session.get(browse_url, timeout=20)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    csrf_input = soup.find("input", {"name": "csrfmiddlewaretoken"})
    csrf_token = csrf_input["value"] if csrf_input else ""

    dept_code = ""
    dept_query = ""
    if department:
        matches = query_departments(session, department)
        if matches:
            dept_code = matches[0]["id"]
            dept_query = matches[0]["name"]
        else:
            dept_query = department

    field_code = ""
    field_query = ""
    if study_field:
        matches = query_study_fields(session, study_field)
        if matches:
            field_code = matches[0]["id"]
            field_query = matches[0]["name"]
        else:
            field_query = study_field

    post_data = {
        "csrfmiddlewaretoken": csrf_token,
        "department": dept_code,
        "query": query or dept_query,
        "type": thesis_type or "",
        "study_field_code": field_code,
        "study_field_query": field_query,
        "status": status or "",
    }

    set_url = f"{APD_BASE_URL}/topics/browse/filter/set/"
    filter_resp = session.post(
        set_url,
        data=post_data,
        headers={"Referer": browse_url},
        timeout=20,
    )
    filter_resp.raise_for_status()


def clear_topic_filters(session: requests.Session) -> None:
    """
    Clears active filters on APD topics.
    """
    url = f"{APD_BASE_URL}/topics/browse/filter/clear/"
    resp = session.get(url, timeout=20)
    resp.raise_for_status()


def parse_topic_row(tr) -> Optional[APDTopicSummary]:
    tds = tr.find_all("td")
    if len(tds) < 6:
        return None

    # First td: title and dept link
    a_topic = tds[0].find("a", href=lambda h: h and "/topics/show/" in h)
    if not a_topic:
        return None

    href = a_topic.get("href", "")
    topic_url = urljoin(APD_BASE_URL, href)
    match_id = re.search(r"/topics/show/(\d+)/", href)
    topic_id = match_id.group(1) if match_id else href

    title = a_topic.get_text(" ", strip=True)

    a_dept = tds[0].find("a", href=lambda h: h and "jednostki" in h)
    department = a_dept.get_text(" ", strip=True) if a_dept else None

    supervisor = tds[1].get_text(" ", strip=True) or None
    study_fields = tds[2].get_text(" ", strip=True) or None
    thesis_type = tds[3].get_text(" ", strip=True) or None
    status = tds[4].get_text(" ", strip=True) or None
    updated_date = tds[5].get_text(" ", strip=True) or None

    return APDTopicSummary(
        id=topic_id,
        title=title,
        url=topic_url,
        department=department,
        supervisor=supervisor,
        study_fields=study_fields,
        thesis_type=thesis_type,
        status=status,
        updated_date=updated_date,
    )


def fetch_topics_page(
    session: requests.Session, page: int = 1
) -> APDTopicBrowseResult:
    """
    Fetches a specific page of topics from /topics/browse/.
    """
    url = f"{APD_BASE_URL}/topics/browse/?page={page}&order=update_date"
    resp = session.get(url, timeout=20)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")

    # Determine total count
    total_count = 0
    elem = soup.find(string=lambda x: x and "Elementy" in x)
    if elem and elem.parent:
        text = elem.parent.get_text(" ", strip=True)
        m = re.search(r"z\s+(\d+)", text)
        if m:
            total_count = int(m.group(1))

    table = soup.find("table")
    topics: List[APDTopicSummary] = []
    if table:
        for tr in table.find_all("tr"):
            topic = parse_topic_row(tr)
            if topic:
                topics.append(topic)

    if total_count == 0:
        total_count = len(topics)

    return APDTopicBrowseResult(
        total_count=total_count,
        page=page,
        topics=topics,
    )


def fetch_all_topics(session: requests.Session) -> List[APDTopicSummary]:
    """
    Fetches all topics across all pages according to current filters.
    """
    first_page = fetch_topics_page(session, page=1)
    all_topics = list(first_page.topics)
    total_count = first_page.total_count

    # Each page contains at most 30 items
    items_per_page = 30
    total_pages = (total_count + items_per_page - 1) // items_per_page

    for page_num in range(2, total_pages + 1):
        res = fetch_topics_page(session, page=page_num)
        all_topics.extend(res.topics)

    return all_topics


def fetch_topic_details(
    session: requests.Session,
    topic_id_or_url: str,
    updated_date: Optional[str] = None,
) -> APDTopicDetails:
    """
    Fetches detailed view for a single topic (e.g. /topics/show/26693/).
    """
    if topic_id_or_url.startswith("http"):
        url = topic_id_or_url
        match = re.search(r"/topics/show/(\d+)/?", url)
        topic_id = match.group(1) if match else topic_id_or_url
    else:
        topic_id = topic_id_or_url.strip("/")
        url = f"{APD_BASE_URL}/topics/show/{topic_id}/"

    resp = session.get(url, timeout=20)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")

    # Extract title from h1 or span
    title = ""
    h1 = soup.find("h1")
    if h1:
        title_span = h1.find("span", class_="block")
        if title_span:
            title = title_span.get_text(" ", strip=True)
        else:
            title = h1.get_text(" ", strip=True)

    fields: Dict[str, str] = {}
    table = soup.find("table")
    if table:
        for tr in table.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) >= 2:
                key = tds[0].get_text(" ", strip=True).rstrip(":")
                val = " ".join(tds[1].get_text(" ", strip=True).split())
                fields[key] = val

    if not title:
        title = fields.get("Temat pracy w języku oryginału", "")

    # Clean organizational info if it contains a link
    org_info = fields.get("Informacje organizacyjne")
    if table and org_info:
        for tr in table.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) >= 2 and "organizacyjne" in tds[0].get_text():
                a = tds[1].find("a")
                if a and a.get("href"):
                    org_info = a["href"]

    return APDTopicDetails(
        id=topic_id,
        title=title,
        url=url,
        preferred_language=fields.get("Preferowany język pracy"),
        description=fields.get("Opis tematu"),
        thesis_type=fields.get("Typ pracy"),
        study_fields=fields.get("Kierunki studiów"),
        organizational_info=org_info,
        proposer=fields.get("Osoba zgłaszająca temat"),
        supervisor=fields.get("Przewidywany opiekun pracy"),
        department=fields.get("Jednostka organizacyjna"),
        max_authors=fields.get("Maksymalna liczba autorów pracy"),
        status=fields.get("Status tematu"),
        updated_date=updated_date,
    )


def fetch_all_topics_detailed(
    session: requests.Session,
    progress_callback: Optional[Callable[[int, int, APDTopicSummary], None]] = None,
) -> List[APDTopicDetails]:
    """
    Fetches all matching topics, then fetches full details for each topic.
    Calls progress_callback(current_index, total_count, summary) if provided.
    """
    summaries = fetch_all_topics(session)
    detailed_topics: List[APDTopicDetails] = []
    total = len(summaries)

    for idx, summary in enumerate(summaries, start=1):
        if progress_callback:
            progress_callback(idx, total, summary)
        details = fetch_topic_details(
            session, summary.id, updated_date=summary.updated_date
        )
        detailed_topics.append(details)

    return detailed_topics
