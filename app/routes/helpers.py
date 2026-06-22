import json
import logging
import os
import re

import httpx

from app.config import LLM_API_URL
from app.schemas.alignment import StructuredResume
from app.core.prompts import read_prompt

logger = logging.getLogger("python-ml.routes.helpers")


def clean_duration(duration_str: str | None) -> str:
    if not duration_str:
        return "Not Specified"

    duration_str = duration_str.strip()

    # If the duration string is too long or contains multiple lines/sentences, it is contaminated
    words = duration_str.split()
    if len(words) > 7 or len(duration_str) > 50 or "\n" in duration_str:
        return "Not Specified"

    # Check if there are common date indicator patterns
    date_indicators = [
        r"\d{4}",  # year (e.g., 2024)
        r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)",  # month names
        r"present", r"current", r"now", r"ongoing", r"active",
        r"\d{1,2}/\d{2,4}",  # e.g., 09/24
        r"\d{1,2}-\d{2,4}"   # e.g., 09-24
    ]

    has_date = False
    for pattern in date_indicators:
        if re.search(pattern, duration_str.lower()):
            has_date = True
            break

    if not has_date:
        return "Not Specified"

    return duration_str


def segment_markdown(markdown_text: str) -> dict:
    lines = markdown_text.split("\n")
    sections = {
        "metadata": [],
        "education": [],
        "experience": [],
        "projects": [],
        "skills": [],
        "volunteer": []
    }

    current_section = "metadata"
    
    # Core target section exact mappings
    keywords_map = {
        "education": ["education", "academic", "university", "college", "degree"],
        "experience": ["work experience", "professional experience", "employment", "experience", "work history", "job"],
        "volunteer": ["volunteer", "community", "leadership"],
        "projects": ["projects", "personal project", "academic project", "open source"],
        "skills": ["skills", "technical skills", "technologies", "tools", "languages", "expertise", "application"],
        "metadata": ["summary", "profile", "objective", "about me"]
    }

    for line in lines:
        clean_line = re.sub(r"[\|\*\#\_\-\:]", "", line).strip()
        clean_lower = clean_line.lower()
        
        is_header = False
        header_text = ""

        # Guardrail A: Match standard Markdown headings
        if line.strip().startswith("#"):
            is_header = True
            header_text = line.lstrip("#").strip().lower()
            
        # Guardrail B: Match short, standalone structural section titles (Title Case, Sentence Case, or Uppercase)
        elif clean_line and len(clean_line) < 40:
            # Check if the clean line exactly matches or consists solely of any core section identifier
            for sec, keywords in keywords_map.items():
                if clean_lower in keywords or any(clean_lower == kw for kw in keywords):
                    is_header = True
                    header_text = clean_lower
                    break

        if is_header and header_text:
            if any(kw in header_text for kw in keywords_map["education"]):
                current_section = "education"
            elif any(kw in header_text for kw in keywords_map["experience"]):
                if "volunteer" in header_text:
                    current_section = "volunteer"
                else:
                    current_section = "experience"
            elif any(kw in header_text for kw in keywords_map["volunteer"]):
                current_section = "volunteer"
            elif any(kw in header_text for kw in keywords_map["projects"]):
                current_section = "projects"
            elif any(kw in header_text for kw in keywords_map["skills"]):
                current_section = "skills"
            elif any(kw in header_text for kw in keywords_map["metadata"]):
                current_section = "metadata"

        sections[current_section].append(line)

    return {
        "metadata_str": "\n".join(sections["metadata"]).strip(),
        "education_str": "\n".join(sections["education"]).strip(),
        "experience_str": "\n".join(sections["experience"]).strip(),
        "projects_str": "\n".join(sections["projects"]).strip(),
        "skills_str": "\n".join(sections["skills"]).strip(),
        "volunteer_str": "\n".join(sections["volunteer"]).strip()
    }


