import io
import logging
import os
from pathlib import Path
from dotenv import load_dotenv
import pymupdf

# Load environment variables
load_dotenv()

# Logger Configuration
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("jobwingman-resume-evaluator")

# LLM Configurations
LLM_API_URL = os.getenv("LLM_API_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL")
PARSING_MODEL = os.getenv("PARSING_MODEL", "qwen2.5:7b")
LLM_GENERATIVE_MODEL = os.getenv("LLM_GENERATIVE_MODEL")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
GOOGLE_API_URL = os.getenv("GOOGLE_API_URL") or os.getenv("JWM_GEMINI_API_URL") or "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent"
if GOOGLE_API_URL:
    GOOGLE_API_URL = GOOGLE_API_URL.strip('"').strip("'")

# Database Configurations
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@127.0.0.1:5432/jobwingman",
)
if "?" in DATABASE_URL:
    DATABASE_URL = DATABASE_URL.split("?")[0]

# Embedding Configurations
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")


class MockDocument:
    def __init__(self, text: str):
        self._text = text

    def export_to_markdown(self) -> str:
        return self._text

    def export_to_text(self) -> str:
        return self._text

    def iterate_items(self):
        return iter([])


class MockConversionResult:
    def __init__(self, doc: MockDocument):
        self.document = doc


class MockConverter:
    def convert(self, source: str) -> MockConversionResult:
        try:
            if isinstance(source, bytes):
                text = self._extract(source)
            elif Path(source).exists():
                file_bytes = Path(source).read_bytes()
                if source.lower().endswith(".pdf"):
                    text = self._extract(file_bytes)
                else:
                    text = file_bytes.decode("utf-8", errors="ignore")
            else:
                text = ""
        except Exception as e:
            logger.error(f"MockConverter conversion failure: {e}")
            text = ""
        return MockConversionResult(MockDocument(text))

    def _extract(self, file_bytes: bytes) -> str:
        try:
            doc = pymupdf.open(stream=file_bytes, filetype="pdf")
            extracted_lines = []
            for page in doc:
                try:
                    text = page.get_text()
                    if text:
                        for line in text.split("\n"):
                            clean_line = line.strip()
                            if clean_line:
                                extracted_lines.append(clean_line)
                except Exception as page_err:
                    logger.warning(f"Failed to extract page text: {page_err}")
            return "\n".join(extracted_lines)
        except Exception as e:
            logger.error(f"Failed to parse PDF with pymupdf: {e}")
            return ""


# Central Document Converter Instance using lightweight pypdf fallback
converter = MockConverter()
