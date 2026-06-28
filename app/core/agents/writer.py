import logging
from app.core.agents.state import AgentState

logger = logging.getLogger("jobwingman-resume-evaluator.agents.writer")


def writer_node(state: AgentState) -> dict[str, object]:
    """
    Writer Agent: Outputs detailed suggestions (ADD/EXPAND/CLARIFY) per region to fill identified skill gaps.
    """
    logger.info("Running Writer Agent")
    missing = state.get("missing_skills", [])
    mapping = state.get("region_mapping", {})

    suggestions = []

    experience_regions = [
        r_id
        for r_id, text in mapping.items()
        if "experience" in r_id.lower() or "work" in r_id.lower()
    ]
    skills_regions = [
        r_id
        for r_id, text in mapping.items()
        if "skills" in r_id.lower() or "tech" in r_id.lower()
    ]

    default_exp_region = (
        experience_regions[0]
        if experience_regions
        else (list(mapping.keys())[0] if mapping else "reg_0")
    )
    default_skill_region = (
        skills_regions[0]
        if skills_regions
        else (list(mapping.keys())[0] if mapping else "reg_0")
    )

    has_errors = len(state.get("validation_errors", [])) > 0

    for i, skill in enumerate(missing):
        sug_type = "ADD" if i % 2 == 0 else "EXPAND"

        target_region = (
            default_skill_region if sug_type == "ADD" else default_exp_region
        )
        original_text = mapping.get(target_region, "")

        content = (
            f"Add '{skill}' to your technical skills list."
            if sug_type == "ADD"
            else f"Mention your project experience using '{skill}' and how it solved business needs."
        )

        if has_errors:
            content += " Ensure this integrates smoothly with existing items without duplication."

        suggestions.append(
            {
                "regionId": target_region,
                "regionText": original_text[:120] + "..."
                if len(original_text) > 120
                else original_text,
                "type": sug_type,
                "content": content,
                "rationale": f"The job description explicitly mentions '{skill}' as a required capability.",
            }
        )

    return {"suggestions": suggestions}
