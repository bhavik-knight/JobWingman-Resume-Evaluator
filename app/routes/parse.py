import logging
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.config import converter
from app.core.database import insert_parsing_log
from app.routes.helpers import extract_structured_from_markdown
from app.schemas.alignment import ParseResponse, ParseRawResponse

logger = logging.getLogger("jobwingman-resume-evaluator.routes.parse")
router = APIRouter(prefix="/api/v1")


@router.post("/parse", response_model=ParseResponse)
async def parse_resume(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    logger.info(f"Received file parsing request for: {file.filename}")

    ext = Path(file.filename).suffix.lower()
    if ext not in [".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"]:
        raise HTTPException(status_code=400, detail="Unsupported file format.")

    # Initialize log state dictionary at the start of the handler lifecycle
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
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as temp_file:
            content = await file.read()
            temp_file.write(content)
            temp_path = temp_file.name

        logger.info(f"Converting file saved at temp path: {temp_path}")
        result = converter.convert(temp_path)
        doc = result.document

        markdown_content = doc.export_to_markdown()
        raw_text_content = doc.export_to_text()

        # Stage 1 Capture: Input telemetry logging
        log_state["markdown_text"] = markdown_content
        log_state["raw_text_length"] = len(markdown_content)

        sections = []

        # Stage 1: Input String Telemetry
        print("\n" + "=" * 40 + " STAGE 1: INPUT TELEMETRY " + "=" * 40)
        print(f"[DEBUG] Raw Markdown Character Length: {len(markdown_content)}")
        print(f"[DEBUG] First 300 Characters Preview:\n{markdown_content[:300]}")
        print("=" * 106 + "\n")

        from fastapi.concurrency import run_in_threadpool

        # Extract structured data using our helper offloaded to thread pool
        structured_data = await run_in_threadpool(
            extract_structured_from_markdown,
            markdown_content, sections, log_state=log_state, doc=doc
        )

        # Stage 2: Print LLM output if available
        print("\n" + "=" * 40 + " STAGE 2: RAW LLM OUTPUT " + "=" * 40)
        print(f"[DEBUG] Raw String Received from Ollama:\n{log_state.get('raw_llm_output', '')}")
        print("=" * 105 + "\n")

        return ParseResponse(
            rawText=raw_text_content,
            markdown=markdown_content,
            sections=sections,
            structured=structured_data,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to parse file using Docling")
        raise HTTPException(status_code=500, detail=f"Parsing failure: {str(e)}")

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
            logger.info("Cleaned up temporary file.")
        # Non-blocking persistent database logging of the lifecycle state
        background_tasks.add_task(insert_parsing_log, log_state)


@router.post("/parse-raw", response_model=ParseRawResponse)
async def parse_resume_raw(file: UploadFile = File(...)):
    logger.info(f"Received raw file parsing request for: {file.filename}")

    ext = Path(file.filename).suffix.lower()
    if ext not in [".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"]:
        raise HTTPException(status_code=400, detail="Unsupported file format.")

    try:
        content = await file.read()
        
        # 1. Extract markdown / raw text via layout segmenter
        from app.parsers.layout_segmenter import extract_clean_markdown
        markdown_content = extract_clean_markdown(content)
        
        # 2. Extract links via link_extractor
        from app.parsers.link_extractor import extract_links
        links = extract_links(content)
        
        return ParseRawResponse(
            rawText=markdown_content,
            markdown=markdown_content,
            links=links
        )
    except Exception as e:
        logger.exception("Failed to parse raw resume")
        raise HTTPException(status_code=500, detail=f"Raw parsing failure: {str(e)}")