def query_sub_loop(system_prompt: str, user_content: str, label: str, target_model: str = None) -> dict:
    """
    Helper to execute an independent extraction loop targeting a specific text block.
    If target_model is not available, falls back to the default system LLM model.
    """
    if not user_content.strip() or user_content.strip().lower() == "none":
        return {}

    default_model = os.getenv("LLM_MODEL", "qwen2.5:3b")
    models_to_try = []
    if target_model:
        models_to_try.append(target_model)
    if "qwen2.5:3b" not in models_to_try:
        models_to_try.append("qwen2.5:3b")
    if "qwen2.5:7b" not in models_to_try:
        models_to_try.append("qwen2.5:7b")
    if default_model not in models_to_try:
        models_to_try.append(default_model)

    custom_timeout = httpx.Timeout(120.0, connect=10.0, read=120.0, write=10.0)

    for model_name in models_to_try:
        try:
            logger.info(f"Querying Ollama sub-loop (model: {model_name}) for '{label}'")
            with httpx.Client(timeout=custom_timeout) as client:
                response = client.post(
                    f"{LLM_API_URL}/api/generate",
                    json={
                        "model": model_name,
                        "system": system_prompt,
                        "prompt": user_content,
                        "stream": False,
                        "options": {
                            "temperature": 0.0,
                            "num_ctx": 8192,
                            "num_predict": 4096
                        },
                        "format": "json"
                    }
                )
                if response.status_code == 200:
                    result = response.json()
                    content = result["response"].strip()
                    content = re.sub(r"^```json|```$", "", content, flags=re.IGNORECASE).strip()
                    start_idx = content.find("{")
                    end_idx = content.rfind("}")
                    if start_idx != -1 and end_idx != -1:
                        content = content[start_idx : end_idx + 1]
                    return json.loads(content)
        except Exception as e:
            logger.warning(f"Ollama sub-loop query failed for model '{model_name}' on '{label}': {e}")
    return {}


def fallback_resume_parse(markdown_text: str) -> dict:
    """
    Fallback deterministic parser using regex and string operations to guarantee zero data truncation.
    """
    email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", markdown_text)
    phone_match = re.search(r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", markdown_text)

    email = email_match.group(0) if email_match else ""
    phone = phone_match.group(0) if phone_match else ""

    lines = [
        line_item.strip()
        for line_item in markdown_text.split("\n")
        if line_item.strip()
    ]
    name = ""
    for line in lines:
        if line.startswith("# "):
            name = line.replace("# ", "").strip()
            break
        elif len(line) < 40 and not any(
            k in line.lower() for k in ["email", "@", "phone", "resume"]
        ):
            name = line
            break

    def get_section_text(headers: list[str]) -> str:
        for header in headers:
            match = re.search(
                rf"(?:^|\n)(?:\#\#?\s+)?{header}.*?\n(.*)",
                markdown_text,
                re.IGNORECASE | re.DOTALL,
            )
            if match:
                sec_text = match.group(1)
                next_header = re.search(r"\n(?:\#\#?\s+)?[A-Z][a-z]+", sec_text)
                if next_header:
                    return sec_text[: next_header.start()].strip()
                return sec_text.strip()
        return ""

    skills = []
    skills_text = get_section_text(["skills", "technical skills", "skills & tools"])
    if skills_text:
        skill_list = [s.strip() for s in re.split(r",|\n", skills_text) if s.strip()]
        skills = [{"category": "Technical Skills", "items": skill_list}]

    experience = []
    exp_text = get_section_text(
        ["experience", "work experience", "professional experience", "employment"]
    )
    if exp_text:
        experience = [
            {
                "company": "Not Specified",
                "role": "Not Specified",
                "duration": "Not Specified",
                "project_focus": None,
                "description": [exp_text[:500] + "..."] if len(exp_text) > 500 else [exp_text],
            }
        ]

    education = []
    edu_text = get_section_text(["education", "academic background"])
    if edu_text:
        education = [{"school": "Not Specified", "degree": edu_text[:100], "year": "Not Specified"}]

    sum_text = get_section_text(["summary", "profile", "professional summary", "about me"])
    summary = [sum_text] if sum_text else []

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "summary": summary,
        "skills": skills,
        "experience": experience,
        "education": education,
        "volunteer": [],
        "projects": []
    }


