from pydantic import BaseModel, Field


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
    core_skill_gaps: list[str] = Field(default_factory=list)
    matched_strengths: list[str] = Field(default_factory=list)
    analytical_summary: str


class EvaluationMetrics(BaseModel):
    match_score: int
    summary_analysis: str
    missing_keywords: list[dict] = Field(default_factory=list)
    tailoring_recommendations: list[str] = Field(default_factory=list)
    suggestions: list[dict] = Field(default_factory=list)
