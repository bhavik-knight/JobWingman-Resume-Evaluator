import logging
import re
import httpx

from app.core.config import LLM_API_URL, LLM_MODEL

logger = logging.getLogger("jobwingman-resume-evaluator.agents.llm")


def query_llm(system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
    """
    Attempts to query a local Ollama instance (defaulting to Llama-3.1).
    Falls back to empty string if the local API is unreachable.
    """
    try:
        payload = {
            "model": LLM_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
        }
        if json_mode:
            payload["format"] = "json"

        response = httpx.post(
            f"{LLM_API_URL}/api/chat",
            json=payload,
            timeout=180.0,
        )
        if response.status_code == 200:
            result = response.json()
            return result["message"]["content"]
    except Exception as e:
        logger.warning(
            f"Local LLM at {LLM_API_URL} not available (falling back to local NLP logic): {e}"
        )

    return ""


def local_nlp_analyzer(resume_text: str, jd_text: str) -> dict[str, object]:
    """
    A smart rule-based fallback that performs keyword extraction and matching
    when the local LLM daemon is offline.
    """
    # Common software developer skills
    common_skills = [
        "python",
        "javascript",
        "typescript",
        "node.js",
        "express",
        "react",
        "vue.js",
        "angular",
        "django",
        "fastapi",
        "flask",
        "postgresql",
        "mysql",
        "mongodb",
        "sqlite",
        "redis",
        "docker",
        "kubernetes",
        "aws",
        "gcp",
        "git",
        "ci/cd",
        "testing",
        "jest",
        "pytest",
        "prisma",
        "bullmq",
        "langgraph",
        "langchain",
        "html",
        "css",
        "tailwindcss",
        "rest api",
        "graphql",
        "microservices",
    ]

    # Extract skills present in JD
    jd_lower = jd_text.lower()
    jd_skills = [
        skill
        for skill in common_skills
        if re.search(r"\b" + re.escape(skill) + r"\b", jd_lower)
    ]

    # Extract skills present in Resume
    resume_lower = resume_text.lower()
    resume_skills = [
        skill
        for skill in common_skills
        if re.search(r"\b" + re.escape(skill) + r"\b", resume_lower)
    ]

    # Identify gaps
    missing = [skill for skill in jd_skills if skill not in resume_skills]

    return {
        "requirements": jd_skills if jd_skills else ["Software Engineering experience"],
        "missing": missing if missing else ["Advanced microservices orchestration"],
    }
