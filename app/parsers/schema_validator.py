# app/parsers/schema_validator.py
import logging
import re
import sys
from app.models.alignment import StructuredResume
from app.validators import fallback_resume_parse, fallback_extract_year, query_sub_loop

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.schema_validator")

# Prompts
SKILLS_TEMPLATE = """You are a highly precise, deterministic resume data parser. Your task is to parse and categorize technical skills from the Skills section.

INSTRUCTION: Carefully read the provided resume text and extract all standalone technical keywords. Classify them cleanly into Languages, Frameworks/Libraries, Technologies, Project Management, and Applications. You are STRICTLY FORBIDDEN from extracting descriptive English phrases, sentence fragments, or action verbs (e.g., do NOT extract 'creating', 'deliver', 'small teams'). Only map true technical tools and methodologies.

UNYIELDING PARSING CONSTRAINTS:
1. Map every skill category into a separate object inside the root 'skills' array.
2. You must fully extract all 5 categories if present in the text: 'Languages', 'Technologies', 'Frameworks/Libraries', 'Project Management', and 'Applications'.
3. Ensure tools like Agile, Jira, Scrum (under Project Management) or LaTeX, Figma, GitHub (under Applications) are completely preserved and never truncated or omitted.
4. Do not output any root-level fields like candidate name, education, experiences, or projects.

JSON OUTPUT SCHEMA:
{
  "skills": [
    {
      "category": "string (one of: Languages, Technologies, Frameworks/Libraries, Project Management, Applications)",
      "items": ["string (skill names)"]
    }
  ]
}
"""

VOLUNTEER_EXPERIENCE_TEMPLATE = """You are a highly precise, deterministic resume data parser. Your task is to parse and categorize volunteer experiences.

CRITICAL BOUNDARY RULE: Only extract items into this array if there is an explicit, independent section in the text dedicated to Volunteer Work, Community Service, or Extra-Curricular Groups. If no such section exists, or if you only see professional jobs, you MUST return a clean empty array [] for 'VolunteerExperience'. You are STRICTLY FORBIDDEN from duplicating or rewriting items from the Professional Experience block.

JSON OUTPUT SCHEMA:
{
  "VolunteerExperience": [
    {
      "company": "string (organization name)",
      "role": "string (role/title)",
      "duration": "string (chronological date/timeline)",
      "description": ["string (bullet points)"]
    }
  ]
}
"""

EDUCATION_TEMPLATE = """You are a highly precise, deterministic resume data parser. Your task is to parse the raw layout text lines of the Education section and extract academic degrees.

CRITICAL DATA ISOLATION RULE: Only extract text that is physically located inside the Academic or Education section block. Do not look at contact header data, phone numbers, or metadata strings to extract degree years.

UNYIELDING PARSING CONSTRAINTS:
1. For each education item, cleanly extract three distinct string values: 'school', 'degree', and 'year'.
2. The 'year' property string MUST strictly contain only chronological date ranges or timelines (e.g., 'Sep 2025 - Present', 'Sep 2020 - May 2022', 'Jul 2009 - Jun 2013').

JSON OUTPUT SCHEMA:
{
  "education": [
    {
      "school": "string",
      "degree": "string or null",
      "year": "string or null"
    }
  ]
}
"""


def deduplicate_list_of_dicts(lst: list) -> list:
    seen = set()
    result = []
    for item in lst:
        if isinstance(item, dict):
            company = str(item.get("company") or "").strip().lower()
            role = str(item.get("role") or "").strip().lower()
            duration = str(item.get("duration") or "").strip().lower()
            desc = item.get("description", [])
            desc_list = desc if isinstance(desc, list) else ([desc] if desc else [])
            desc_tuple = tuple(str(d).strip().lower() for d in desc_list)
            key = (company, role, duration, desc_tuple)
            if key in seen:
                continue
            seen.add(key)
        result.append(item)
    return result


def get_destination_url(link: str) -> str:
    """Extracts the raw target URL from a markdown hyperlink or raw URL."""
    match = re.search(r"\]\((https?://[^\)]+)\)", link)
    if match:
        return match.group(1).strip()
    match_raw = re.search(r"https?://[^\s]+", link)
    if match_raw:
        return match_raw.group(0).strip()
    return link.strip()


