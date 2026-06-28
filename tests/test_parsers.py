from app.parsers import (
    clean_duration,
    clean_social_placeholder,
    preprocess_scrambled_layout,
    segment_markdown,
    run_scoring_evaluation,
)

def test_parsers_direct_import():
    assert clean_duration("2020 - Present") == "2020 - Present"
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

