"""Typed configuration for every service via pydantic-settings.

All defaults are safe for local development and tests. No real secrets are ever
required; production values come from secret stores injected as env vars.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Core
    environment: str = "local"
    log_level: str = "INFO"
    service_name: str = "meridian-service"
    default_tenant_id: str = "00000000-0000-0000-0000-000000000001"
    secret_key: str = "mock-dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expires_minutes: int = 60

    # Postgres
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "meridian"
    postgres_user: str = "meridian"
    postgres_password: str = "mock"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = "mock"
    qdrant_collection_prefix: str = "finintel"

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "mock"

    # S3 / MinIO
    s3_endpoint_url: str | None = "http://localhost:9000"
    s3_access_key_id: str = "mock"
    s3_secret_access_key: str = "mock"
    s3_bucket: str = "meridian-raw"
    s3_region: str = "us-east-1"

    # EDGAR
    edgar_user_agent: str = "Meridian FinIntel research contact@example.com"
    edgar_contact_email: str = "contact@example.com"
    edgar_max_rps: float = 8.0
    edgar_base_url: str = "https://data.sec.gov"
    edgar_archives_url: str = "https://www.sec.gov"
    edgar_cache_dir: str = ".edgar-cache"

    # Queue
    queue_backend: str = "memory"
    queue_url: str = "redis://localhost:6379/1"
    queue_name: str = "meridian-events"
    queue_dlq_name: str = "meridian-events-dlq"
    queue_max_retries: int = 3

    # LLM
    llm_provider: str = "stub"
    llm_model: str = "stub-deterministic"
    llm_max_tokens: int = 800
    aws_region: str = "us-east-1"
    aws_access_key_id: str = "mock"
    aws_secret_access_key: str = "mock"
    bedrock_model_id: str = "mock"
    azure_openai_endpoint: str = "https://mock.openai.azure.com"
    azure_openai_api_key: str = "mock"
    azure_openai_deployment: str = "mock"
    anthropic_api_key: str = "mock"

    # ML
    mlflow_tracking_uri: str = "http://localhost:5000"
    model_name: str = "finbert-risk-tagger"
    model_stage: str = "Production"
    risk_model_path: str = "artifacts/registry/risk_classifier.json"
    embedding_dim: int = 384
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    max_embed_batch: int = 64

    # Services / gateway
    control_plane_url: str = "http://localhost:8000"
    query_service_url: str = "http://localhost:8001"
    ingestion_service_url: str = "http://localhost:8002"
    ml_inference_url: str = "http://localhost:8003"
    gateway_rate_limit_per_minute: int = 120
    query_timeout_seconds: int = 30
    max_question_chars: int = 2000
    max_top_k: int = 50
    min_retrieval_score: float = 0.15
    answer_cache_ttl_seconds: int = 300
    prompt_version: str = "v1"

    # Observability
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    otel_service_namespace: str = "meridian"
    tracing_enabled: bool = False

    # Billing
    stripe_api_key: str = "mock"
    stripe_webhook_secret: str = "mock"
    billing_provider: str = "mock"

    disclaimer: str = Field(
        default=(
            "This is evidence-only research output generated from public filings. "
            "It is not investment advice and does not recommend buying or selling any security."
        )
    )

    @property
    def postgres_dsn(self) -> str:
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @model_validator(mode="after")
    def _enforce_production_secrets(self) -> Settings:
        """Fail fast if a production deployment is running on mock credentials."""
        if self.environment.lower() in {"prod", "production"}:
            insecure = {"", "mock", "mock-dev-secret-change-me", "changeme", "change-me"}
            if self.secret_key in insecure:
                raise ValueError("SECRET_KEY must be set to a strong value in production")
            if self.postgres_password in insecure:
                raise ValueError("POSTGRES_PASSWORD must be set in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
