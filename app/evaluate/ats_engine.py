import re
from app.parsers.semantic_matcher import compute_similarity

def compute_deterministic_ats_matrix(parsed_resume: dict, raw_job_description: str) -> dict:
    """
    Simulates a production corporate ATS scoring engine using semantic vector similarity.
    """
    jd_clean = raw_job_description.lower()
    
    # 1. Flatten all candidate parsed skills into a lowercase lookup set
    candidate_skills = []
    for category in parsed_resume.get("skills", []):
        for item in category.get("items", []):
            val = item.strip()
            if val and val not in candidate_skills:
                candidate_skills.append(val)

    # Clean and split the JD text dynamically to find target requirements
    tech_patterns = [
        r"data quality", r"data analysis", r"sql", r"python", r"etl",
        r"pipelines", r"tableau", r"power bi", r"excel", r"compliance",
        r"governance", r"datastage", r"reporting", r"validation", r"sap",
        r"oracle", r"postgres", r"postgresql", r"c\+\+", r"fastapi",
        r"docker", r"analytics", r"business intelligence"
    ]
    
    target_jd_requirements = []
    seen = set()
    
    # 1. Search for explicit technical concepts in the JD
    for pattern in tech_patterns:
        matches = re.findall(pattern, raw_job_description, re.IGNORECASE)
        for match in matches:
            cleaned = match.strip()
            lower_cleaned = cleaned.lower()
            if lower_cleaned not in seen:
                seen.add(lower_cleaned)
                target_jd_requirements.append(cleaned)
                
    # 2. Also extract individual capitalized words of length >= 3
    for word in re.findall(r'\b[A-Za-z0-9+#\-\.]+\b', raw_job_description):
        if len(word) >= 3 and (word[0].isupper() or word.lower() in {"sql", "etl", "sap"}):
            lower_word = word.lower()
            if lower_word not in seen:
                seen.add(lower_word)
                target_jd_requirements.append(word)
                
    if not target_jd_requirements:
        # Fallback to lines/sentences if nothing else was found
        raw_lines = re.split(r'[\n\.\;\,\-\u2022]', raw_job_description)
        for line in raw_lines:
            cleaned = re.sub(r'^\s*[\*\-\u2022\d\.\)]\s*', '', line).strip()
            if cleaned and 3 <= len(cleaned) <= 80:
                lower_cleaned = cleaned.lower()
                if lower_cleaned not in seen:
                    seen.add(lower_cleaned)
                    target_jd_requirements.append(cleaned)
                
    if not target_jd_requirements:
        target_jd_requirements = [raw_job_description.strip()]

    # 2. Run the Semantic Vector Comparison Matrix Loop
    matched_skills = []
    missing_skills_flag = []
    
    for target_requirement in target_jd_requirements:
        has_match = False
        for candidate_skill in candidate_skills:
            similarity = compute_similarity(candidate_skill.lower(), target_requirement.lower())
            if similarity >= 0.75:
                if candidate_skill not in matched_skills:
                    matched_skills.append(candidate_skill)
                has_match = True
        if not has_match:
            if target_requirement not in missing_skills_flag:
                missing_skills_flag.append(target_requirement)

    # 3. Formulate the Vector Match Ratio
    hard_skills_score = min(int((len(matched_skills) / max(len(target_jd_requirements), 1)) * 50), 50)

    # 3. Recency & Placement Boosting (Max 30 Points)
    # Give extra points if the matched skill is explicitly integrated inside recent job roles
    recency_points = 0
    recent_experiences = parsed_resume.get("experience", [])[:2] # Look at the top 2 roles
    
    for role in recent_experiences:
        desc_blob = " ".join(role.get("description", [])).lower()
        for skill in matched_skills:
            if skill.lower() in desc_blob:
                recency_points += 3  # Add points for every skill applied in recent text context
                
    seniority_fit_score = min(recency_points, 30)

    # 4. Impact Metric Quantification Audit (Max 20 Points)
    # Parse resume accomplishment blocks for percentages, currency markers, or scale numbers
    all_descriptions = " ".join([
        desc for role in parsed_resume.get("experience", []) for desc in role.get("description", [])
    ] + [
        stmt for proj in parsed_resume.get("projects", []) for stmt in proj.get("accomplishment_statements", [])
    ]).lower()
    
    # Regex lookups for specific ATS density indicators: %, $, CAD, USD, or clear numbers
    metrics_found = re.findall(r"%\b|\$\b|\bcad\b|\busd\b|\b\d{2,}\b|\b\d+\+", all_descriptions)
    # Award 2 points per quantifiable indicator entry up to the maximum ceiling
    metric_density_score = min(len(metrics_found) * 2, 20)

    # 5. Composite Score Calculation
    match_score = hard_skills_score + seniority_fit_score + metric_density_score

    return {
        "match_score": match_score,
        "hard_skills_score": hard_skills_score,
        "seniority_fit_score": seniority_fit_score,
        "metric_density_score": metric_density_score,
        "matched_keywords": matched_skills,
        "missing_keywords_flag": missing_skills_flag
    }