def deduplicate_project_links(links: list) -> list:
    """
    Deduplicates links by target URL.
    Preserves the most descriptive markdown hyperlink (longest label).
    """
    url_to_best_link = {}
    for link in links:
        link_str = str(link).strip()
        if not link_str:
            continue
        dest_url = get_destination_url(link_str)
        
        # Determine descriptiveness score
        match = re.match(r"^\[(.*)\]\((https?://[^\)]+)\)$", link_str)
        if match:
            label = match.group(1).strip()
            score = len(label)
        else:
            score = -1
            
        if dest_url not in url_to_best_link:
            url_to_best_link[dest_url] = (link_str, score)
        else:
            existing_link, existing_score = url_to_best_link[dest_url]
            if score > existing_score:
                url_to_best_link[dest_url] = (link_str, score)
                
    seen_urls = set()
    deduped = []
    for link in links:
        link_str = str(link).strip()
        if not link_str:
            continue
        dest_url = get_destination_url(link_str)
        if dest_url not in seen_urls:
            seen_urls.add(dest_url)
            best_link, _ = url_to_best_link[dest_url]
            deduped.append(best_link)
    return deduped


def sanitize_extracted_data(data: dict) -> dict:
    """
    Sanitizes candidate resume fields:
    1. Removes token soup/fragments starting with '##' and of length <= 1 from skills items.
    2. Filters out sentence clauses and action verbs from the 'Languages' skills array.
    3. Removes all loose spaces from phone numbers.
    4. Safely drops duplicate entries in VolunteerExperience and ProfessionalExperience.
    5. Drops VolunteerExperience entries with "Not Specified" company & duration if a valid populated match exists.
    6. Deduplicates project link arrays preserving only the most descriptive markdown label.
    7. Standardizes Project context fields to consistently default to None.
    """
    # 1. Clean Token Soup & Filter 'Languages' Skill Category Array
    forbidden_verbs = {"creating", "providing", "leading", "enhancing", "streamlining", "developing", "implementing", "managing", "building"}
    for key in ["skills", "Skills"]:
        skills_arr = data.get(key)
        if isinstance(skills_arr, list):
            for cat_obj in skills_arr:
                if isinstance(cat_obj, dict) and "items" in cat_obj:
                    cat_name = str(cat_obj.get("category", "")).strip().lower()
                    items = cat_obj.get("items")
                    if isinstance(items, list):
                        items_clean = []
                        for i in items:
                            i_str = str(i).strip()
                            # Base token soup filters
                            if i_str.startswith("##") or len(i_str) <= 1:
                                continue
                            
                            # Language-specific filter
                            if cat_name == "languages":
                                words = i_str.split()
                                if len(words) > 3:
                                    continue
                                words_lower = [w.lower().rstrip(",.()[]{}") for w in words]
                                if any(verb in words_lower for verb in forbidden_verbs) or any(w.endswith("ing") for w in words_lower):
                                    continue
                                    
                            items_clean.append(i_str)
                        cat_obj["items"] = items_clean

    # 2. Standardize Contact Information (Phone format)
    phone = data.get("phone")
    if isinstance(phone, str):
        data["phone"] = re.sub(r"\s+", "", phone)

    # 3. Deduplicate Section Arrays (Volunteer and Professional Experience)
    for key in ["experience", "ProfessionalExperience"]:
        val = data.get(key)
        if isinstance(val, list):
            data[key] = deduplicate_list_of_dicts(val)

    # Volunteer Experience deduplication & drop rule
    for key in ["volunteer", "VolunteerExperience"]:
        val = data.get(key)
        if isinstance(val, list):
            deduped = deduplicate_list_of_dicts(val)
            has_valid = any(
                (item.get("company") != "Not Specified" or item.get("duration") != "Not Specified")
                for item in deduped if isinstance(item, dict)
            )
            if has_valid:
                filtered_vol = []
                for item in deduped:
                    if isinstance(item, dict):
                        co = item.get("company", "Not Specified")
                        dur = item.get("duration", "Not Specified")
                        if co == "Not Specified" and dur == "Not Specified":
                            continue
                    filtered_vol.append(item)
                data[key] = filtered_vol
            else:
                data[key] = deduped

    # 4. Projects: Link Deduplication & Context Normalization
    for key in ["projects", "Projects"]:
        projects_arr = data.get(key)
        if isinstance(projects_arr, list):
            for proj in projects_arr:
                if isinstance(proj, dict):
                    # Link Deduplication
                    if "links" in proj and isinstance(proj["links"], list):
                        proj["links"] = deduplicate_project_links(proj["links"])
                    # Context Normalization
                    ctx = proj.get("context")
                    if ctx is not None:
                        ctx_str = str(ctx).strip()
                        if ctx_str in ("", "None", "null", "Not Specified"):
                            proj["context"] = None
                        else:
                            proj["context"] = ctx_str
    # 5. Education: Drop Broken/Phantom Objects
    phone_clean = re.sub(r"\D", "", phone) if phone else ""
    for key in ["education", "Education"]:
        edu_arr = data.get(key)
        if isinstance(edu_arr, list):
            filtered_edu = []
            for edu in edu_arr:
                if not isinstance(edu, dict):
                    filtered_edu.append(edu)
                    continue
                deg = edu.get("degree")
                if deg is None or deg == "Not Specified":
                    continue
                yr = edu.get("year")
                if yr:
                    yr_str = str(yr).strip()
                    yr_clean = re.sub(r"\D", "", yr_str)
                    if phone_clean and yr_clean and yr_clean in phone_clean:
                        continue
                filtered_edu.append(edu)
            data[key] = filtered_edu

    return data


