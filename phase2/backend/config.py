"""Environment settings and the Azure OpenAI client."""
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from openai import AsyncAzureOpenAI

ROOT_DIR = Path(__file__).resolve().parent.parent
PROMPTS_DIR = ROOT_DIR / "prompts"

# Model calls
MAX_OUTPUT_TOKENS = 1500
REQUEST_TIMEOUT_SECONDS = 60
MAX_RETRIES = 3
MAX_RETRY_DELAY_SECONDS = 20
MAX_TOOL_ATTEMPTS = 3

# Request limits
MAX_USER_MESSAGE_CHARS = 4000
MAX_ASSISTANT_MESSAGE_CHARS = 12000
MAX_COLLECT_MESSAGES = 120
MAX_COLLECT_CHARS = 60000
MAX_QA_MESSAGES = 400
# Q&A history budget. Characters are used as a cheap proxy: Hebrew runs at roughly 2-3 per token.
QA_HISTORY_CHAR_BUDGET = 12000


@dataclass(frozen=True)
class Settings:
    openai_endpoint: str
    openai_key: str
    openai_api_version: str
    collection_deployment: str
    qa_deployment: str
    knowledge_dir: Path
    log_dir: Path
    max_concurrent_calls: int


@lru_cache(maxsize=1)
def read_config() -> Settings:
    load_dotenv(ROOT_DIR / ".env")
    required = ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"Missing configuration: {', '.join(missing)}. See .env.example.")
    default_deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT") or "gpt-4o"
    return Settings(
        openai_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        openai_key=os.environ["AZURE_OPENAI_API_KEY"],
        openai_api_version=os.environ.get("AZURE_OPENAI_API_VERSION") or "2024-10-21",
        collection_deployment=os.environ.get("AZURE_OPENAI_COLLECTION_DEPLOYMENT") or default_deployment,
        qa_deployment=os.environ.get("AZURE_OPENAI_QA_DEPLOYMENT") or default_deployment,
        knowledge_dir=Path(os.environ.get("KNOWLEDGE_DIR") or ROOT_DIR.parent / "phase2_data"),
        log_dir=Path(os.environ.get("LOG_DIR") or ROOT_DIR / "logs"),
        max_concurrent_calls=int(os.environ.get("MAX_CONCURRENT_CALLS") or 8),
    )


def create_openai_client(settings: Settings) -> AsyncAzureOpenAI:
    # Retries are handled in llm.py so that they can be logged.
    return AsyncAzureOpenAI(
        azure_endpoint=settings.openai_endpoint,
        api_key=settings.openai_key,
        api_version=settings.openai_api_version,
        max_retries=0,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


@lru_cache(maxsize=None)
def read_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8").strip()
