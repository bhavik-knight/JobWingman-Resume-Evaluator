import logging
from app.core.agents.state import AgentState

logger = logging.getLogger("jobwingman-resume-evaluator.agents.regionizer")


def regionizer_node(state: AgentState) -> dict[str, object]:
    """
    Regionizer Agent: Tags and indexes unstructured parser blocks with stable IDs.
    """
    logger.info("Running Regionizer Agent")
    mapping = {}
    for section in state.get("resume_sections", []):
        sec_id = section.get("id", "unknown")
        sec_text = section.get("text", "")
        mapping[sec_id] = sec_text

    return {"region_mapping": mapping}
