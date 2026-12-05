import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.core.credentials import AzureKeyCredential
from dotenv import load_dotenv
from openai import AzureOpenAI

ROOT_DIR = Path(__file__).resolve().parent.parent

MAX_OUTPUT_TOKENS = 4096
MAX_RETRIES = 3
REQUEST_TIMEOUT_SECONDS = 90
RENDER_DPI = 200
MAX_PAGES = 5
MAX_FILE_SIZE_MB = 20


@dataclass(frozen=True)
class Settings:
    di_endpoint: str
    di_key: str
    openai_endpoint: str
    openai_key: str
    openai_api_version: str
    openai_deployment: str


@lru_cache(maxsize=1)
def read_config() -> Settings:
    load_dotenv(ROOT_DIR / ".env")
    required = ("AZURE_DI_ENDPOINT", "AZURE_DI_KEY", "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"Missing configuration: {', '.join(missing)}. See .env.example.")
    return Settings(
        di_endpoint=os.environ["AZURE_DI_ENDPOINT"],
        di_key=os.environ["AZURE_DI_KEY"],
        openai_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        openai_key=os.environ["AZURE_OPENAI_API_KEY"],
        openai_api_version=os.environ.get("AZURE_OPENAI_API_VERSION") or "2024-10-21",
        openai_deployment=os.environ.get("AZURE_OPENAI_DEPLOYMENT") or "gpt-4o",
    )


@lru_cache(maxsize=1)
def get_openai_client() -> AzureOpenAI:
    settings = read_config()
    return AzureOpenAI(
        azure_endpoint=settings.openai_endpoint,
        api_key=settings.openai_key,
        api_version=settings.openai_api_version,
        max_retries=MAX_RETRIES,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


@lru_cache(maxsize=1)
def get_document_intelligence_client() -> DocumentIntelligenceClient:
    settings = read_config()
    return DocumentIntelligenceClient(settings.di_endpoint, AzureKeyCredential(settings.di_key))
