import json
import logging
import os
import re
import tempfile

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.config import LLM_API_URL, LLM_MODEL, converter
from app.core.database import insert_parsing_log
from app.routes.helpers import extract_structured_from_markdown
from app.schemas.alignment import (
    JobMetadata,
    JobReferral,
    EvaluationMetrics,
    UnifiedEvaluateResponse,
    StructuredResume,
)

logger = logging.getLogger("python-ml.routes.evaluate")
router = APIRouter(prefix="/api/v1")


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

    # Normalize optional parameters (convert empty string or None to None)
    ref_name = referral_name.strip() if referral_name and referral_name.strip() else None
    ref_email = referral_email.strip() if referral_email and referral_email.strip() else None
    dl = deadline.strip() if deadline and deadline.strip() else None

    # Stage A: Extraction
    ext = os.path.splitext(file.filename)[1].lower()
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
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
            logger.info("Cleaned up temporary file.")

    # Commit parsing telemetry log
    insert_parsing_log(log_state)

    # Stage B: The Alignment and Scoring Prompt (Secondary Ollama loop)
    agent_system = (
        "You are an expert technical recruiting auditor. Compare the candidate's extracted profile structure against the target role requirements:\n"
        f"Target Position: {position} at {company}\n"
        f"Job Description text: {job_description}\n\n"
        "Calculate an explicit alignment score out of 100% based on project relevance, keyword density, and experience depth.\n\n"
        "Return a minified raw JSON payload matching these keys exactly:\n"
        "{\n"
        "  \"match_score\": 82,\n"
        "  \"summary_analysis\": \"A single dense paragraph evaluating alignment.\",\n"
        "  \"missing_keywords\": [{\"category\": \"string\", \"skills\": [\"string\"]}],\n"
        "  \"tailoring_recommendations\": [\"Actionable bullet strings to optimize descriptions.\"]\n"
        "}"
    )

    resume_json_str = json.dumps(structured_resume.dict())
    agent_prompt = f"Candidate Profile:\n{resume_json_str}"
    custom_timeout = httpx.Timeout(120.0, connect=10.0, read=120.0, write=10.0)

    try:
        async with httpx.AsyncClient(timeout=custom_timeout) as client:
            response = await client.post(
                f"{LLM_API_URL}/api/generate",
                json={
                    "model": LLM_MODEL,
                    "system": agent_system,
                    "prompt": agent_prompt,
                    "stream": False,
                    "options": {
                        "temperature": 0.0,
                        "num_ctx": 8192,
                        "num_predict": 4096
                    },
                    "format": EvaluationMetrics.model_json_schema()
                }
            )
            if response.status_code == 200:
                result = response.json()
                content = result["response"].strip()
                content = re.sub(r"^```json|```$", "", content, flags=re.IGNORECASE).strip()
                start_idx = content.find("{")
                end_idx = content.rfind("}")
                if start_idx != -1 and end_idx != -1:
                    content = content[start_idx : end_idx + 1]

                evaluation_metrics = EvaluationMetrics.model_validate_json(content)
            else:
                raise HTTPException(status_code=500, detail="Failed response from LLM comparison.")
    except Exception as e:
        logger.exception("Failed to run alignment comparison scoring loop")
        evaluation_metrics = EvaluationMetrics(
            match_score=50,
            summary_analysis="Failed to generate alignment analysis due to an internal error.",
            missing_keywords=[],
            tailoring_recommendations=["Review job description manually for missing keywords."]
        )

    # Build outbound response schema
    job_metadata = JobMetadata(
        position=str(position),
        company=str(company),
        job_posting_date=str(job_posting_date),
        deadline=dl,
        referral=JobReferral(name=ref_name, email=ref_email)
    )

    return UnifiedEvaluateResponse(
        job_metadata=job_metadata,
        extracted_profile=structured_resume,
        evaluation_metrics=evaluation_metrics
    )
