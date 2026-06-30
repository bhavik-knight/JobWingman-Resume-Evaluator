from pydantic import BaseModel


class SkillCategory(BaseModel):
    category: str
    items: list[str]


class ProjectItem(BaseModel):
    title: str
    context: str | None = None
    bullets: list[str]


class ExperienceItem(BaseModel):
    company: str
    role: str
    duration: str
    description: list[str]


class EducationItem(BaseModel):
    school: str
    degree: str | None = None
    year: str | None = None


class StructuredResume(BaseModel):
    name: str
    email: str
    phone: str
    summary: list[str]
    education: list[EducationItem]
    experience: list[ExperienceItem]
    volunteer: list[ExperienceItem]
    projects: list[ProjectItem]
    skills: list[SkillCategory]
