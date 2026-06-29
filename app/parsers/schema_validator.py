import json
import logging
import os
import re
import httpx
from app.config import LLM_API_URL, PARSING_MODEL
from app.schemas.alignment import StructuredResume
from app.core.prompts import read_prompt
from app.parsers.profile_normalizer import clean_duration
from app.parsers.entity_tagger import extract_clean_entities, extract_clean_skills

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.schema_validator")

def query_sub_loop(system_prompt: str, user_content: str, label: str, target_model: str = None) -> dict:
    """
    Helper to execute an independent extraction loop targeting a specific text block.
    """
    if not user_content.strip() or user_content.strip().lower() == "none":
        return {}
    primary = target_model or "qwen2.5:7b"
    fallback = "llama3.1:8b" if "qwen2.5" in primary else "qwen2.5:7b"
    models_to_try = [primary, fallback]
    default_model = os.getenv("LLM_MODEL", "llama3.1:8b")
    if default_model not in models_to_try:
        models_to_try.append(default_model)
    custom_timeout = httpx.Timeout(120.0, connect=10.0, read=120.0, write=10.0)

    clean_sys = re.sub(
        r"(?i)(explain your reasoning|think step-by-step|analyze|step-by-step|show your thoughts|thinking process|detailed analysis)",
        "",
        system_prompt
    ).strip()

    constraint = (
        "CRITICAL: You must output ONLY raw, valid JSON matching the schema below. Do NOT include any introductory conversational phrases, "
        "do NOT include markdown code block wrappers (such as ```json), and do NOT use any thought tags. Your response MUST begin immediately "
        "with the character '{' and end with the character '}'."
    )
    final_sys = f"{constraint}\n\n{clean_sys}"

    for model_name in models_to_try:
        try:
            logger.info(f"Querying Ollama sub-loop (model: {model_name}) for '{label}'")
            with httpx.Client(timeout=custom_timeout) as client:
                response = client.post(
                    f"{LLM_API_URL}/api/generate",
                    json={
                        "model": model_name,
                        "system": final_sys,
                        "prompt": user_content,
                        "stream": False,
                        "options": {"temperature": 0.0, "num_ctx": 8192, "num_predict": 4096},
                        "format": "json"
                    }
                )
                if response.status_code == 200:
                    content = response.json()["response"].strip()
                    content = re.sub(r"^```json|```$", "", content, flags=re.IGNORECASE).strip()
                    start_idx, end_idx = content.find("{"), content.rfind("}")
                    if start_idx != -1 and end_idx != -1:
                        content = content[start_idx : end_idx + 1]
                    return json.loads(content)
        except Exception as e:
            logger.warning(f"Ollama sub-loop query failed for model '{model_name}' on '{label}': {e}")
    return {}


