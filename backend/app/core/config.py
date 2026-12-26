"""Environment-driven configuration.

All settings come from environment variables (prefix ``TRIALGRAPH_``) or a local ``.env``.
Nothing secret has a default; the database URL default targets a local development server.
"""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRIALGRAPH_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    env: str = Field("development", description="development | test | production")
    database_url: str = "postgresql+psycopg://trialgraph@localhost:5433/trialgraph"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_timeout_s: float = 5.0
    # Server-side statement timeout applied to every API connection (ms).
    db_statement_timeout_ms: int = 5000

    cors_origins: list[str] = ["http://localhost:5173"]
    log_level: str = "INFO"
    log_json: bool = True

    # API request bounds
    max_page_size: int = 100
    max_query_length: int = 300

    # External sources
    ctgov_base_url: str = "https://clinicaltrials.gov/api/v2"
    ctgov_requests_per_second: float = 5.0
    ncbi_base_url: str = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
    ncbi_api_key: SecretStr | None = None
    ncbi_tool: str = "trialgraph"
    ncbi_email: str | None = None
    opentargets_graphql_url: str = "https://api.platform.opentargets.org/api/v4/graphql"
    # The GraphQL API publishes no rate limit; stay well below anything abusive.
    opentargets_requests_per_second: float = 2.0
    http_timeout_s: float = 60.0
    http_max_retries: int = 6

    # Embeddings
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_device: str | None = None
    embedding_batch_size: int = 64
    model_cache_dir: str | None = None
    # Load the default search model when the API starts, so the first semantic or hybrid
    # request does not pay the model load (about 6 s). Off in tests.
    preload_embedding_model: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
