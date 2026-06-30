# app/parsers/scorer.py
import json
import logging
import os
import re
import httpx
from app.config import LLM_API_URL, GOOGLE_API_URL

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.scorer")


def run_scoring_evaluation(structured_resume_dict: dict, position: str, company: str, job_description: str, llm_api_url: str = None) -> dict:
    """
    Runs the generative evaluation loop using a hybrid orchestrator architecture.
    """
    if llm_api_url is None:
        llm_api_url = LLM_API_URL

    with open("app/prompts/evaluation_rubric.md", "r", encoding="utf-8") as f:
        prompt_template = f.read()
    agent_system = prompt_template.format(
        position=position,
        company=company,
        job_description=job_description
    )

    gemini_key = os.getenv("GOOGLE_API_KEY")
    if gemini_key:
        try:
            logger.info("Querying scoring evaluation using Google Gemini API (gemini-flash-latest)")
            with httpx.Client(timeout=httpx.Timeout(60.0)) as client:
                url = GOOGLE_API_URL
                headers = {
                    "Content-Type": "application/json",
                    "X-goog-api-key": gemini_key
                }
                response = client.post(
                    url,
                    headers=headers,
                    json={
                        "contents": [{
                            "parts": [
                                {"text": "System Instruction Matrix:\n" + agent_system},
                                {"text": "Candidate Structural Context Profile:\n" + json.dumps(structured_resume_dict)}
                            ]
                        }],
                        "generationConfig": {
                            "responseMimeType": "application/json",
                            "temperature": 0.0
                        }
                    }
                )
                if response.status_code == 200:
                    response_data = response.json()
                    generated_text = response_data["candidates"][0]["content"]["parts"][0]["text"].strip()
                    
                    # Remove any accidentally generated markdown wrappers safely if present
                    if generated_text.startswith("```"):
                        # Strip outer markdown container tags gracefully
                        cleaned_text = re.sub(r"^```(?:json)?\n|```$", "", generated_text, flags=re.IGNORECASE).strip()
                    else:
                        cleaned_text = generated_text

                    # Parse the verified textual clean block directly
                    parsed = json.loads(cleaned_text)
                    return parsed
        except Exception as e:
            logger.exception("Failed to query Gemini API, falling back to local model")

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
                parsed = json.loads(content)
                return parsed
    except Exception as e:
        logger.exception("Failed to run alignment comparison scoring loop")
        
    return {
        "match_score": -1,
        "hard_skills_score": 0,
        "seniority_fit_score": 0,
        "metric_density_score": 0,
        "summary_analysis": "Failed to generate alignment analysis.",
        "missing_keywords": [], "tailoring_recommendations": [], "suggestions": []
    }