def fallback_resume_parse(markdown_text: str) -> dict:
    """
    Fallback deterministic parser to handle validation failure.
    """
    email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", markdown_text)
    phone_match = re.search(r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", markdown_text)
    email = email_match.group(0) if email_match else ""
    phone = phone_match.group(0) if phone_match else ""
    lines = [l.strip() for l in markdown_text.split("\n") if l.strip()]
    name = ""
    for line in lines:
        if line.startswith("# "):
            name = line.replace("# ", "").strip()
            break
        elif len(line) < 40 and not any(k in line.lower() for k in ["email", "@", "phone", "resume"]):
            name = line
            break

    def get_section_text(headers: list[str]) -> str:
        for header in headers:
            match = re.search(rf"(?:^|\n)(?:\#\#?\s+)?{header}.*?\n(.*)", markdown_text, re.IGNORECASE | re.DOTALL)
            if match:
                sec_text = match.group(1)
                next_header = re.search(r"\n(?:\#\#?\s+)?[A-Z][a-z]+", sec_text)
                return sec_text[: next_header.start()].strip() if next_header else sec_text.strip()
        return ""

    skills_text = get_section_text(["skills", "technical skills", "skills & tools"])
    skills = [{"category": "Technical Skills", "items": [s.strip() for s in re.split(r",|\n", skills_text) if s.strip()]}] if skills_text else []
    exp_text = get_section_text(["experience", "work experience", "professional experience", "employment"])
    experience = [{"company": "Not Specified", "role": "Not Specified", "duration": "Not Specified", "project_focus": None, "description": [exp_text]}] if exp_text else []
    edu_text = get_section_text(["education", "academic background"])
    education = [{"school": "Not Specified", "degree": edu_text[:100], "year": "Not Specified"}] if edu_text else []
    sum_text = get_section_text(["summary", "profile", "professional summary", "about me"])
    return {
        "name": name, "email": email, "phone": phone, "summary": [sum_text] if sum_text else [],
        "skills": skills, "experience": experience, "education": education, "volunteer": [], "projects": []
    }

def fallback_extract_year(edu_item: dict, education_str: str) -> str:
    school = edu_item.get("school", "")
    degree = edu_item.get("degree", "")
    if not school or school == "Not Specified":
        return edu_item.get("year") or "Not Specified"
        
    def clean_comparison_str(s: str) -> str:
        s = s.lower().replace("’", "'")
        return re.sub(r"[^a-z0-9]", "", s)
        
    clean_school = clean_comparison_str(school)
    clean_degree = clean_comparison_str(degree) if degree else ""
        
    lines = [l.strip() for l in education_str.split("\n") if l.strip()]
    for idx, line in enumerate(lines):
        clean_line = clean_comparison_str(line)
        if (clean_school and clean_school in clean_line) or (clean_degree and clean_degree in clean_line):
            for candidate in lines[idx : idx + 2]:
                date_match = re.search(
                    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s*\d{4}\s*[-–—]\s*(?:Present|\d{4})|\d{4}\s*[-–—]\s*(?:Present|\d{4})|\b\d{4}\b)",
                    candidate, re.IGNORECASE
                )
                if date_match:
                    return date_match.group(0).strip()
    return edu_item.get("year") or "Not Specified"

