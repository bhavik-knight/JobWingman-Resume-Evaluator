# app/routes/evaluate.py
from datetime import datetime
import json
import logging
import os
import re
import tempfile
from pathlib import Path
from typing import Union

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, Request
from pydantic import BaseModel, TypeAdapter

from app.config import LLM_API_URL, LLM_MODEL, converter
from app.core.database import insert_parsing_log
from app.routes.helpers import extract_structured_from_markdown, run_scoring_evaluation
from app.schemas.alignment import (
    JobMetadata,
    JobReferral,
    EvaluationMetrics,
    UnifiedEvaluateResponse,
    StructuredResume,
)
from app.evaluate.evaluator_engine import compute_job_alignment

logger = logging.getLogger("jobwingman-resume-evaluator.routes.evaluate")
router = APIRouter(prefix="/api/v1")


from app.evaluate.schemas import (
    SeniorityAlignment,
    EvaluationRequest,
    EvaluationResponse,
)


def normalize_date_string(date_str: str | None) -> str | None:
    if not date_str or not date_str.strip():
        return None
    cleaned = date_str.strip()
    try:
        from dateutil import parser
        parsed = parser.parse(cleaned)
        return parsed.isoformat()
    except Exception:
        return cleaned


@router.post("/evaluate", response_model=Union[UnifiedEvaluateResponse, EvaluationResponse])
async def evaluate_resume(request: Request):
    content_type = request.headers.get("content-type", "")
    
    if "application/json" in content_type:
        try:
            body = await request.json()
            req = EvaluationRequest(**body)
            res = await compute_job_alignment(req.resume_data, req.job_description)
            res.pop("markdown", None)
            return EvaluationResponse(**res)
        except Exception as e:
            logger.exception("JSON evaluation request failed")
            raise HTTPException(status_code=400, detail=f"Invalid JSON request: {str(e)}")
            
    # Fallback to multipart/form-data handler
    try:
        form = await request.form()
        file = form.get("file")
        position = form.get("position")
        company = form.get("company")
        job_description = form.get("job_description")
        job_posting_date = form.get("job_posting_date")
        referral_name = form.get("referral_name")
        referral_email = form.get("referral_email")
        deadline = form.get("deadline")

        # Check required fields
        if not file or not position or not company or not job_description or not job_posting_date:
            raise HTTPException(status_code=422, detail="Missing required multipart/form-data fields")
            
        # Support both Starlette's UploadFile and other similar upload types
        if not hasattr(file, "filename") or not hasattr(file, "read"):
            raise HTTPException(status_code=422, detail="Invalid file upload")
            
        position = str(position)
        company = str(company)
        job_description = str(job_description)
        job_posting_date = str(job_posting_date)
        referral_name = str(referral_name) if referral_name else None
        referral_email = str(referral_email) if referral_email else None
        deadline = str(deadline) if deadline else None
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to parse multipart/form-data request")
        raise HTTPException(status_code=422, detail=f"Request parsing error: {str(e)}")

    logger.info("Processing unified evaluate request (multipart/form-data)")

    # Normalize dates safely without strict datetime validation crashes
    posting_date_normalized = normalize_date_string(job_posting_date) or job_posting_date.strip()
    deadline_normalized = normalize_date_string(deadline)

    # Normalize optional parameters (convert empty string or None to None)
    ref_name = referral_name.strip() if referral_name and referral_name.strip() else None
    ref_email = referral_email.strip() if referral_email and referral_email.strip() else None

    # Stage A: Extraction
    ext = Path(file.filename).suffix.lower()
    if ext not in [".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"]:
        raise HTTPException(status_code=400, detail="Unsupported file format.")

    log_state = {
        "resume_name": file.filename,
        "raw_text_length": 0,
        "markdown_text": "",
        "raw_llm_output": "",
        "cleaned_json_output": None,
        "is_success": False,
        "error_message": None,
    }

    temp_path = None
    structured_resume = None
    markdown_content = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as temp_file:
            content = await file.read()
            temp_file.write(content)
            temp_path = temp_file.name

        logger.info(f"Converting file saved at temp path: {temp_path}")
        result = converter.convert(temp_path)
        doc = result.document
        markdown_content = doc.export_to_markdown()

        log_state["markdown_text"] = markdown_content
        log_state["raw_text_length"] = len(markdown_content)

        sections = []
        from fastapi.concurrency import run_in_threadpool

        structured_data = await run_in_threadpool(
            extract_structured_from_markdown,
            markdown_content, sections, log_state=log_state, doc=doc
        )
        structured_resume = StructuredResume(**structured_data)
        log_state["is_success"] = True
    except Exception as e:
        logger.exception("Failed to parse resume file")
        log_state["error_message"] = str(e)
        insert_parsing_log(log_state)
        raise HTTPException(status_code=500, detail=f"Parsing failure: {str(e)}")
    finally:
        if temp_path and Path(temp_path).exists():
            os.remove(temp_path)
            logger.info("Cleaned up temporary file.")

    # Commit parsing telemetry log
    insert_parsing_log(log_state)

    # Stage B: The Alignment and Scoring Prompt (Secondary Ollama loop)
    from fastapi.concurrency import run_in_threadpool
    try:
        eval_data = await run_in_threadpool(
            run_scoring_evaluation,
            structured_resume.dict(),
            position,
            company,
            job_description,
            LLM_API_URL
        )
        # Defensive normalization for missing_keywords array
        if "missing_keywords" in eval_data and isinstance(eval_data["missing_keywords"], list):
            eval_data["missing_keywords"] = [
                {"keyword": item, "category": "Core Requirement"} if isinstance(item, str) else item
                for item in eval_data["missing_keywords"]
            ]
            
            normalized_keywords = {}
            for item in eval_data["missing_keywords"]:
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
            eval_data["missing_keywords"] = [
                {"category": cat, "skills": list(set(skills))}
                for cat, skills in normalized_keywords.items()
            ]
        
        # Defensive normalization for suggestions array
        if "suggestions" in eval_data and isinstance(eval_data["suggestions"], list):
            eval_data["suggestions"] = [
                {"text": item, "priority": "Medium"} if isinstance(item, str) else item
                for item in eval_data["suggestions"]
            ]
            
            normalized_suggestions = []
            for item in eval_data["suggestions"]:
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
            eval_data["suggestions"] = normalized_suggestions

        evaluation_metrics = EvaluationMetrics.model_validate(eval_data)
    except Exception as e:
        logger.exception("Failed to run alignment comparison scoring loop")
        evaluation_metrics = EvaluationMetrics(
            match_score=50,
            summary_analysis="Failed to generate alignment analysis due to an internal error.",
            missing_keywords=[],
            tailoring_recommendations=["Review job description manually for missing keywords."],
            suggestions=[]
        )

    # Build outbound response schema
    job_metadata = JobMetadata(
        position=str(position),
        company=str(company),
        job_posting_date=posting_date_normalized,
        deadline=deadline_normalized,
        referral=JobReferral(name=ref_name, email=ref_email)
    )

    response_data_dict = {
        "job_metadata": job_metadata,
        "extracted_profile": structured_resume,
        "evaluation_metrics": evaluation_metrics,
        "markdown": markdown_content
    }
    response_data_dict.pop("markdown", None)

    return UnifiedEvaluateResponse(**response_data_dict)
