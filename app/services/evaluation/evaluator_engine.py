# app/evaluator/evaluator_engine.py
import json
import logging
import httpx
import re
from app.core.config import LLM_API_URL
from app.prompts.evaluation_templates import EVALUATION_TEMPLATE
from app.services.evaluation.ats_engine import compute_deterministic_ats_matrix
from app.models.alignment import EvaluationMetrics

logger = logging.getLogger("jobwingman-resume-evaluator.evaluator.evaluator_engine")


async def compute_job_alignment(resume_data: dict, job_description: str) -> dict:
    """
    Asynchronously evaluates a candidate's structured resume data against a Job Description.
    Invokes deterministic ATS matrix in Python first, and passes the computed scores to qwen3-coder:latest.
    """
    logger.info("Starting hybrid Python-LLM ATS alignment computation")

    # 1. Invoke the deterministic Python ATS engine
    ats_results = compute_deterministic_ats_matrix(resume_data, job_description)

    # 2. Rewrite the Local LLM Prompt Template Context
    prompt_injection = (
        "The internal Python engine has completed a deterministic verification pass. \n"
        "The candidate has been assigned these unalterable baseline metrics:\n"
        f"- hard_skills_score: {ats_results['hard_skills_score']}\n"
        f"- seniority_fit_score: {ats_results['seniority_fit_score']}\n"
        f"- metric_density_score: {ats_results['metric_density_score']}\n"
        f"- match_score: {ats_results['match_score']}\n\n"
        "Your absolute instruction is to generate a JSON response tracking this exact scoring layout. "
        "Do not recalculate or modify these integer numbers. "
        f"Focus your processing capability on analyzing the matched keywords ({ats_results['matched_keywords']}) "
        f"and missing flags ({ats_results['missing_keywords_flag']}) to author the narrative elements: "
        "'summary_analysis', 'tailoring_recommendations', and 'suggestions'."
    )

    formatted_prompt = EVALUATION_TEMPLATE.format(
        resume_data=json.dumps(resume_data, indent=2),
        job_description=job_description
    )
    formatted_prompt += f"\n\nINSTRUCTION:\n{prompt_injection}\n"

    models_to_try = ["qwen3-coder:latest", "qwen2.5:7b"]
    
    fallback_response = {
        "match_score": ats_results["match_score"],
        "hard_skills_score": ats_results["hard_skills_score"],
        "seniority_fit_score": ats_results["seniority_fit_score"],
        "project_complexity_score": ats_results.get("project_complexity_score", 0),
        "metric_density_score": ats_results["metric_density_score"],
        "seniority_alignment": {
            "matched": False,
            "reason": "Evaluation failed or timed out during local LLM generation."
        },
        "core_skill_gaps": [],
        "matched_strengths": [],
        "summary_analysis": "Evaluation failed to execute due to model timeout or local API unavailability. Default values returned.",
        "analytical_summary": "Evaluation failed to execute due to model timeout or local API unavailability. Default values returned."
    }
    
    for model in models_to_try:
        try:
            logger.info(f"Querying Ollama evaluation model: {model}")
            async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0, read=120.0)) as client:
                payload = {
                    "model": model,
                    "prompt": formatted_prompt,
                    "stream": False,
                    "options": {
                        "temperature": 0.0,
                        "num_ctx": 8192,
                        "num_predict": 2048
                    },
                    "format": "json"
                }
                res = await client.post(f"{LLM_API_URL}/api/generate", json=payload)
                if res.status_code == 200:
                    resp_data = res.json()
                    response_text = resp_data.get("response", "").strip()
                    content = re.sub(r"^```json|```$", "", response_text, flags=re.IGNORECASE).strip()
                    start, end = content.find("{"), content.rfind("}")
                    if start != -1 and end != -1:
                        parsed = json.loads(content[start:end+1])
                    else:
                        parsed = json.loads(content)
                    
                    # Basic key validation
                    required_keys = ["seniority_alignment", "core_skill_gaps", "matched_strengths", "analytical_summary"]
                    if all(k in parsed for k in required_keys):
                        # 3. Package and Stitch the Final Payload Output
                        parsed.update({
                            "hard_skills_score": ats_results["hard_skills_score"],
                            "seniority_fit_score": ats_results["seniority_fit_score"],
                            "project_complexity_score": ats_results.get("project_complexity_score", 0),
                            "metric_density_score": ats_results["metric_density_score"],
                            "match_score": ats_results["match_score"],
                            "summary_analysis": parsed.get("analytical_summary") or parsed.get("summary_analysis") or ""
                        })
                        parsed.pop("markdown", None)
                        
                        # Validate using EvaluationMetrics
                        EvaluationMetrics.model_validate(parsed)
                        
                        logger.info(f"Successfully computed alignment with model: {model}")
                        return parsed
                    else:
                        logger.warning(f"Response from {model} was missing keys, trying next model...")
        except Exception as e:
            logger.warning(f"Ollama evaluation failed for model {model}: {e}")
            
    logger.error("All models failed for compute_job_alignment. Returning fallback.")
    fallback_response.pop("markdown", None)
    return fallback_response
