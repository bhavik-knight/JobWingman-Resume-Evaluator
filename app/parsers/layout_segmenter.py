import logging
import re
import io
import pymupdf
from app.parsers.profile_normalizer import clean_social_placeholder

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.layout_segmenter")


def extract_clean_markdown(file_bytes: bytes) -> str:
    """
    Uses pymupdf to extract clean text streams and interactive annotation links
    from binary file bytes without layout tables or formatting pipes.
    """
    try:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
        
        extracted_lines = []
        for page in doc:
            try:
                # 1. Standard text canvas extraction
                text = page.get_text()
                if text:
                    last_empty = False
                    for line in text.split("\n"):
                        clean_line = line.strip()
                        if clean_line:
                            extracted_lines.append(clean_line)
                            last_empty = False
                        else:
                            if not last_empty:
                                extracted_lines.append("")
                                last_empty = True
            except Exception as page_err:
                logger.warning(f"Failed to extract text from page: {page_err}")
                
        # 2. Extract hypermedia links using standalone link extractor
        links = []
        try:
            from app.services.extraction.link_extractor import extract_links
            links = extract_links(file_bytes)
            for link in links:
                url = link.get("url")
                text = link.get("text")
                if url:
                    if text:
                        extracted_lines.append(f"[{text}]({url})")
                    else:
                        extracted_lines.append(url)
        except Exception as link_err:
            logger.warning(f"Standalone link extraction failed: {link_err}")
            
        raw_text = "\n".join(extracted_lines)
        
        # Print raw text and links directly to console
        print("\n" + "=" * 40 + " PARSER EXTRACTED RAW TEXT & LINKS " + "=" * 40)
        print(f"--- Raw Text Length: {len(raw_text)} ---")
        print(f"--- First 500 characters ---\n{raw_text[:500]}")
        print("\n--- Extracted Links ---")
        for link in links:
            print(f"Page {link.get('page')}: {link.get('url')} ({link.get('type')}) - Label: {link.get('text')}")
        print("=" * 115 + "\n")
        
        return raw_text
    except Exception as e:
        logger.error(f"Failed to parse PDF bytes cleanly with pymupdf: {e}")
        return ""


def preprocess_scrambled_layout(markdown_text: str) -> str:
    """
    Identifies if the markdown contains scrambled layout blocks (e.g. an education table
    immediately following the education header is erroneously placed inside another section)
    and repositions them to restore logical reading flow.
    """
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


