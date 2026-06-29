from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class ApplicationStatusUpdate(BaseModel):
    status: str  # saved | applied | ignored


class ApplicationOut(BaseModel):
    id: str
    user_id: str
    job_id: str
    status: str
    applied_at: Optional[datetime]

    class Config:
        from_attributes = True


class GeneratedDocOut(BaseModel):
    id: str
    type: str
    content: str
    validation_flags_json: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True
