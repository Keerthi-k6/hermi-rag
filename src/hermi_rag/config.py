"""Settings, read from the environment with the `HERMI_` prefix or from `.env`."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["mock", "openai", "anthropic", "openai_compatible"]


class Settings(BaseSettings):
    # Validation errors would otherwise print the raw input, including keys.
    model_config = SettingsConfigDict(
        env_prefix="HERMI_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    llm_provider: Provider = "mock"
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = ""
    llm_timeout_s: float = Field(default=60, gt=0)

    docs_dir: Path = Path("data/docs")
    db_path: Path = Path("var/retail.duckdb")
    report_path: Path = Path("evals/report.json")
    static_dir: Path = Path("frontend/dist")
    model_cache_dir: Path = Path(".cache/models")

    # Empty means an in-process Qdrant, which needs no server.
    qdrant_url: str = ""
    qdrant_api_key: SecretStr = SecretStr("")
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimension: int = Field(default=384, ge=1)
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    reranker_enabled: bool = True
    rerank_depth: int = Field(default=15, ge=1, le=100)
    chunk_size: int = Field(default=180, ge=20)
    chunk_overlap: int = Field(default=30, ge=0)

    sql_max_rows: int = Field(default=200, ge=1, le=10_000)
    sql_timeout_s: float = Field(default=5, gt=0)
    sql_workers: int = Field(default=2, ge=1, le=32)
    # Parts of the SQL prompt; see evals/reports/sql-ablation-dev.md for what each one adds.
    sql_link_schema: bool = False
    sql_rules: bool = True
    sql_examples: int = Field(default=0, ge=0, le=8)
    max_retries: int = Field(default=1, ge=0, le=3)

    # Empty means no authentication, which is only safe on a private machine.
    api_keys: list[SecretStr] = []
    # Requests a minute for each API key, or for each address without keys. 0 turns the limit off.
    rate_limit_per_minute: int = Field(default=0, ge=0)
    rate_limit_burst: int = Field(default=10, ge=1)
    max_running: int = Field(default=8, ge=1)
    max_waiting: int = Field(default=32, ge=0)
    max_wait_s: float = Field(default=10, gt=0)
    request_timeout_s: float = Field(default=120, gt=0)
    metrics_enabled: bool = True

    cors_origins: list[str] = ["http://localhost:5173"]
    # Checked against the Host header, which stops DNS rebinding. Add your domain when deploying.
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]

    trace_path: Path = Path("var/traces.jsonl")
    otlp_endpoint: str = ""
    langfuse_host: str = ""
    langfuse_project_id: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def check(self) -> Self:
        if any(len(key.get_secret_value()) < 16 for key in self.api_keys):
            raise ValueError("each key in HERMI_API_KEYS needs at least 16 characters")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("HERMI_CHUNK_OVERLAP must be smaller than HERMI_CHUNK_SIZE")
        if self.llm_provider in ("openai", "anthropic") and not self.llm_api_key.get_secret_value():
            raise ValueError(f"HERMI_LLM_API_KEY is required for the {self.llm_provider} provider")
        if self.llm_provider == "openai_compatible" and not self.llm_base_url:
            raise ValueError("HERMI_LLM_BASE_URL is required for the openai_compatible provider")
        if self.llm_provider != "mock" and not self.llm_model:
            raise ValueError("HERMI_LLM_MODEL is required for a real provider")
        if self.langfuse_host and not (
            self.langfuse_project_id and self.langfuse_secret_key.get_secret_value()
        ):
            raise ValueError(
                "HERMI_LANGFUSE_PROJECT_ID and HERMI_LANGFUSE_SECRET_KEY are required for Langfuse"
            )
        return self
