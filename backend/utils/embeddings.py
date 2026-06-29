"""
Semantic embeddings using sentence-transformers paraphrase-MiniLM-L3-v2.
~17MB model, downloads once, fully local after that.
Runs in a thread executor to avoid blocking the async event loop.
"""
import asyncio
from sentence_transformers import SentenceTransformer

_model = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer("paraphrase-MiniLM-L3-v2")
    return _model


def _encode(texts: list[str]) -> list[list[float]]:
    model = _get_model()
    return model.encode(texts, normalize_embeddings=True).tolist()


async def embed_text(text: str) -> list[float]:
    loop = asyncio.get_event_loop()
    results = await loop.run_in_executor(None, _encode, [text])
    return results[0]


async def embed_texts(texts: list[str]) -> list[list[float]]:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _encode, texts)
