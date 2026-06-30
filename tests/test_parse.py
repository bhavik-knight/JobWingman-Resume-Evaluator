import io
from unittest.mock import patch, MagicMock
import pytest

from app.models.extraction import ExtractStructuredResponse

@patch("app.parsers.layout_segmenter.extract_clean_markdown")
@patch("app.services.extraction.link_extractor.extract_links")
@patch("app.api.v1.parse.extract_resume_pipeline")
def test_parse_resume_success(mock_extract_pipeline, mock_extract_links, mock_extract_md, client):
    # Setup mocks
    mock_extract_md.return_value = "# John Doe\nEmail: john@doe.com"
    mock_extract_links.return_value = [
        {"url": "https://linkedin.com/in/johndoe", "type": "linkedin", "page": 1, "text": "LinkedIn"}
    ]
    
    mock_response = ExtractStructuredResponse(
        name="John Doe",
        email="john@doe.com",
        phone="123-456-7890",
        linkedin="",
        github="",
        portfolio="",
        Summary=["Experienced software engineer"],
        ProfessionalExperience=[
            {"company": "Tech Corp", "role": "Software Engineer", "duration": "2020 - Present", "project_focus": None, "description": ["Developed features"]}
        ],
        VolunteerExperience=[],
        Education=[
            {"school": "University of Science", "degree": "B.S. CS", "year": "2020"}
        ],
        Projects=[],
        Skills=[
            {"category": "Languages", "items": ["Python", "C++"]}
        ],
        AwardsWorkshops=[],
        seniority_level="Junior"
    )
    mock_extract_pipeline.return_value = mock_response.model_dump()

    # Create dummy pdf file content
    file_content = b"%PDF-1.4 dummy pdf content"
    files = {"file": ("resume.pdf", io.BytesIO(file_content), "application/pdf")}

    response = client.post("/api/v1/parse", files=files)
    
    assert response.status_code == 200
    json_resp = response.json()
    assert json_resp["name"] == "John Doe"
    assert json_resp["email"] == "john@doe.com"
    assert json_resp["Skills"][0]["category"] == "Languages"
    assert "Python" in json_resp["Skills"][0]["items"]


def test_parse_resume_unsupported_format(client):
    file_content = b"dummy text content"
    files = {"file": ("resume.invalid", io.BytesIO(file_content), "text/plain")}

    response = client.post("/api/v1/parse", files=files)
    assert response.status_code == 400
    assert "Unsupported file format" in response.json()["detail"]


@patch("app.parsers.layout_segmenter.extract_clean_markdown")
def test_parse_resume_conversion_failure(mock_extract_md, client):
    mock_extract_md.side_effect = Exception("Layout extraction crash")

    file_content = b"%PDF-1.4 dummy content"
    files = {"file": ("resume.pdf", io.BytesIO(file_content), "application/pdf")}

    response = client.post("/api/v1/parse", files=files)
    assert response.status_code == 422
    assert "Text extraction failed" in response.json()["detail"]


@patch("app.parsers.layout_segmenter.extract_clean_markdown")
@patch("app.services.extraction.link_extractor.extract_links")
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
