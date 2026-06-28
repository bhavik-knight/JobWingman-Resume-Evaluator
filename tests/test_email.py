from unittest.mock import patch
import pytest

@pytest.fixture
def mock_email_payload():
    return {
        "resume": "John Doe is a Python developer.",
        "jobDescription": "Looking for Python developer with FastAPI.",
        "company": "Test Company",
        "title": "Software Engineer"
    }


@patch("app.routes.email.query_llm")
def test_generate_email_success(mock_query, mock_email_payload, client):
    # Setup mock LLM response
    mock_query.return_value = "Subject: Hello World!\n\nThis is a follow-up email from John Doe."

    response = client.post("/api/v1/generate-email", json=mock_email_payload)
    
    assert response.status_code == 200
    json_resp = response.json()
    assert json_resp["subject"] == "Hello World!"
    assert json_resp["body"] == "This is a follow-up email from John Doe."


@patch("app.routes.email.query_llm")
def test_generate_email_success_no_subject_header(mock_query, mock_email_payload, client):
    # Setup mock LLM response without Subject: header
    mock_query.return_value = "This is a follow-up email body."

    response = client.post("/api/v1/generate-email", json=mock_email_payload)
    
    assert response.status_code == 200
    json_resp = response.json()
    assert json_resp["subject"] == "Following up: Software Engineer application at Test Company"
    assert json_resp["body"] == "This is a follow-up email body."


@patch("app.routes.email.query_llm")
def test_generate_email_fallback(mock_query, mock_email_payload, client):
    # Setup mock LLM to return None (error/timeout)
    mock_query.return_value = None

    response = client.post("/api/v1/generate-email", json=mock_email_payload)
    
    assert response.status_code == 200
    json_resp = response.json()
    # Should use local fallback generator
    assert "Follow up: Software Engineer application at Test Company" in json_resp["subject"]
    assert "Hi Test Company Recruitment Team" in json_resp["body"]
    assert "John Doe" in json_resp["body"]
