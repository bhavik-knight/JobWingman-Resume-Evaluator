import re

def coerce_to_string(val) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return " / ".join(str(i).strip() for i in val if str(i).strip())
    return str(val).strip()

def heal_exp_item(exp):
    if isinstance(exp, str):
        return {"company": "Not Specified", "role": "Not Specified", "duration": "Not Specified", "project_focus": None, "description": [exp]}
    if isinstance(exp, dict):
        desc = exp.get("description", exp.get("bullets", exp.get("responsibilities", [])))
        desc = [d.strip() for d in desc.split("\n") if d.strip()] if isinstance(desc, str) else ([str(d) for d in desc if d] if isinstance(desc, list) else ([str(desc)] if desc else []))
        return {
            "company": coerce_to_string(exp.get("company")) or "Not Specified",
            "role": coerce_to_string(exp.get("role")) or "Not Specified",
            "duration": coerce_to_string(exp.get("duration")) or "Not Specified",
            "project_focus": coerce_to_string(exp.get("project_focus")) or None,
            "description": desc
        }
    return None

def heal_education_items(education_list):
    healed = []
    for edu in education_list:
        if isinstance(edu, str):
            healed.append({"school": edu, "degree": None, "year": None})
        elif isinstance(edu, dict):
            healed.append({
                "school": coerce_to_string(edu.get("school") or edu.get("institution") or edu.get("university") or edu.get("college")) or "Not Specified",
                "degree": coerce_to_string(edu.get("degree")) or None,
                "year": coerce_to_string(edu.get("year")) or None
            })
    return healed

def heal_skills_items(skills_list):
    healed = []
    for sk in skills_list:
        if isinstance(sk, dict):
            cat = sk.get("category") or sk.get("name") or "Skills"
            items = sk.get("items") or sk.get("skills", sk.get("list", []))
            items = [i.strip() for i in re.split(r'[,|;]', items) if i.strip()] if isinstance(items, str) else ([str(i) for i in items if i] if isinstance(items, list) else ([str(items)] if items else []))
            healed.append({"category": coerce_to_string(cat), "items": items})
        elif isinstance(sk, str):
            cat, items_str = sk.split(":", 1) if ":" in sk else ("Skills", sk)
            items = [item.strip() for item in re.split(r'[,|;]', items_str) if item.strip()]
            healed.append({"category": cat.strip(), "items": items})
    return healed

def heal_projects_items(projects_list):
    healed = []
    for proj in projects_list:
        if isinstance(proj, dict):
            bullets = proj.get("accomplishment_statements", proj.get("bullets", proj.get("description", [])))
            bullets = [b.strip() for b in bullets.split("\n") if b.strip()] if isinstance(bullets, str) else ([str(b) for b in bullets if b] if isinstance(bullets, list) else ([str(bullets)] if bullets else []))
            links = proj.get("links", [])
            links = [str(l) for l in links if l] if isinstance(links, list) else ([links] if links else [])
            healed.append({
                "title": coerce_to_string(proj.get("title")) or "Not Specified",
                "context": coerce_to_string(proj.get("context")) or None,
                "accomplishment_statements": bullets,
                "links": links
            })
    return healed

def heal_award_workshop_items(awards_list):
    healed = []
    if isinstance(awards_list, str):
        awards_list = [awards_list]
    if not isinstance(awards_list, list):
        return []
    for item in awards_list:
        if isinstance(item, str):
            healed.append({"title": item, "date": "Not Specified", "description": []})
        elif isinstance(item, dict):
            desc = item.get("description", item.get("bullets", []))
            desc = [d.strip() for d in desc.split("\n") if d.strip()] if isinstance(desc, str) else ([str(d) for d in desc if d] if isinstance(desc, list) else ([str(desc)] if desc else []))
            healed.append({
                "title": coerce_to_string(item.get("title")) or "Not Specified",
                "date": coerce_to_string(item.get("date") or item.get("year")) or "Not Specified",
                "description": desc
            })
    return healed

def heal_extra_curricular_items(extra_list):
    healed = []
    if isinstance(extra_list, str):
        extra_list = [extra_list]
    if not isinstance(extra_list, list):
        return []
    for item in extra_list:
        if isinstance(item, str):
            healed.append({"role": "Member/Participant", "organization": item, "duration": "Not Specified", "description": []})
        elif isinstance(item, dict):
            desc = item.get("description", item.get("bullets", []))
            desc = [d.strip() for d in desc.split("\n") if d.strip()] if isinstance(desc, str) else ([str(d) for d in desc if d] if isinstance(desc, list) else ([str(desc)] if desc else []))
            healed.append({
                "role": coerce_to_string(item.get("role")) or "Not Specified",
                "organization": coerce_to_string(item.get("organization") or item.get("company")) or "Not Specified",
                "duration": coerce_to_string(item.get("duration") or item.get("year")) or "Not Specified",
                "description": desc
            })
    return healed
