# app/parsers/scorer.py
import json
import logging
import os
import re
import httpx
from app.core.config import LLM_API_URL, GOOGLE_API_URL, GOOGLE_API_KEY, LLM_GENERATIVE_MODEL, LLM_MODEL

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.scorer")

LOCAL_PROMPT_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "prompts", "local_evaluation_rubric.md"))
EVALUATION_RUBRIC_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "prompts", "evaluation_rubric.md"))


def run_scoring_evaluation(structured_resume_dict: dict, position: str, company: str, job_description: str, llm_api_url: str = None, model_provider: str = "ollama") -> dict:
    """
    Runs the generative evaluation loop using a hybrid orchestrator architecture.
    """
    if llm_api_url is None:
        llm_api_url = LLM_API_URL

    with open(EVALUATION_RUBRIC_PATH, "r", encoding="utf-8") as f:
        prompt_template = f.read()
    agent_system = prompt_template.format(
        position=position,
        company=company,
        job_description=job_description
    )

    google_key = os.getenv("GOOGLE_API_KEY") or GOOGLE_API_KEY
    use_gemini = (model_provider == "gemini" and google_key)

    if use_gemini:
        logger.info("Routing evaluation to Google Gemini API (gemini-flash-latest).")
        base_url = GOOGLE_API_URL or "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent"
        url = base_url if "?" in base_url else f"{base_url}?key={google_key}"
        headers = {
            "Content-Type": "application/json",
            "X-goog-api-key": google_key
        }
        try:
            with httpx.Client(timeout=httpx.Timeout(60.0)) as client:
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
                    required_keys = ["match_score", "summary_analysis", "missing_keywords", "tailoring_recommendations", "suggestions"]
                    if all(k in parsed for k in required_keys):
                        return parsed
                    else:
                        logger.warning(f"Gemini response was missing required keys: {list(parsed.keys())}")
        except Exception as e:
            logger.exception("Failed to query Gemini API, falling back to local model")

    # Local Ollama loop
    logger.info("Routing evaluation locally via Ollama instance infrastructure.")
    if os.path.exists(LOCAL_PROMPT_PATH):
        with open(LOCAL_PROMPT_PATH, "r", encoding="utf-8") as f:
            local_system_prompt_template = f.read().strip()
        local_system_prompt = local_system_prompt_template.format(
            position=position,
            company=company,
            job_description=job_description
        )
    else:
        logger.warning("Local evaluation prompt file missing, using generic rubric string.")
        local_system_prompt = agent_system

    models_to_try = []
    env_gen_model = os.getenv("LLM_GENERATIVE_MODEL") or LLM_GENERATIVE_MODEL
    if env_gen_model:
        models_to_try.append(env_gen_model)
    env_llm_model = os.getenv("LLM_MODEL") or LLM_MODEL
    if env_llm_model:
        models_to_try.append(env_llm_model)
        
    for default_model in ["qwen3-coder:latest", "llama3.1:8b", "qwen2.5:7b"]:
        if default_model not in models_to_try:
            models_to_try.append(default_model)

    for model_name in models_to_try:
        try:
            logger.info(f"Querying scoring evaluation (model: {model_name})")
            with httpx.Client(timeout=httpx.Timeout(120.0)) as client:
                response = client.post(
                    f"{llm_api_url}/api/generate",
                    json={
                        "model": model_name,
                        "system": local_system_prompt,
                        "prompt": f"Please evaluate the following candidate profile structured JSON data:\n\n{json.dumps(structured_resume_dict)}\n\nGenerate the scoring evaluation JSON containing match_score, summary_analysis, missing_keywords, tailoring_recommendations, and suggestions.",
                        "stream": False,
                        "options": {"temperature": 0.0},
                        "format": "json"
                    }
                )
                if response.status_code == 200:
                    content = response.json()["response"].strip()
                    content = re.sub(r"^```json|```$", "", content, flags=re.IGNORECASE).strip()
                    start_idx, end_idx = content.find("{"), content.rfind("}")
                    if start_idx != -1 and end_idx != -1:
                        content = content[start_idx : end_idx + 1]
                    parsed = json.loads(content)
                    required_keys = ["match_score", "summary_analysis", "missing_keywords", "tailoring_recommendations", "suggestions"]
                    if all(k in parsed for k in required_keys):
                        logger.info(f"Successfully generated scoring evaluation using local model: {model_name}")
                        return parsed
                    else:
                        logger.warning(f"Local model {model_name} response was missing required keys: {list(parsed.keys())}")
        except Exception as e:
            logger.warning(f"Failed to query local model {model_name}: {e}")
        
    return {
        "match_score": -1,
        "hard_skills_score": 0,
        "seniority_fit_score": 0,
        "metric_density_score": 0,
        "summary_analysis": "Failed to generate alignment analysis.",
        "missing_keywords": [], "tailoring_recommendations": [], "suggestions": []
    }