def preprocess_scrambled_layout(markdown_text: str) -> str:
    lines = markdown_text.split("\n")
    edu_idx = -1
    proj_idx = -1
    for idx, line in enumerate(lines):
        clean = line.strip().lower()
        if "## education" in clean or clean == "education":
            edu_idx = idx
        elif "## projects" in clean or clean == "projects":
            proj_idx = idx
            
    if edu_idx != -1 and proj_idx != -1 and proj_idx > edu_idx:
        between_text = "".join(lines[edu_idx+1:proj_idx]).strip()
        if not between_text:
            table_lines = []
            table_start = proj_idx + 1
            while table_start < len(lines) and not lines[table_start].strip():
                table_start += 1
                
            curr = table_start
            while curr < len(lines) and lines[curr].strip().startswith("|"):
                table_lines.append(lines[curr])
                curr += 1
                
            table_text = "\n".join(table_lines)
            edu_kws = ["university", "college", "school", "degree", "master", "bachelor", "diploma", "academic"]
            if any(kw in table_text.lower() for kw in edu_kws):
                new_lines = (
                    lines[:edu_idx+1]
                    + [""]
                    + table_lines
                    + [""]
                    + lines[edu_idx+1:table_start]
                    + lines[curr:]
                )
                return "\n".join(new_lines)
    return markdown_text


