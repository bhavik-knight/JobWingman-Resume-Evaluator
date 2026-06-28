import copy
import json
import logging
import re

from app.core.agents.llm import query_llm
from app.core.agents.state import AgentState
from app.core.prompts import read_prompt

logger = logging.getLogger("jobwingman-resume-evaluator.agents.optimizer")


def local_nlp_optimizer(
    structured_resume: dict[str, object], missing_skills: list, job_description: str
) -> dict[str, object]:
    """
    Deterministic rule-based fallback to align the resume structure when the LLM is offline.
    Adds missing skills, appends target alignment context to summary, and updates experiences.
    """
    logger.info("Applying local NLP fallback optimizations.")
    optimized = copy.deepcopy(structured_resume)

    # 1. Update skills
    current_skills = [
        str(s).lower() for s in optimized.get("skills", []) if s is not None
    ]
    for skill in missing_skills:
        if str(skill).lower() not in current_skills:
            if "skills" not in optimized or optimized["skills"] is None:
                optimized["skills"] = []
            optimized["skills"].append(skill)

    # 2. Adjust summary based on target role keyword in JD
    jd_words = job_description.lower().split()
    target_role = "Target Role"
    for i, word in enumerate(jd_words):
        if word in ["developer", "engineer", "analyst", "manager", "designer"]:
            start = max(0, i - 1)
            target_role = " ".join(jd_words[start : i + 1]).title()
            break

    current_summary = optimized.get("summary", "") or ""
    if isinstance(current_summary, list):
        current_summary = " ".join(str(s) for s in current_summary)
    elif not isinstance(current_summary, str):
        current_summary = str(current_summary)
        
    skills_context = (
        f", with specialized capabilities in {', '.join(missing_skills[:3])}"
        if missing_skills
        else ""
    )
    new_summary = f"{current_summary.strip()} Dedicated professional aligned to excel in a {target_role} capacity{skills_context}."
    optimized["summary"] = new_summary.strip()

    experience = optimized.get("experience", [])
    if experience and missing_skills:
        for idx, exp in enumerate(experience):
            desc = exp.get("description", [])
            skill_to_add = missing_skills[idx % len(missing_skills)]
            addition = f"Utilized {skill_to_add} to optimize key system components and improve operational workflow alignment."
            if isinstance(desc, list):
                # We can either append to the list of bullets or append to the last element.
                # Let's copy to avoid mutating any shared references
                desc_copy = list(desc)
                desc_copy.append(addition)
                exp["description"] = desc_copy
            else:
                desc_str = str(desc or "")
                exp["description"] = (desc_str.strip() + " " + addition).strip()

    return optimized


def optimizer_node(state: AgentState) -> dict[str, object]:
    """
    Optimizer Agent: Uses LLM to add/remove skills, align professional summary,
    and adjust project/experience accomplishments to match the job description.
    """
    logger.info("Running Optimizer Agent")
    structured = state.get("structured_resume", {})
    jd = state.get("job_description", "")
    missing = state.get("missing_skills", [])

    if not structured:
        logger.warning("No structured resume data available to optimize.")
        return {"optimized_resume": {}}

    system_prompt = read_prompt("resume_optimizer.md")

    user_prompt = f"Structured Resume:\n{json.dumps(structured, indent=2)}\n\nJob Description:\n{jd}"

    llm_output = query_llm(system_prompt, user_prompt)

    if llm_output:
        try:
            clean_json = re.sub(
                r"^```json|```$", "", llm_output.strip(), flags=re.IGNORECASE
            ).strip()
            data = json.loads(clean_json)
            # Basic structural verification
            if "name" in data or "skills" in data or "experience" in data:
                logger.info("Successfully optimized resume structure using LLM.")
                return {"optimized_resume": data}
        except Exception as e:
            logger.error(f"Failed to parse Optimizer LLM output: {e}")

    # Fallback if LLM is offline or output is invalid JSON
    fallback_data = local_nlp_optimizer(structured, missing, jd)
    return {"optimized_resume": fallback_data}