def extract_structured_from_markdown(
    markdown_text: str,
    sections_list: list = None,
    log_state: dict = None,
    doc = None,
    model_target: str = "qwen2.5:7b"
) -> dict:
    """
    Wrapper around the unified extract_resume_pipeline.
    Validates output using StructuredResume and provides fallback parsing on error.
    """
    try:
        from app.services.extraction.orchestrator import extract_resume_pipeline
        # Call the unified extraction pipeline
        result = extract_resume_pipeline(markdown_text, [], primary_model=model_target)
        
        # Apply sanitation
        result = sanitize_extracted_data(result)
        
        # Validate output using StructuredResume
        validated = StructuredResume.model_validate(result)
        validated_dict = validated.model_dump()
        validated_dict["seniority_level"] = result.get("seniority_level", "Junior")
        
        if log_state is not None:
            log_state["is_success"] = True
            log_state["cleaned_json_output"] = validated_dict
            log_state["raw_llm_output"] = "Unified extraction core execution"
            
        return validated_dict
    except Exception as e:
        logger.error(f"Validation failure, falling back: {e}")
        return fallback_resume_parse(markdown_text)


# Override / Monkeypatch targets in the orchestrator module dynamically to ensure total isolation
try:
    import app.services.extraction.orchestrator as orch
    orch.VOLUNTEER_EXPERIENCE_TEMPLATE = VOLUNTEER_EXPERIENCE_TEMPLATE
    orch.EDUCATION_TEMPLATE = EDUCATION_TEMPLATE

    original_extract_resume_pipeline = orch.extract_resume_pipeline

    def aligned_extract_resume_pipeline(raw_text: str, links: list, primary_model: str = "qwen2.5:7b") -> dict:
        # Align the Text Stream Input: Pass uniform newline characters (\n) to separate resume bullets
        normalized_text = str(raw_text).replace("\r\n", "\n").replace("\r", "\n")
        return original_extract_resume_pipeline(normalized_text, links, primary_model=primary_model)

    # Apply back to orchestrator and all already-loaded sys.modules to guarantee identical interception
    orch.extract_resume_pipeline = aligned_extract_resume_pipeline

    for mod_name, mod in list(sys.modules.items()):
        if mod_name.startswith("app.") and hasattr(mod, "extract_resume_pipeline"):
            setattr(mod, "extract_resume_pipeline", aligned_extract_resume_pipeline)
            
except Exception as e:
    logger.error(f"Failed to dynamically initialize schema validator overrides: {e}")
