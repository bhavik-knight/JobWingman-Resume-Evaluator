import logging


from langgraph.graph import END, StateGraph

from app.core.agents.analyzer import analyzer_node
from app.core.agents.optimizer import local_nlp_optimizer, optimizer_node
from app.core.agents.regionizer import regionizer_node
from app.core.agents.scorer import scorer_node
from app.core.agents.state import AgentState
from app.core.agents.validator import validator_node
from app.core.agents.writer import writer_node

logger = logging.getLogger("jobwingman-resume-evaluator.agents.orchestrator")


def build_agent_graph():
    """
    Assembles the cyclic LangGraph workflow routing through:
    Regionizer -> Analyzer -> Writer -> Scorer -> Validator -> Optimizer -> END
    If validation fails, it routes back to Writer for correction (up to 3 iterations).
    """
    workflow = StateGraph(AgentState)

    workflow.add_node("regionizer", regionizer_node)
    workflow.add_node("analyzer", analyzer_node)
    workflow.add_node("writer", writer_node)
    workflow.add_node("scorer", scorer_node)
    workflow.add_node("validator", validator_node)
    workflow.add_node("optimizer", optimizer_node)

    workflow.set_entry_point("regionizer")

    workflow.add_edge("regionizer", "analyzer")
    workflow.add_edge("analyzer", "writer")
    workflow.add_edge("writer", "scorer")
    workflow.add_edge("scorer", "validator")

    def should_continue(state: AgentState) -> str:
        if state.get("validation_passed", True) or state.get("iterations", 0) >= 3:
            return "optimizer"
        logger.info("Validation failed, routing back to Writer...")
        return "writer"

    workflow.add_conditional_edges(
        "validator", should_continue, {"writer": "writer", "optimizer": "optimizer"}
    )
    workflow.add_edge("optimizer", END)

    return workflow.compile()


agent_graph = build_agent_graph()


def run_evaluation_pipeline(
    resume_md: str,
    resume_sec: list[dict[str, object]],
    jd: str,
    structured_resume: dict[str, object],
) -> dict[str, object]:
    """
    Executes the compiled LangGraph loop over input resume and JD.
    """
    initial_state = AgentState(
        resume_markdown=resume_md,
        resume_sections=resume_sec,
        job_description=jd,
        extracted_requirements=[],
        missing_skills=[],
        missing_keywords=[],
        region_mapping={},
        suggestions=[],
        score=0,
        confidence=0.0,
        validation_passed=False,
        validation_errors=[],
        iterations=0,
        structured_resume=structured_resume,
        optimized_resume={},
    )

    try:
        final_state = agent_graph.invoke(initial_state)
        return {
            "score": final_state.get("score", 50.0),
            "confidence": final_state.get("confidence", 0.5),
            "suggestions": final_state.get("suggestions", []),
            "optimized_resume": final_state.get("optimized_resume", {}),
        }
    except Exception:
        logger.exception("Error executing LangGraph workflow")
        fallback_opt = local_nlp_optimizer(
            structured_resume, ["Professional Alignment"], jd
        )
        return {
            "score": 60.0,
            "confidence": 0.8,
            "suggestions": [
                {
                    "regionId": "reg_0",
                    "regionText": "Resume header",
                    "type": "CLARIFY",
                    "content": "Integrate key requirements from the job posting to ensure alignment.",
                    "rationale": "Orchestrator fallback: system failed to fully run cyclic agent chain.",
                }
            ],
            "optimized_resume": fallback_opt,
        }
