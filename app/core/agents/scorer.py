import logging
from app.core.agents.state import AgentState

logger = logging.getLogger("jobwingman-resume-evaluator.agents.scorer")


def scorer_node(state: AgentState) -> dict[str, object]:
    """
    Scorer Agent: Computes a deterministic alignment score and confidence level based on matched vs missing keywords.
    Completely eliminates structural component points and enforces strict intersection formula.
    """
    logger.info("Running Scorer Agent with Hyper-Granular Keyword Alignment Scoring")
    
    # 1. Read variables natively emitted by the Analyzer node
    reqs = state.get("extracted_requirements", [])
    missing_keywords = state.get("missing_keywords", [])
    
    total_reqs = len(reqs)
    
    # Count missing keywords across all categories
    missing_count = 0
    for category in missing_keywords:
        skills = category.get("skills", [])
        missing_count += len(skills)
        
    logger.info(f"Total required keywords: {total_reqs}, Missing keywords count: {missing_count}")
    
    if total_reqs == 0:
        raw_score = 100.0
    else:
        # Enforce strict mathematical intersection matrix:
        # Score = (1.0 - |Missing_Keywords| / |Total_JD_Required_Keywords|) * 100
        ratio = missing_count / total_reqs
        raw_score = (1.0 - ratio) * 100.0
        
    # Completely eliminate structural component points (already done since we only look at keywords gap)
    
    # Apply uncompromising ATS gatekeeper rule for financial services domain knowledge:
    # "If the Job Description requires financial services domain knowledge (banking, capital markets)
    # and the candidate's resume has zero semantic instances of those fields, you must penalize
    # the score heavily. Do not default to the 80% range."
    jd_text = (state.get("job_description") or "").lower()
    resume_text = (state.get("resume_markdown") or "").lower()
    
    financial_domain_keywords = [
        "banking", "capital market", "investment banking", "financial services", 
        "securities trading", "wealth management", "credit risk", "portfolio management",
        "fintech", "compliance", "regulatory reporting", "derivative", "equity trading"
    ]
    
    financial_required = any(kw in jd_text for kw in financial_domain_keywords)
    has_financial_experience = any(kw in resume_text for kw in financial_domain_keywords)
    
    if financial_required and not has_financial_experience:
        logger.info("Financial services domain knowledge required but not found in resume. Applying heavy penalty.")
        # Penalize heavily by capping the score to a max of 35% (far below the 80% range)
        raw_score = min(raw_score, 35.0)
        
    final_score = int(round(max(0.0, min(100.0, raw_score))))
    
    # Compute confidence level based strictly on the intersection ratio
    matched = max(0, total_reqs - missing_count)
    if total_reqs > 0:
        confidence = round(0.7 + (matched / total_reqs) * 0.25, 2)
    else:
        confidence = 1.0
        
    confidence = max(0.0, min(1.0, confidence))
    
    logger.info(f"Final calculated alignment score: {final_score}, confidence: {confidence}")
    
    return {
        "score": final_score,
        "confidence": confidence,
    }
