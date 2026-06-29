from pydantic import BaseModel
from typing import List


class SkillGap(BaseModel):
    skill: str
    frequency: int
    learning_weeks: int


class LearningRoadmapItem(BaseModel):
    skill: str
    learning_weeks: int
    jobs_unlocked_pct: int
    suggested_resources: List[str]


class CareerCoachOut(BaseModel):
    top_jobs_analysed: int
    skill_gaps: List[SkillGap]
    learning_roadmap: List[LearningRoadmapItem]
    summary: str
