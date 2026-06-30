from typing import Optional
from pydantic import BaseModel
from app.models.alignment import (
    ExperienceItem,
    SkillCategory,
    ProjectItem,
    EducationItem,
    AwardWorkshopItem,
    ExtraCurricularItem,
)


class ExtractStructuredResponse(BaseModel):
    name: str
    email: str
    phone: str
    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None
    Summary: list[str] = []
    ProfessionalExperience: list[ExperienceItem] = []
    VolunteerExperience: list[ExperienceItem] = []
    Skills: list[SkillCategory] = []
    Education: list[EducationItem] = []
    Projects: list[ProjectItem] = []
    AwardsWorkshops: list[AwardWorkshopItem] = []
    ExtraCurriculars: list[ExtraCurricularItem] = []
    seniority_level: str = "Junior"
