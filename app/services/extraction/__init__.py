import logging
from app.parsers.layout_segmenter import segment_markdown, preprocess_scrambled_layout
from app.services.extraction.metadata import extract_metadata
from app.services.extraction.professional_experience import extract_professional_experience
from app.services.extraction.volunteer_experience import extract_volunteer_experience
from app.services.extraction.skills import extract_skills
from app.services.extraction.education import extract_education
from app.services.extraction.projects import extract_projects
from app.services.extraction.awards import extract_awards
from app.services.extraction.extracurriculars import extract_extracurriculars

logger = logging.getLogger("jobwingman-resume-evaluator.extractor")

def extract_all(rawText: str) -> dict:
    """
    Orchestrates the independent extraction of different resume sections.
    """
    logger.info("Starting modular extraction pipeline")
    
    # 1. Preprocess and segment markdown
    processed_text = preprocess_scrambled_layout(rawText)
    segments = segment_markdown(processed_text)
    
    # 2. Extract sections independently
    metadata_res = extract_metadata(segments.get("metadata_str", ""))
    
    # Pass combined experience and volunteer text to avoid layout segmentation routing mismatches
    exp_and_vol_text = (
        f"--- PROFILE ---\n{segments.get('metadata_str', '')}\n\n"
        f"--- WORK EXPERIENCE ---\n{segments.get('experience_str', '')}\n\n"
        f"--- VOLUNTEER EXPERIENCE ---\n{segments.get('volunteer_str', '')}"
    )
    prof_res = extract_professional_experience(exp_and_vol_text)
    vol_res = extract_volunteer_experience(exp_and_vol_text)
    
    skills_res = extract_skills(segments.get("skills_str", ""))
    education_res = extract_education(segments.get("education_str", ""))
    projects_res = extract_projects(segments.get("projects_str", ""))
    
    # For awards and extracurriculars, evaluate full text to be completely robust
    awards_res = extract_awards(rawText)
    extra_res = extract_extracurriculars(rawText)
    
    vol_items = vol_res.get("VolunteerExperience") or vol_res.get("volunteer_experience") or []
    extra_items = extra_res.get("ExtraCurriculars") or extra_res.get("extra_curriculars") or []
    
    # Deduplicate and append extra-curriculars to volunteer items
    existing_pairs = set()
    for item in vol_items:
        co = (item.get("company") or "").strip().lower()
        ro = (item.get("role") or "").strip().lower()
        if co and ro:
            existing_pairs.add((co, ro))
            
    for item in extra_items:
        org = (item.get("organization") or "").strip().lower()
        role = (item.get("role") or "").strip().lower()
        if (org, role) not in existing_pairs:
            mapped_item = {
                "company": item.get("organization") or "Not Specified",
                "role": item.get("role") or "Not Specified",
                "duration": item.get("duration") or "Not Specified",
                "project_focus": None,
                "description": item.get("description") or []
            }
            vol_items.append(mapped_item)
            existing_pairs.add((org, role))

    # 3. Combine results (supporting defensive lookup for both title-cased and lower-cased fields)
    combined = {
        "name": metadata_res.get("name") or prof_res.get("name") or vol_res.get("name") or "",
        "email": metadata_res.get("email") or prof_res.get("email") or vol_res.get("email") or "",
        "phone": metadata_res.get("phone") or prof_res.get("phone") or vol_res.get("phone") or "",
        "linkedin": metadata_res.get("linkedin") or prof_res.get("linkedin") or vol_res.get("linkedin") or "",
        "github": metadata_res.get("github") or prof_res.get("github") or vol_res.get("github") or "",
        "portfolio": metadata_res.get("portfolio") or prof_res.get("portfolio") or vol_res.get("portfolio") or "",
        "Summary": metadata_res.get("Summary") or metadata_res.get("summary") or prof_res.get("Summary") or prof_res.get("summary") or [],
        "ProfessionalExperience": prof_res.get("ProfessionalExperience") or prof_res.get("professional_experience") or [],
        "VolunteerExperience": vol_items,
        "Skills": skills_res.get("Skills") or skills_res.get("skills") or [],
        "Education": education_res.get("Education") or education_res.get("education") or [],
        "Projects": projects_res.get("Projects") or projects_res.get("projects") or [],
        "AwardsWorkshops": awards_res.get("AwardsWorkshops") or awards_res.get("awards_workshops") or [],
        "ExtraCurriculars": []
    }
    
    return combined