def segment_markdown(markdown_text: str) -> dict:
    """
    Splits resume markdown into clean structural section pools, handling
    inverted layout routing for bottom-placed contact chunks.
    """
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
    
    keywords_map = {
        "education": ["education", "academic", "university", "college", "degree"],
        "experience": ["work experience", "professional experience", "employment", "experience", "work history", "job"],
        "volunteer": ["volunteer", "community", "leadership"],
        "projects": ["projects", "personal project", "academic project", "open source"],
        "skills": ["skills", "technical skills", "technologies", "tools", "languages", "expertise", "application"],
        "metadata": ["summary", "profile", "objective", "about me"]
    }

    def is_contact_line(line_str: str) -> bool:
        line_lower = line_str.lower()
        if "@" in line_lower or "mailto:" in line_lower:
            return True
        if any(tld in line_lower for tld in [".com", ".ca", ".org", ".net", ".io", ".edu"]):
            if any(keyword in line_lower for keyword in ["email", "mail", "linkedin", "github", "portfolio", "website", "http", "www"]):
                return True
            if re.search(r"[\w\.-]+@[\w\.-]+\.\w+", line_str) or re.search(r"https?://|www\.", line_str):
                return True
        if any(keyword in line_lower for keyword in ["phone", "tel", "cell", "mobile"]):
            return True
        if re.search(r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", line_str):
            return True
        if any(keyword in line_lower for keyword in ["linkedin", "github", "portfolio"]):
            return True
        return False

    email_tokens = ["@", ".ca", ".com", "mailto:"]
    has_email = any(any(token in line.lower() for token in email_tokens) for line in lines)
    extracted_line_indices = set()
    
    if has_email:
        blocks = []
        current_block = []
        for idx, line in enumerate(lines):
            if line.strip():
                current_block.append((idx, line))
            else:
                if current_block:
                    blocks.append(current_block)
                    current_block = []
        if current_block:
            blocks.append(current_block)
            
        contact_block_indices = set()
        for block_idx, block in enumerate(blocks):
            has_contact = any(is_contact_line(line) for _, line in block)
            contains_other_header = False
            for _, line in block:
                clean_line = re.sub(r"[\|\*\#\_\-\:]", "", line).strip()
                clean_lower = clean_line.lower()
                for sec, keywords in keywords_map.items():
                    if sec != "metadata":
                        if clean_lower in keywords or any(clean_lower == kw for kw in keywords):
                            contains_other_header = True
                            break
                if contains_other_header:
                    break
                    
            if has_contact and not contains_other_header:
                contact_block_indices.add(block_idx)
                
        name_line_indices = set()
        name_found = False
        
        if blocks:
            first_block = blocks[0]
            first_line_idx, first_line = first_block[0]
            clean_first = re.sub(r"[\|\*\#\_\-\:]", "", first_line).strip()
            if len(clean_first) < 40:
                clean_lower = clean_first.lower()
                is_section = False
                for sec, keywords in keywords_map.items():
                    if clean_lower in keywords or any(clean_lower == kw for kw in keywords):
                        is_section = True
                        break
                if not is_section:
                    for l_idx, line_val in first_block:
                        clean_l = re.sub(r"[\|\*\#\_\-\:]", "", line_val).strip()
                        clean_l_lower = clean_l.lower()
                        is_sec_hdr = False
                        for sec, keywords in keywords_map.items():
                            if clean_l_lower in keywords or any(clean_l_lower == kw for kw in keywords):
                                is_sec_hdr = True
                                break
                        if is_sec_hdr:
                            break
                        name_line_indices.add(l_idx)
                    name_found = True
                    
        if not name_found:
            for idx, line in enumerate(lines):
                stripped = line.strip()
                if stripped.startswith("# ") and len(stripped) < 40:
                    name_line_indices.add(idx)
                    break
                elif len(stripped) < 40:
                    clean_lower = re.sub(r"[\|\*\#\_\-\:]", "", stripped).strip().lower()
                    is_section = False
                    for sec, keywords in keywords_map.items():
                        if clean_lower in keywords or any(clean_lower == kw for kw in keywords):
                            is_section = True
                            break
                    if not is_section and not any(tk in clean_lower for tk in ["@", "phone", "email", "tel"]):
                        name_line_indices.add(idx)
                        break
                        
        extracted_lines = []
        for idx, line in enumerate(lines):
            if idx in name_line_indices:
                extracted_lines.append(clean_social_placeholder(line))
                extracted_line_indices.add(idx)
                
        for block_idx in sorted(contact_block_indices):
            block = blocks[block_idx]
            for idx, line in block:
                if idx not in extracted_line_indices:
                    extracted_lines.append(clean_social_placeholder(line))
                    extracted_line_indices.add(idx)
                    
        sections["metadata"].extend(extracted_lines)

    for idx, line in enumerate(lines):
        if idx in extracted_line_indices:
            continue
            
        clean_line = re.sub(r"[\|\*\#\_\-\:]", "", line).strip()
        clean_lower = clean_line.lower()
        is_header = False
        header_text = ""

        if line.strip().startswith("#"):
            is_header = True
            header_text = re.sub(r"[\|\*\#\_\-\:]", "", line).strip().lower()
        elif clean_line and len(clean_line) < 40:
            for sec, keywords in keywords_map.items():
                if clean_lower in keywords or any(clean_lower == kw for kw in keywords):
                    is_header = True
                    header_text = clean_lower
                    break

        if is_header and header_text:
            matched_header = re.sub(r"[\|\*\#\_\-\:]", "", header_text).strip().lower()
            if any(kw in matched_header for kw in keywords_map["education"]):
                current_section = "education"
            elif any(kw in matched_header for kw in keywords_map["experience"]):
                if "volunteer" in matched_header:
                    current_section = "volunteer"
                else:
                    current_section = "experience"
            elif any(kw in matched_header for kw in keywords_map["volunteer"]):
                current_section = "volunteer"
            elif any(kw in matched_header for kw in keywords_map["projects"]):
                current_section = "projects"
            elif any(kw in matched_header for kw in keywords_map["skills"]):
                current_section = "skills"
            elif any(kw in matched_header for kw in keywords_map["metadata"]):
                current_section = "metadata"

        if current_section == "metadata":
            cleaned_line = clean_social_placeholder(line)
        else:
            cleaned_line = line
        sections[current_section].append(cleaned_line)

    return {
        "metadata_str": "\n".join(sections["metadata"]).strip(),
        "education_str": "\n".join(sections["education"]).strip(),
        "experience_str": "\n".join(sections["experience"]).strip(),
        "projects_str": "\n".join(sections["projects"]).strip(),
        "skills_str": "\n".join(sections["skills"]).strip(),
        "volunteer_str": "\n".join(sections["volunteer"]).strip()
    }