from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class JobOut(BaseModel):
    id: str
    title: str
    company: str
    location: Optional[str]
    salary_min: Optional[float]
    salary_max: Optional[float]
    description: str
    url: Optional[str]
    fetched_at: datetime

    class Config:
        from_attributes = True


class RankedJobOut(BaseModel):
    job: JobOut
    match_score: float
    growth_score: float
    final_score: float
    risk_label: str
    score_breakdown: dict
    explainability: dict
