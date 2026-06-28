# tests/test_extract.py
import pytest
from unittest.mock import patch, MagicMock


@patch("app.parsers.entity_tagger.extract_clean_entities")
@patch("app.parsers.entity_tagger.extract_clean_skills")
@patch("app.parsers.schema_validator.query_sub_loop")
def test_extract_structured_success(mock_query, mock_skills, mock_entities, client):
    # Mock stage 1
    mock_entities.return_value = {
        "NAME": ["Bhavik Bhagat"],
        "EMAIL": ["bhavik@smu.ca"],
        "PHONE": ["123-456-7890"],
    }
    mock_skills.return_value = ["Python", "FastAPI"]
    
    # Mock stage 2 LLM response
    mock_query.return_value = {
        "name": "Bhavik Bhagat",
        "email": "bhavik@smu.ca",
        "phone": "123-456-7890",
        "Summary": ["Experienced dev"],
        "ProfessionalExperience": [
            {
                "company": "Tech Company",
                "role": "Backend Engineer",
                "duration": "2020 - 2024",
                "description": ["Developed microservices"]
            }
        ],
        "VolunteerExperience": [],
        "Skills": [
            {
                "category": "Languages",
                "items": ["Python"]
            }
        ],
        "Education": [
            {
                "school": "SMU",
                "degree": "M.Sc.",
                "year": "2024"
            }
        ],
        "Projects": [
            {
                "title": "High-Dimensional Analysis",
                "context": "Python & Tableau",
                "accomplishment_statements": ["Built a Tableau dashboard for high-dimensional data"],
                "links": []
            }
        ],
        "AwardsWorkshops": ["Best project award"]
    }
    
    payload = {
        "rawText": "Bhavik Bhagat resume text...",
        "links": '[{"url": "https://public.tableau.com/app/profile/bhavik.knight/viz/HighDimensionalAnalysisofHighDemandProduct/AnalysisofHighDemandProduct", "type": "website", "page": 2, "text": "Dashboard"}]'
    }
    
    response = client.post("/api/v1/extract-structured", data=payload)
    assert response.status_code == 200
    json_resp = response.json()
    assert json_resp["name"] == "Bhavik Bhagat"
    assert json_resp["email"] == "bhavik@smu.ca"
    assert json_resp["seniority_level"] == "Mid-Level"  # 2020 - 2024 (4 years) => Mid-Level
    assert len(json_resp["Projects"]) == 1
    assert "tableau.com" in json_resp["Projects"][0]["links"][0]


@patch("app.parsers.entity_tagger.extract_clean_entities")
@patch("app.parsers.entity_tagger.extract_clean_skills")
@patch("app.parsers.schema_validator.query_sub_loop")
def test_extract_structured_coercion(mock_query, mock_skills, mock_entities, client):
    mock_entities.return_value = {}
    mock_skills.return_value = []
    
    # Mock Stage 2 LLM response with type-mismatched fields
    mock_query.return_value = {
        "name": "Bhavik Bhagat",
        "email": "bhavik@smu.ca",
        "phone": "123-456-7890",
        "Summary": "Single summary string instead of list",
        "ProfessionalExperience": [
            {
                "company": "Tech Company",
                "role": ["Director of Business Ops", "Systems Coordinator"],  # List instead of string
                "duration": "2020 - 2024",
                "description": "Single description string instead of list"
            }
        ],
        "VolunteerExperience": [],
        "Skills": [
            {
                "category": "Languages",
                "items": "Python"  # String instead of list
            }
        ],
        "Education": [
            {
                "school": "SMU",
                "degree": ["B.Sc.", "M.Sc."],
                "year": "2024"
            }
        ],
        "Projects": [],
        "AwardsWorkshops": "Best project award"
    }
    
    payload = {
        "rawText": "Bhavik Bhagat resume text...",
        "links": "[]"
    }
    
    response = client.post("/api/v1/extract-structured", data=payload)
    assert response.status_code == 200
    json_resp = response.json()
    assert json_resp["name"] == "Bhavik Bhagat"
    # Verifies list was coerced to string using ' / '
    assert json_resp["ProfessionalExperience"][0]["role"] == "Director of Business Ops / Systems Coordinator"
    # Verifies string was coerced to list of strings
    assert json_resp["Summary"] == ["Single summary string instead of list"]
    assert json_resp["ProfessionalExperience"][0]["description"] == ["Single description string instead of list"]
    assert json_resp["Skills"][0]["items"] == ["Python"]
    assert json_resp["Education"][0]["degree"] == "B.Sc. / M.Sc."
    assert json_resp["AwardsWorkshops"] == ["Best project award"]


@patch("app.parsers.entity_tagger.extract_clean_entities")
@patch("app.parsers.entity_tagger.extract_clean_skills")
@patch("app.parsers.schema_validator.query_sub_loop")
def test_extract_structured_dynamic_model(mock_query, mock_skills, mock_entities, client):
    mock_entities.return_value = {}
    mock_skills.return_value = []
    mock_query.return_value = {
        "name": "Bhavik Bhagat",
        "email": "bhavik@smu.ca",
        "phone": "123-456-7890",
    }
    
    payload = {
        "rawText": "Bhavik Bhagat resume text...",
        "links": "[]",
        "model_target": "my-custom-model:latest"
    }
    
    response = client.post("/api/v1/extract-structured", data=payload)
    assert response.status_code == 200
    mock_query.assert_called_once()
    kwargs = mock_query.call_args[1]
    assert kwargs["target_model"] == "my-custom-model:latest"
