"""Build storage adapters from configuration.

Services call these factories so local runs use in-memory stand-ins unless a
real backend is requested, and cloud runs use the managed services unchanged.
"""

from __future__ import annotations

from libs.common.config import Settings, get_settings
from libs.storage.cache import InMemoryCache, RedisCache
from libs.storage.graph import InMemoryGraphStore, Neo4jGraphStore
from libs.storage.objectstore import InMemoryObjectStore, S3ObjectStore
from libs.storage.queue import InMemoryQueue, RedisStreamsQueue
from libs.storage.vector import InMemoryVectorStore, QdrantVectorStore


def build_vector_store(settings: Settings | None = None, *, force_memory: bool | None = None):
    settings = settings or get_settings()
    use_memory = force_memory if force_memory is not None else settings.environment == "test"
    if use_memory or not settings.qdrant_url:
        return InMemoryVectorStore()
    return QdrantVectorStore(
        settings.qdrant_url,
        api_key=settings.qdrant_api_key,
        prefix=settings.qdrant_collection_prefix,
        dim=settings.embedding_dim,
    )


def build_graph_store(settings: Settings | None = None, *, force_memory: bool | None = None):
    settings = settings or get_settings()
    use_memory = force_memory if force_memory is not None else settings.environment == "test"
    if use_memory or not settings.neo4j_uri:
        return InMemoryGraphStore()
    return Neo4jGraphStore(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)


def build_object_store(settings: Settings | None = None, *, force_memory: bool | None = None):
    settings = settings or get_settings()
    use_memory = force_memory if force_memory is not None else settings.environment == "test"
    if use_memory or not settings.s3_endpoint_url:
        return InMemoryObjectStore()
    return S3ObjectStore(
        settings.s3_bucket,
        endpoint_url=settings.s3_endpoint_url,
        access_key_id=settings.s3_access_key_id,
        secret_access_key=settings.s3_secret_access_key,
        region=settings.s3_region,
    )


def build_cache(settings: Settings | None = None, *, force_memory: bool | None = None):
    settings = settings or get_settings()
    use_memory = force_memory if force_memory is not None else settings.environment == "test"
    if use_memory:
        return InMemoryCache()
    return RedisCache(settings.redis_url)


def build_event_queue(settings: Settings | None = None, *, force_memory: bool | None = None):
    settings = settings or get_settings()
    use_memory = force_memory if force_memory is not None else settings.environment == "test"
    if use_memory or settings.queue_backend == "memory":
        return InMemoryQueue(max_retries=settings.queue_max_retries)
    return RedisStreamsQueue(
        settings.queue_url,
        settings.queue_name,
        dlq_stream=settings.queue_dlq_name,
        max_retries=settings.queue_max_retries,
    )
