from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class APDTopicSummary(BaseModel):
    """Summary of a thesis topic in APD browse listing."""

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    url: str
    department: Optional[str] = None
    supervisor: Optional[str] = None
    study_fields: Optional[str] = None
    thesis_type: Optional[str] = None
    status: Optional[str] = None
    updated_date: Optional[str] = None


class APDTopicDetails(BaseModel):
    """Detailed information for a single thesis topic."""

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    url: str
    preferred_language: Optional[str] = None
    description: Optional[str] = None
    thesis_type: Optional[str] = None
    study_fields: Optional[str] = None
    organizational_info: Optional[str] = None
    proposer: Optional[str] = None
    supervisor: Optional[str] = None
    department: Optional[str] = None
    max_authors: Optional[str] = None
    status: Optional[str] = None
    updated_date: Optional[str] = None


class APDTopicBrowseResult(BaseModel):
    """Paginated collection of topics with total count."""

    model_config = ConfigDict(frozen=True)

    total_count: int
    page: int
    topics: List[APDTopicSummary]
