import logging
from pathlib import Path

logger = logging.getLogger("jobwingman-resume-evaluator.core.prompts")


def read_prompt(filename: str) -> str:
    """
    Reads a prompt file from the app/prompts directory.
    """
    current_dir = Path(__file__).resolve().parent
    # app/core is the parent directory of this file, app/prompts is sibling to core
    prompts_dir = (current_dir / ".." / "prompts").resolve()
    filepath = prompts_dir / filename
    try:
        return filepath.read_text(encoding="utf-8").strip()
    except Exception as e:
        logger.exception(f"Failed to read prompt file: {filepath}")
        raise RuntimeError(f"Required prompt file {filename} not found.") from e
