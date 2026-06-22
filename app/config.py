import logging
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

# Logger Configuration
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("python-ml")

# LLM Configurations
LLM_API_URL = os.getenv("LLM_API_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "llama3.1:8b")

# Configure pipeline options to disable visual VLM/OCR to save memory
pipeline_options = PdfPipelineOptions()
pipeline_options.do_ocr = False
pipeline_options.do_table_structure = False
pipeline_options.do_code_enrichment = False
pipeline_options.do_formula_enrichment = False
pipeline_options.do_picture_classification = False
pipeline_options.do_picture_description = False

# Central Document Converter Instance (Singleton using standard Docling parser in lightweight mode)
converter = DocumentConverter(
    format_options={
        InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)
    }
)
