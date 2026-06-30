def extract_education(text: str) -> dict:
    from app.core.prompts import read_prompt
    import app.validators.llm_client
    edu_prompt = read_prompt("sub_education.md")
    res = app.validators.llm_client.query_sub_loop(edu_prompt, text, "education", target_model="llama3.1:8b")
    return res if isinstance(res, dict) else {}
