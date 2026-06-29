# app/extractor/orchestrator.py
import logging
from app.extractor import extract_all
from app.extractor.utils import (
    coerce_to_string,
    coerce_to_list_of_strings,
    inject_links_to_structured_data,
    clean_hallucinated_links_from_fields,
)
from app.parsers.entity_tagger import extract_clean_entities, extract_clean_skills
from app.parsers.profile_normalizer import clean_email, compute_seniority_level, clean_duration, format_markdown_links
from app.parsers.schema_validator import fallback_extract_year
from app.validators import (
    heal_exp_item,
    heal_education_items,
    heal_skills_items,
    heal_projects_items,
    heal_award_workshop_items,
    heal_extra_curricular_items,
)

logger = logging.getLogger("jobwingman-resume-evaluator.extractor.orchestrator")


def run_extraction_pipeline(rawText: str, links_list: list[dict]) -> dict:
    """
    Executes the two-stage extraction pipeline:
    1. Encoder-Tagger Pass (BERT) to build global entity pools.
    2. Generative Structuring Pass (LLM-based modular extraction).
    3. Types coercion, healing, normalization, link injection, and hallucination filtering.
    """
    # Stage 1: Encoder-Tagger Pass (High-Precision Extraction)
    bert_entities = extract_clean_entities(rawText)
    bert_skills = extract_clean_skills(rawText)
    
    global_entity_pool = {
        "skills": bert_skills,
        "names": bert_entities.get("NAME") or bert_entities.get("CANDIDATE NAME") or [],
        "emails": bert_entities.get("EMAIL") or bert_entities.get("EMAIL ADDRESS") or [],
        "phones": bert_entities.get("PHONE") or bert_entities.get("PHONE NUMBER") or [],
        "organizations": bert_entities.get("ORG") or bert_entities.get("ORGANIZATION") or [],
        "dates": bert_entities.get("DATE") or [],
    }

    # Stage 2: Generative Structuring Pass (LLM-Based Grouping via modular extractor package)
    llm_data = extract_all(rawText)
    if not llm_data:
        llm_data = {}
        
    # Ensure names/emails/phones are supplemented via BERT/fallbacks if missing
    if not llm_data.get("name") and global_entity_pool["names"]:
        llm_data["name"] = global_entity_pool["names"][0]
    if not llm_data.get("email") and global_entity_pool["emails"]:
        llm_data["email"] = global_entity_pool["emails"][0]
    if not llm_data.get("phone") and global_entity_pool["phones"]:
        llm_data["phone"] = global_entity_pool["phones"][0]
        
    # Format/coerce types of fields returned from LLM to match Pydantic expectations
    llm_data["name"] = coerce_to_string(llm_data.get("name"))
    
    email_clean = clean_email(coerce_to_string(llm_data.get("email")))
    if email_clean:
        llm_data["email"] = f"[{email_clean}](mailto:{email_clean})"
    else:
        llm_data["email"] = ""
        
    llm_data["phone"] = coerce_to_string(llm_data.get("phone"))
    llm_data["linkedin"] = coerce_to_string(llm_data.get("linkedin"))
    llm_data["github"] = coerce_to_string(llm_data.get("github"))
    llm_data["portfolio"] = coerce_to_string(llm_data.get("portfolio"))
    
    # Ensure Summary is a list of strings
    llm_data["Summary"] = coerce_to_list_of_strings(llm_data.get("Summary"))
    
    # Ensure ProfessionalExperience matches ExperienceItem
    llm_data["ProfessionalExperience"] = [item for exp in llm_data.get("ProfessionalExperience", []) if (item := heal_exp_item(exp))]
    
    # Ensure VolunteerExperience matches ExperienceItem
    llm_data["VolunteerExperience"] = [item for exp in llm_data.get("VolunteerExperience", []) if (item := heal_exp_item(exp))]
    
    # Ensure Skills matches list[SkillCategory]
    llm_data["Skills"] = heal_skills_items(llm_data.get("Skills", []))
    
    # Ensure Education matches list[EducationItem]
    llm_data["Education"] = heal_education_items(llm_data.get("Education", []))
    
    # Enforce education year fallback from raw text if missing
    for edu in llm_data["Education"]:
        if not edu.get("year") or edu.get("year") == "Not Specified":
            year_fallback = fallback_extract_year(edu, rawText)
            if year_fallback and year_fallback != "Not Specified":
                edu["year"] = year_fallback
            else:
                edu["year"] = None
    
    # Ensure Projects matches list[ProjectItem]
    llm_data["Projects"] = heal_projects_items(llm_data.get("Projects", []))
    
    # Ensure AwardsWorkshops matches list[AwardWorkshopItem]
    llm_data["AwardsWorkshops"] = heal_award_workshop_items(llm_data.get("AwardsWorkshops", []))
    
    # Ensure ExtraCurriculars matches list[ExtraCurricularItem]
    llm_data["ExtraCurriculars"] = heal_extra_curricular_items(llm_data.get("ExtraCurriculars", []))
    
    # Calculate seniority level programmatically via date math
    llm_data["seniority_level"] = compute_seniority_level(llm_data["ProfessionalExperience"])
    
    # Inject links into projects or contact fields
    llm_data = inject_links_to_structured_data(llm_data, links_list)
    
    # Clean duration formats
    for exp in llm_data["ProfessionalExperience"]:
        exp["duration"] = clean_duration(exp.get("duration", ""))
    for vol in llm_data["VolunteerExperience"]:
        vol["duration"] = clean_duration(vol.get("duration", ""))
            
    llm_data = format_markdown_links(llm_data)
    
    # Remove any unverified/hallucinated links in text fields
    llm_data = clean_hallucinated_links_from_fields(llm_data, links_list)
    
    return llm_data
