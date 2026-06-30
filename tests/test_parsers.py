from app.parsers import (
    clean_duration,
    clean_social_placeholder,
    preprocess_scrambled_layout,
    segment_markdown,
    run_scoring_evaluation,
)


def test_parsers_direct_import():
    assert clean_duration("2020 - Present") == "2020 - Present"
    assert clean_duration(["2020 - Present"]) == "2020 - Present"
    assert clean_duration([]) == "Not Specified"
    assert clean_duration(1234) == "1234"
    assert clean_duration(12) == "Not Specified"
    assert clean_social_placeholder("Linkedin") == "[linkedin.com/in/bhavik-bhagat](https://linkedin.com/in/bhavik-bhagat)"
    
    # Test scrambled layout preprocessing
    scrambled = """## Education
## Projects

| University | Degree | Year |
|---|---|---|
| Saint Mary's University | M.Sc. | 2024 |

Some other text
"""
    preprocessed = preprocess_scrambled_layout(scrambled)
    assert "| Saint Mary's University | M.Sc. | 2024 |" in preprocessed
    
    # Test segmentation
    segmented = segment_markdown("# John Doe\njohn@doe.com\n\n## Skills\nFastAPI")
    assert "john@doe.com" in segmented["metadata_str"]
    assert "FastAPI" in segmented["skills_str"]


def test_run_scoring_evaluation(monkeypatch):
    called_model = None
    called_system = None
    
    class MockResponse:
        status_code = 200
        def json(self):
            return {
                "response": '{"match_score": 75, "summary_analysis": "Good match", "missing_keywords": [], "tailoring_recommendations": [], "suggestions": []}'
            }
            
    def mock_post(self, url, json, **kwargs):
        nonlocal called_model, called_system
        called_model = json.get("model")
        called_system = json.get("system")
        return MockResponse()
        
    import httpx
    monkeypatch.setattr(httpx.Client, "post", mock_post)
    
    res = run_scoring_evaluation(
        {
            "name": "Jane Doe",
            "skills": [
                {"category": "Languages", "items": ["SQL"]}
            ]
        },
        "Software Engineer",
        "Acme",
        "SQL developer needed",
        llm_api_url="http://mock-api"
    )
    
    assert res["match_score"] == 75
    assert called_model == "qwen3-coder:latest"
    assert "technical recruiter" in called_system.lower()
    assert "match_score" in called_system.lower()


