import logging
import os
import tempfile
import json
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.config import converter
from app.core.database import insert_parsing_log
from app.routes.extract import ExtractStructuredResponse, extract_structured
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

    try:
        # Call parse_resume_raw to get raw text and links
        raw_res = await parse_resume_raw(file=file)
    except Exception as e:
        logger.exception("Failed raw parsing inside unified parse route")
        if isinstance(e, HTTPException):
            if e.status_code == 400:
                raise
            raise HTTPException(status_code=422, detail=f"Text extraction failed: {e.detail}")
        raise HTTPException(status_code=422, detail=f"Text extraction failed: {str(e)}")

    log_state = {
        "resume_name": file.filename,
        "raw_text_length": len(raw_res.rawText),
        "markdown_text": raw_res.rawText,
        "raw_llm_output": "",
        "cleaned_json_output": None,
        "is_success": False,
        "error_message": None,
    }

    try:
        # Call extract_structured to structure the data
        links_json = json.dumps(raw_res.links)
        result = await extract_structured(
            rawText=raw_res.rawText,
            links=links_json,
            model_target=model_target
        )

        log_state["cleaned_json_output"] = result.model_dump()
        log_state["is_success"] = True
        return result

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
