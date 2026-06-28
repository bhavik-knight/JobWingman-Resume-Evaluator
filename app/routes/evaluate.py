from datetime import datetime
import json
import logging
import os
import re
import tempfile
from pathlib import Path

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import TypeAdapter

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

logger = logging.getLogger("jobwingman-resume-evaluator.routes.evaluate")
router = APIRouter(prefix="/api/v1")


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


@router.post("/evaluate", response_model=UnifiedEvaluateResponse)
async def evaluate_resume(
    file: UploadFile = File(...),
    position: str = Form(...),
    company: str = Form(...),
    job_description: str = Form(...),
    job_posting_date: str = Form(...),
    referral_name: str | None = Form(None),
    referral_email: str | None = Form(None),
    deadline: str | None = Form(None),
):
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

    return UnifiedEvaluateResponse(
        job_metadata=job_metadata,
        extracted_profile=structured_resume,
        evaluation_metrics=evaluation_metrics,
        markdown=markdown_content
    )
