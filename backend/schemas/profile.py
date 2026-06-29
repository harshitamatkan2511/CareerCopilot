from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class ExperienceItem(BaseModel):
    role: str
    company: str
    years: float
    description: str


class ProjectItem(BaseModel):
    name: str
    tech: List[str]
    description: str


class EducationItem(BaseModel):
    degree: str
    institution: str
    year: Optional[int] = None


class SalaryPreference(BaseModel):
    min: Optional[int] = None
    max: Optional[int] = None
    currency: str = "USD"


class ParsedProfile(BaseModel):
    skills: List[str]
    experience: List[ExperienceItem]
    projects: List[ProjectItem]
    education: List[EducationItem]
    domains: List[str]
    preferred_locations: List[str]
    salary_preference: Optional[SalaryPreference] = None


class ProfileOut(BaseModel):
    id: str
    user_id: str
    parsed_json: str
    updated_at: datetime

    class Config:
        from_attributes = True
