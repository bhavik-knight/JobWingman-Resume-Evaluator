def extract_extracurriculars(text: str) -> dict:
    from app.core.prompts import read_prompt
    import app.validators.llm_client
    prompt = read_prompt("sub_extracurriculars.md")
    res = app.validators.llm_client.query_sub_loop(prompt, text, "extracurriculars", target_model="qwen2.5:7b")
    return res if isinstance(res, dict) else {}
