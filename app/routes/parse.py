import logging
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.config import converter
from app.core.database import insert_parsing_log
from app.routes.extract import ExtractStructuredResponse
from app.schemas.alignment import ParseRawResponse

logger = logging.getLogger("jobwingman-resume-evaluator.routes.parse")
router = APIRouter(prefix="/api/v1")


@router.post("/parse", response_model=ExtractStructuredResponse)
async def parse_resume(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    model_target: str = "qwen2.5:7b"
):
    logger.info(f"Received file parsing request for: {file.filename}")

    ext = Path(file.filename).suffix.lower()
    if ext not in [".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"]:
        raise HTTPException(status_code=400, detail="Unsupported file format.")

    try:
        content = await file.read()
    except Exception as e:
        logger.exception("Failed to read uploaded file")
        raise HTTPException(status_code=400, detail=f"Failed to read file: {str(e)}")

    try:
        from app.parsers.layout_segmenter import extract_clean_markdown
        from app.parsers.link_extractor import extract_links
        
        # Step 1: Run native PDF layout extractor logic to generate the pristine rawText and links
        raw_text = extract_clean_markdown(content)
        links_list = extract_links(content)
    except Exception as e:
        logger.exception("Failed to extract text from PDF")
        raise HTTPException(status_code=422, detail=f"Text extraction failed: {str(e)}")

    log_state = {
        "resume_name": file.filename,
        "raw_text_length": len(raw_text),
        "markdown_text": raw_text,
        "raw_llm_output": "",
        "cleaned_json_output": None,
        "is_success": False,
        "error_message": None,
    }

    try:
        from fastapi.concurrency import run_in_threadpool
        from app.parsers.schema_validator import extract_structured_from_markdown

        # Step 2: Feed rawText directly into the imported core service function
        structured_data = await run_in_threadpool(
            extract_structured_from_markdown,
            raw_text, None, log_state, None, model_target
        )

        from app.routes.extract import (
            coerce_to_string,
            coerce_to_list_of_strings,
            inject_links_to_structured_data
        )

        from app.parsers.profile_normalizer import clean_email
        email_clean = clean_email(coerce_to_string(structured_data.get("email")))
        email_val = f"[{email_clean}](mailto:{email_clean})" if email_clean else ""

        llm_data = {
            "name": coerce_to_string(structured_data.get("name")),
            "email": email_val,
            "phone": coerce_to_string(structured_data.get("phone")),
            "linkedin": coerce_to_string(structured_data.get("linkedin")),
            "github": coerce_to_string(structured_data.get("github")),
            "portfolio": coerce_to_string(structured_data.get("portfolio")),
            "Summary": coerce_to_list_of_strings(structured_data.get("summary")),
            "ProfessionalExperience": [],
            "VolunteerExperience": [],
            "Skills": [],
            "Education": [],
            "Projects": [],
            "AwardsWorkshops": coerce_to_list_of_strings(structured_data.get("AwardsWorkshops")),
            "seniority_level": coerce_to_string(structured_data.get("seniority_level") or "Junior")
        }

        for exp in structured_data.get("experience", []):
            if isinstance(exp, dict):
                llm_data["ProfessionalExperience"].append({
                    "company": coerce_to_string(exp.get("company")),
                    "role": coerce_to_string(exp.get("role")),
                    "duration": coerce_to_string(exp.get("duration")),
                    "project_focus": coerce_to_string(exp.get("project_focus")) or None,
                    "description": coerce_to_list_of_strings(exp.get("description"))
                })

        for exp in structured_data.get("volunteer", []):
            if isinstance(exp, dict):
                llm_data["VolunteerExperience"].append({
                    "company": coerce_to_string(exp.get("company")),
                    "role": coerce_to_string(exp.get("role")),
                    "duration": coerce_to_string(exp.get("duration")),
                    "project_focus": coerce_to_string(exp.get("project_focus")) or None,
                    "description": coerce_to_list_of_strings(exp.get("description"))
                })

        for sk in structured_data.get("skills", []):
            if isinstance(sk, dict):
                llm_data["Skills"].append({
                    "category": coerce_to_string(sk.get("category")),
                    "items": coerce_to_list_of_strings(sk.get("items"))
                })

        for edu in structured_data.get("education", []):
            if isinstance(edu, dict):
                llm_data["Education"].append({
                    "school": coerce_to_string(edu.get("school")),
                    "degree": coerce_to_string(edu.get("degree")) or None,
                    "year": coerce_to_string(edu.get("year")) or None
                })

        for proj in structured_data.get("projects", []):
            if isinstance(proj, dict):
                llm_data["Projects"].append({
                    "title": coerce_to_string(proj.get("title")),
                    "context": coerce_to_string(proj.get("context")) or None,
                    "accomplishment_statements": coerce_to_list_of_strings(proj.get("accomplishment_statements")),
                    "links": coerce_to_list_of_strings(proj.get("links"))
                })

        from app.parsers.schema_validator import fallback_extract_year
        for edu in llm_data["Education"]:
            if not edu.get("year") or edu.get("year") == "Not Specified":
                year_fallback = fallback_extract_year(edu, raw_text)
                if year_fallback and year_fallback != "Not Specified":
                    edu["year"] = year_fallback
                else:
                    edu["year"] = None

        from app.parsers.profile_normalizer import compute_seniority_level
        llm_data["seniority_level"] = compute_seniority_level(llm_data["ProfessionalExperience"])

        llm_data = inject_links_to_structured_data(llm_data, links_list)

        from app.parsers.profile_normalizer import clean_duration, format_markdown_links
        for exp in llm_data["ProfessionalExperience"]:
            exp["duration"] = clean_duration(exp.get("duration", ""))
        for vol in llm_data["VolunteerExperience"]:
            vol["duration"] = clean_duration(vol.get("duration", ""))
                
        llm_data = format_markdown_links(llm_data)

        log_state["cleaned_json_output"] = llm_data
        log_state["is_success"] = True
        return ExtractStructuredResponse.model_validate(llm_data)

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed structured extraction orchestrator")
        raise HTTPException(status_code=500, detail=f"Structured extraction failure: {str(e)}")

    finally:
        background_tasks.add_task(insert_parsing_log, log_state)


@router.post("/parse-raw", response_model=ParseRawResponse)
async def parse_resume_raw(file: UploadFile = File(...)):
    logger.info(f"Received raw file parsing request for: {file.filename}")

    ext = Path(file.filename).suffix.lower()
    if ext not in [".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"]:
        raise HTTPException(status_code=400, detail="Unsupported file format.")

    try:
        content = await file.read()
        
        # 1. Extract raw text via layout segmenter
        from app.parsers.layout_segmenter import extract_clean_markdown
        raw_text = extract_clean_markdown(content)
        
        # 2. Extract links via link_extractor
        from app.parsers.link_extractor import extract_links
        links = extract_links(content)
        
        return ParseRawResponse(
            rawText=raw_text,
            links=links
        )
    except Exception as e:
        logger.exception("Failed to parse raw resume")
        raise HTTPException(status_code=500, detail=f"Raw parsing failure: {str(e)}")
