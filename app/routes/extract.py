# app/routes/extract.py
import logging
import json
import re
from fastapi import APIRouter, HTTPException, Form
from pydantic import BaseModel
from typing import Optional

from app.schemas.alignment import ExperienceItem, SkillCategory, ProjectItem, EducationItem
from app.config import PARSING_MODEL

logger = logging.getLogger("jobwingman-resume-evaluator.routes.extract")
router = APIRouter(prefix="/api/v1")


def coerce_to_string(val) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return " / ".join(str(item).strip() for item in val if str(item).strip())
    return str(val).strip()


def coerce_to_list_of_strings(val) -> list[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return [str(item).strip() for item in val if str(item).strip()]
    if isinstance(val, str):
        lines = [line.strip() for line in val.split("\n") if line.strip()]
        return lines if lines else [val.strip()]
    return [str(val).strip()]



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
    AwardsWorkshops: list[str] = []
    seniority_level: str = "Junior"



SYSTEM_PROMPT = (
    "You are a high-fidelity resume structuring assistant. Your goal is to map the provided raw resume text into the required JSON schema.\n"
    "Use the provided Global Entity Pool to verify all technical skills, names, and organizations.\n"
    "If a section like 'Awards', 'Workshops', or 'Projects' exists in the raw text, make sure to include it in the schema under the appropriate fields.\n\n"
    "You MUST respond ONLY with a valid JSON object matching the following structure:\n"
    "{\n"
    '  "name": "Candidate Name",\n'
    '  "email": "Email Address",\n'
    '  "phone": "Phone Number",\n'
    '  "linkedin": "LinkedIn URL or empty string",\n'
    '  "github": "GitHub URL or empty string",\n'
    '  "portfolio": "Portfolio URL or empty string",\n'
    '  "Summary": ["Summary bullet points/statements"],\n'
    '  "ProfessionalExperience": [\n'
    "    {\n"
    '      "company": "Company Name",\n'
    '      "role": "Role Title",\n'
    '      "duration": "Duration (dates/timelines)",\n'
    '      "project_focus": "Project focus or null",\n'
    '      "description": ["Responsibility/accomplishment bullet points"]\n'
    "    }\n"
    "  ],\n"
    '  "VolunteerExperience": [\n'
    "    {\n"
    '      "company": "Organization Name",\n'
    '      "role": "Role Title",\n'
    '      "duration": "Duration (dates/timelines)",\n'
    '      "project_focus": "Project focus or null",\n'
    '      "description": ["Volunteer bullet points"]\n'
    "    }\n"
    "  ],\n"
    '  "Skills": [\n'
    "    {\n"
    '      "category": "Skill Category (e.g. Languages, Frameworks, etc.)",\n'
    '      "items": ["Skill item"]\n'
    "    }\n"
    "  ],\n"
    '  "Education": [\n'
    "    {\n"
    '      "school": "School Name",\n'
    '      "degree": "Degree/Major or null",\n'
    '      "year": "Graduation year or date range (e.g. Sep 2025 - Present) - MUST NOT be null if dates are present next to the school name"\n'
    "    }\n"
    "  ],\n"
    '  "Projects": [\n'
    "    {\n"
    '      "title": "Project Title",\n'
    '      "context": "Project context/technologies used or null",\n'
    '      "accomplishment_statements": ["Accomplishment bullet points"],\n'
    '      "links": ["Project link or empty"]\n'
    "    }\n"
    "  ],\n"
    '  "AwardsWorkshops": ["Award or workshop name"]\n'
    "}\n\n"
    "Ensure all array fields default to an empty array `[]` if not present in the resume text.\n"
    "Ensure that no markdown wraps the response and return ONLY valid raw JSON."
)


def inject_links_to_structured_data(data: dict, links: list[dict]) -> dict:
    """Helper to associate extracted links to matching project scopes and profile urls"""
    for link in links:
        l_type = link.get("type")
        url = link.get("url")
        
        if l_type == "linkedin" and not data.get("linkedin"):
            data["linkedin"] = url
        elif l_type == "github" and not data.get("github"):
            data["github"] = url
        elif (l_type == "portfolio" or l_type == "website") and not data.get("portfolio"):
            if "linkedin" not in url and "github" not in url:
                data["portfolio"] = url
        elif l_type == "email" and not data.get("email"):
            data["email"] = url.replace("mailto:", "").strip()

    # Match links against project structures
    for proj in data.get("Projects", []):
        p_title = proj.get("title", "").lower()
        p_context = (proj.get("context") or "").lower()
        p_statements = [s.lower() for s in proj.get("accomplishment_statements", [])]
        p_links = proj.get("links", [])
        if not isinstance(p_links, list):
            p_links = [p_links] if p_links else []

        for link in links:
            url = link.get("url")
            label = (link.get("text") or "").lower()
            if not url or url in p_links:
                continue

            label_match = label and (label in p_title or label in p_context or any(label in s for s in p_statements))
            url_match = url.lower() in p_title or url.lower() in p_context or any(url.lower() in s for s in p_statements)
            
            # Special logic for Tableau high-dimensional analytics project
            if "tableau" in url.lower() and ("dimensional" in p_title or "demand" in p_title or "tableau" in p_title):
                label_match = True
                
            if label_match or url_match:
                formatted = f"[{link.get('text')}]({url})" if link.get("text") else url
                if formatted not in p_links:
                    p_links.append(formatted)
                    
        proj["links"] = p_links
        
    return data


@router.post("/extract-structured", response_model=ExtractStructuredResponse)
async def extract_structured(
    rawText: str = Form(..., description="The raw resume text stream"),
    links: str = Form("[]", description="JSON array string of extracted links, e.g. []"),
    model_target: str = Form("qwen2.5:7b", description="Dynamic target model name")
):
    logger.info("Received request for /api/v1/extract-structured")
    
    try:
        links_list = json.loads(links) if links.strip() else []
        if not isinstance(links_list, list):
            links_list = []
    except Exception:
        links_list = []
        
    try:
        # Stage 1: Encoder-Tagger Pass (High-Precision Extraction)
        from app.parsers.entity_tagger import extract_clean_entities, extract_clean_skills
        bert_entities = extract_clean_entities(rawText)
        bert_skills = extract_clean_skills(rawText)
        
        global_entity_pool = {
            "skills": bert_skills,
            "names": bert_entities.get("NAME") or bert_entities.get("CANDIDATE NAME") or [],
            "emails": bert_entities.get("EMAIL") or bert_entities.get("EMAIL ADDRESS") or [],
            "phones": bert_entities.get("PHONE") or bert_entities.get("PHONE NUMBER") or [],
            "organizations": bert_entities.get("ORG") or bert_entities.get("ORGANIZATION") or [],
            "dates": bert_entities.get("DATE") or [],
        }
        
        # Stage 2: Generative Structuring Pass (LLM-Based Grouping)
        user_content = f"Raw Resume Text:\n{rawText}\n\nGlobal Entity Pool:\n{json.dumps(global_entity_pool, indent=2)}"
        
        from app.parsers.schema_validator import query_sub_loop
        llm_data = query_sub_loop(SYSTEM_PROMPT, user_content, "structured_extraction", target_model=model_target)
        
        if not llm_data:
            llm_data = {}
            
        # Ensure names/emails/phones are supplemented via BERT/fallbacks if missing
        if not llm_data.get("name") and global_entity_pool["names"]:
            llm_data["name"] = global_entity_pool["names"][0]
        if not llm_data.get("email") and global_entity_pool["emails"]:
            llm_data["email"] = global_entity_pool["emails"][0]
        if not llm_data.get("phone") and global_entity_pool["phones"]:
            llm_data["phone"] = global_entity_pool["phones"][0]
            
        # Format/coerce types of fields returned from LLM to match Pydantic expectations
        llm_data["name"] = coerce_to_string(llm_data.get("name"))
        
        from app.parsers.profile_normalizer import clean_email
        email_clean = clean_email(coerce_to_string(llm_data.get("email")))
        if email_clean:
            llm_data["email"] = f"[{email_clean}](mailto:{email_clean})"
        else:
            llm_data["email"] = ""
            
        llm_data["phone"] = coerce_to_string(llm_data.get("phone"))
        llm_data["linkedin"] = coerce_to_string(llm_data.get("linkedin"))
        llm_data["github"] = coerce_to_string(llm_data.get("github"))
        llm_data["portfolio"] = coerce_to_string(llm_data.get("portfolio"))
        
        # Ensure Summary is a list of strings
        llm_data["Summary"] = coerce_to_list_of_strings(llm_data.get("Summary"))
        
        # Ensure ProfessionalExperience matches ExperienceItem
        prof_list = []
        for exp in llm_data.get("ProfessionalExperience", []):
            if isinstance(exp, dict):
                prof_list.append({
                    "company": coerce_to_string(exp.get("company")),
                    "role": coerce_to_string(exp.get("role")),
                    "duration": coerce_to_string(exp.get("duration")),
                    "project_focus": coerce_to_string(exp.get("project_focus")) or None,
                    "description": coerce_to_list_of_strings(exp.get("description"))
                })
        llm_data["ProfessionalExperience"] = prof_list
        
        # Ensure VolunteerExperience matches ExperienceItem
        vol_list = []
        for exp in llm_data.get("VolunteerExperience", []):
            if isinstance(exp, dict):
                vol_list.append({
                    "company": coerce_to_string(exp.get("company")),
                    "role": coerce_to_string(exp.get("role")),
                    "duration": coerce_to_string(exp.get("duration")),
                    "project_focus": coerce_to_string(exp.get("project_focus")) or None,
                    "description": coerce_to_list_of_strings(exp.get("description"))
                })
        llm_data["VolunteerExperience"] = vol_list
        
        # Ensure Skills matches list[SkillCategory]
        skills_list = []
        for sk in llm_data.get("Skills", []):
            if isinstance(sk, dict):
                skills_list.append({
                    "category": coerce_to_string(sk.get("category")),
                    "items": coerce_to_list_of_strings(sk.get("items"))
                })
        llm_data["Skills"] = skills_list
        
        # Ensure Education matches list[EducationItem]
        edu_list = []
        for edu in llm_data.get("Education", []):
            if isinstance(edu, dict):
                edu_list.append({
                    "school": coerce_to_string(edu.get("school")),
                    "degree": coerce_to_string(edu.get("degree")) or None,
                    "year": coerce_to_string(edu.get("year")) or None
                })
        llm_data["Education"] = edu_list
        
        # Enforce education year fallback from raw text if missing
        from app.parsers.schema_validator import fallback_extract_year
        for edu in llm_data["Education"]:
            if not edu.get("year") or edu.get("year") == "Not Specified":
                year_fallback = fallback_extract_year(edu, rawText)
                if year_fallback and year_fallback != "Not Specified":
                    edu["year"] = year_fallback
                else:
                    edu["year"] = None
        
        # Ensure Projects matches list[ProjectItem]
        proj_list = []
        for proj in llm_data.get("Projects", []):
            if isinstance(proj, dict):
                proj_list.append({
                    "title": coerce_to_string(proj.get("title")),
                    "context": coerce_to_string(proj.get("context")) or None,
                    "accomplishment_statements": coerce_to_list_of_strings(proj.get("accomplishment_statements")),
                    "links": coerce_to_list_of_strings(proj.get("links"))
                })
        llm_data["Projects"] = proj_list
        
        # Ensure AwardsWorkshops is a list of strings
        llm_data["AwardsWorkshops"] = coerce_to_list_of_strings(llm_data.get("AwardsWorkshops"))
        
        # Calculate seniority level programmatically via date math
        from app.parsers.profile_normalizer import compute_seniority_level
        llm_data["seniority_level"] = compute_seniority_level(llm_data["ProfessionalExperience"])
        
        # Inject links into projects or contact fields
        llm_data = inject_links_to_structured_data(llm_data, links_list)
        
        # Clean duration formats
        from app.parsers.profile_normalizer import clean_duration, format_markdown_links
        for exp in llm_data["ProfessionalExperience"]:
            exp["duration"] = clean_duration(exp.get("duration", ""))
        for vol in llm_data["VolunteerExperience"]:
            vol["duration"] = clean_duration(vol.get("duration", ""))
                
        llm_data = format_markdown_links(llm_data)
        return ExtractStructuredResponse.model_validate(llm_data)
        
    except Exception as e:
        logger.exception("Failed structured extraction orchestrator")
        raise HTTPException(status_code=500, detail=f"Structured extraction failure: {str(e)}")