def test_run_scoring_evaluation_gemini(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-google-key")
    called_url = None
    called_headers = None
    called_json = None
    
    class MockResponse:
        status_code = 200
        def json(self):
            return {
                "candidates": [{
                    "content": {
                        "parts": [{
                            "text": '{"match_score": 90, "summary_analysis": "Excellent match", "missing_keywords": [], "tailoring_recommendations": [], "suggestions": []}'
                        }]
                    }
                }]
            }
            
    def mock_post(self, url, json, headers, **kwargs):
        nonlocal called_url, called_headers, called_json
        called_url = url
        called_headers = headers
        called_json = json
        return MockResponse()
        
    import httpx
    monkeypatch.setattr(httpx.Client, "post", mock_post)
    
    res = run_scoring_evaluation(
        {
            "name": "Jane Doe",
            "skills": [
                {"category": "Languages", "items": ["SQL"]}
            ]
        },
        "Software Engineer",
        "Acme",
        "SQL developer needed",
        model_provider="gemini"
    )
    
    assert res["match_score"] == 90
    assert "key=test-google-key" in called_url or called_headers.get("X-goog-api-key") == "test-google-key"


def test_extract_clean_entities_and_skills():
    from app.parsers.entity_tagger import extract_clean_entities, extract_clean_skills
    
    # Test extract_clean_skills
    skills = extract_clean_skills("Some skill text")
    assert skills == []
    
    # Test extract_clean_entities
    entities = extract_clean_entities("Some metadata text")
    assert entities == {}


def test_extract_clean_markdown_annotations(monkeypatch):
    import pymupdf
    
    class MockPage:
        def get_text(self):
            return "This is some body text on the page."
            
        def get_links(self):
            return [{"uri": "https://github.com/test-user"}]
            
    class MockDoc:
        def __init__(self, *args, **kwargs):
            pass
            
        def __iter__(self):
            return iter([MockPage()])
            
    monkeypatch.setattr(pymupdf, "open", lambda *args, **kwargs: MockDoc())
    
    from app.parsers.layout_segmenter import extract_clean_markdown
    
    res = extract_clean_markdown(b"dummy pdf content")
    assert "This is some body text on the page." in res
    assert "https://github.com/test-user" in res


def test_extract_structured_from_markdown_links(monkeypatch):
    from app.parsers.schema_validator import extract_structured_from_markdown
    from unittest.mock import patch
    
    
    with patch("app.services.extraction.orchestrator.query_sub_loop") as mock_query:
        mock_query.side_effect = [
            {"name": "Bhavik Bhagat", "email": ""},  # 1. metadata
            {"ProfessionalExperience": []},          # 2. professional_experience
            {"VolunteerExperience": []},             # 3. volunteer_experience
            {"skills": []},                          # 4. skills
            {"education": []},                       # 5. education
            {"Projects": []},                        # 6. projects
            {"AwardsWorkshops": []},                 # 7. awards
            {"ExtraCurriculars": []},                 # 8. extracurriculars
            {}                                       # 9. arbitrator
        ]
        
        raw_markdown = """
# Bhavik Bhagat
Here are some links:
mailto: bhavik.kantilal.bhagat@smu.ca
https://linkedin.com/in/bhavikbhagat
https://github.com/bhavik-knight
https://bhavikbhagat.netlify.app
        """
        
        res = extract_structured_from_markdown(raw_markdown)
        assert res["email"] == "bhavik.kantilal.bhagat@smu.ca"
        assert res["linkedin"] == "[LinkedIn](https://linkedin.com/in/bhavikbhagat)"
        assert res["github"] == "[GitHub](https://github.com/bhavik-knight)"
        assert res["portfolio"] == "[Portfolio](https://bhavikbhagat.netlify.app)"


def test_awards_and_extracurriculars_empty_defaults():
    from app.parsers.schema_validator import extract_structured_from_markdown
    from unittest.mock import patch
    
    with patch("app.services.extraction.orchestrator.query_sub_loop") as mock_query:
        mock_query.side_effect = [
            {"name": "Test Candidate", "email": ""}, # 1. metadata
            {"ProfessionalExperience": []},          # 2. professional_experience
            {"VolunteerExperience": []},             # 3. volunteer_experience
            {"skills": []},                          # 4. skills
            {"education": []},                       # 5. education
            {"Projects": []},                        # 6. projects
            {"AwardsWorkshops": []},                 # 7. awards
            {"ExtraCurriculars": []},                 # 8. extracurriculars
            {}                                       # 9. arbitrator
        ]
        
        res = extract_structured_from_markdown("# Test Candidate")
        assert "AwardsWorkshops" in res
        assert "ExtraCurriculars" in res
        assert res["AwardsWorkshops"] == []
        assert res["ExtraCurriculars"] == []


def test_clean_hallucinated_links_from_fields():
    from app.services.extraction.utils import clean_hallucinated_links_from_fields

    mock_data = {
        "Summary": [
            "Experienced with [PowerBI](https://www.powerbi.com) and RAG.",
            "Strong team lead."
        ],
        "VolunteerExperience": [
            {
                "company": "Not Specified",
                "role": "Class Rep",
                "description": [
                    "[Assisted faculty](https://www.edx.org/)",
                    "Worked with [MIT](https://www.mit.edu) curriculum."
                ]
            }
        ]
    }

    verified_links = [
        {"url": "https://www.powerbi.com", "text": "PowerBI"},
        {"url": "https://www.mit.edu", "text": "MIT"}
    ]

    cleaned = clean_hallucinated_links_from_fields(mock_data, verified_links)

    # PowerBI and MIT are verified, so they should remain as markdown links
    assert "https://www.powerbi.com" in cleaned["Summary"][0]
    assert "https://www.mit.edu" in cleaned["VolunteerExperience"][0]["description"][1]

    # edX is not verified, so it should be stripped to its label text
    assert cleaned["VolunteerExperience"][0]["description"][0] == "Assisted faculty"


def test_sanitize_extracted_data():
    from app.parsers.schema_validator import sanitize_extracted_data

    mock_data = {
        "phone": "+1 (902) - 338 - 0682",
        "skills": [
            {
                "category": "Languages",
                "items": [
                    "Python", "##java", "C++", "a",
                    "enhancing and streamlining software and hardware solutions",
                    "creating web apps"
                ]
            }
        ],
        "experience": [
            {
                "company": "Tech Corp",
                "role": "Engineer",
                "duration": "2020 - 2022",
                "description": ["Code", "Test"]
            },
            {
                "company": "Tech Corp",
                "role": "Engineer",
                "duration": "2020 - 2022",
                "description": ["Code", "Test"]
            }
        ],
        "volunteer": [
            {
                "company": "Charity",
                "role": "Volunteer",
                "duration": "2021",
                "description": []
            },
            {
                "company": "Not Specified",
                "role": "Not Specified",
                "duration": "Not Specified",
                "description": []
            }
        ],
        "projects": [
            {
                "title": "Project A",
                "context": "Not Specified",
                "accomplishment_statements": ["Did stuff"],
                "links": [
                    "https://github.com/foo",
                    "[GitHub](https://github.com/foo)",
                    "[High-Dimensional Analysis](https://github.com/foo)"
                ]
            }
        ],
        "education": [
            {
                "school": "Uni A",
                "degree": "B.Sc.",
                "year": "2020"
            },
            {
                "school": "Uni B",
                "degree": "Not Specified",
                "year": "2021"
            },
            {
                "school": "Uni C",
                "degree": "M.Sc.",
                "year": "338"
            },
            {
                "school": "Uni D",
                "degree": None,
                "year": "2022"
            }
        ]
    }

    sanitized = sanitize_extracted_data(mock_data)

    # Check phone formatting
    assert sanitized["phone"] == "+1(902)-338-0682"

    # Check skills token soup removal & languages filtering
    assert sanitized["skills"][0]["items"] == ["Python", "C++"]

    # Check experience deduplication
    assert len(sanitized["experience"]) == 1

    # Check volunteer "Not Specified" dropped because a valid match exists
    assert len(sanitized["volunteer"]) == 1
    assert sanitized["volunteer"][0]["company"] == "Charity"

    # Check projects link deduplication (best markdown)
    assert sanitized["projects"][0]["links"] == ["[High-Dimensional Analysis](https://github.com/foo)"]

    # Check projects context normalization
    assert sanitized["projects"][0]["context"] is None

    # Check education filtering (Uni B, Uni C, Uni D dropped)
    assert len(sanitized["education"]) == 1
    assert sanitized["education"][0]["school"] == "Uni A"


def test_aligned_extract_resume_pipeline_newlines(monkeypatch):
    import app.services.extraction.orchestrator as orch
    import app.parsers.schema_validator as sv
    
    received_text = None
    def mock_original(text, links, primary_model="qwen2.5:7b"):
        nonlocal received_text
        received_text = text
        return {}
        
    monkeypatch.setattr(sv, "original_extract_resume_pipeline", mock_original)
    
    orch.extract_resume_pipeline("Line 1\r\nLine 2\rLine 3", [])
    assert received_text == "Line 1\nLine 2\nLine 3"


