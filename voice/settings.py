"""All settings in one place. They come from the environment, and never from the code."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

NOTHING = SecretStr("")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    db_host: str = "127.0.0.1"
    db_port: int = 5488
    db_name: str = "quickbite"
    owner_password: SecretStr = NOTHING  # only for migrations and backups
    door_password: SecretStr = NOTHING  # the program that takes the calls

    model_host: str = "http://127.0.0.1:11434"
    model: str = "qwen3:4b-instruct"
    model_threads: int = 0  # 0: Ollama decides. Measure it on the machine that will run it
    ear: str = "models/whisper-base"
    ear_threads: int = 4
    ear_window: int = 6  # seconds that the ear looks at. 30 is how Whisper was trained
    lines: int = 2  # so many calls at the same time. Measured, see lesson 88.7

    secret: SecretStr = NOTHING  # signs the login cookies
    secure_cookie: bool = True  # false only for http://127.0.0.1
    traces: str = "traces"
    version: str = "dev"
    color: str = "blue"  # which of the two houses this is

    def database(self, role: str) -> str:
        password = getattr(self, f"{role}_password").get_secret_value()
        user = "postgres" if role == "owner" else role
        return (
            f"host={self.db_host} port={self.db_port} dbname={self.db_name}"
            f" user={user} password={password}"
        )


@lru_cache
def settings() -> Settings:
    return Settings()
