import logging
from app.core.agents.state import AgentState

logger = logging.getLogger("jobwingman-resume-evaluator.agents.validator")


def validator_node(state: AgentState) -> dict[str, object]:
    """
    Validator Agent: Evaluates the suggestions list to filter out redundancies or contradictions.
    """
    logger.info("Running Validator Agent")
    suggestions = state.get("suggestions", [])
    errors = []

    seen_regions = {}
    for sug in suggestions:
        r_id = sug.get("regionId")
        s_type = sug.get("type")
        if not r_id or not s_type:
            continue
        key = f"{r_id}:{s_type}"
        if key in seen_regions:
            errors.append(
                f"Redundant suggestion: multiple '{s_type}' actions proposed for region '{r_id}'."
            )
        seen_regions[key] = True

    passed = len(errors) == 0
    current_iterations = state.get("iterations", 0)

    return {
        "validation_passed": passed,
        "validation_errors": errors,
        "iterations": current_iterations + 1
    }
