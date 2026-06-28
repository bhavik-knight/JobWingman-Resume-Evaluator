import io
from unittest.mock import patch, MagicMock
import pytest

@patch("app.routes.parse.converter")
@patch("app.routes.parse.extract_structured_from_markdown")
def test_parse_resume_success(mock_extract, mock_converter, client):
    # Setup mock converter
    mock_result = MagicMock()
    mock_doc = MagicMock()
    mock_doc.export_to_markdown.return_value = "# John Doe\nEmail: john@doe.com"
    mock_doc.export_to_text.return_value = "John Doe john@doe.com"
    mock_result.document = mock_doc
    mock_converter.convert.return_value = mock_result

    # Setup mock structured extraction output
    mock_structured = {
        "name": "John Doe",
        "email": "[john@doe.com](mailto:john@doe.com)",
        "phone": "123-456-7890",
        "linkedin": "",
        "github": "",
        "portfolio": "",
        "summary": ["Experienced software engineer"],
        "education": [{"school": "University of Science", "degree": "B.S. CS", "year": "2020"}],
        "experience": [{"company": "Tech Corp", "role": "Software Engineer", "duration": "2020 - Present", "project_focus": None, "description": ["Developed features"]}],
        "volunteer": [],
        "projects": [],
        "skills": [{"category": "Languages", "items": ["Python", "C++"]}]
    }
    mock_extract.return_value = mock_structured

    # Create dummy pdf file content
    file_content = b"%PDF-1.4 dummy pdf content"
    files = {"file": ("resume.pdf", io.BytesIO(file_content), "application/pdf")}

    response = client.post("/api/v1/parse", files=files)
    
    assert response.status_code == 200
    json_resp = response.json()
    assert json_resp["markdown"] == "# John Doe\nEmail: john@doe.com"
    assert json_resp["structured"]["name"] == "John Doe"
    assert json_resp["structured"]["email"] == "[john@doe.com](mailto:john@doe.com)"
    assert json_resp["structured"]["skills"][0]["category"] == "Languages"
    assert "Python" in json_resp["structured"]["skills"][0]["items"]


def test_parse_resume_unsupported_format(client):
    file_content = b"dummy text content"
    files = {"file": ("resume.invalid", io.BytesIO(file_content), "text/plain")}

    response = client.post("/api/v1/parse", files=files)
    assert response.status_code == 400
    assert "Unsupported file format" in response.json()["detail"]


@patch("app.routes.parse.converter")
def test_parse_resume_conversion_failure(mock_converter, client):
    # Force converter to raise an exception
    mock_converter.convert.side_effect = Exception("Docling conversion crash")

    file_content = b"%PDF-1.4 dummy content"
    files = {"file": ("resume.pdf", io.BytesIO(file_content), "application/pdf")}

    response = client.post("/api/v1/parse", files=files)
    assert response.status_code == 500
    assert "Parsing failure" in response.json()["detail"]


@patch("app.parsers.layout_segmenter.extract_clean_markdown")
@patch("app.parsers.link_extractor.extract_links")
def test_parse_resume_raw_success(mock_extract_links, mock_extract_markdown, client):
    mock_extract_markdown.return_value = "This is raw text on page."
    mock_extract_links.return_value = [
        {"url": "https://linkedin.com/in/test", "type": "linkedin", "page": 1, "text": "LinkedIn"}
    ]

    file_content = b"%PDF-1.4 dummy content"
    files = {"file": ("resume.pdf", io.BytesIO(file_content), "application/pdf")}

    response = client.post("/api/v1/parse-raw", files=files)
    assert response.status_code == 200
    json_resp = response.json()
    assert json_resp["rawText"] == "This is raw text on page."
    assert "markdown" not in json_resp
    assert len(json_resp["links"]) == 1
    assert json_resp["links"][0]["url"] == "https://linkedin.com/in/test"
    assert json_resp["links"][0]["text"] == "LinkedIn"
