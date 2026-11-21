"""Qdrant client and collection management."""

import logging
from typing import Optional

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import get_settings

log = logging.getLogger("evalix.db.qdrant")
settings = get_settings()


def create_qdrant_client() -> Optional[AsyncQdrantClient]:
    if not settings.enable_vector_search:
        return None
    try:
        kwargs = {}
        if settings.qdrant_api_key:
            kwargs["api_key"] = settings.qdrant_api_key
        return AsyncQdrantClient(url=settings.qdrant_url, timeout=5, **kwargs)
    except Exception as exc:
        log.warning("Failed to create Qdrant client: %s", exc)
        return None


async def ensure_collection(client: AsyncQdrantClient) -> bool:
    try:
        exists = await client.collection_exists(settings.qdrant_collection)
        if not exists:
            await client.create_collection(
                collection_name=settings.qdrant_collection,
                vectors_config=qmodels.VectorParams(
                    size=settings.embedding_dim,
                    distance=qmodels.Distance.COSINE,
                ),
            )
        return True
    except Exception as exc:
        log.warning("Qdrant collection check/creation failed: %s", exc)
        return False
