import chromadb
from chromadb.config import Settings
from backend.config import get_settings
from functools import lru_cache

app_settings = get_settings()


@lru_cache
def get_chroma_client() -> chromadb.Client:
    return chromadb.PersistentClient(
        path=app_settings.chromadb_path,
        settings=Settings(anonymized_telemetry=False),
    )


def get_profile_collection():
    client = get_chroma_client()
    return client.get_or_create_collection(
        name="profile_embeddings",
        metadata={"hnsw:space": "cosine"},
    )


def get_job_collection():
    client = get_chroma_client()
    return client.get_or_create_collection(
        name="job_embeddings",
        metadata={"hnsw:space": "cosine"},
    )


def get_preference_collection():
    """v2 — behavioural signals. Created but not yet populated."""
    client = get_chroma_client()
    return client.get_or_create_collection(
        name="preference_embeddings",
        metadata={"hnsw:space": "cosine"},
    )