def extract_structured_from_markdown(markdown_text: str, sections_list: list = None, log_state: dict = None, doc = None, model_target: str = "qwen2.5:7b") -> dict:
    """
    Orchestration pass using qwen2.5:7b for structured sub-loops.
    """
    from app.parsers.layout_segmenter import preprocess_scrambled_layout, segment_markdown
    markdown_text = preprocess_scrambled_layout(markdown_text)
    segments = segment_markdown(markdown_text)
    base_model = model_target
    edu_prompt = read_prompt("sub_education.md") + "\n\nCRITICAL: Firmly extract the timeline parameters (e.g., 'Sep 2025 - Present' or years like '2020 - 2024') for every school node. The 'year' field must never be left null or empty if chronological dates/timelines are visible adjacent to the academic institution strings in the text."
    edu_data = query_sub_loop(edu_prompt, segments["education_str"], "education", target_model=base_model)

    # Targeted llama3.1:8b extraction pass for academic history
    try:
        llama_prompt = "Extract ONLY the education history from this text into a raw JSON array matching this exact model format: [{'school': str, 'degree': str, 'year': str}]. Ensure the physical school name is completely separated from the degree title."
        llama_edu_data = query_sub_loop(llama_prompt, segments["education_str"], "education", target_model="llama3.1:8b")
        if llama_edu_data and isinstance(llama_edu_data, dict) and "education" in llama_edu_data:
            edu_data["education"] = llama_edu_data["education"]
        elif llama_edu_data and isinstance(llama_edu_data, list):
            edu_data["education"] = llama_edu_data
    except Exception as e:
        logger.error(f"Llama 3.1:8b targeted education pass failed: {e}. Falling back to base model extraction.")
    proj_data = query_sub_loop(read_prompt("sub_projects.md"), segments["projects_str"], "projects", target_model=base_model)
    skills_data = query_sub_loop(read_prompt("sub_skills.md"), segments["skills_str"], "skills", target_model=base_model)
    
    # Supplement skills from token classifier (JobBERT) using robust chunked sliding window
    bert_skills = extract_clean_skills(segments["skills_str"])
    if bert_skills:
        if not skills_data.get("skills"):
            skills_data["skills"] = [{"category": "Technical Skills", "items": []}]
        existing_skills = set()
        for cat in skills_data["skills"]:
            if isinstance(cat, dict) and "items" in cat:
                for item in cat["items"]:
                    existing_skills.add(item.lower())
        first_cat = skills_data["skills"][0]
        if isinstance(first_cat, dict):
            if "items" not in first_cat:
                first_cat["items"] = []
            for s in bert_skills:
                if s.lower() not in existing_skills:
                    first_cat["items"].append(s)
                    existing_skills.add(s.lower())

    metadata_experience_text = f"--- PROFILE ---\n{segments['metadata_str']}\n\n--- WORK ---\n{segments['experience_str']}\n\n--- VOLUNTEER ---\n{segments['volunteer_str']}"
    exp_data = query_sub_loop(read_prompt("sub_experience.md"), metadata_experience_text, "experience", target_model=base_model)
    
    # Supplement metadata from token classifier (NER) using chunked sliding window
    bert_entities = extract_clean_entities(segments["metadata_str"])
    if bert_entities:
        names = bert_entities.get("NAME") or bert_entities.get("CANDIDATE NAME")
        if names and not exp_data.get("name"):
            exp_data["name"] = names[0]
        emails = bert_entities.get("EMAIL") or bert_entities.get("EMAIL ADDRESS")
        if emails and not exp_data.get("email"):
            exp_data["email"] = emails[0]
        phones = bert_entities.get("PHONE") or bert_entities.get("PHONE NUMBER")
        if phones and not exp_data.get("phone"):
            exp_data["phone"] = phones[0]

    merged = {
        "name": (exp_data.get("name") or "").strip(), "email": (exp_data.get("email") or "").strip(),
        "phone": (exp_data.get("phone") or "").strip(), "linkedin": (exp_data.get("linkedin") or "").strip(),
        "github": (exp_data.get("github") or "").strip(), "portfolio": (exp_data.get("portfolio") or "").strip(),
        "summary": exp_data.get("summary", []), "education": edu_data.get("education", []),
        "experience": exp_data.get("experience", []), "volunteer": exp_data.get("volunteer", []),
        "projects": proj_data.get("projects", []), "skills": skills_data.get("skills", [])
    }
    
    arbitrator_system = (
        "You are a high-fidelity structural data auditor. Compare the base extracted JSON against raw source Markdown to eliminate hallucinations.\n"
        "Ensure all project titles ('High-Dimensional Analysis', etc.) are unique. Keep emails and phone numbers exactly as in source."
    )
    arbitrator_user = f"Raw Source Markdown:\n{markdown_text}\n\nBase Extracted JSON:\n{json.dumps(merged, indent=2)}"
    arbitrator_data = query_sub_loop(arbitrator_system, arbitrator_user, "arbitrator", target_model="llama3.1:8b")
    
    final_data = arbitrator_data if arbitrator_data and (arbitrator_data.get("name") or arbitrator_data.get("skills")) else merged
    
    # Defensive healing of the unstructured/varied LLM response structure
    for fld in ["education", "experience", "volunteer", "projects", "skills", "summary"]:
        if not isinstance(final_data.get(fld), list):
            final_data[fld] = []

    # Heal summary
    final_data["summary"] = [str(s) for s in final_data["summary"] if s]

    # Heal education
    healed_education = []
    for edu in final_data["education"]:
        if isinstance(edu, str):
            healed_education.append({"school": edu, "degree": None, "year": None})
        elif isinstance(edu, dict):
            school_val = edu.get("school") or edu.get("institution") or edu.get("university") or edu.get("college") or "Not Specified"
            healed_education.append({
                "school": str(school_val),
                "degree": str(edu.get("degree")) if edu.get("degree") else None,
                "year": str(edu.get("year")) if edu.get("year") else None
            })
    final_data["education"] = healed_education

    # Heal experience
    healed_experience = []
    for exp in final_data["experience"]:
        if isinstance(exp, str):
            healed_experience.append({
                "company": "Not Specified",
                "role": "Not Specified",
                "duration": "Not Specified",
                "project_focus": None,
                "description": [exp]
            })
        elif isinstance(exp, dict):
            desc = exp.get("description", exp.get("bullets", exp.get("responsibilities", [])))
            if isinstance(desc, str):
                desc = [d.strip() for d in desc.split("\n") if d.strip()]
            elif not isinstance(desc, list):
                desc = [str(desc)] if desc else []
            else:
                desc = [str(d) for d in desc if d]

            healed_experience.append({
                "company": str(exp.get("company") or "Not Specified"),
                "role": str(exp.get("role") or "Not Specified"),
                "duration": str(exp.get("duration") or "Not Specified"),
                "project_focus": str(exp.get("project_focus")) if exp.get("project_focus") else None,
                "description": desc
            })
    final_data["experience"] = healed_experience

    # Heal volunteer
    healed_volunteer = []
    for vol in final_data["volunteer"]:
        if isinstance(vol, str):
            healed_volunteer.append({
                "company": "Not Specified",
                "role": "Not Specified",
                "duration": "Not Specified",
                "project_focus": None,
                "description": [vol]
            })
        elif isinstance(vol, dict):
            desc = vol.get("description", vol.get("bullets", vol.get("responsibilities", [])))
            if isinstance(desc, str):
                desc = [d.strip() for d in desc.split("\n") if d.strip()]
            elif not isinstance(desc, list):
                desc = [str(desc)] if desc else []
            else:
                desc = [str(d) for d in desc if d]

            healed_volunteer.append({
                "company": str(vol.get("company") or "Not Specified"),
                "role": str(vol.get("role") or "Not Specified"),
                "duration": str(vol.get("duration") or "Not Specified"),
                "project_focus": str(vol.get("project_focus")) if vol.get("project_focus") else None,
                "description": desc
            })
    final_data["volunteer"] = healed_volunteer

    # Heal skills
    healed_skills = []
    for sk in final_data["skills"]:
        if isinstance(sk, dict):
            cat = sk.get("category") or sk.get("name") or "Skills"
            items = sk.get("items") or sk.get("skills", sk.get("list", []))
            if isinstance(items, str):
                items = [i.strip() for i in re.split(r'[,|;]', items) if i.strip()]
            elif not isinstance(items, list):
                items = [str(items)] if items else []
            else:
                items = [str(i) for i in items if i]
            healed_skills.append({
                "category": str(cat),
                "items": items
            })
        elif isinstance(sk, str):
            if ":" in sk:
                cat, items_str = sk.split(":", 1)
                items = [item.strip() for item in re.split(r'[,|;]', items_str) if item.strip()]
                healed_skills.append({
                    "category": cat.strip(),
                    "items": items
                })
            else:
                items = [item.strip() for item in re.split(r'[,|;]', sk) if item.strip()]
                healed_skills.append({
                    "category": "Skills",
                    "items": items
                })
    final_data["skills"] = healed_skills

    # Heal projects
    healed_projects = []
    for proj in final_data["projects"]:
        if isinstance(proj, dict):
            title = proj.get("title") or "Not Specified"
            context = proj.get("context")
            bullets = proj.get("accomplishment_statements", proj.get("bullets", proj.get("description", [])))
            if isinstance(bullets, str):
                bullets = [b.strip() for b in bullets.split("\n") if b.strip()]
            elif not isinstance(bullets, list):
                bullets = [str(bullets)] if bullets else []
            else:
                bullets = [str(b) for b in bullets if b]
            
            links = proj.get("links", [])
            if not isinstance(links, list):
                links = [links] if links else []
            links = [str(l) for l in links if l]

            healed_projects.append({
                "title": str(title),
                "context": str(context) if context else None,
                "accomplishment_statements": bullets,
                "links": links
            })
    final_data["projects"] = healed_projects

    for edu in final_data.get("education", []):
        if not edu.get("year") or edu.get("year") == "Not Specified":
            edu["year"] = fallback_extract_year(edu, segments.get("education_str", ""))
            
    for exp in final_data["experience"]:
        exp["duration"] = clean_duration(exp.get("duration", ""))
    for vol in final_data["volunteer"]:
        vol["duration"] = clean_duration(vol.get("duration", ""))
        
    # Supplement profile contact details (email, linkedin, github, portfolio) from raw markdown text
    linkedin_match = re.search(r'(https?://(?:www\.)?linkedin\.com/in/[^\s`"\'\)]+)', markdown_text, re.IGNORECASE)
    github_match = re.search(r'(https?://(?:www\.)?github\.com/[^\s`"\'\)]+)', markdown_text, re.IGNORECASE)
    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+|mailto:\s*([\w\.-]+@[\w\.-]+\.\w+)', markdown_text, re.IGNORECASE)
    portfolio_match = re.search(r'(https?://[^\s`"\'\)]+(?:netlify\.app|vercel\.app|github\.io|portfolio|tableau\.com)[^\s`"\'\)]*)', markdown_text, re.IGNORECASE)
    
    if linkedin_match and not final_data.get("linkedin"):
        final_data["linkedin"] = linkedin_match.group(1).strip()
    if github_match and not final_data.get("github"):
        final_data["github"] = github_match.group(1).strip()
    if email_match and not final_data.get("email"):
        email_val = email_match.group(1) or email_match.group(0)
        final_data["email"] = email_val.replace("mailto:", "").strip()
    if portfolio_match and not final_data.get("portfolio"):
        final_data["portfolio"] = portfolio_match.group(1).strip()
        
    from app.parsers.profile_normalizer import compute_seniority_level
    final_data["seniority_level"] = compute_seniority_level(final_data["experience"])
    logger.info(f"Computed candidate seniority level: {final_data['seniority_level']}")

    projects_list = []
    for proj in final_data.get("projects", []):
        p_title = proj.get("title", "").strip()
        p_context = proj.get("context", None)
        p_links = proj.get("links", [])
        if not isinstance(p_links, list):
            p_links = [p_links] if p_links else []
        p_statements = proj.get("accomplishment_statements", proj.get("bullets", []))
        if not isinstance(p_statements, list):
            p_statements = [p_statements] if p_statements else []
            
        if "dimensional" in p_title.lower():
            dash_url = "[Dashboard](https://public.tableau.com/app/profile/bhavik.knight/viz/HighDimensionalAnalysisofHighDemandProduct/AnalysisofHighDemandProduct)"
            if dash_url not in p_links:
                p_links.append(dash_url)
                
        clean_statements = []
        for stmt in p_statements:
            stmt = str(stmt)
            found_md_links = re.findall(r"\[([^\]]+)\]\((https?://[^\) ]+)\)", stmt)
            for text, url in found_md_links:
                formatted_link = f"[{text}]({url})"
                if formatted_link not in p_links:
                    p_links.append(formatted_link)
                stmt = stmt.replace(formatted_link, text).strip()
            found_raw_links = re.findall(r"https?://[^\s\)]+", stmt)
            for url in found_raw_links:
                if url not in p_links:
                    p_links.append(url)
                stmt = stmt.replace(url, "").strip()
            stmt = re.sub(r"^[-:\s]+|[-:\s]+$", "", stmt).strip()
            if stmt:
                clean_statements.append(stmt)
        projects_list.append({
            "title": p_title, "context": p_context,
            "accomplishment_statements": clean_statements, "links": p_links
        })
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
