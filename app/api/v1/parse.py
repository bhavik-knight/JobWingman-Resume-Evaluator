import logging
import json
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.core.database import insert_parsing_log
from app.models.extraction import ExtractStructuredResponse
from app.models.alignment import ParseRawResponse
from app.services.extraction.orchestrator import extract_resume_pipeline

logger = logging.getLogger("jobwingman-resume-evaluator.routes.parse")
router = APIRouter(prefix="/api/v1")


@router.post("/parse", response_model=ExtractStructuredResponse)
async def parse_resume(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    logger.info(f"Received file parsing request for: {file.filename}")

    ext = Path(file.filename).suffix.lower()
    if ext not in [".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"]:
        raise HTTPException(status_code=400, detail="Unsupported file format.")

    try:
        try:
            content = await file.read()
            # 1. Extract raw text via layout segmenter
            from app.parsers.layout_segmenter import extract_clean_markdown
            raw_text = extract_clean_markdown(content)
            
            # 2. Extract links via link_extractor
            from app.services.extraction.link_extractor import extract_links
            links = extract_links(content)
        except Exception as e:
            logger.exception("Failed raw parsing inside unified parse route")
            raise HTTPException(status_code=422, detail=f"Text extraction failed: {str(e)}")

        try:
            # 3. Pipe identical parameters straight into extract_resume_pipeline
            llm_data = extract_resume_pipeline(raw_text, links)
            result = ExtractStructuredResponse.model_validate(llm_data)
        except Exception as e:
            logger.exception("Unified extraction pipeline failed")
            raise HTTPException(status_code=500, detail=f"Extraction failure: {str(e)}")

        log_state = {
            "resume_name": file.filename,
            "raw_text_length": len(raw_text),
            "markdown_text": raw_text,
            "raw_llm_output": "",
            "cleaned_json_output": result.model_dump(),
            "is_success": True,
            "error_message": None,
        }
        background_tasks.add_task(insert_parsing_log, log_state)
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Unified parsing pipeline failed")
        raise HTTPException(status_code=500, detail=f"Parsing pipeline failure: {str(e)}")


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
        from app.services.extraction.link_extractor import extract_links
        links = extract_links(content)
        
        return ParseRawResponse(
            rawText=raw_text,
            links=links
        )
    except Exception as e:
        logger.exception("Failed to parse raw resume")
        raise HTTPException(status_code=500, detail=f"Raw parsing failure: {str(e)}")
