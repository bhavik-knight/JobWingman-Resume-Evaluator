from typing import TypedDict


class AgentState(TypedDict):
    resume_markdown: str
    resume_sections: list[dict[str, object]]
    job_description: str
    extracted_requirements: list[str]
    missing_skills: list[str]
    missing_keywords: list[dict[str, object]]
    region_mapping: dict[str, str]  # region_id -> original_text
    suggestions: list[dict[str, object]]
    score: int
    confidence: float
    validation_passed: bool
    validation_errors: list[str]
    iterations: int
    structured_resume: dict[str, object]
    optimized_resume: dict[str, object]