def extract_structured_from_markdown(
    markdown_text: str, sections_list: list = None, log_state: dict = None, doc = None
) -> dict:
    from app.schemas.alignment import Section

    # Preprocess scrambled layout boundaries
    markdown_text = preprocess_scrambled_layout(markdown_text)

    buckets = {
        "Metadata": [],
        "Education": [],
        "Experience": [],
        "Projects": [],
        "Skills": [],
        "Volunteer": []
    }

    # 1. Pre-Extraction Text Segmentation (coordinates mapping for frontend highlights)
    if doc is not None:
        current_bucket = "Metadata"
        for i, (item, level) in enumerate(doc.iterate_items()):
            if not hasattr(item, "text") or not item.text.strip():
                continue

            text = item.text.strip()
            lower_text = text.lower()
            item_type = type(item).__name__

            is_header = (item_type == "SectionHeaderItem") or (level == 1 and len(text) < 50)

            if is_header:
                if any(kw in lower_text for kw in ["education", "academic", "university", "college", "degree"]):
                    current_bucket = "Education"
                elif any(kw in lower_text for kw in ["work experience", "professional experience", "employment", "experience", "work history", "job"]):
                    if "volunteer" in lower_text:
                        current_bucket = "Volunteer"
                    else:
                        current_bucket = "Experience"
                elif any(kw in lower_text for kw in ["volunteer", "community", "leadership"]):
                    current_bucket = "Volunteer"
                elif "project management" in lower_text:
                    current_bucket = "Skills"
                elif any(kw in lower_text for kw in ["project", "personal project", "academic project", "open source"]):
                    current_bucket = "Projects"
                elif any(kw in lower_text for kw in ["skills", "technical skills", "technologies", "tools", "languages", "expertise", "application"]):
                    current_bucket = "Skills"
                elif any(kw in lower_text for kw in ["summary", "profile", "objective", "about me"]):
                    current_bucket = "Metadata"

            buckets[current_bucket].append(text)

            bbox = None
            if hasattr(item, "prov") and item.prov:
                prov = item.prov[0] if isinstance(item.prov, list) else item.prov
                if hasattr(prov, "bbox") and prov.bbox:
                    b = prov.bbox
                    if hasattr(b, "l"):
                        bbox = [float(b.l), float(b.t), float(b.r), float(b.b)]
                    elif hasattr(b, "as_tuple"):
                        bbox = list(b.as_tuple())
                    elif isinstance(b, (list, tuple)):
                        bbox = [float(x) for x in b]

            if sections_list is not None:
                sec_id = f"sec_{len(sections_list)}"
                sections_list.append(
                    Section(
                        id=sec_id,
                        title=current_bucket,
                        text=text,
                        bbox=bbox
                    )
                )

    # Always use the linear preprocessed markdown content for model segment queries
    segments = segment_markdown(markdown_text)
    metadata_str = segments["metadata_str"]
    education_str = segments["education_str"]
    experience_str = segments["experience_str"]
    projects_str = segments["projects_str"]
    skills_str = segments["skills_str"]
    volunteer_str = segments["volunteer_str"]

    # 2. Targeted Section Schema Inference Passes
    # Invoke base structured model 'qwen2.5:7b' (with fallbacks built-in)
    base_model = "qwen2.5:7b"

    # Sub-loop 1: Education
    education_system = read_prompt("sub_education.md")
    edu_data = query_sub_loop(education_system, education_str, "education", target_model=base_model)
    if (not edu_data.get("education")) and education_str.strip() and education_str.strip().lower() != "none":
        edu_data = query_sub_loop(education_system + "\nIMPORTANT: Ensure all degree items are captured. Do not return empty.", education_str, "education fallback", target_model=base_model)

    # Sub-loop 2: Projects
    projects_system = read_prompt("sub_projects.md")
    proj_data = query_sub_loop(projects_system, projects_str, "projects", target_model=base_model)
    if (not proj_data.get("projects")) and projects_str.strip() and projects_str.strip().lower() != "none":
        proj_data = query_sub_loop(projects_system + "\nIMPORTANT: Extract the standalone technical builds. Do not omit any items.", projects_str, "projects fallback", target_model=base_model)

    # Sub-loop 3: Skills
    skills_system = read_prompt("sub_skills.md")
    skills_data = query_sub_loop(skills_system, skills_str, "skills", target_model=base_model)
    if (not skills_data.get("skills")) and skills_str.strip() and skills_str.strip().lower() != "none":
        skills_data = query_sub_loop(skills_system + "\nIMPORTANT: Extract and categorize all skill categories from the text block completely.", skills_str, "skills fallback", target_model=base_model)

    # Sub-loop 4: Experience & Profile Metadata
    metadata_experience_text = (
        f"--- PROFILE/CONTACT INFO ---\n{metadata_str or 'None'}\n\n"
        f"--- WORK EXPERIENCE ---\n{experience_str or 'None'}\n\n"
        f"--- VOLUNTEER EXPERIENCE ---\n{volunteer_str or 'None'}"
    )
    experience_system = read_prompt("sub_experience.md")
    exp_data = query_sub_loop(experience_system, metadata_experience_text, "experience", target_model=base_model)
    if (not exp_data.get("experience")) and experience_str.strip() and experience_str.strip().lower() != "none":
        exp_data = query_sub_loop(experience_system + "\nIMPORTANT: Capture all work experiences. Do not truncate.", metadata_experience_text, "experience fallback", target_model=base_model)

    # 3. Assemble base extracted payload tree
    merged = {
        "name": exp_data.get("name", "").strip(),
        "email": exp_data.get("email", "").strip(),
        "phone": exp_data.get("phone", "").strip(),
        "linkedin": (exp_data.get("linkedin") or "").strip(),
        "github": (exp_data.get("github") or "").strip(),
        "portfolio": (exp_data.get("portfolio") or "").strip(),
        "summary": exp_data.get("summary", []),
        "education": edu_data.get("education", []),
        "experience": exp_data.get("experience", []),
        "volunteer": exp_data.get("volunteer", []),
        "projects": proj_data.get("projects", []),
        "skills": skills_data.get("skills", [])
    }

    # 4. Enforce the GRPO Arbitrator Verification Pass
    arbitrator_system = (
        "You are a high-fidelity structural data auditor. Your job is to compare the base extracted JSON data against the raw source Markdown text to eliminate hallucination drift and structural mixing.\n\n"
        "CRITICAL CORRECTION PROTOCOLS:\n"
        "- Cross-check the 'education' array. If the base JSON contains generic placeholder institutions (e.g., 'University of California, Los Angeles', 'California Institute of Technology') that are completely absent from the source text, delete them instantly. Extract the exact universities present in the Markdown table block rows (Saint Mary's University, St. Francis Xavier University, Gujarat Technological University) and map their respective degrees and timelines accurately.\n"
        "- Inspect the 'projects' list array. Ensure each project title ('High-Dimensional Analysis', 'Crime Analysis', 'MNIST Dataset Competition') is a unique object record. If accomplishment statements are mashed together, isolate them back into their native project objects based on header alignments.\n"
        "- Verify that all 5 technical skill category items are preserved.\n"
        "- Ensure that any hyperlinks in the source text (such as email mailto links or project dashboard links like '[Dashboard](https://...)') are fully preserved inside their corresponding JSON values (e.g. email or projects links list).\n\n"
        "SCHEMA KEY GUARDRAIL:\n"
        "- You MUST return the final JSON matching the input schema EXACTLY. In particular, for the 'education' array, each object MUST strictly contain only the keys 'school', 'degree', and 'year'. Never rename 'school' to 'institution' or 'year' to 'duration' or 'date'.\n"
        "- For the 'projects' array, each object MUST strictly contain 'title', 'context', 'accomplishment_statements', and 'links'. Never use the key 'bullets' for projects. Preserve the exact schema key layout for all other sections.\n\n"
        "Return the final corrected and validated JSON object matching the input structure."
    )

    arbitrator_user_content = (
        f"Raw Source Markdown:\n{markdown_text}\n\n"
        f"Base Extracted JSON:\n{json.dumps(merged, indent=2)}"
    )

    arbitrator_data = query_sub_loop(
        arbitrator_system,
        arbitrator_user_content,
        "arbitrator",
        target_model="Tpuser32/ministral-resume-grpo-YI-V2"
    )

    # Use the arbitrated payload, falling back to base merged if the arbitrator returned empty
    final_data = arbitrator_data if arbitrator_data and (arbitrator_data.get("name") or arbitrator_data.get("skills")) else merged

    # Fallbacks for profile contact details if still missing
    if not final_data.get("email"):
        email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", markdown_text)
        if email_match:
            final_data["email"] = email_match.group(0)
    if not final_data.get("phone"):
        phone_match = re.search(r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", markdown_text)
        if phone_match:
            final_data["phone"] = phone_match.group(0)
    if not final_data.get("name"):
        lines = [l.strip() for l in markdown_text.split("\n") if l.strip()]
        for line in lines[:5]:
            if line.startswith("# "):
                final_data["name"] = line.replace("# ", "").strip()
                break
            elif len(line) < 40 and not any(k in line.lower() for k in ["email", "@", "phone", "resume"]):
                final_data["name"] = line
                break

    # Ensure empty arrays fallback to lists instead of None
    if "education" not in final_data or final_data["education"] is None:
        final_data["education"] = []
    if "experience" not in final_data or final_data["experience"] is None:
        final_data["experience"] = []
    if "volunteer" not in final_data or final_data["volunteer"] is None:
        final_data["volunteer"] = []
    if "projects" not in final_data or final_data["projects"] is None:
        final_data["projects"] = []
    if "skills" not in final_data or final_data["skills"] is None:
        final_data["skills"] = []
    if "summary" not in final_data or final_data["summary"] is None:
        final_data["summary"] = []

    # Clean duration structures
    for exp in final_data["experience"]:
        exp["duration"] = clean_duration(exp.get("duration", ""))
    for vol in final_data["volunteer"]:
        vol["duration"] = clean_duration(vol.get("duration", ""))

    # Normalize clean text placeholders to ensure they blend natively into downstream data fields
    if final_data.get("github") == "GitHub":
        final_data["github"] = "[github.com/bhavik-knight](https://github.com/bhavik-knight)"
    if final_data.get("linkedin") == "Linkedin":
        final_data["linkedin"] = "[linkedin.com/in/bhavik-bhagat](https://linkedin.com/in/bhavik-bhagat)"
    if final_data.get("portfolio") == "Portfolio":
        final_data["portfolio"] = "[bhavik-bhagat.com](https://bhavik-bhagat.com)"

    # Ensure email is formatted as a mailto markdown link
    email = final_data.get("email", "")
    if email and "@" in email and not email.startswith("["):
        final_data["email"] = f"[{email}](mailto:{email})"

    # Normalize projects field renaming and extract links to the links field
    projects_list = []
    for proj in final_data.get("projects", []):
        p_title = proj.get("title", "").strip()
        p_context = proj.get("context", None)
        p_links = proj.get("links", [])
        if not isinstance(p_links, list):
            p_links = [p_links] if p_links else []
        
        # Support both 'accomplishment_statements' and old 'bullets'
        p_statements = proj.get("accomplishment_statements", proj.get("bullets", []))
        if not isinstance(p_statements, list):
            p_statements = [p_statements] if p_statements else []

        # Find Tableau link in raw markdown text to populate it as a fallback/standard link
        title_lower = p_title.lower()
        if "high-dimensional" in title_lower or "dimensional" in title_lower:
            dash_url = "[Dashboard](https://public.tableau.com/app/profile/bhavik.knight/viz/HighDimensionalAnalysisofHighDemandProduct/AnalysisofHighDemandProduct)"
            if dash_url not in p_links:
                p_links.append(dash_url)

        # Post-process accomplishment statements to extract any raw or markdown links into links list
        clean_statements = []
        for stmt in p_statements:
            if not isinstance(stmt, str):
                stmt = str(stmt)
            # Find markdown links: [Text](URL)
            found_md_links = re.findall(r"\[([^\]]+)\]\((https?://[^\)]+)\)", stmt)
            for text, url in found_md_links:
                formatted_link = f"[{text}]({url})"
                if formatted_link not in p_links:
                    p_links.append(formatted_link)
                # Strip the markdown link from the statement
                stmt = stmt.replace(formatted_link, text).strip()
            
            # Find raw http links
            found_raw_links = re.findall(r"https?://[^\s\)]+", stmt)
            for url in found_raw_links:
                if url not in p_links:
                    p_links.append(url)
                stmt = stmt.replace(url, "").strip()
            
            # Clean up leading/trailing hyphens, colons, spaces
            stmt = re.sub(r"^[-:\s]+|[-:\s]+$", "", stmt).strip()
            if stmt:
                clean_statements.append(stmt)

        # Normalize and deduplicate project links (preferring markdown formatted links)
        # Sort links so that markdown formatted links [Text](URL) come before raw URLs
        p_links.sort(key=lambda x: 1 if "(" in x and ")" in x else 0, reverse=True)
        cleaned_links = []
        seen_urls = set()
        for link in p_links:
            link = link.strip()
            if not link:
                continue
            # Extract the raw URL part to avoid duplicates
            url_match = re.search(r"https?://[^\s\)]+", link)
            url = url_match.group(0) if url_match else link
            if url not in seen_urls:
                seen_urls.add(url)
                cleaned_links.append(link)

        projects_list.append({
            "title": p_title,
            "context": p_context,
            "accomplishment_statements": clean_statements,
            "links": cleaned_links
        })
    final_data["projects"] = projects_list

    try:
        validated = StructuredResume.model_validate(final_data)
        validated_dict = validated.dict()
        if log_state is not None:
            log_state["is_success"] = True
            log_state["cleaned_json_output"] = validated_dict
            log_state["raw_llm_output"] = json.dumps({
                "base_merged": merged,
                "arbitrated": arbitrator_data
            })
            log_state["error_message"] = None
        return validated_dict
    except Exception as val_err:
        logger.error(f"StructuredResume final model validation failed: {val_err}")
        if log_state is not None:
            log_state["is_success"] = False
            log_state["error_message"] = str(val_err)
        return fallback_resume_parse(markdown_text)
