# app/evaluate/schemas.py
from pydantic import BaseModel

class SeniorityAlignment(BaseModel):
    matched: bool
    reason: str

class EvaluationRequest(BaseModel):
    resume_data: dict
    job_description: str

class EvaluationResponse(BaseModel):
    match_score: int
    hard_skills_score: int
    seniority_fit_score: int
    project_complexity_score: int
    metric_density_score: int
    seniority_alignment: SeniorityAlignment
    core_skill_gaps: list[str]
    matched_strengths: list[str]
    analytical_summary: str
