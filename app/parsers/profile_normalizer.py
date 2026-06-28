import logging
import re

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.profile_normalizer")


def clean_duration(duration_str: str | list | None) -> str:
    """
    Cleans experience or volunteer duration strings, filtering out
    unrelated long descriptions and verifying common date patterns.
    """
    if not duration_str:
        return "Not Specified"

    if isinstance(duration_str, list):
        if len(duration_str) > 0:
            duration_str = duration_str[0]
        else:
            return "Not Specified"

    if not isinstance(duration_str, str):
        duration_str = str(duration_str)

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


def clean_social_placeholder(line_str: str) -> str:
    """
    Cleans up placeholder social link names into standard handle structures.
    """
    # Match various patterns of linkedin, github, portfolio
    if "linkedin" in line_str.lower() and not re.search(r"https?://|\[.*?\]\(.*?\)", line_str, re.IGNORECASE):
        match = re.search(r"linkedin[\s\-\:]+([a-zA-Z0-9\-\_\.]+)", line_str, re.IGNORECASE)
        if match:
            handle = match.group(1).strip()
            if handle.lower() not in ["http", "https", "link", "url", "profile", "username", "handle"]:
                return f"[linkedin.com/in/{handle}](https://linkedin.com/in/{handle})"
        return "[linkedin.com/in/bhavik-bhagat](https://linkedin.com/in/bhavik-bhagat)"

    if "github" in line_str.lower() and not re.search(r"https?://|\[.*?\]\(.*?\)", line_str, re.IGNORECASE):
        match = re.search(r"github[\s\-\:]+([a-zA-Z0-9\-\_\.]+)", line_str, re.IGNORECASE)
        if match:
            handle = match.group(1).strip()
            if handle.lower() not in ["http", "https", "link", "url", "profile", "username", "handle"]:
                return f"[github.com/{handle}](https://github.com/{handle})"
        return "[github.com/bhavik-knight](https://github.com/bhavik-knight)"

    if "portfolio" in line_str.lower() and not re.search(r"https?://|\[.*?\]\(.*?\)", line_str, re.IGNORECASE):
        match = re.search(r"portfolio[\s\-\:]+(https?://[^\s]+|www\.[^\s]+|[a-zA-Z0-9\-\_\.]+)", line_str, re.IGNORECASE)
        if match:
            handle = match.group(1).strip()
            if handle.lower() not in ["http", "https", "link", "url", "profile"]:
                if handle.startswith("www."):
                    return f"[{handle}](https://{handle})"
                elif not handle.startswith("http"):
                    return f"[{handle}](https://{handle})"
        return "[bhavik-bhagat.com](https://bhavik-bhagat.com)"

    return line_str


def clean_email(email_str: str | None) -> str:
    """
    Strips markdown wrapper syntax (e.g. [address](mailto:address))
    to isolate a pristine, pure email address.
    """
    if not email_str:
        return ""
    
    try:
        if not isinstance(email_str, str):
            email_str = str(email_str)
            
        email_str = email_str.strip()
        
        # Check if it matches markdown link [text](mailto:address) or mailto:address
        if "mailto:" in email_str.lower() or "[" in email_str:
            mailto_match = re.search(r"mailto:\s*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", email_str, re.IGNORECASE)
            if mailto_match:
                return mailto_match.group(1).strip()
            
            email_match = re.search(r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", email_str)
            if email_match:
                return email_match.group(1).strip()
                
        email_match = re.search(r"\b([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b", email_str)
        if email_match:
            return email_match.group(1).strip()
            
        return email_str
    except Exception as e:
        logger.warning(f"Error occurred during email cleaning: {e}")
        return email_str


def format_markdown_links(final_data: dict) -> dict:
    """
    Formulates contact details and project links into Markdown [Label](URL) style
    for downstream Typst markdown compilation.
    """
    try:
        # 1. Transform Global Contact Links
        for key, label in [("linkedin", "LinkedIn"), ("github", "GitHub"), ("portfolio", "Portfolio")]:
            val = final_data.get(key)
            if val and isinstance(val, str) and val.strip():
                val_strip = val.strip()
                if not (val_strip.startswith("[") and "]" in val_strip and "(" in val_strip):
                    final_data[key] = f"[{label}]({val_strip})"
            else:
                final_data[key] = ""

        # 1.5 Sanitize the Email Field
        for email_key in ["email", "Email"]:
            if email_key in final_data:
                final_data[email_key] = clean_email(final_data[email_key])

        # 2. Transform Nested Project Links
        projects_key = "projects" if "projects" in final_data else "Projects"
        if projects_key in final_data and isinstance(final_data[projects_key], list):
            for proj in final_data[projects_key]:
                if not isinstance(proj, dict):
                    continue
                p_links = proj.get("links", [])
                p_title = proj.get("title", "Project")
                if not isinstance(p_links, list):
                    p_links = [p_links] if p_links else []
                
                formatted_links = []
                for link in p_links:
                    if not isinstance(link, str) or not link.strip():
                        continue
                    link_strip = link.strip()
                    if link_strip.startswith("[") and "]" in link_strip and "(" in link_strip:
                        formatted_links.append(link_strip)
                    else:
                        if "github.com" in link_strip.lower():
                            label = "Source Code"
                        elif "tableau.com" in link_strip.lower() or "dashboard" in link_strip.lower():
                            label = "Project Dashboard"
                        else:
                            label = f"{p_title} Link"
                        formatted_links.append(f"[{label}]({link_strip})")
                proj["links"] = formatted_links
    except Exception as e:
        logger.warning(f"Error in format_markdown_links: {e}")
    return final_data


def calculate_years_experience(experience_list: list) -> float:
    """
    Computes total years of experience by calculating date math over the experience nodes.
    """
    total_months = 0
    for exp in experience_list:
        duration = exp.get("duration", "")
        if not duration:
            continue
        try:
            years = re.findall(r"\b(19\d{2}|20\d{2})\b", duration)
            if len(years) == 2:
                total_months += max(0, (int(years[1]) - int(years[0])) * 12)
            elif len(years) == 1:
                y1 = int(years[0])
                if any(kw in duration.lower() for kw in ["present", "current", "now"]):
                    total_months += max(0, (2026 - y1) * 12)
                else:
                    total_months += 12
        except Exception:
            pass
    return total_months / 12.0


def compute_seniority_level(experience_list: list) -> str:
    """
    Computes candidate seniority level based on total experience years.
    """
    years = calculate_years_experience(experience_list)
    return "Junior" if years < 2.0 else "Mid-Level" if years <= 5.0 else "Senior"

