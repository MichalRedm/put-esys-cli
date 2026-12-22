from typing import List, Optional

from pydantic import BaseModel


class SubmittedFile(BaseModel):
    name: str
    url: str


class AssignmentRow(BaseModel):
    key: str
    value: str
    files: List[SubmittedFile]


class AssignmentInfo(BaseModel):
    id: str
    title: str
    intro: str
    tables: List[List[AssignmentRow]]
    course_id: Optional[str] = None
    course_name: Optional[str] = None
