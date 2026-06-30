from app.api.v1.helpers import (
    clean_duration,
    segment_markdown,
    preprocess_scrambled_layout,
    fallback_resume_parse,
)

def test_clean_duration():
    # Valid date timelines
    assert clean_duration("Sept 2021 - Present") == "Sept 2021 - Present"
    assert clean_duration("2020 - 2022") == "2020 - 2022"
    assert clean_duration("09/2019 to current") == "09/2019 to current"
    
    # Missing duration
    assert clean_duration(None) == "Not Specified"
    assert clean_duration("") == "Not Specified"
    
    # Contaminated / too long text
    assert clean_duration("This is a very long description of work duration that exceeds maximum allowed words") == "Not Specified"
    assert clean_duration("Line 1\nLine 2") == "Not Specified"
    
    # No date patterns found
    assert clean_duration("Summer time duration") == "Not Specified"


def test_segment_markdown():
    markdown = """# John Doe
Email: john@doe.com

## Summary
Experienced software engineer.

## Education
Saint Mary's University - Master of Science

## Experience
Software Engineer at Tech Corp (2020 - Present)
- Developed APIs

## Projects
Personal Website
- Built with React

## Skills
Python, Javascript, FastAPI

## Volunteer
Community coding mentor"""
    
    segmented = segment_markdown(markdown)
    
    assert "john@doe.com" in segmented["metadata_str"]
    assert "Experienced software engineer" in segmented["metadata_str"]
    assert "Saint Mary's University" in segmented["education_str"]
    assert "Tech Corp" in segmented["experience_str"]
    assert "Personal Website" in segmented["projects_str"]
    assert "FastAPI" in segmented["skills_str"]
    assert "Community coding mentor" in segmented["volunteer_str"]


def test_preprocess_scrambled_layout():
    # Normal markdown - no change
    normal = "# Education\nSaint Mary's University\n# Projects\nMy project"
    assert preprocess_scrambled_layout(normal) == normal
    
    # Scrambled layout with a table immediately after education
    scrambled = """## Education
## Projects

| University | Degree | Year |
|---|---|---|
| Saint Mary's University | M.Sc. | 2024 |

Some other text
"""
    preprocessed = preprocess_scrambled_layout(scrambled)
    assert "| Saint Mary's University | M.Sc. | 2024 |" in preprocessed
    # Check that table moved after Education and before Projects
    assert preprocessed.index("Education") < preprocessed.index("Saint Mary's University")
    assert preprocessed.index("Saint Mary's University") < preprocessed.index("Projects")


def test_fallback_resume_parse():
    markdown = """# Jane Smith
jane.smith@example.com
Phone: (123) 456-7890

## Professional Summary
Detail-oriented data engineer.

## Skills
Python, SQL, AWS, Docker

## Experience
Senior Data Engineer at Acme Inc (2021 - 2024)
- Designed pipelines

## Education
BS Computer Science, 2020"""
    
    parsed = fallback_resume_parse(markdown)
    
    assert parsed["name"] == "Jane Smith"
    assert parsed["email"] == "jane.smith@example.com"
    assert parsed["phone"] == "(123) 456-7890"
    assert "Detail-oriented" in parsed["summary"][0]
    assert parsed["skills"][0]["category"] == "Technical Skills"
    assert "Python" in parsed["skills"][0]["items"]
    assert parsed["experience"][0]["company"] == "Not Specified"
    assert parsed["education"][0]["school"] == "Not Specified"


def test_segment_markdown_inverted_layout_and_socials():
    markdown = """## | Education |
Saint Mary's University - Master of Science

## Experience
Software Engineer at Tech Corp (2020 - Present)

# Jane Doe
Email: jane.doe@example.ca
Phone: 123-456-7890
Linkedin
GitHub: jane-doe-code
"""
    segmented = segment_markdown(markdown)
    
    # Check that contact info and name are in metadata_str
    assert "Jane Doe" in segmented["metadata_str"]
    assert "jane.doe@example.ca" in segmented["metadata_str"]
    assert "123-456-7890" in segmented["metadata_str"]
    
    # Check social link placeholder clean up
    assert "[linkedin.com/in/bhavik-bhagat](https://linkedin.com/in/bhavik-bhagat)" in segmented["metadata_str"]
    assert "[github.com/jane-doe-code](https://github.com/jane-doe-code)" in segmented["metadata_str"]
    
    # Check that education header was correctly identified and parsed, preserving raw layout indicators
    assert "Saint Mary's University" in segmented["education_str"]
    assert "## | Education |" in segmented["education_str"]
    
    # Check that experience is parsed
    assert "Software Engineer at Tech Corp" in segmented["experience_str"]


def test_clean_email():
    from app.parsers.profile_normalizer import clean_email
    assert clean_email("[Yaxuan.Zhang@smu.ca](mailto:Yaxuan.Zhang@smu.ca)") == "Yaxuan.Zhang@smu.ca"
    assert clean_email("mailto:bhavik.knight@gmail.com") == "bhavik.knight@gmail.com"
    assert clean_email("  bhavik.knight@gmail.com  ") == "bhavik.knight@gmail.com"
    assert clean_email("[bhavik@smu.ca]") == "bhavik@smu.ca"
    assert clean_email("no-email-here") == "no-email-here"
    assert clean_email(None) == ""


def test_format_markdown_links():
    from app.parsers.profile_normalizer import format_markdown_links
    raw_data = {
        "linkedin": "https://linkedin.com/in/bhavikbhagat",
        "github": "https://github.com/bhavik-knight",
        "portfolio": "https://bhavikbhagat.netlify.app",
        "projects": [
            {
                "title": "My Awesome Project",
                "links": [
                    "https://github.com/bhavik-knight/project",
                    "https://my-dashboard.tableau.com/dashboard"
                ]
            }
        ]
    }
    
    formatted = format_markdown_links(raw_data)
    assert formatted["linkedin"] == "[LinkedIn](https://linkedin.com/in/bhavikbhagat)"
    assert formatted["github"] == "[GitHub](https://github.com/bhavik-knight)"
    assert formatted["portfolio"] == "[Portfolio](https://bhavikbhagat.netlify.app)"
    assert formatted["projects"][0]["links"][0] == "[Source Code](https://github.com/bhavik-knight/project)"
    assert formatted["projects"][0]["links"][1] == "[Project Dashboard](https://my-dashboard.tableau.com/dashboard)"

