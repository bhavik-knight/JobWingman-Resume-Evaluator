import io
import json
from unittest.mock import patch, MagicMock
import pytest

@pytest.fixture
def mock_upload_file():
    return ("resume.pdf", io.BytesIO(b"%PDF-1.4 dummy pdf"), "application/pdf")


@patch("app.routes.evaluate.converter")
@patch("app.routes.evaluate.extract_structured_from_markdown")
@patch("app.routes.evaluate.run_scoring_evaluation")
def test_evaluate_resume_success(mock_run_scoring, mock_extract, mock_converter, mock_upload_file, client):
    # Setup mock converter
    mock_result = MagicMock()
    mock_doc = MagicMock()
    mock_doc.export_to_markdown.return_value = "# John Doe"
    mock_result.document = mock_doc
    mock_converter.convert.return_value = mock_result

    # Setup mock structured extraction
    mock_extract.return_value = {
        "name": "John Doe",
        "email": "[john@doe.com](mailto:john@doe.com)",
        "phone": "123-456-7890",
        "linkedin": "",
        "github": "",
        "portfolio": "",
        "summary": ["Summary line"],
        "education": [{"school": "University of Science", "degree": "B.S. CS", "year": "2020"}],
        "experience": [{"company": "Tech Corp", "role": "Software Engineer", "duration": "2020 - Present", "project_focus": None, "description": ["Developed features"]}],
        "volunteer": [],
        "projects": [],
        "skills": [{"category": "Languages", "items": ["Python"]}]
    }

    # Setup mock scoring evaluation response
    mock_run_scoring.return_value = {
        "match_score": 85,
        "summary_analysis": "Excellent candidate profile.",
        "missing_keywords": [{"category": "Frameworks", "skills": ["FastAPI"]}],
        "tailoring_recommendations": ["Highlight FastAPI projects."]
    }

    # Form payload
    data = {
        "position": "Software Engineer",
        "company": "FastAPI Inc",
        "job_description": "We need a Python developer with FastAPI experience.",
        "job_posting_date": "2026-06-22T00:00:00Z",
        "deadline": "2026-07-22T00:00:00Z",
        "referral_name": "Jane Smith",
        "referral_email": "jane@fastapi.com"
    }

    response = client.post(
        "/api/v1/evaluate",
        data=data,
        files={"file": mock_upload_file}
    )

    assert response.status_code == 200
    resp_json = response.json()
    assert resp_json["job_metadata"]["position"] == "Software Engineer"
    assert resp_json["job_metadata"]["company"] == "FastAPI Inc"
    assert resp_json["job_metadata"]["job_posting_date"].startswith("2026-06-22")
    assert resp_json["job_metadata"]["deadline"].startswith("2026-07-22")
    assert resp_json["job_metadata"]["referral"]["name"] == "Jane Smith"
    assert resp_json["job_metadata"]["referral"]["email"] == "jane@fastapi.com"
    
    assert resp_json["evaluation_metrics"]["match_score"] == 85
    assert resp_json["evaluation_metrics"]["summary_analysis"] == "Excellent candidate profile."
    assert resp_json["evaluation_metrics"]["missing_keywords"][0]["category"] == "Frameworks"


@patch("app.routes.evaluate.converter")
@patch("app.routes.evaluate.extract_structured_from_markdown")
@patch("app.routes.evaluate.run_scoring_evaluation")
def test_evaluate_resume_invalid_posting_date(mock_run_scoring, mock_extract, mock_converter, mock_upload_file, client):
    # Setup mock converter
    mock_result = MagicMock()
    mock_doc = MagicMock()
    mock_doc.export_to_markdown.return_value = "# John Doe"
    mock_result.document = mock_doc
    mock_converter.convert.return_value = mock_result

    # Setup mock structured extraction
    mock_extract.return_value = {
        "name": "John Doe",
        "email": "[john@doe.com](mailto:john@doe.com)",
        "phone": "123-456-7890",
        "linkedin": "",
        "github": "",
        "portfolio": "",
        "summary": ["Summary line"],
        "education": [],
        "experience": [],
        "volunteer": [],
        "projects": [],
        "skills": []
    }

    # Setup mock scoring evaluation response
    mock_run_scoring.return_value = {
        "match_score": 85,
        "summary_analysis": "Excellent candidate profile.",
        "missing_keywords": [],
        "tailoring_recommendations": []
    }

    data = {
        "position": "Software Engineer",
        "company": "FastAPI Inc",
        "job_description": "JD text",
        "job_posting_date": "not-a-date",
    }

    response = client.post(
        "/api/v1/evaluate",
        data=data,
        files={"file": mock_upload_file}
    )
    assert response.status_code == 200
    assert response.json()["job_metadata"]["job_posting_date"] == "not-a-date"


