"""All settings come from the .env file (see .env.example)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    database_url: str = "sqlite:///./prism.db"
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "qwen3:8b"
    llm_disable_thinking: bool = True
    embedding_model: str = "BAAI/bge-m3"
    upload_dir: str = "../data/uploads"
    max_upload_mb: int = 50

    mastery_threshold: float = 0.8
    mastery_gain: float = 0.3
    mastery_drop: float = 0.3
    blind_spot_min_sure: int = 3
    blind_spot_max_accuracy: float = 0.5
    yellow_shrink_weight: float = 0.5
    novelty_max_similarity: float = 0.85
    variants_to_clear: int = 3
    axes_to_clear: int = 2
    mcq_buffer_size: int = 20


settings = Settings()
