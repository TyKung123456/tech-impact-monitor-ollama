from typing import List

from pydantic import AnyHttpUrl, Field, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = Field(..., alias="DATABASE_URL")
    redis_url: str = Field(..., alias="REDIS_URL")
    meili_url: AnyHttpUrl = Field(..., alias="MEILI_URL")
    meili_master_key: str = Field(..., alias="MEILI_MASTER_KEY")
    allowed_origins: str = Field("http://localhost:3000", alias="ALLOWED_ORIGINS")
    legacy_table_name: str | None = Field(None, alias="LEGACY_TABLE_NAME")
    internal_system_file: str | None = Field(None, alias="INTERNAL_SYSTEM_FILE")
    internal_system_table: str | None = Field("SW-Architecture", alias="INTERNAL_SYSTEM_TABLE")

    # LLM configuration
    ollama_base_url: str | None = Field("http://localhost:7869", alias="OLLAMA_BASE_URL")
    openai_api_key: str | None = Field(None, alias="OPENAI_API_KEY")
    llm_model_name: str = Field("gemma3:4b", alias="MODEL_NAME")
    ollama_classify_timeout_seconds: float = Field(90.0, alias="OLLAMA_CLASSIFY_TIMEOUT_SECONDS")
    ollama_summary_timeout_seconds: float = Field(90.0, alias="OLLAMA_SUMMARY_TIMEOUT_SECONDS")

    # Gemini / Google Generative AI
    google_api_key: str | None = Field(None, alias="GOOGLE_API_KEY")
    google_api_keys_raw: str | None = Field(None, alias="GOOGLE_API_KEYS")
    gemini_api_key: str | None = Field(None, alias="GEMINI_API_KEY")  # Keep for legacy .env files
    google_model_name: str = Field("gemini-2.5-flash", alias="GOOGLE_MODEL_NAME")
    google_model_fallbacks: str = Field("", alias="GOOGLE_MODEL_FALLBACKS")
    google_timeout_seconds: float = Field(45.0, alias="GOOGLE_TIMEOUT_SECONDS")
    google_api_endpoint: str = Field("https://generativelanguage.googleapis.com/v1beta", alias="GOOGLE_API_ENDPOINT")

    # Groq LLMs (free tier models)
    groq_api_key: str | None = Field(None, alias="GROQ_API_KEY")
    groq_model_name: str = Field("llama-3.1-8b-instant", alias="GROQ_MODEL_NAME")
    groq_model_fallbacks: str = Field("llama-3.1-70b-versatile,llama3-8b-8192", alias="GROQ_MODEL_FALLBACKS")
    groq_timeout_seconds: float = Field(45.0, alias="GROQ_TIMEOUT_SECONDS")

    # Unsloth LLMs
    unsloth_api_base: str | None = Field(None, alias="UNSLOTH_API_BASE")
    unsloth_model_name: str = Field("Qwen2.5-7B-Instruct-bnb-4bit", alias="UNSLOTH_MODEL_NAME")
    unsloth_timeout_seconds: float = Field(90.0, alias="UNSLOTH_TIMEOUT_SECONDS")
    unsloth_api_key: str | None = Field(None, alias="UNSLOTH_API_KEY")
    unsloth_completion_path: str = Field("/v1/chat/completions", alias="UNSLOTH_COMPLETION_PATH")

    # Hugging Face Inference API
    huggingface_api_base: str = Field("https://api-inference.huggingface.co/models", alias="HF_API_BASE")
    huggingface_api_token: str | None = Field(None, alias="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")
    huggingface_model_name: str | None = Field(None, alias="HF_MODEL_NAME")
    huggingface_timeout_seconds: float = Field(60.0, alias="HF_TIMEOUT_SECONDS")

    # Email Notification Settings
    email_enabled: bool = Field(False, alias="EMAIL_ENABLED")
    email_host: str | None = Field(None, alias="EMAIL_HOST")
    email_port: int = Field(587, alias="EMAIL_PORT")
    email_use_tls: bool = Field(True, alias="EMAIL_USE_TLS")
    email_username: str | None = Field(None, alias="EMAIL_USERNAME")
    email_password: str | None = Field(None, alias="EMAIL_PASSWORD")
    email_sender: str = Field("no-reply@techimpactmonitor.com", alias="EMAIL_SENDER")
    email_recipients_raw: str | None = Field(None, alias="EMAIL_RECIPIENTS")
    email_recipient: str | None = Field(None, alias="EMAIL_RECIPIENT")

    @model_validator(mode='after')
    def unify_google_api_keys(self) -> 'Settings':
        if self.gemini_api_key and not self.google_api_key:
            self.google_api_key = self.gemini_api_key
        return self

    def google_model_fallback_list(self) -> List[str]:
        return [item.strip() for item in (self.google_model_fallbacks or "").split(",") if item.strip()]

    def google_api_keys_list(self) -> List[str]:
        keys: List[str] = []
        raw = self.google_api_keys_raw or ""
        for item in raw.split(","):
            candidate = item.strip()
            if candidate and candidate not in keys:
                keys.append(candidate)
        if self.google_api_key and self.google_api_key not in keys:
            keys.append(self.google_api_key)
        return keys

    def groq_model_fallback_list(self) -> List[str]:
        return [item.strip() for item in (self.groq_model_fallbacks or "").split(",") if item.strip()]

    def email_recipient_list(self) -> List[str]:
        recipients: List[str] = []
        for raw in (self.email_recipients_raw, self.email_recipient):
            if not raw:
                continue
            for candidate in (item.strip() for item in raw.split(",")):
                if not candidate or candidate in recipients:
                    continue
                recipients.append(candidate)
        return recipients

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
