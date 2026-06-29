import re

def fallback_resume_parse(markdown_text: str) -> dict:
    email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", markdown_text)
    phone_match = re.search(r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", markdown_text)
    lines = [l.strip() for l in markdown_text.split("\n") if l.strip()]
    name = next((line.replace("# ", "").strip() for line in lines if line.startswith("# ")), None) or next((line for line in lines if len(line) < 40 and not any(k in line.lower() for k in ["email", "@", "phone", "resume"])), "")
    
    def get_section_text(headers: list[str]) -> str:
        for header in headers:
            match = re.search(rf"(?:^|\n)(?:\#\#?\s+)?{header}.*?\n(.*)", markdown_text, re.IGNORECASE | re.DOTALL)
            if match:
                sec_text = match.group(1)
                next_header = re.search(r"\n(?:\#\#?\s+)?[A-Z][a-z]+", sec_text)
                return sec_text[: next_header.start()].strip() if next_header else sec_text.strip()
        return ""

    skills_text = get_section_text(["skills", "technical skills", "skills & tools"])
    exp_text = get_section_text(["experience", "work experience", "professional experience", "employment"])
    edu_text = get_section_text(["education", "academic background"])
    sum_text = get_section_text(["summary", "profile", "professional summary", "about me"])
    return {
        "name": name, "email": email_match.group(0) if email_match else "", "phone": phone_match.group(0) if phone_match else "", "summary": [sum_text] if sum_text else [],
        "skills": [{"category": "Technical Skills", "items": [s.strip() for s in re.split(r",|\n", skills_text) if s.strip()]}] if skills_text else [],
        "experience": [{"company": "Not Specified", "role": "Not Specified", "duration": "Not Specified", "project_focus": None, "description": [exp_text]}] if exp_text else [],
        "education": [{"school": "Not Specified", "degree": edu_text[:100], "year": "Not Specified"}] if edu_text else [], "volunteer": [], "projects": []
    }

def fallback_extract_year(edu_item: dict, education_str: str) -> str:
    school, degree = edu_item.get("school", ""), edu_item.get("degree", "")
    if not school or school == "Not Specified":
        return edu_item.get("year") or "Not Specified"
    clean = lambda s: re.sub(r"[^a-z0-9]", "", s.lower().replace("’", "'"))
    c_school, c_degree = clean(school), clean(degree) if degree else ""
    lines = [l.strip() for l in education_str.split("\n") if l.strip()]
    for idx, line in enumerate(lines):
        if (c_school and c_school in clean(line)) or (c_degree and c_degree in clean(line)):
            for candidate in lines[idx : idx + 2]:
                m = re.search(r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s*\d{4}\s*[-–—]\s*(?:Present|\d{4})|\d{4}\s*[-–—]\s*(?:Present|\d{4})|\b\d{4}\b)", candidate, re.IGNORECASE)
                if m:
                    return m.group(0).strip()
    return edu_item.get("year") or "Not Specified"
