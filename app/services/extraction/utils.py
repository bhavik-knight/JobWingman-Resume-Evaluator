import re
import json

def coerce_to_string(val) -> str:
    return " / ".join(str(i).strip() for i in val if str(i).strip()) if isinstance(val, list) else str(val or "").strip()


def coerce_to_list_of_strings(val) -> list[str]:
    if not val: return []
    if isinstance(val, list): return [str(i).strip() for i in val if str(i).strip()]
    return [line.strip() for line in str(val).split("\n") if line.strip()] or [str(val).strip()]


def inject_links_to_structured_data(data: dict, links: list[dict]) -> dict:
    for link in links:
        l_type, url = link.get("type"), link.get("url")
        if not url: continue
        if l_type == "linkedin" and not data.get("linkedin"): data["linkedin"] = url
        elif l_type == "github" and not data.get("github"): data["github"] = url
        elif l_type in ["portfolio", "website"] and not data.get("portfolio") and "linkedin" not in url and "github" not in url: data["portfolio"] = url
        elif l_type == "email" and not data.get("email"): data["email"] = url.replace("mailto:", "").strip()
    for proj in data.get("Projects", []):
        p_title, p_context, p_links = proj.get("title", "").lower(), (proj.get("context") or "").lower(), proj.get("links", [])
        p_statements = [s.lower() for s in proj.get("accomplishment_statements", [])]
        if not isinstance(p_links, list): p_links = [p_links] if p_links else []
        for link in links:
            url, label = link.get("url"), (link.get("text") or "").lower()
            if not url or url in p_links: continue
            label_match = label and (label in p_title or label in p_context or any(label in s for s in p_statements))
            url_match = url.lower() in p_title or url.lower() in p_context or any(url.lower() in s for s in p_statements)
            if "tableau" in url.lower() and ("dimensional" in p_title or "demand" in p_title or "tableau" in p_title): label_match = True
            if label_match or url_match:
                formatted = f"[{link.get('text')}]({url})" if link.get("text") else url
                if formatted not in p_links: p_links.append(formatted)
        proj["links"] = p_links
    return data


def clean_hallucinated_links_from_fields(data: dict, links_list: list[dict]) -> dict:
    verified_urls = {link.get("url") for link in links_list if link.get("url")}
    clean_verified = {u.lower().rstrip('/') for u in verified_urls}
    
    def strip_unverified(text: str) -> str:
        if not isinstance(text, str):
            return text
        def replace_link(match):
            label = match.group(1)
            url = match.group(2).strip()
            url_lower = url.lower().rstrip('/')
            if url_lower.startswith("mailto:"):
                return match.group(0)
            if url_lower in clean_verified or any(u in url_lower for u in clean_verified):
                return match.group(0)
            if any(domain in url_lower for domain in ["linkedin.com", "github.com"]):
                return match.group(0)
            return label
        return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", replace_link, text)

    # Clean Summary
    if "Summary" in data and isinstance(data["Summary"], list):
        data["Summary"] = [strip_unverified(s) for s in data["Summary"]]

    # Clean ProfessionalExperience
    for exp in data.get("ProfessionalExperience", []):
        if isinstance(exp, dict) and "description" in exp:
            exp["description"] = [strip_unverified(s) for s in exp["description"]]

    # Clean VolunteerExperience
    for vol in data.get("VolunteerExperience", []):
        if isinstance(vol, dict):
            if "description" in vol:
                vol["description"] = [strip_unverified(s) for s in vol["description"]]
            if "project_focus" in vol and vol["project_focus"]:
                vol["project_focus"] = strip_unverified(vol["project_focus"])

    # Clean Projects
    for proj in data.get("Projects", []):
        if isinstance(proj, dict):
            if "accomplishment_statements" in proj:
                proj["accomplishment_statements"] = [strip_unverified(s) for s in proj["accomplishment_statements"]]
            if "context" in proj and proj["context"]:
                proj["context"] = strip_unverified(proj["context"])

    # Clean AwardsWorkshops
    for item in data.get("AwardsWorkshops", []):
        if isinstance(item, dict) and "description" in item:
            item["description"] = [strip_unverified(s) for s in item["description"]]

    # Clean ExtraCurriculars
    for item in data.get("ExtraCurriculars", []):
        if isinstance(item, dict) and "description" in item:
            item["description"] = [strip_unverified(s) for s in item["description"]]

    return data
