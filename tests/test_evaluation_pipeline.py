import pytest
import re
from app.services.evaluation.ats_engine import compute_deterministic_ats_matrix

@pytest.fixture
def sample_candidate_profile():
    """Provides a type-safe mock of a structured candidate resume."""
    return {
        "name": "Bhavik Bhagat",
        "skills": [
            {"category": "Languages", "items": ["Python", "SQL", "C++"]},
            {"category": "Technologies", "items": ["Tableau", "Power BI", "PostgreSQL"]}
        ],
        "experience": [
            {"company": "Speriti", "role": "Developer", "description": ["Optimized backend pipelines by 40%."]}
        ],
        "projects": []
    }

# Parameterize multiple entirely different job descriptions to verify domain adaptability
@pytest.mark.parametrize("arbitrary_job_description", [
    "We need a Python developer who knows SQL and can build Postgres databases.",
    "Looking for a Business Intelligence analyst with expertise in Tableau, Power BI, and reporting dashboards.",
    "Enterprise Risk and Compliance Officer wanted. Must understand data governance and regulatory auditing workflows.",
    "Random legacy system administrator posting. Cobol, Fortran, Mainframe architecture.",
])
def test_ats_engine_logical_invariants(sample_candidate_profile, arbitrary_job_description):
    """
    Verifies that the ATS calculation engine evaluates math contracts and token placements
    accurately across completely unrelated, arbitrary job descriptions without hardcoding rules.
    """
    # 1. Execute the local matrix calculation pass
    results = compute_deterministic_ats_matrix(sample_candidate_profile, arbitrary_job_description)
    
    # 2. Extract clean flat lookup sets for the candidate's tools
    candidate_skills_flat = {
        item.lower().strip() 
        for category in sample_candidate_profile.get("skills", []) 
        for item in category.get("items", [])
    }
    jd_lowercase = arbitrary_job_description.lower()

    # 3. Assert outputs match type validation expectations
    assert isinstance(results["match_score"], int)
    assert 0 <= results["match_score"] <= 100
    assert isinstance(results["matched_keywords"], list)
    assert isinstance(results["missing_keywords_flag"], list)

    # Extract JD requirements using the same logic for validation
    tech_patterns = [
        r"data quality", r"data analysis", r"sql", r"python", r"etl",
        r"pipelines", r"tableau", r"power bi", r"excel", r"compliance",
        r"governance", r"datastage", r"reporting", r"validation", r"sap",
        r"oracle", r"postgres", r"postgresql", r"c\+\+", r"fastapi",
        r"docker", r"analytics", r"business intelligence"
    ]
    
    target_jd_requirements = []
    seen = set()
    for pattern in tech_patterns:
        matches = re.findall(pattern, arbitrary_job_description, re.IGNORECASE)
        for match in matches:
            cleaned = match.strip().lower()
            if cleaned not in seen:
                seen.add(cleaned)
                target_jd_requirements.append(cleaned)
    for word in re.findall(r'\b[A-Za-z0-9+#\-\.]+\b', arbitrary_job_description):
        if len(word) >= 3 and (word[0].isupper() or word.lower() in {"sql", "etl", "sap"}):
            lower_word = word.lower()
            if lower_word not in seen:
                seen.add(lower_word)
                target_jd_requirements.append(lower_word)
                
    if not target_jd_requirements:
        raw_lines = re.split(r'[\n\.\;\,\-\u2022]', arbitrary_job_description)
        for line in raw_lines:
            cleaned = re.sub(r'^\s*[\*\-\u2022\d\.\)]\s*', '', line).strip()
            if cleaned and 3 <= len(cleaned) <= 80:
                lower_cleaned = cleaned.lower()
                if lower_cleaned not in seen:
                    seen.add(lower_cleaned)
                    target_jd_requirements.append(lower_cleaned)
                    
    if not target_jd_requirements:
        target_jd_requirements = [arbitrary_job_description.lower().strip()]

    # 4. Universal Property Assertion: Validating Matched Keywords
    from app.parsers.semantic_matcher import compute_similarity
    for keyword in results["matched_keywords"]:
        kw_clean = keyword.lower().strip()
        # Invariant: Every matched keyword MUST exist on the resume
        assert kw_clean in candidate_skills_flat, f"Hallucinated match: '{keyword}' is not on the resume."
        # And it must be semantically relevant to at least one JD requirement
        assert any(
            compute_similarity(kw_clean, req) >= 0.75 or kw_clean in req
            for req in target_jd_requirements
        ), f"Hallucinated match: '{keyword}' is not semantically in the job description."

    # 5. Universal Property Assertion: Validating Missing Keywords
    for keyword in results["missing_keywords_flag"]:
        kw_clean = keyword.lower().strip()
        # Invariant: Every missing keyword MUST be a JD requirement
        assert kw_clean in jd_lowercase, f"False missing alert: '{keyword}' is not required by the job description."
        # And the candidate must lack a close semantic neighbor for it
        assert not any(
            compute_similarity(kw_clean, skill) >= 0.75
            for skill in candidate_skills_flat
        ), f"False missing alert: Candidate actually has a semantic match for '{keyword}'."