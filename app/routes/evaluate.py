# app/routes/evaluate.py
from datetime import datetime
import json
import logging
import os
import re
from typing import Union

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, Request

from app.core.config import LLM_API_URL
from app.core.database import insert_parsing_log
from app.routes.helpers import run_scoring_evaluation
from app.models.alignment import (
    JobMetadata,
    JobReferral,
    EvaluationMetrics,
    UnifiedEvaluateResponse,
    StructuredResume,
)
from app.services.evaluation.evaluator_engine import compute_job_alignment
from app.services.extraction.orchestrator import run_unified_extraction_core
from app.services.evaluation.schemas import (
    SeniorityAlignment,
    EvaluationRequest,
    EvaluationResponse,
)

logger = logging.getLogger("jobwingman-resume-evaluator.routes.evaluate")
router = APIRouter(prefix="/api/v1")


@router.post("/evaluate", response_model=Union[UnifiedEvaluateResponse, EvaluationResponse])
async def evaluate_resume(
    request: Request,
    file: UploadFile = File(None),
    position: str = Form(None),
    company: str = Form(None),
    job_description: str = Form(None),
    job_posting_date: str = Form(None),
    deadline: str = Form(None),
    referral_name: str = Form(None),
    referral_email: str = Form(None),
    model_provider: str = Form("ollama")
):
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
        if not file or not position or not company or not job_description or not job_posting_date:
            raise HTTPException(status_code=422, detail="Missing required multipart/form-data fields")
            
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

    ref_name = referral_name.strip() if referral_name and referral_name.strip() else None
    ref_email = referral_email.strip() if referral_email and referral_email.strip() else None

    # Stage A: Extraction using unified orchestrator core
    try:
        extracted_data = await run_unified_extraction_core(file)
        profile_dict = extracted_data.get("extracted_profile", extracted_data)
        structured_resume = StructuredResume(**profile_dict)
        
        # Log telemetry
        log_state = {
            "resume_name": file.filename,
            "raw_text_length": len(extracted_data.get("markdown", "")),
            "markdown_text": extracted_data.get("markdown", ""),
            "raw_llm_output": "",
            "cleaned_json_output": profile_dict,
            "is_success": True,
            "error_message": None,
        }
        insert_parsing_log(log_state)
    except Exception as e:
        logger.exception("Failed to parse resume file")
        raise HTTPException(status_code=500, detail=f"Parsing failure: {str(e)}")

    # Stage B: The Alignment and Scoring Prompt
    from fastapi.concurrency import run_in_threadpool
    try:
        eval_data = await run_in_threadpool(
            run_scoring_evaluation,
            profile_dict,
            position,
            company,
            job_description,
            LLM_API_URL,
            model_provider
        )
        
        if not isinstance(eval_data, dict):
            eval_data = {}

        # Guarantee the presence of critical narrative structures with robust fallback strings
        sanitized_eval = {
            "match_score": eval_data.get("match_score", -1),
            "hard_skills_score": eval_data.get("hard_skills_score", 0),
            "seniority_fit_score": eval_data.get("seniority_fit_score", 0),
            "project_complexity_score": eval_data.get("project_complexity_score", 0),
            "metric_density_score": eval_data.get("metric_density_score", 0),
            "summary_analysis": eval_data.get("summary_analysis", "No analysis provided."),
            "missing_keywords": eval_data.get("missing_keywords", []),
            "tailoring_recommendations": eval_data.get("tailoring_recommendations", []),
            "suggestions": eval_data.get("suggestions", [])
        }

        evaluation_metrics = EvaluationMetrics(**sanitized_eval)
    except Exception as e:
        logger.exception("Failed to run alignment comparison scoring loop")
        evaluation_metrics = EvaluationMetrics(
            match_score=-1,
            summary_analysis="Failed to generate alignment analysis due to an internal error.",
            missing_keywords=[],
            tailoring_recommendations=["Review job description manually for missing keywords."],
            suggestions=[]
        )

    # Build outbound response schema
    job_metadata = JobMetadata(
        position=str(position),
        company=str(company),
        job_posting_date=job_posting_date.strip() if job_posting_date else "",
        deadline=deadline,
        referral=JobReferral(name=ref_name, email=ref_email)
    )

    response_data_dict = {
        "job_metadata": job_metadata,
        "extracted_profile": structured_resume,
        "evaluation_metrics": evaluation_metrics
    }

    return UnifiedEvaluateResponse(**response_data_dict)
