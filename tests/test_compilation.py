from unittest.mock import patch, MagicMock
import pytest

@pytest.fixture
def mock_resume_payload():
    return {
        "name": "John Doe",
        "email": "john@doe.com",
        "phone": "123-456-7890",
        "summary": ["Experienced software engineer"],
        "education": [{"school": "University of Science", "degree": "B.S. CS", "year": "2020"}],
        "experience": [{"company": "Tech Corp", "role": "Software Engineer", "duration": "2020 - Present", "description": ["Developed features"]}],
        "volunteer": [],
        "projects": [{"title": "Portfolio Web", "context": "Personal Project", "bullets": ["Built website"]}],
        "skills": [{"category": "Languages", "items": ["Python", "C++"]}]
    }


@patch("app.routes.compilation.shutil.which")
@patch("app.routes.compilation.subprocess.Popen")
@patch("app.routes.compilation.Path.exists")
def test_compile_typst_success(mock_exists, mock_popen, mock_which, mock_resume_payload, client):
    # Setup mocks
    mock_which.return_value = "/usr/local/bin/typst"
    mock_exists.return_value = True  # Mock template file exists

    mock_process = MagicMock()
    mock_process.communicate.return_value = (b"%PDF-1.4 mock pdf binary bytes", b"")
    mock_process.returncode = 0
    mock_popen.return_value = mock_process

    response = client.post("/api/v1/compile-typst", json=mock_resume_payload)
    
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content == b"%PDF-1.4 mock pdf binary bytes"


@patch("app.routes.compilation.shutil.which")
def test_compile_typst_missing_binary(mock_which, mock_resume_payload, client):
    # Typst not found on system
    mock_which.return_value = None

    with patch("app.routes.compilation.Path.exists") as mock_exists:
        mock_exists.return_value = False  # Home directory also doesn't contain it

        response = client.post("/api/v1/compile-typst", json=mock_resume_payload)
        assert response.status_code == 500
        assert "Typst CLI compiler not found" in response.json()["detail"]


@patch("app.routes.compilation.shutil.which")
@patch("app.routes.compilation.subprocess.Popen")
@patch("app.routes.compilation.Path.exists")
def test_compile_typst_failure(mock_exists, mock_popen, mock_which, mock_resume_payload, client):
    # Setup mocks for failed compilation
    mock_which.return_value = "/usr/local/bin/typst"
    mock_exists.return_value = True

    mock_process = MagicMock()
    mock_process.communicate.return_value = (b"", b"Error: Typst failed on line 12")
    mock_process.returncode = 1
    mock_popen.return_value = mock_process

    response = client.post("/api/v1/compile-typst", json=mock_resume_payload)
    assert response.status_code == 500
    assert "Typst compilation failed" in response.json()["detail"]
