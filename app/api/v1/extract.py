# app/routes/extract.py
import logging
import json
from fastapi import APIRouter, HTTPException, Form

from app.models.extraction import ExtractStructuredResponse
from app.services.extraction.orchestrator import extract_resume_pipeline

logger = logging.getLogger("jobwingman-resume-evaluator.routes.extract")
router = APIRouter(prefix="/api/v1")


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
