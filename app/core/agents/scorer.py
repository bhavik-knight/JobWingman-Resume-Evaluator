import logging
from app.core.agents.state import AgentState

logger = logging.getLogger("python-ml.agents.scorer")


def scorer_node(state: AgentState) -> dict[str, object]:
    """
    Scorer Agent: Computes a deterministic alignment score and confidence level based on matched vs missing skills.
    """
    logger.info("Running Scorer Agent")
    reqs = state.get("extracted_requirements", [])
    missing = state.get("missing_skills", [])

    total_reqs = len(reqs)
    if total_reqs == 0:
        return {"score": 100.0, "confidence": 1.0}

    matched = total_reqs - len(missing)
    raw_score = (matched / total_reqs) * 100.0

    final_score = max(30.0, min(95.0, raw_score))
    final_score = int(round(final_score))

    return {
        "score": final_score,
        "confidence": round(0.7 + (matched / total_reqs) * 0.25, 2),
    }
