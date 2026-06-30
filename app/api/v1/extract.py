# app/routes/extract.py
import logging
import json
from fastapi import APIRouter, HTTPException, Form
from pydantic import BaseModel
from typing import Optional

from app.models.alignment import ExperienceItem, SkillCategory, ProjectItem, EducationItem, AwardWorkshopItem, ExtraCurricularItem
from app.services.extraction.orchestrator import extract_resume_pipeline

logger = logging.getLogger("jobwingman-resume-evaluator.routes.extract")
router = APIRouter(prefix="/api/v1")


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


@router.post("/extract-structured", response_model=ExtractStructuredResponse)
async def extract_structured(
    rawText: str = Form(..., description="The raw resume text stream"),
    links: str = Form("[]", description="JSON array string of extracted links, e.g. []")
):
    logger.info("Received request for /api/v1/extract-structured")
    
    try:
        links_list = json.loads(links) if links.strip() else []
        if not isinstance(links_list, list):
            links_list = []
    except Exception:
        links_list = []
        
    try:
        llm_data = extract_resume_pipeline(rawText, links_list)
        return ExtractStructuredResponse.model_validate(llm_data)
    except Exception as e:
        logger.exception("Failed structured extraction orchestrator")
        raise HTTPException(status_code=500, detail=f"Structured extraction failure: {str(e)}")
