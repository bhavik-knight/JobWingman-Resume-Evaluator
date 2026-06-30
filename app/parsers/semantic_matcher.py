import logging
import numpy as np
from sentence_transformers import SentenceTransformer
from app.core.config import EMBEDDING_MODEL

logger = logging.getLogger("jobwingman-resume-evaluator.parsers.semantic_matcher")

_model = None


def get_embedding_model():
    """
    Lazy-loads and returns the SentenceTransformer instance.
    Sets sequence limit to 8,192 tokens.
    """
    global _model
    if _model is None:
        try:
            logger.info(f"Loading {EMBEDDING_MODEL} sentence transformer model")
            _model = SentenceTransformer(EMBEDDING_MODEL)
            _model.max_seq_length = 8192
        except Exception as e:
            logger.error(f"Failed to load sentence transformer model: {e}")
            return None
    return _model


def compute_similarity(profile_text: str, jd_text: str) -> float:
    """
    Computes cosine similarity between profile text and job description parameters.
    """
    if not profile_text.strip() or not jd_text.strip():
        return 0.0
        
    model = get_embedding_model()
    if not model:
        return 0.0
        
    try:
        embeddings = model.encode([profile_text, jd_text], convert_to_numpy=True)
        
        norm1 = np.linalg.norm(embeddings[0])
        norm2 = np.linalg.norm(embeddings[1])
        if norm1 == 0 or norm2 == 0:
            return 0.0
            
        similarity = np.dot(embeddings[0], embeddings[1]) / (norm1 * norm2)
        return float(similarity)
    except Exception as e:
        logger.error(f"Failed to compute similarity: {e}")
        return 0.0
