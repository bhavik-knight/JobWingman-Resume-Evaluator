def extract_awards(text: str) -> dict:
    from app.core.prompts import read_prompt
    import app.validators.llm_client
    prompt = read_prompt("sub_awards.md")
    res = app.validators.llm_client.query_sub_loop(prompt, text, "awards", target_model="qwen2.5:7b")
    return res if isinstance(res, dict) else {}
