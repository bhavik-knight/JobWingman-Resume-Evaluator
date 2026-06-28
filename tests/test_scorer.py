import pytest
from app.core.agents.scorer import scorer_node
from app.core.agents.state import AgentState


def test_scorer_node_basic():
    state = AgentState(
        resume_markdown="Experienced software developer.",
        resume_sections=[],
        job_description="We need a developer with Python, FastAPI, and Docker.",
        extracted_requirements=["Python", "FastAPI", "Docker"],
        missing_skills=["FastAPI"],
        missing_keywords=[
            {
                "category": "Frameworks",
                "skills": ["FastAPI"]
            }
        ],
        region_mapping={},
        suggestions=[],
        score=0,
        confidence=0.0,
        validation_passed=False,
        validation_errors=[],
        iterations=0,
        structured_resume={},
        optimized_resume={}
    )
    
    result = scorer_node(state)
    
    # 3 total requirements, 1 missing keyword => Score = (1 - 1/3) * 100 = 66.67 => 67
    assert result["score"] == 67
    assert isinstance(result["score"], int)
    assert result["confidence"] > 0.0


def test_scorer_node_financial_penalty():
    # JD requires financial services but resume has none
    state = AgentState(
        resume_markdown="Experienced software developer working in gaming.",
        resume_sections=[],
        job_description="We are a top investment banking firm looking for someone with financial services domain knowledge.",
        extracted_requirements=["Python", "Investment Banking", "Docker"],
        missing_skills=["Investment Banking"],
        missing_keywords=[
            {
                "category": "Domain Knowledge",
                "skills": ["Investment Banking"]
            }
        ],
        region_mapping={},
        suggestions=[],
        score=0,
        confidence=0.0,
        validation_passed=False,
        validation_errors=[],
        iterations=0,
        structured_resume={},
        optimized_resume={}
    )
    
    result = scorer_node(state)
    
    # Normally score would be (1 - 1/3) * 100 = 67.
    # But because it requires banking/financial and resume has none, it is penalized heavily and capped at 35.
    assert result["score"] == 35


def test_scorer_node_financial_success():
    # JD requires financial services and resume has banking experience mentioned
    state = AgentState(
        resume_markdown="Experienced software developer working in banking sector.",
        resume_sections=[],
        job_description="We are a top investment banking firm looking for someone with financial services domain knowledge.",
        extracted_requirements=["Python", "Investment Banking", "Docker"],
        missing_skills=["Docker"],
        missing_keywords=[
            {
                "category": "Tools",
                "skills": ["Docker"]
            }
        ],
        region_mapping={},
        suggestions=[],
        score=0,
        confidence=0.0,
        validation_passed=False,
        validation_errors=[],
        iterations=0,
        structured_resume={},
        optimized_resume={}
    )
    
    result = scorer_node(state)
    
    # Normally score is (1 - 1/3) * 100 = 67. Banking/financial domain keywords exist in resume, so no penalty.
    assert result["score"] == 67
