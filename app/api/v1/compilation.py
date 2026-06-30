import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

logger = logging.getLogger("jobwingman-resume-evaluator.routes.compilation")
router = APIRouter(prefix="/api/v1")


class SkillCategory(BaseModel):
    category: str
    items: list[str]


class ProjectItem(BaseModel):
    title: str
    context: str | None = None
    bullets: list[str]


class ExperienceItem(BaseModel):
    company: str
    role: str
    duration: str
    description: list[str]


class EducationItem(BaseModel):
    school: str
    degree: str | None = None
    year: str | None = None


class StructuredResume(BaseModel):
    name: str
    email: str
    phone: str
    summary: list[str]
    education: list[EducationItem]
    experience: list[ExperienceItem]
    volunteer: list[ExperienceItem]
    projects: list[ProjectItem]
    skills: list[SkillCategory]


@router.post("/compile-typst")
async def compile_typst(resume: StructuredResume):
    logger.info("Starting Typst compilation using templates/resume.typ")

    # Find typst executable on the native host path
    typst_path = shutil.which("typst")
    if not typst_path:
        user_local = Path("~/.local/bin/typst").expanduser()
        if user_local.exists():
            typst_path = str(user_local)
        else:
            raise HTTPException(
                status_code=500,
                detail="Typst CLI compiler not found. Please install it on the host system.",
            )

    # Resolve template path
    current_dir = Path(__file__).resolve().parent
    templates_dir = (current_dir / ".." / ".." / "templates").resolve()
    template_path = templates_dir / "resume.typ"

    if not template_path.exists():
        raise HTTPException(
            status_code=500,
            detail=f"Typst template not found at {template_path}",
        )

    try:
        # Convert Pydantic object to JSON string
        resume_json = json.dumps(resume.model_dump())

        # Compile PDF directly to stdout (using '-' as output)
        process = subprocess.Popen(
            [
                typst_path,
                "compile",
                template_path,
                "-",
                "--input",
                f"data={resume_json}",
                "--format",
                "pdf",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        pdf_bytes, stderr = process.communicate()

        if process.returncode != 0:
            error_msg = stderr.decode("utf-8")
            logger.error(f"Typst compilation failed: {error_msg}")
            raise HTTPException(
                status_code=500, detail=f"Typst compilation failed: {error_msg}"
            )

        return Response(content=pdf_bytes, media_type="application/pdf")

    except Exception as e:
        logger.exception("Error during Typst compilation")
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(
            status_code=500, detail=f"Failed to run Typst compilation: {str(e)}"
        )
