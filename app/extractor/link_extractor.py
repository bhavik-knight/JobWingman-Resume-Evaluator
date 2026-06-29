# app/extractor/link_extractor.py
"""Standalone PDF link extractor using PyMuPDF - zero impact on existing parser"""
import pymupdf
import re
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ExtractedLink:
    url: str
    link_type: str  # 'linkedin', 'github', 'email', 'website', etc.
    page: int
    context: str = ""
    label: str = ""


class PDFLinkExtractor:
    """Extract links without interfering with text extraction"""
    
    def __init__(self):
        self.links: list[ExtractedLink] = []
    
    def extract(self, file_bytes: bytes) -> list[ExtractedLink]:
        """Main extraction method using PyMuPDF"""
        self.links = []
        
        try:
            doc = pymupdf.open(stream=file_bytes, filetype="pdf")
            for page_num, page in enumerate(doc, start=1):
                try:
                    for link in page.get_links():
                        if "uri" in link:
                            url = link["uri"].strip()
                            if url:
                                # Extract link text overlay from bounding box
                                text_label = ""
                                if "from" in link:
                                    text_label = page.get_text("text", clip=link["from"]).strip()
                                    # Normalize whitespace
                                    text_label = " ".join(text_label.split())
                                    
                                self.links.append(ExtractedLink(
                                    url=url,
                                    link_type=self._classify(url),
                                    page=page_num,
                                    label=text_label
                                ))
                except Exception as page_err:
                    logger.debug(f"Failed to extract links from page {page_num}: {page_err}")
        except Exception as e:
            logger.warning(f"PyMuPDF link extraction failed: {e}")
            
        # Strategy 2: If no links or very few links found, try regex fallback on raw bytes
        if len(self.links) < 2:
            self._extract_from_bytes(file_bytes)
            
        return self._deduplicate()
    
    def _extract_from_bytes(self, file_bytes: bytes):
        """Extract URLs directly from PDF bytes using regex as a fallback"""
        try:
            # Decode with error handling
            text = file_bytes.decode('utf-8', errors='ignore')
            
            # Find URLs in raw PDF content
            url_patterns = [
                # Standard URLs
                r'/URI\s*\((.*?)\)',  # PDF URI references
                r'https?://[^\s<>"\'\)\]]+',
                r'www\.[^\s<>"\'\)\]]+\.[a-zA-Z]{2,}',
                # Email
                r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}',
                # LinkedIn
                r'linkedin\.com/in/[^\s<>"\'\)\]]+',
                # GitHub
                r'github\.com/[^\s<>"\'\)\]]+',
            ]
            
            for pattern in url_patterns:
                matches = re.finditer(pattern, text, re.IGNORECASE)
                for match in matches:
                    url = match.group(0)
                    if url.startswith('/URI('):
                        url = url[5:-1]  # Strip /URI( and )
                    url = url.strip().rstrip(')')
                    
                    if url and len(url) > 5:
                        self.links.append(ExtractedLink(
                            url=url,
                            link_type=self._classify(url),
                            page=0,  # Unknown page from raw bytes
                            label=""
                        ))
        except Exception as e:
            logger.warning(f"Regex link extraction failed: {e}")
    
    def _classify(self, url: str) -> str:
        """Categorize the link"""
        url_lower = url.lower()
        if 'linkedin.com' in url_lower: return 'linkedin'
        if 'github.com' in url_lower: return 'github'
        if '@' in url or url.startswith('mailto:'): return 'email'
        if 'portfolio' in url_lower: return 'portfolio'
        return 'website'
    
    def _deduplicate(self) -> list[ExtractedLink]:
        """Remove duplicate links"""
        seen = set()
        unique = []
        for link in self.links:
            if link.url not in seen:
                seen.add(link.url)
                unique.append(link)
        return unique

    @staticmethod
    def extract_links(file_bytes: bytes) -> list[dict]:
        """Extract links - returns list of dicts"""
        extractor = PDFLinkExtractor()
        links = extractor.extract(file_bytes)
        return [
            {
                "url": l.url,
                "type": l.link_type,
                "page": l.page,
                "text": l.label
            }
            for l in links
        ]


# Bind module level helper for backwards compatibility
extract_links = PDFLinkExtractor.extract_links
