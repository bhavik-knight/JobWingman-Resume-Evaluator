import os
import re
import httpx
import logging
from app.core.config import LLM_API_URL

logger = logging.getLogger("jobwingman-resume-evaluator.validators.llm_client")

def query_sub_loop(system_prompt: str, user_content: str, label: str, target_model: str = None) -> dict:
    import json
    if not user_content.strip() or user_content.strip().lower() == "none":
        return {}
    primary = target_model or "qwen2.5:7b"
    fallback = "llama3.1:8b" if "qwen2.5" in primary else "qwen2.5:7b"
    models_to_try = [primary, fallback]
    if os.getenv("LLM_MODEL", "llama3.1:8b") not in models_to_try:
        models_to_try.append(os.getenv("LLM_MODEL", "llama3.1:8b"))
    clean_sys = re.sub(r"(?i)(explain your reasoning|think step-by-step|analyze|step-by-step|show your thoughts|thinking process|detailed analysis)", "", system_prompt).strip()
    constraint = (
        "CRITICAL: You must output ONLY raw, valid JSON matching the schema below. Do NOT include introductory phrases, markdown block wrappers, or thought tags. Response must begin with '{' and end with '}'.\n"
        "INSTRUCTION: Do not summarize or combine lines. If a section contains detailed descriptions or technical metrics, you must extract them word-for-word. Budget for a long, high-fidelity JSON output."
    )
    final_sys = f"{constraint}\n\n{clean_sys}"
    for model in models_to_try:
        try:
            logger.info(f"Querying Ollama sub-loop (model: {model}) for '{label}'")
            with httpx.Client(timeout=httpx.Timeout(120.0, connect=10.0, read=120.0)) as client:
                res = client.post(f"{LLM_API_URL}/api/generate", json={"model": model, "system": final_sys, "prompt": user_content, "stream": False, "options": {"temperature": 0.0, "num_ctx": 8192, "num_predict": 8192}, "format": "json"})
                if res.status_code == 200:
                    content = re.sub(r"^```json|```$", "", res.json()["response"].strip(), flags=re.IGNORECASE).strip()
                    start, end = content.find("{"), content.rfind("}")
                    return json.loads(content[start:end+1]) if start != -1 and end != -1 else json.loads(content)
        except Exception as e:
            logger.warning(f"Ollama sub-loop query failed for model '{model}' on '{label}': {e}")
    return {}
