import logging
import torch
from transformers import AutoTokenizer, AutoModelForTokenClassification, pipeline, BitsAndBytesConfig

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.entity_tagger")


def get_pipeline(model_name: str, task: str = "ner"):
    """
    Initializes a token classification pipeline with quantization on CUDA if available.
    """
    try:
        device = 0 if torch.cuda.is_available() else -1
        logger.info(f"Loading HF model {model_name} on device index: {device}")
        
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        
        kwargs = {}
        if torch.cuda.is_available():
            # Enforce 8-bit quantization to secure our resource boundary
            quantization_config = BitsAndBytesConfig(load_in_8bit=True)
            kwargs["quantization_config"] = quantization_config
            kwargs["device_map"] = "auto"
            model = AutoModelForTokenClassification.from_pretrained(model_name, **kwargs)
            return pipeline(task, model=model, tokenizer=tokenizer, aggregation_strategy="simple")
        else:
            model = AutoModelForTokenClassification.from_pretrained(model_name)
            return pipeline(task, model=model, tokenizer=tokenizer, device=-1, aggregation_strategy="simple")
    except Exception as e:
        logger.error(f"Failed to load HF model {model_name}: {e}")
        return None


# Lazy loaded pipeline cache
_ner_pipeline = None
_skill_pipeline = None


def get_ner_pipeline():
    global _ner_pipeline
    if _ner_pipeline is None:
        _ner_pipeline = get_pipeline("yashpwr/resume-ner-bert-v2", task="ner")
    return _ner_pipeline


def get_skill_pipeline():
    global _skill_pipeline
    if _skill_pipeline is None:
        _skill_pipeline = get_pipeline("jjzha/jobbert_skill_extraction", task="ner")
    return _skill_pipeline


def extract_entities(text: str) -> list:
    """
    Extracts entities (names, organizations, etc.) from the text.
    """
    pipe = get_ner_pipeline()
    if not pipe or not text.strip():
        return []
    try:
        return pipe(text)
    except Exception as e:
        logger.error(f"NER extraction failed: {e}")
        return []


def extract_skills(text: str) -> list:
    """
    Extracts skills from the text.
    """
    pipe = get_skill_pipeline()
    if not pipe or not text.strip():
        return []
    try:
        return pipe(text)
    except Exception as e:
        logger.error(f"Skill extraction failed: {e}")
        return []
