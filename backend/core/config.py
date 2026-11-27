from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openrouter_api_key: str | None = None
    groq_api_key: str | None = None
    civicbridge_model: str = "gpt-4o-mini"

    upstash_redis_rest_url: str | None = None
    upstash_redis_rest_token: str | None = None
    database_url: str | None = None

    telegram_bot_token: str | None = None
    telegram_webhook_secret: str | None = None
    whatsapp_token: str | None = None
    whatsapp_verify_token: str | None = None
    whatsapp_phone_number_id: str | None = None

    civicbridge_env: str = "development"
    civicbridge_pii_ttl_seconds: int = 900
    civicbridge_min_citation_score: float = 0.18
    civic_packs_dir: str = "civic_packs"

    @property
    def has_upstash(self) -> bool:
        return bool(self.upstash_redis_rest_url and self.upstash_redis_rest_token)

    @property
    def has_telegram(self) -> bool:
        return bool(self.telegram_bot_token)

    @property
    def has_whatsapp(self) -> bool:
        return bool(self.whatsapp_token and self.whatsapp_phone_number_id)

    @property
    def groq_keys(self) -> list[str]:
        if not self.groq_api_key:
            return []
        return [k.strip() for k in self.groq_api_key.split(",") if k.strip()]

    @property
    def resolved_llm_config(self) -> tuple[str, str, str] | None:
        if self.openai_api_key:
            return (
                self.openai_api_key,
                self.openai_base_url.rstrip("/"),
                self.civicbridge_model,
            )
        if self.openrouter_api_key:
            model = (
                self.civicbridge_model
                if "/" in self.civicbridge_model
                else f"openai/{self.civicbridge_model}"
            )
            return (self.openrouter_api_key, "https://openrouter.ai/api/v1", model)
        if self.groq_keys:
            model = (
                self.civicbridge_model
                if self.civicbridge_model != "gpt-4o-mini"
                else "openai/gpt-oss-120b"
            )
            return (self.groq_keys[0], "https://api.groq.com/openai/v1", model)
        return None

    def channel_status(self) -> dict[str, object]:
        llm_cfg = self.resolved_llm_config
        return {
            "web_sandbox": "active",
            "telegram": "active" if self.has_telegram else "ready_for_token",
            "whatsapp": "active" if self.has_whatsapp else "ready_for_token",
            "vault_backend": "upstash_redis" if self.has_upstash else "memory_ttl",
            "retriever_backend": "pgvector_hybrid" if self.database_url else "bm25_tfidf_local",
            "llm_mode": "external_api" if llm_cfg else "deterministic_grounded",
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
