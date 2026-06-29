import json
import logging
import os
import re
import httpx
from app.config import LLM_API_URL

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.scorer")


def run_scoring_evaluation(structured_resume_dict: dict, position: str, company: str, job_description: str, llm_api_url: str = None) -> dict:
    """
    Runs the generative evaluation loop strictly targeting Llama 3.1.
    """
    if llm_api_url is None:
        llm_api_url = LLM_API_URL
    agent_system = (
        "You are an expert technical recruiting auditor. Compare the candidate's profile against requirements:\n"
        f"Position: {position} at {company}\nDescription: {job_description}\n"
        "SCORING CONSTRAINTS:\n"
        "- Ignore placeholders. Calculate alignment match score dynamically. Do not default or anchor to 82%.\n"
        "Return a minified raw JSON payload matching: match_score (int), summary_analysis (str), missing_keywords (list), tailoring_recommendations (list), suggestions (list)."
    )
    model_name = os.getenv("LLM_GENERATIVE_MODEL", "qwen3-coder:latest")
    try:
        logger.info(f"Querying scoring evaluation (model: {model_name})")
        with httpx.Client(timeout=httpx.Timeout(120.0)) as client:
            response = client.post(
                f"{llm_api_url}/api/generate",
                json={
                    "model": model_name, "system": agent_system,
                    "prompt": json.dumps(structured_resume_dict),
                    "stream": False, "options": {"temperature": 0.0}, "format": "json"
                }
            )
            if response.status_code == 200:
                content = response.json()["response"].strip()
                content = re.sub(r"^```json|```$", "", content, flags=re.IGNORECASE).strip()
                start_idx, end_idx = content.find("{"), content.rfind("}")
                if start_idx != -1 and end_idx != -1:
                    content = content[start_idx : end_idx + 1]
                return json.loads(content)
    except Exception as e:
        logger.exception("Failed to run alignment comparison scoring loop")
    return {
        "match_score": 50, "summary_analysis": "Failed to generate alignment analysis.",
        "missing_keywords": [], "tailoring_recommendations": [], "suggestions": []
    }
