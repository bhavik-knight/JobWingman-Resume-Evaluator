import logging
import os

logger = logging.getLogger("python-ml.core.prompts")


def read_prompt(filename: str) -> str:
    """
    Reads a prompt file from the app/prompts directory.
    """
    current_dir = os.path.dirname(os.path.abspath(__file__))
    # app/core is the parent directory of this file, app/prompts is sibling to core
    prompts_dir = os.path.abspath(os.path.join(current_dir, "..", "prompts"))
    filepath = os.path.join(prompts_dir, filename)
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception as e:
        logger.exception(f"Failed to read prompt file: {filepath}")
        raise RuntimeError(f"Required prompt file {filename} not found.") from e
