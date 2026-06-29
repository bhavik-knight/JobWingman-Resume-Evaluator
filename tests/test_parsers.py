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
        {"name": "Jane Doe"},
        "Software Engineer",
        "Acme",
        "Python developer needed",
        llm_api_url="http://mock-api"
    )
    
    assert res["match_score"] == 75
    assert called_model == "llama3.1:8b"
    assert "SCORING CONSTRAINTS" in called_system
    assert "Do not default or anchor to 82%" in called_system


def test_extract_clean_entities_and_skills(monkeypatch):
    called_chunks = []
    
    # Reset lazy-loaded caches to prevent state pollution from other tests
    import app.parsers.entity_tagger
    monkeypatch.setattr(app.parsers.entity_tagger, "_ner_pipeline", None)
    monkeypatch.setattr(app.parsers.entity_tagger, "_skill_pipeline", None)
    
    def mock_get_pipeline(model_name, task="ner"):
        def pipe(chunk_text, *args, **kwargs):
            called_chunks.append(chunk_text)
            if "skill" in model_name:
                return [
                    {"entity": "B-SKILL", "word": "Python"},
                    {"entity_group": "I-SKILL", "word": "FastAPI"},
                ]
            else:
                return [
                    {"entity_group": "NAME", "word": "John Doe"},
                    {"entity": "B-EMAIL", "word": "john@doe.com"},
                ]
        return pipe

    monkeypatch.setattr("app.parsers.entity_tagger.get_pipeline", mock_get_pipeline)
    
    # Import inside the test to use the monkeypatched module variables
    from app.parsers.entity_tagger import extract_clean_entities, extract_clean_skills, chunk_text
    
    # Test chunking helper
    text = "word " * 400
    chunks = chunk_text(text, max_words=300, overlap=50)
    assert len(chunks) == 2
    
    # Test extract_clean_skills
    skills = extract_clean_skills("Some skill text")
    assert "Python" in skills
    assert "FastAPI" in skills
    
    # Test extract_clean_entities
    entities = extract_clean_entities("Some metadata text")
    assert entities["NAME"] == ["John Doe"]
    assert entities["EMAIL"] == ["john@doe.com"]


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
    
    monkeypatch.setattr("app.parsers.schema_validator.extract_clean_entities", lambda text: {})
    monkeypatch.setattr("app.parsers.schema_validator.extract_clean_skills", lambda text: [])
    
    with patch("app.parsers.schema_validator.query_sub_loop") as mock_query:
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
    
    with patch("app.parsers.schema_validator.query_sub_loop") as mock_query:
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
    from app.extractor.utils import clean_hallucinated_links_from_fields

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


