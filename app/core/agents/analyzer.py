import json
import logging
import re

from app.core.agents.llm import local_nlp_analyzer, query_llm
from app.core.agents.state import AgentState
from app.core.prompts import read_prompt

logger = logging.getLogger("jobwingman-resume-evaluator.agents.analyzer")


def analyzer_node(state: AgentState) -> dict[str, object]:
    """
    Analyzer Agent: Processes Job Description requirements, extracts skill clusters,
    and identifies gaps compared to the resume.
    """
    logger.info("Running Analyzer Agent")
    resume_text = state.get("resume_markdown", "")
    jd_text = state.get("job_description", "")

    llm_prompt = f"Resume:\n{resume_text}\n\nJob Description:\n{jd_text}"
    system_prompt = read_prompt("jd_analyzer.md")

    llm_output = query_llm(system_prompt, llm_prompt)

    if llm_output:
        try:
            clean_json = re.sub(
                r"^```json|```$", "", llm_output.strip(), flags=re.IGNORECASE
            ).strip()
            data = json.loads(clean_json)
            missing_keywords = data.get("missing_keywords", [])
            if not missing_keywords and "missing" in data:
                missing_keywords = [{"category": "Technical Skills", "skills": data["missing"]}]
            return {
                "extracted_requirements": data.get("requirements", []),
                "missing_skills": data.get("missing", []),
                "missing_keywords": missing_keywords,
            }
        except Exception as e:
            logger.error(f"Failed to parse Analyzer LLM output: {e}")

    # Fallback to local rule-based parsing
    fallback_data = local_nlp_analyzer(resume_text, jd_text)
    missing_skills = fallback_data["missing"]
    missing_keywords = [{"category": "Technical Skills", "skills": missing_skills}]
    return {
        "extracted_requirements": fallback_data["requirements"],
        "missing_skills": missing_skills,
        "missing_keywords": missing_keywords,
    }
