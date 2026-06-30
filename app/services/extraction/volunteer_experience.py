def extract_volunteer_experience(text: str) -> dict:
    from app.core.prompts import read_prompt
    import app.validators.llm_client
    prompt = read_prompt("sub_volunteer_experience.md")
    res = app.validators.llm_client.query_sub_loop(prompt, text, "volunteer_experience", target_model="qwen2.5:7b")
    return res if isinstance(res, dict) else {}
