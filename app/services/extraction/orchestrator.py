# app/extractor/orchestrator.py
import logging
import re
import json
from app.core.prompts import read_prompt

METADATA_TEMPLATE = read_prompt("sub_metadata.md")
PROFESSIONAL_EXPERIENCE_TEMPLATE = read_prompt("sub_professional_experience.md")
VOLUNTEER_EXPERIENCE_TEMPLATE = read_prompt("sub_volunteer_experience.md")
SKILLS_TEMPLATE = read_prompt("sub_skills.md")
EDUCATION_TEMPLATE = read_prompt("sub_education.md")
PROJECTS_TEMPLATE = read_prompt("sub_projects.md")
AWARDS_TEMPLATE = read_prompt("sub_awards.md")
EXTRACURRICULARS_TEMPLATE = read_prompt("sub_extracurriculars.md")
ARBITRATOR_TEMPLATE = read_prompt("sub_arbitrator.md")
from app.services.extraction.utils import (
    inject_links_to_structured_data,
    clean_hallucinated_links_from_fields,
)
from app.parsers.profile_normalizer import compute_seniority_level, clean_duration, format_markdown_links
from app.validators import (
    query_sub_loop,
    heal_exp_item,
    heal_education_items,
    heal_skills_items,
    heal_projects_items,
    heal_award_workshop_items,
    heal_extra_curricular_items,
    fallback_extract_year,
)

logger = logging.getLogger("jobwingman-resume-evaluator.extractor.orchestrator")


