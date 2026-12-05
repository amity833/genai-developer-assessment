"""Azure OpenAI calls (native SDK)."""
import base64
import json
import logging
import time

import pymupdf

import app.config as config
from app.utils import read_prompt, sanitize_llm_input

logger = logging.getLogger(__name__)

UNTRUSTED_CONTENT_WARNING = read_prompt("untrusted_content_warning.md")


def render_pages(pdf_bytes: bytes, dpi: int = config.RENDER_DPI) -> list[str]:
    """Render every PDF page to a PNG data URL, so the model sees the layout and checkboxes."""
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        return [
            "data:image/png;base64," + base64.b64encode(page.get_pixmap(dpi=dpi).tobytes("png")).decode("ascii")
            for page in doc
        ]


def parse_json(raw: str) -> dict:
    """Parse the first JSON object (or list of objects) in the model response."""
    text = (raw or "").strip()
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        raise ValueError("Model response contains no JSON")
    value, _ = json.JSONDecoder().raw_decode(text[min(starts):])
    if isinstance(value, list):
        value = value[0] if value else None
    if not isinstance(value, dict):
        raise ValueError("Unexpected response format from the model")
    return value


def generate(pdf_bytes: bytes, prompt: str, text_sys: str, ocr_text: str = "") -> dict:
    return generate_from_images(render_pages(pdf_bytes), prompt, text_sys, ocr_text=ocr_text)


def generate_from_images(image_urls: list[str], prompt: str, text_sys: str, ocr_text: str = "") -> dict:
    settings = config.read_config()
    content = []
    if ocr_text:
        content.append({"type": "text",
                        "text": f"[OCR reference - Azure Document Intelligence]\n{sanitize_llm_input(ocr_text)}"})
    content.extend({"type": "image_url", "image_url": {"url": url, "detail": "high"}}
                   for url in image_urls)

    started = time.perf_counter()
    response = config.get_openai_client().chat.completions.create(
        model=settings.openai_deployment,
        messages=[
            {"role": "system", "content": f"{text_sys}\n\n{prompt}\n\n{UNTRUSTED_CONTENT_WARNING}"},
            {"role": "user", "content": content},
        ],
        response_format={"type": "json_object"},
        temperature=0,
        max_tokens=config.MAX_OUTPUT_TOKENS,
    )
    choice = response.choices[0]
    logger.info("Azure OpenAI (%s) answered in %.1fs, finish_reason=%s, tokens=%s",
                settings.openai_deployment, time.perf_counter() - started, choice.finish_reason,
                response.usage.total_tokens if response.usage else "n/a")
    if not choice.message.content:
        raise ValueError(f"Model returned no text (finish_reason={choice.finish_reason})")
    try:
        return parse_json(choice.message.content)
    except (ValueError, json.JSONDecodeError):
        # The raw output is not logged: it holds personal data.
        logger.error("Could not parse the model response (finish_reason=%s)", choice.finish_reason)
        raise
