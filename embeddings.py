"""Free, local text embeddings. The model files ship with the app, so no API key or download is needed."""
import threading

import numpy as np

from config import BASE_DIR

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIM = 384
MODEL_DIR = BASE_DIR / "embed_model"

_model = None
_lock = threading.Lock()


def _load():
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                from fastembed import TextEmbedding
                _model = TextEmbedding(MODEL_NAME, specific_model_path=str(MODEL_DIR))
    return _model


def _normalise(vectors) -> np.ndarray:
    out = np.asarray(list(vectors), dtype=np.float32)
    out /= np.linalg.norm(out, axis=1, keepdims=True) + 1e-12
    return out


def embed_documents(texts: list[str]) -> np.ndarray:
    return _normalise(_load().passage_embed(texts, batch_size=16))


def embed_queries(texts: list[str]) -> np.ndarray:
    return _normalise(_load().query_embed(texts))
