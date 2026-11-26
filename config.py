from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "BEright Automation — Industrial AI Quality Control"
    DATABASE_URL: str = "sqlite:///./data/factory_qc.db"
    GEMINI_API_KEY: str = ""
    GEMINI_API_KEY_2: str = ""
    GROQ_API_KEY: str = ""
    GEMINI_MODELS: str = "gemini-3.8-flash,gemini-2.5-flash,gemini-2.5-pro,gemini-2.5-flash-lite"
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    DAILY_TOKEN_CAP: int = 250000
    MONTHLY_TOKEN_CAP: int = 5000000
    MIN_SECONDS_BETWEEN_CALLS: float = 4.5

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()