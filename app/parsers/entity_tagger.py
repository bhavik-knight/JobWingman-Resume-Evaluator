# app/parsers/entity_tagger.py
import logging

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.entity_tagger")


def extract_entities(text: str) -> list:
    """Stub function returning empty list after stripping Hugging Face pipelines."""
    return []


def extract_skills(text: str) -> list:
    """Stub function returning empty list after stripping Hugging Face pipelines."""
    return []


def extract_clean_entities(text: str) -> dict[str, list[str]]:
    """Stub function returning empty dict after stripping Hugging Face pipelines."""
    return {}


def extract_clean_skills(text: str) -> list[str]:
    """Stub function returning empty list after stripping Hugging Face pipelines."""
    return []
