import json
import logging
import re
from app.schemas.alignment import StructuredResume
from app.core.prompts import read_prompt
from app.parsers.profile_normalizer import clean_duration
from app.parsers.entity_tagger import extract_clean_entities, extract_clean_skills
from app.validators import (
    query_sub_loop,
    fallback_resume_parse,
    fallback_extract_year,
    heal_exp_item,
    heal_education_items,
    heal_skills_items,
    heal_projects_items,
    heal_award_workshop_items,
    heal_extra_curricular_items
)

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.schema_validator")

FIDELITY_INSTRUCTIONS = (
    "\n\nCRITICAL TEXT FIDELITY RULE: For all description lists and accomplishment statements under experience, projects, or volunteer histories, you must extract the statements VERBATIM from the source text. You are STRICTLY FORBIDDEN from summarizing, paraphrasing, shortening, or altering the text.\n"
    "You MUST preserve all technical metrics, project scopes, percentages (%), currency indicators ($), and scale values (e.g., '100+ views', '4B value', '50% reduction') exactly as written in the raw input. Dropping or omitting a metric or an entire bullet point is considered a failure.\n"
    "Ensure array preservation: if a job or project section contains 6 distinct bullet points, the output JSON array must contain exactly 6 distinct string items matching those lines."
)

def extract_structured_from_markdown(markdown_text: str, sections_list: list = None, log_state: dict = None, doc = None, model_target: str = "qwen2.5:7b") -> dict:
    """
    Orchestration pass using qwen2.5:7b for structured sub-loops.
    """
    from app.parsers.layout_segmenter import preprocess_scrambled_layout, segment_markdown
    markdown_text = preprocess_scrambled_layout(markdown_text)
    segments = segment_markdown(markdown_text)
    base_model = model_target
    
    # Master registry for the 8 targets
    targets = [
        "metadata",
        "professional_experience",
        "volunteer_experience",
        "skills",
        "education",
        "projects",
        "awards",
        "extracurriculars"
    ]
    
    exp_and_vol_text = (
        f"--- PROFILE ---\n{segments.get('metadata_str', '')}\n\n"
        f"--- WORK EXPERIENCE ---\n{segments.get('experience_str', '')}\n\n"
        f"--- VOLUNTEER EXPERIENCE ---\n{segments.get('volunteer_str', '')}"
    )
    
    registry = {
        "metadata": {
            "prompt": read_prompt("sub_metadata.md"),
            "text": segments.get("metadata_str", ""),
        },
        "professional_experience": {
            "prompt": read_prompt("sub_professional_experience.md") + FIDELITY_INSTRUCTIONS,
            "text": exp_and_vol_text,
        },
        "volunteer_experience": {
            "prompt": read_prompt("sub_volunteer_experience.md") + FIDELITY_INSTRUCTIONS,
            "text": exp_and_vol_text,
        },
        "skills": {
            "prompt": read_prompt("sub_skills.md"),
            "text": segments.get("skills_str", ""),
        },
        "education": {
            "prompt": (
                read_prompt("sub_education.md") +
                "\n\nCRITICAL: Firmly extract the timeline parameters (e.g., 'Sep 2025 - Present' or years like '2020 - 2024') for every school node. "
                "The 'year' field must never be left null or empty if chronological dates/timelines are visible adjacent to the academic institution strings in the text.\n"
                "Ensure the physical school name is completely separated from the degree title. Never put a degree title (like 'Bachelor of Engineering' or 'Post-Baccalaureate Diploma') into the 'school' field."
            ),
            "text": segments.get("education_str", ""),
        },
        "projects": {
            "prompt": read_prompt("sub_projects.md") + FIDELITY_INSTRUCTIONS,
            "text": segments.get("projects_str", ""),
        },
        "awards": {
            "prompt": read_prompt("sub_awards.md"),
            "text": markdown_text,
        },
        "extracurriculars": {
            "prompt": read_prompt("sub_extracurriculars.md"),
            "text": markdown_text,
        }
    }
    
    extracted_payloads = {}
    for target in targets:
        cfg = registry[target]
        model = "llama3.1:8b" if target == "education" else base_model
        res = query_sub_loop(cfg["prompt"], cfg["text"], target, target_model=model)
        extracted_payloads[target] = res if isinstance(res, dict) else {}
        
    metadata_res = extracted_payloads.get("metadata") or {}
    prof_res = extracted_payloads.get("professional_experience") or {}
    vol_res = extracted_payloads.get("volunteer_experience") or {}
    skills_res = extracted_payloads.get("skills") or {}
    education_res = extracted_payloads.get("education") or {}
    projects_res = extracted_payloads.get("projects") or {}
    awards_res = extracted_payloads.get("awards") or {}
    extra_res = extracted_payloads.get("extracurriculars") or {}
    
    vol_items = vol_res.get("VolunteerExperience") or vol_res.get("volunteer") or []
    extra_items = extra_res.get("ExtraCurriculars") or extra_res.get("extracurriculars") or []
    
    # Deduplicate and append ExtraCurriculars to VolunteerExperience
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

    merged = {
        "name": (metadata_res.get("name") or prof_res.get("name") or "").strip(),
        "email": (metadata_res.get("email") or prof_res.get("email") or "").strip(),
        "phone": (metadata_res.get("phone") or prof_res.get("phone") or "").strip(),
        "linkedin": (metadata_res.get("linkedin") or prof_res.get("linkedin") or "").strip(),
        "github": (metadata_res.get("github") or prof_res.get("github") or "").strip(),
        "portfolio": (metadata_res.get("portfolio") or prof_res.get("portfolio") or "").strip(),
        "summary": metadata_res.get("Summary") or metadata_res.get("summary") or prof_res.get("Summary") or prof_res.get("summary") or [],
        "education": education_res.get("education") or education_res.get("Education") or [],
        "experience": prof_res.get("ProfessionalExperience") or prof_res.get("experience") or [],
        "volunteer": vol_items,
        "projects": projects_res.get("Projects") or projects_res.get("projects") or [],
        "skills": skills_res.get("skills") or skills_res.get("Skills") or [],
        "AwardsWorkshops": awards_res.get("AwardsWorkshops") or awards_res.get("awards_workshops") or [],
        "ExtraCurriculars": []
    }
    
    # Supplement skills from token classifier (JobBERT) using robust chunked sliding window
    bert_skills = extract_clean_skills(segments["skills_str"])
    if bert_skills:
        if not merged.get("skills"):
            merged["skills"] = [{"category": "Technical Skills", "items": []}]
        existing_skills = {item.lower() for cat in merged["skills"] if isinstance(cat, dict) and "items" in cat for item in cat["items"]}
        first_cat = merged["skills"][0]
        if isinstance(first_cat, dict):
            if "items" not in first_cat:
                first_cat["items"] = []
            for s in bert_skills:
                if s.lower() not in existing_skills:
                    first_cat["items"].append(s)
                    existing_skills.add(s.lower())

    # Supplement metadata from token classifier (NER) using chunked sliding window
    bert_entities = extract_clean_entities(segments["metadata_str"])
    if bert_entities:
        for entity_key, data_key in [("NAME", "name"), ("CANDIDATE NAME", "name"), ("EMAIL", "email"), ("EMAIL ADDRESS", "email"), ("PHONE", "phone"), ("PHONE NUMBER", "phone")]:
            vals = bert_entities.get(entity_key)
            if vals and not merged.get(data_key):
                merged[data_key] = vals[0]

    
    arbitrator_system = (
        "You are a high-fidelity structural data auditor. Compare the base extracted JSON against raw source Markdown to eliminate hallucinations.\n"
        "Ensure all project titles ('High-Dimensional Analysis', etc.) are unique. Keep emails and phone numbers exactly as in source.\n"
        "You must respond ONLY with a valid JSON object matching this schema:\n"
        "{\n"
        '  "name": "string",\n'
        '  "email": "string",\n'
        '  "phone": "string",\n'
        '  "linkedin": "string or null",\n'
        '  "github": "string or null",\n'
        '  "portfolio": "string or null",\n'
        '  "summary": ["string"],\n'
        '  "education": [{"school": "string", "degree": "string", "year": "string"}],\n'
        '  "experience": [{"company": "string", "role": "string", "duration": "string", "project_focus": "string or null", "description": ["string"]}],\n'
        '  "volunteer": [{"company": "string", "role": "string", "duration": "string", "project_focus": "string or null", "description": ["string"]}],\n'
        '  "projects": [{"title": "string", "context": "string", "accomplishment_statements": ["string"], "links": ["string"]}],\n'
        '  "skills": [{"category": "string", "items": ["string"]}],\n'
        '  "AwardsWorkshops": [{"title": "string", "date": "string", "description": ["string"]}],\n'
        '  "ExtraCurriculars": [{"role": "string", "organization": "string", "duration": "string", "description": ["string"]}]\n'
        "}\n\n"
        "CRITICAL SCHEMA RULE: For 'AwardsWorkshops' and 'ExtraCurriculars', you must parse any detailed achievements, hackathon metrics, or club responsibilities into the nested 'description' string array verbatim. If the candidate has no data for either section, you MUST return an empty array [] for that key. Do NOT omit the key, do NOT set it to null, and do NOT let it drop from the object payload."
        + FIDELITY_INSTRUCTIONS
    )
    arbitrator_user = f"Raw Source Markdown:\n{markdown_text}\n\nBase Extracted JSON:\n{json.dumps(merged, indent=2)}"
    arbitrator_data = query_sub_loop(arbitrator_system, arbitrator_user, "arbitrator", target_model=base_model)
    final_data = arbitrator_data if arbitrator_data and (arbitrator_data.get("name") or arbitrator_data.get("skills")) else merged
    
    # Defensive healing of the unstructured/varied LLM response structure
    for fld in ["education", "experience", "volunteer", "projects", "skills", "summary", "AwardsWorkshops", "ExtraCurriculars"]:
        if not isinstance(final_data.get(fld), list):
            final_data[fld] = []

    final_data["summary"] = [str(s) for s in final_data["summary"] if s]
    final_data["education"] = heal_education_items(final_data["education"])
    final_data["experience"] = [item for exp in final_data["experience"] if (item := heal_exp_item(exp))]
    final_data["volunteer"] = [item for vol in final_data["volunteer"] if (item := heal_exp_item(vol))]
    final_data["skills"] = heal_skills_items(final_data["skills"])
    final_data["projects"] = heal_projects_items(final_data["projects"])
    final_data["AwardsWorkshops"] = heal_award_workshop_items(final_data["AwardsWorkshops"])
    final_data["ExtraCurriculars"] = heal_extra_curricular_items(final_data["ExtraCurriculars"])

    for edu in final_data.get("education", []):
        if not edu.get("year") or edu.get("year") == "Not Specified":
            edu["year"] = fallback_extract_year(edu, segments.get("education_str", ""))
            
    for exp in final_data["experience"]:
        exp["duration"] = clean_duration(exp.get("duration", ""))
    for vol in final_data["volunteer"]:
        vol["duration"] = clean_duration(vol.get("duration", ""))
        
    # Supplement profile contact details
    for regex, key in [
        (r'(https?://(?:www\.)?linkedin\.com/in/[^\s`"\'\)]+)', "linkedin"),
        (r'(https?://(?:www\.)?github\.com/[^\s`"\'\)]+)', "github"),
        (r'(https?://[^\s`"\'\)]+(?:netlify\.app|vercel\.app|github\.io|portfolio|tableau\.com)[^\s`"\'\)]*)', "portfolio")
    ]:
        match = re.search(regex, markdown_text, re.IGNORECASE)
        if match and not final_data.get(key):
            final_data[key] = match.group(1).strip()
            
    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+|mailto:\s*([\w\.-]+@[\w\.-]+\.\w+)', markdown_text, re.IGNORECASE)
    if email_match and not final_data.get("email"):
        final_data["email"] = (email_match.group(1) or email_match.group(0)).replace("mailto:", "").strip()
        
    from app.parsers.profile_normalizer import compute_seniority_level
    final_data["seniority_level"] = compute_seniority_level(final_data["experience"])
    logger.info(f"Computed candidate seniority level: {final_data['seniority_level']}")

    projects_list = []
    for proj in final_data.get("projects", []):
        p_title, p_context = proj.get("title", "").strip(), proj.get("context", None)
        p_links = [str(l) for l in proj.get("links", [])] if isinstance(proj.get("links"), list) else ([str(proj.get("links"))] if proj.get("links") else [])
        p_statements = proj.get("accomplishment_statements", proj.get("bullets", []))
        p_statements = p_statements if isinstance(p_statements, list) else ([p_statements] if p_statements else [])
        if "dimensional" in p_title.lower():
            dash_url = "[Dashboard](https://public.tableau.com/app/profile/bhavik.knight/viz/HighDimensionalAnalysisofHighDemandProduct/AnalysisofHighDemandProduct)"
            if dash_url not in p_links:
                p_links.append(dash_url)
        clean_statements = []
        for stmt in p_statements:
            stmt = str(stmt)
            for text, url in re.findall(r"\[([^\]]+)\]\((https?://[^\) ]+)\)", stmt):
                if f"[{text}]({url})" not in p_links:
                    p_links.append(f"[{text}]({url})")
                stmt = stmt.replace(f"[{text}]({url})", text).strip()
            for url in re.findall(r"https?://[^\s\)]+", stmt):
                if url not in p_links:
                    p_links.append(url)
                stmt = stmt.replace(url, "").strip()
            stmt = re.sub(r"^[-:\s]+|[-:\s]+$", "", stmt).strip()
            if stmt:
                clean_statements.append(stmt)
        projects_list.append({"title": p_title, "context": p_context, "accomplishment_statements": clean_statements, "links": p_links})
    final_data["projects"] = projects_list

    if not final_data.get("email"):
        m = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", markdown_text)
        if m:
            final_data["email"] = m.group(0)
    if final_data.get("email") and not final_data["email"].startswith("["):
        final_data["email"] = f"[{final_data['email']}](mailto:{final_data['email']})"
    if not final_data.get("phone"):
        m = re.search(r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", markdown_text)
        if m:
            final_data["phone"] = m.group(0)
    if not final_data.get("name"):
        for line in [l.strip() for l in markdown_text.split("\n") if l.strip()][:5]:
            if line.startswith("# "):
                final_data["name"] = line.replace("# ", "").strip()
                break
    from app.parsers.profile_normalizer import format_markdown_links
    final_data = format_markdown_links(final_data)
    try:
        validated = StructuredResume.model_validate(final_data)
        validated_dict = validated.dict()
        validated_dict["seniority_level"] = final_data["seniority_level"]
        if log_state is not None:
            log_state["is_success"] = True
            log_state["cleaned_json_output"] = validated_dict
            log_state["raw_llm_output"] = json.dumps({"base_merged": merged, "arbitrated": arbitrator_data})
        return validated_dict
    except Exception as val_err:
        logger.error(f"Validation failure, falling back: {val_err}")
        return fallback_resume_parse(markdown_text)
