import sys
import os
import json

# Add python-ml package path to sys.path
sys.path.append("/home/bhavik/Dropbox/edu/dal/build-it/python-ml")

from app.config import converter
from app.routes.helpers import extract_structured_from_markdown

def main():
    pdf_path = "/home/bhavik/Dropbox/edu/dal/build-it/python-ml/resume/Bhavik_Bhagat_2526_Dev_Resume.pdf"
    if not os.path.exists(pdf_path):
        print(f"Error: PDF path not found: {pdf_path}")
        return

    print("--- Converting PDF using Docling ---")
    result = converter.convert(pdf_path)
    doc = result.document
    markdown_content = doc.export_to_markdown()
    
    print("\n--- Running extract_structured_from_markdown ---")
    sections = []
    log_state = {}
    
    output = extract_structured_from_markdown(markdown_content, sections, log_state=log_state, doc=doc)
    
    print("\n--- Log State Info ---")
    print(f"Success: {log_state.get('is_success')}")
    if log_state.get("error_message"):
        print(f"Error Message: {log_state['error_message']}")

    print("\n--- Final Structured Resume Output ---")
    print(json.dumps(output, indent=2))

if __name__ == "__main__":
    main()
