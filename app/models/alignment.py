from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class Section(BaseModel):
    id: str
    title: str
    text: str
    bbox: list[float] | None = None


class SkillCategory(BaseModel):
    category: str  # e.g., "Languages", "Frameworks/Libraries"
    items: list[str]  # e.g., ["Python", "SQL"]


class ProjectItem(BaseModel):
    title: str
    context: str | None = None  # e.g., "Data Analytics & Data Science"
    accomplishment_statements: list[str]
    links: list[str] = []


class ExperienceItem(BaseModel):
    company: str
    role: str
    duration: str  # Must strictly contain chronological dates or timelines
    project_focus: str | None = None  # To capture blocks like "Homent Project" safely
    description: list[str]  # Switched to a list of strings to preserve individual bullet integrity


class EducationItem(BaseModel):
    school: str
    degree: str | None = None
    year: str | None = None


class AwardWorkshopItem(BaseModel):
    title: str
    date: Optional[str] = "Not Specified"
    description: list[str] = Field(default_factory=list)


class ExtraCurricularItem(BaseModel):
    role: str
    organization: str
    duration: Optional[str] = "Not Specified"
    description: list[str] = Field(default_factory=list)


class StructuredResume(BaseModel):
    name: str
    email: str
    phone: str
    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None
    summary: list[str]  # Preserves multi-line summary impact
    education: list[EducationItem]
    experience: list[ExperienceItem]
    volunteer: list[ExperienceItem]  # Added to capture volunteer roles
    projects: list[ProjectItem]      # Reintroduced projects
    skills: list[SkillCategory]      # Switched from flat list to categorized map
    AwardsWorkshops: list[AwardWorkshopItem] = Field(default_factory=list)
    ExtraCurriculars: list[ExtraCurricularItem] = Field(default_factory=list)


class ParseResponse(BaseModel):
    rawText: str
    markdown: str
    sections: list[Section]
    structured: StructuredResume | None = None


class ParseRawResponse(BaseModel):
    rawText: str
    links: list[dict]


class EvaluateRequest(BaseModel):
    parsedResume: ParseResponse
    jobDescription: str


class Suggestion(BaseModel):
    regionId: str
    regionText: str
    type: str  # ADD, EXPAND, CLARIFY
    content: str
    rationale: str


class EvaluateResponse(BaseModel):
    score: int
    confidence: float
    suggestions: list[Suggestion]
    optimizedResume: StructuredResume | None = None


class EmailRequest(BaseModel):
    resume: str
    jobDescription: str
    company: str
    title: str


class EmailResponse(BaseModel):
    subject: str
    body: str


class CompareRequest(BaseModel):
    structured_resume: StructuredResume
    job_description: str


class MissingKeywordCategory(BaseModel):
    category: str
    skills: list[str]


class CompareResponse(BaseModel):
    match_score: int
    summary_analysis: str
    missing_keywords: list[MissingKeywordCategory]
    tailoring_recommendations: list[str]


class JobReferral(BaseModel):
    name: str | None = None
    email: str | None = None


class JobMetadata(BaseModel):
    position: str
    company: str
    job_posting_date: str
    deadline: str | None = None
    referral: JobReferral

    @field_validator("job_posting_date", "deadline", mode="before")
    @classmethod
    def normalize_date(cls, v: str | None) -> str | None:
        if not v or not v.strip():
            return None
        cleaned = v.strip()
        try:
            from dateutil import parser
            parsed = parser.parse(cleaned)
            return parsed.isoformat()
        except Exception:
            return cleaned


class EvaluationMetrics(BaseModel):
    match_score: int
    summary_analysis: str
    missing_keywords: list[dict] = Field(default_factory=list)
    tailoring_recommendations: list[str] = Field(default_factory=list)
    suggestions: list[dict] = Field(default_factory=list)

    @field_validator("missing_keywords", mode="before")
    @classmethod
    def normalize_missing_keywords(cls, v: list | None) -> list:
        if not v or not isinstance(v, list):
            return []
        
        # Coerce any strings to dicts first
        coerced = [
            {"keyword": item, "category": "Core Requirement"} if isinstance(item, str) else item
            for item in v
        ]
        
        normalized_keywords = {}
        for item in coerced:
            if isinstance(item, dict):
                cat = item.get("category") or "Core Requirement"
                kw = item.get("keyword") or item.get("skills")
                if isinstance(kw, list):
                    skills = kw
                else:
                    skills = [str(kw)] if kw else []
                
                if cat not in normalized_keywords:
                    normalized_keywords[cat] = []
                normalized_keywords[cat].extend(skills)
                
        return [
            {"category": cat, "skills": list(set(skills))}
            for cat, skills in normalized_keywords.items()
        ]

    @field_validator("suggestions", mode="before")
    @classmethod
    def normalize_suggestions(cls, v: list | None) -> list:
        if not v or not isinstance(v, list):
            return []
        
        coerced = [
            {"text": item, "priority": "Medium"} if isinstance(item, str) else item
            for item in v
        ]
        
        normalized_suggestions = []
        for item in coerced:
            if isinstance(item, dict):
                content_val = item.get("text") or item.get("content") or ""
                priority_val = item.get("priority") or "Medium"
                normalized_suggestions.append({
                    "regionId": str(item.get("regionId", "general")),
                    "regionText": str(item.get("regionText", "resume")),
                    "type": str(item.get("type", "ADD")),
                    "content": str(content_val),
                    "rationale": str(item.get("rationale", f"Priority: {priority_val}"))
                })
        return normalized_suggestions


class UnifiedEvaluateResponse(BaseModel):
    job_metadata: JobMetadata
    extracted_profile: StructuredResume
    evaluation_metrics: EvaluationMetrics
    markdown: Optional[str] = None