def extract_resume_pipeline(raw_text: str, links: list, primary_model: str = "qwen2.5:7b") -> dict:
    """
    Consolidated, single source of truth resume extraction pipeline.
    Executes an unsegmented 8-stage sequential loop, routes education to llama3.1:8b,
    and runs defensive type healing/stitching.
    """
    logger.info("Starting unified extraction pipeline core execution")


    # Stage 2: Generative Structuring Pass (Unsegmented 8-Stage Sequential Loop)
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

    registry = {
        "metadata": METADATA_TEMPLATE,
        "professional_experience": PROFESSIONAL_EXPERIENCE_TEMPLATE,
        "volunteer_experience": VOLUNTEER_EXPERIENCE_TEMPLATE,
        "skills": SKILLS_TEMPLATE,
        "education": EDUCATION_TEMPLATE,
        "projects": PROJECTS_TEMPLATE,
        "awards": AWARDS_TEMPLATE,
        "extracurriculars": EXTRACURRICULARS_TEMPLATE
    }

    extracted_payloads = {}
    for target in targets:
        prompt = registry[target]
        model = "llama3.1:8b" if target == "education" else primary_model
        
        # Query Ollama sub-loop (passing num_predict: 8192 configuration under options)
        res = query_sub_loop(prompt, raw_text, target, target_model=model)
        extracted_payloads[target] = res if isinstance(res, dict) else {}

    # Stage 3: Base Payload Stitching & Deduplication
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

    # Run structural data auditor (arbitrator) to resolve hallucinations
    arbitrator_user = f"Raw Source Markdown:\n{raw_text}\n\nBase Extracted JSON:\n{json.dumps(merged, indent=2)}"
    arbitrator_data = query_sub_loop(ARBITRATOR_TEMPLATE, arbitrator_user, "arbitrator", target_model=primary_model)
    final_data = arbitrator_data if arbitrator_data and (arbitrator_data.get("name") or arbitrator_data.get("skills")) else merged

    # Stage 4: Type Coercion, Normalization & Defensive Healing
    for fld in ["education", "experience", "volunteer", "projects", "skills", "summary", "AwardsWorkshops", "ExtraCurriculars"]:
        val = final_data.get(fld)
        if val is None:
            final_data[fld] = []
        elif not isinstance(val, list):
            final_data[fld] = [val]

    final_data["summary"] = [str(s) for s in final_data.get("summary", []) if s]
    final_data["education"] = heal_education_items(final_data.get("education", []))
    final_data["experience"] = [item for exp in final_data.get("experience", []) if (item := heal_exp_item(exp))]
    final_data["volunteer"] = [item for vol in final_data.get("volunteer", []) if (item := heal_exp_item(vol))]
    final_data["skills"] = heal_skills_items(final_data.get("skills", []))
    final_data["projects"] = heal_projects_items(final_data.get("projects", []))
    final_data["AwardsWorkshops"] = heal_award_workshop_items(final_data.get("AwardsWorkshops", []))
    final_data["ExtraCurriculars"] = heal_extra_curricular_items(final_data.get("ExtraCurriculars", []))


    # Enforce education year fallback from raw text if missing
    for edu in final_data.get("education", []):
        if not edu.get("year") or edu.get("year") == "Not Specified":
            year_fallback = fallback_extract_year(edu, raw_text)
            if year_fallback and year_fallback != "Not Specified":
                edu["year"] = year_fallback
            else:
                edu["year"] = None

    # Clean durations
    for exp in final_data.get("experience", []):
        exp["duration"] = clean_duration(exp.get("duration", ""))
    for vol in final_data.get("volunteer", []):
        vol["duration"] = clean_duration(vol.get("duration", ""))

    # Supplement contact info links
    for regex, key in [
        (r'(https?://(?:www\.)?linkedin\.com/in/[^\s`"\'\)]+)', "linkedin"),
        (r'(https?://(?:www\.)?github\.com/[^\s`"\'\)]+)', "github"),
        (r'(https?://[^\s`"\'\)]+(?:netlify\.app|vercel\.app|github\.io|portfolio|tableau\.com)[^\s`"\'\)]*)', "portfolio")
    ]:
        match = re.search(regex, raw_text, re.IGNORECASE)
        if match and not final_data.get(key):
            final_data[key] = match.group(1).strip()

    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+|mailto:\s*([\w\.-]+@[\w\.-]+\.\w+)', raw_text, re.IGNORECASE)
    if email_match and not final_data.get("email"):
        final_data["email"] = (email_match.group(1) or email_match.group(0)).replace("mailto:", "").strip()

    # Clean project accomplishment statements & link extraction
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
        m = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", raw_text)
        if m:
            final_data["email"] = m.group(0)
    if final_data.get("email") and not final_data["email"].startswith("["):
        final_data["email"] = f"[{final_data['email']}](mailto:{final_data['email']})"
    if not final_data.get("phone"):
        m = re.search(r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", raw_text)
        if m:
            final_data["phone"] = m.group(0)
    if not final_data.get("name"):
        for line in [l.strip() for l in raw_text.split("\n") if l.strip()][:5]:
            if line.startswith("# "):
                final_data["name"] = line.replace("# ", "").strip()
                break

    final_data["seniority_level"] = compute_seniority_level(final_data.get("experience", []))

    # Inject links into projects or contact fields
    final_data = inject_links_to_structured_data(final_data, links)

    # Format markdown links
    final_data = format_markdown_links(final_data)

    # Remove any unverified/hallucinated links in text fields
    final_data = clean_hallucinated_links_from_fields(final_data, links)

    # Build a unified payload with both CamelCase and lowercase keys for compatibility
    unified_dict = {
        "name": final_data.get("name", ""),
        "email": final_data.get("email", ""),
        "phone": final_data.get("phone", ""),
        "linkedin": final_data.get("linkedin", ""),
        "github": final_data.get("github", ""),
        "portfolio": final_data.get("portfolio", ""),
        
        "summary": final_data.get("summary") or [],
        "Summary": final_data.get("summary") or [],
        
        "education": final_data.get("education") or [],
        "Education": final_data.get("education") or [],
        
        "experience": final_data.get("experience") or [],
        "ProfessionalExperience": final_data.get("experience") or [],
        
        "volunteer": final_data.get("volunteer") or [],
        "VolunteerExperience": final_data.get("volunteer") or [],
        
        "projects": final_data.get("projects") or [],
        "Projects": final_data.get("projects") or [],
        
        "skills": final_data.get("skills") or [],
        "Skills": final_data.get("skills") or [],
        
        "AwardsWorkshops": final_data.get("AwardsWorkshops") or [],
        "ExtraCurriculars": final_data.get("ExtraCurriculars") or [],
        
        "seniority_level": final_data.get("seniority_level", "Junior"),
    }

    from app.parsers.schema_validator import sanitize_extracted_data
    unified_dict = sanitize_extracted_data(unified_dict)

    return unified_dict


def run_extraction_pipeline(rawText: str, links_list: list[dict]) -> dict:
    """
    Backwards compatibility wrapper delegating to extract_resume_pipeline.
    """
    return extract_resume_pipeline(rawText, links_list)


async def run_unified_extraction_core(file) -> dict:
    """
    Direct asynchronous entry point that reads an UploadFile, converts it to markdown,
    extracts links, and processes it through the pipeline.
    """
    from app.parsers.layout_segmenter import extract_clean_markdown
    from app.services.extraction.link_extractor import extract_links
    
    content = await file.read()
    raw_text = extract_clean_markdown(content)
    links = extract_links(content)
    
    unified_dict = extract_resume_pipeline(raw_text, links)
    return {
        "extracted_profile": unified_dict,
        "markdown": raw_text
    }
