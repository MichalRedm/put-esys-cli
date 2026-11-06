from typing import Optional

from pydantic import BaseModel, ConfigDict


class APDThesis(BaseModel):
    """Skeleton schema for APD thesis entry."""

    model_config = ConfigDict(frozen=True)

    id: Optional[str] = None
    title: str
    author: Optional[str] = None
    supervisor: Optional[str] = None
    status: Optional[str] = None
