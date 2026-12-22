from typing import Optional

from pydantic import BaseModel


class CalendarEvent(BaseModel):
    id: str
    title: str
    due_timestamp: int
    due_date: str
    course_id: Optional[str] = None
    course_name: Optional[str] = None
    event_type: str = "other"
    module_name: Optional[str] = None
    url: Optional[str] = None
    description: Optional[str] = None