@patch("app.routes.evaluate.converter")
@patch("app.routes.evaluate.extract_structured_from_markdown")
@patch("app.routes.evaluate.run_scoring_evaluation")
def test_evaluate_resume_invalid_deadline(mock_run_scoring, mock_extract, mock_converter, mock_upload_file, client):
    # Setup mock converter
    mock_result = MagicMock()
    mock_doc = MagicMock()
    mock_doc.export_to_markdown.return_value = "# John Doe"
    mock_result.document = mock_doc
    mock_converter.convert.return_value = mock_result

    # Setup mock structured extraction
    mock_extract.return_value = {
        "name": "John Doe",
        "email": "[john@doe.com](mailto:john@doe.com)",
        "phone": "123-456-7890",
        "linkedin": "",
        "github": "",
        "portfolio": "",
        "summary": ["Summary line"],
        "education": [],
        "experience": [],
        "volunteer": [],
        "projects": [],
        "skills": []
    }

    # Setup mock scoring evaluation response
    mock_run_scoring.return_value = {
        "match_score": 85,
        "summary_analysis": "Excellent candidate profile.",
        "missing_keywords": [],
        "tailoring_recommendations": []
    }

    data = {
        "position": "Software Engineer",
        "company": "FastAPI Inc",
        "job_description": "JD text",
        "job_posting_date": "2026-06-22T00:00:00Z",
        "deadline": "not-a-date"
    }

    response = client.post(
        "/api/v1/evaluate",
        data=data,
        files={"file": mock_upload_file}
    )
    assert response.status_code == 200
    assert response.json()["job_metadata"]["deadline"] == "not-a-date"


@patch("app.routes.evaluate.converter")
@patch("app.routes.evaluate.extract_structured_from_markdown")
@patch("app.routes.evaluate.run_scoring_evaluation")
def test_evaluate_resume_llm_failure_fallback(mock_run_scoring, mock_extract, mock_converter, mock_upload_file, client):
    # Setup mock converter
    mock_result = MagicMock()
    mock_doc = MagicMock()
    mock_doc.export_to_markdown.return_value = "# John Doe"
    mock_result.document = mock_doc
    mock_converter.convert.return_value = mock_result

    # Setup mock structured extraction
    mock_extract.return_value = {
        "name": "John Doe",
        "email": "[john@doe.com](mailto:john@doe.com)",
        "phone": "123-456-7890",
        "linkedin": "",
        "github": "",
        "portfolio": "",
        "summary": [],
        "education": [],
        "experience": [],
        "volunteer": [],
        "projects": [],
        "skills": []
    }

    # Simulate scoring loop timeout/failure
    mock_run_scoring.side_effect = Exception("Connection timed out")

    data = {
        "position": "Software Engineer",
        "company": "FastAPI Inc",
        "job_description": "JD text",
        "job_posting_date": "2026-06-22T00:00:00Z",
    }

    response = client.post(
        "/api/v1/evaluate",
        data=data,
        files={"file": mock_upload_file}
    )

    assert response.status_code == 200
    resp_json = response.json()
    # Should fallback to default score 50 and fallback message
    assert resp_json["evaluation_metrics"]["match_score"] == 50
    assert "Failed to generate alignment analysis" in resp_json["evaluation_metrics"]["summary_analysis"]


@patch("app.routes.evaluate.compute_job_alignment")
def test_evaluate_json_success(mock_alignment, client):
    mock_alignment.return_value = {
        "match_score": 85,
        "hard_skills_score": 40,
        "seniority_fit_score": 20,
        "project_complexity_score": 15,
        "metric_density_score": 10,
        "seniority_alignment": {"matched": True, "reason": "Looks good"},
        "core_skill_gaps": ["Go"],
        "matched_strengths": ["Python"],
        "analytical_summary": "Great fit"
    }

    payload = {
        "resume_data": {
            "name": "Bhavik Bhagat",
            "skills": [{"category": "Languages", "items": ["Python"]}]
        },
        "job_description": "Looking for Python and Go developer"
    }

    response = client.post(
        "/api/v1/evaluate",
        json=payload
    )

    assert response.status_code == 200
    resp_json = response.json()
    assert resp_json["match_score"] == 85
    assert resp_json["hard_skills_score"] == 40
    assert resp_json["seniority_fit_score"] == 20
    assert resp_json["project_complexity_score"] == 15
    assert resp_json["metric_density_score"] == 10
    assert resp_json["seniority_alignment"]["matched"] is True
    assert resp_json["seniority_alignment"]["reason"] == "Looks good"
    assert resp_json["core_skill_gaps"] == ["Go"]
    assert resp_json["matched_strengths"] == ["Python"]
    assert resp_json["analytical_summary"] == "Great fit"
