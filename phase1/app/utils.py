import re
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "Prompts"


def read_prompt(relative_path: str) -> str:
    """Read a markdown prompt, relative to the Prompts folder."""
    return (PROMPTS_DIR / relative_path).read_text(encoding="utf-8").strip()


def sanitize_llm_input(text: str) -> str:
    """Strip ANSI escapes and control characters from untrusted text before sending it to the LLM."""
    if not text:
        return ""
    text = re.sub(r"\x1b\[[0-9;]*[a-zA-Z]", "", text)
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)


def digits_only(value) -> str:
    return re.sub(r"\D", "", str(value or ""))
