# tests/test_extract.py
import pytest
from unittest.mock import patch, MagicMock


@patch("app.parsers.entity_tagger.extract_clean_entities")
@patch("app.parsers.entity_tagger.extract_clean_skills")
@patch("app.services.extraction.orchestrator.query_sub_loop")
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
        "summary": ["Experienced dev"],
        "ProfessionalExperience": [
            {
                "company": "Tech Company",
                "role": "Backend Engineer",
                "duration": "2020 - 2024",
                "description": ["Developed microservices"]
            }
        ],
        "experience": [
            {
                "company": "Tech Company",
                "role": "Backend Engineer",
                "duration": "2020 - 2024",
                "description": ["Developed microservices"]
            }
        ],
        "VolunteerExperience": [],
        "volunteer": [],
        "Skills": [
            {
                "category": "Languages",
                "items": ["Python"]
            }
        ],
        "skills": [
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
        "education": [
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
        "projects": [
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
@patch("app.services.extraction.orchestrator.query_sub_loop")
def test_extract_structured_coercion(mock_query, mock_skills, mock_entities, client):
    mock_entities.return_value = {}
    mock_skills.return_value = []
    
    # Mock Stage 2 LLM response with type-mismatched fields
    mock_query.return_value = {
        "name": "Bhavik Bhagat",
        "email": "bhavik@smu.ca",
        "phone": "123-456-7890",
        "Summary": "Single summary string instead of list",
        "summary": "Single summary string instead of list",
        "ProfessionalExperience": [
            {
                "company": "Tech Company",
                "role": ["Director of Business Ops", "Systems Coordinator"],  # List instead of string
                "duration": "2020 - 2024",
                "description": "Single description string instead of list"
            }
        ],
        "experience": [
            {
                "company": "Tech Company",
                "role": ["Director of Business Ops", "Systems Coordinator"],  # List instead of string
                "duration": "2020 - 2024",
                "description": "Single description string instead of list"
            }
        ],
        "VolunteerExperience": [],
        "volunteer": [],
        "Skills": [
            {
                "category": "Languages",
                "items": "Python"  # String instead of list
            }
        ],
        "skills": [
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
        "education": [
            {
                "school": "SMU",
                "degree": ["B.Sc.", "M.Sc."],
                "year": "2024"
            }
        ],
        "Projects": [],
        "projects": [],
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
    assert json_resp["AwardsWorkshops"] == [{"title": "Best project award", "date": "Not Specified", "description": []}]


@patch("app.parsers.entity_tagger.extract_clean_entities")
@patch("app.parsers.entity_tagger.extract_clean_skills")
@patch("app.services.extraction.orchestrator.query_sub_loop")
def test_extracurriculars_merged_into_volunteer(mock_query, mock_skills, mock_entities, client):
    mock_entities.return_value = {}
    mock_skills.return_value = []
    
    # We mock query_sub_loop to return different things for different sections.
    # Order of queries in extract_all:
    # 1. metadata
    # 2. professional_experience
    # 3. volunteer_experience
    # 4. skills
    # 5. education
    # 6. projects
    # 7. awards
    # 8. extracurriculars
    
    queries = {
        "metadata": {"name": "Bhavik Bhagat", "email": "bhavik@smu.ca"},
        "professional_experience": {"ProfessionalExperience": []},
        "volunteer_experience": {
            "VolunteerExperience": [
                {
                    "company": "NGO Team",
                    "role": "Volunteer Tutor",
                    "duration": "2020",
                    "description": ["Taught Python"]
                }
            ]
        },
        "skills": {"Skills": []},
        "education": {"Education": []},
        "projects": {"Projects": []},
        "awards": {"AwardsWorkshops": []},
        "extracurriculars": {
            "ExtraCurriculars": [
                {
                    "role": "Class Representative",
                    "organization": "Traditional Education",
                    "duration": "2019 - 2020",
                    "description": ["Acted as a liaison between students and faculty"]
                }
            ]
        }
    }
    
    def side_effect(prompt, text, section_key, *args, **kwargs):
        return queries.get(section_key, {})
        
    mock_query.side_effect = side_effect
    
    payload = {
        "rawText": "Bhavik Bhagat resume text...",
        "links": "[]"
    }
    
    response = client.post("/api/v1/extract-structured", data=payload)
    assert response.status_code == 200
    json_resp = response.json()
    
    # ExtraCurriculars should be returned as empty list
    assert json_resp["ExtraCurriculars"] == []
    
    # Both NGO Team and Traditional Education should be in VolunteerExperience
    vol_exp = json_resp["VolunteerExperience"]
    assert len(vol_exp) == 2
    
    # Check details of merged item
    tutor_item = next(x for x in vol_exp if x["company"] == "NGO Team")
    class_rep_item = next(x for x in vol_exp if x["company"] == "Traditional Education")
    
    assert tutor_item["role"] == "Volunteer Tutor"
    assert class_rep_item["role"] == "Class Representative"
    assert class_rep_item["description"] == ["Acted as a liaison between students and faculty"]




