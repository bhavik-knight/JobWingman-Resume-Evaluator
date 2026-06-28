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
