# app/evaluate/evaluator_engine.py
import json
import logging
import httpx
import re
from app.config import LLM_API_URL
from app.prompts.evaluation_templates import EVALUATION_TEMPLATE

logger = logging.getLogger("jobwingman-resume-evaluator.evaluate.evaluator_engine")


async def compute_job_alignment(resume_data: dict, job_description: str) -> dict:
    """
    Asynchronously evaluates a candidate's structured resume data against a Job Description.
    Calculates key metrics programmatically in Python and uses qwen3-coder:latest for narrative gen.
    """
    logger.info("Starting programmatic ATS job alignment computation")

    # 1. Programmatic Keyword Match Tracker
    candidate_skills = []
    if "skills" in resume_data and isinstance(resume_data["skills"], list):
        for skill_cat in resume_data["skills"]:
            if isinstance(skill_cat, dict) and "items" in skill_cat and isinstance(skill_cat["items"], list):
                candidate_skills.extend([str(i).lower().strip() for i in skill_cat["items"]])
    
    jd_lower = job_description.lower()
    matched_count = sum(1 for skill in candidate_skills if skill in jd_lower)
    hard_skills_score = int((matched_count / max(len(candidate_skills), 1)) * 40)

    # 2. Metric Density Scanner
    descriptions = []
    if "experience" in resume_data and isinstance(resume_data["experience"], list):
        for exp in resume_data["experience"]:
            if isinstance(exp, dict) and "description" in exp and isinstance(exp["description"], list):
                descriptions.extend([str(d) for d in exp["description"]])
    if "projects" in resume_data and isinstance(resume_data["projects"], list):
        for proj in resume_data["projects"]:
            if isinstance(proj, dict) and "accomplishment_statements" in proj and isinstance(proj["accomplishment_statements"], list):
                descriptions.extend([str(d) for d in proj["accomplishment_statements"]])
    
    combined_text = " ".join(descriptions)
    # Match percentage %, currency tags ($, USD, CAD), and plain integers > 1
    pattern = re.compile(r"%\s*|\$\s*|\b(?:USD|CAD)\b|\b[2-9]\d*\b|\b1\d+\b")
    metric_matches = pattern.findall(combined_text)
    metric_count = len(metric_matches)
    metric_density_score = min(metric_count * 2, 10)

    # 3. Calculate Seniority and Project Complexity programmatically
    role_count = len(resume_data.get("experience", []))
    is_senior_jd = "senior" in jd_lower or "lead" in jd_lower or "principal" in jd_lower
    if is_senior_jd:
        seniority_fit_score = min(10 + role_count * 4, 30)
    else:
        seniority_fit_score = min(15 + role_count * 4, 30)

    project_count = len(resume_data.get("projects", []))
    desc_length = sum(len(d) for d in descriptions)
    project_complexity_score = min(10 + project_count * 3 + min(desc_length // 200, 5), 20)

    # Calculate absolute sum of the sub-scores
    match_score = hard_skills_score + seniority_fit_score + project_complexity_score + metric_density_score

    logger.info(f"Programmatic scores calculated: hard_skills={hard_skills_score}, seniority={seniority_fit_score}, project={project_complexity_score}, metric={metric_density_score}, sum={match_score}")

    # Build prompt instructions with calculations
    instruction_text = (
        "INSTRUCTION: Python has calculated the following definitive ATS scores for this candidate:\n"
        f" - hard_skills_score: {hard_skills_score}\n"
        f" - seniority_fit_score: {seniority_fit_score}\n"
        f" - project_complexity_score: {project_complexity_score}\n"
        f" - metric_density_score: {metric_density_score}\n"
        f" - match_score: {match_score}\n"
        "Your ONLY job is to output a structured JSON schema matching these exact score numbers. "
        "You are FORBIDDEN from altering these math scores. Generate the companion 'summary_analysis', "
        "'missing_keywords', and 'suggestions' arrays to perfectly explain and match these numbers."
    )

    formatted_prompt = EVALUATION_TEMPLATE.format(
        resume_data=json.dumps(resume_data, indent=2),
        job_description=job_description
    )
    formatted_prompt += f"\n\n{instruction_text}\n"

    models_to_try = ["qwen3-coder:latest", "qwen2.5:7b"]
    
    fallback_response = {
        "match_score": match_score,
        "hard_skills_score": hard_skills_score,
        "seniority_fit_score": seniority_fit_score,
        "project_complexity_score": project_complexity_score,
        "metric_density_score": metric_density_score,
        "seniority_alignment": {
            "matched": False,
            "reason": "Evaluation failed or timed out during local LLM generation."
        },
        "core_skill_gaps": [],
        "matched_strengths": [],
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
                        # Force override scores to ensure absolute programmatic compliance
                        parsed["hard_skills_score"] = hard_skills_score
                        parsed["seniority_fit_score"] = seniority_fit_score
                        parsed["project_complexity_score"] = project_complexity_score
                        parsed["metric_density_score"] = metric_density_score
                        parsed["match_score"] = match_score
                        
                        parsed.pop("markdown", None)
                        logger.info(f"Successfully computed alignment with model: {model}")
                        return parsed
                    else:
                        logger.warning(f"Response from {model} was missing keys, trying next model...")
        except Exception as e:
            logger.warning(f"Ollama evaluation failed for model {model}: {e}")
            
    logger.error("All models failed for compute_job_alignment. Returning fallback.")
    fallback_response.pop("markdown", None)
    return fallback_response
