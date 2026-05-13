from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime config.

    LLM access is via OpenRouter using the OpenAI-compatible API. This lets us
    swap models (Anthropic / OpenAI / Google / open weights) without code changes.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    openrouter_api_key: str = Field(default="", validation_alias="OPENROUTER_API_KEY")
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1", validation_alias="OPENROUTER_BASE_URL"
    )
    model: str = Field(default="anthropic/claude-sonnet-4.5", validation_alias="BRAIN_MODEL")
    data_dir: Path = Field(default=Path("./data"), validation_alias="BRAIN_DATA_DIR")
    trace_dir: Path = Field(default=Path("./traces"), validation_alias="BRAIN_TRACE_DIR")
    vector_dir: Path = Field(default=Path("./.chroma"), validation_alias="BRAIN_VECTOR_DIR")
    hitl_required: bool = Field(default=True, validation_alias="BRAIN_HITL_REQUIRED")
    investigator_top_k: int = Field(default=10, validation_alias="BRAIN_INVESTIGATOR_TOP_K")

    def model_post_init(self, _ctx) -> None:
        for d in (self.data_dir, self.trace_dir, self.vector_dir):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
