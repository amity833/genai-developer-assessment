"""OCR with Azure Document Intelligence (layout model)."""
import logging
import re
from dataclasses import dataclass, field

from azure.ai.documentintelligence.models import (
    AnalyzeDocumentRequest, DocumentAnalysisFeature, DocumentContentFormat,
)

import app.config as config

logger = logging.getLogger(__name__)

OCR_MODEL = "prebuilt-layout"
# A label belongs to a checkbox if it ends within this fraction of the page width from the box.
MAX_LABEL_GAP = 0.08
# Option labels are short. Longer lines are bullet icons of running text detected as checkboxes.
MAX_LABEL_LENGTH = 40


@dataclass
class OcrResult:
    text: str
    pages: list = field(default_factory=list)  # page geometry: lines, words, selection marks


def ocr_pdf(pdf_bytes: bytes) -> OcrResult:
    """Run layout analysis. The text is markdown, followed by the ticked checkboxes paired with their labels."""
    client = config.get_document_intelligence_client()
    logger.info("Calling Document Intelligence (%s), %d bytes", OCR_MODEL, len(pdf_bytes))
    poller = client.begin_analyze_document(
        OCR_MODEL,
        AnalyzeDocumentRequest(bytes_source=pdf_bytes),
        # Needed for digits that overlap the marks pre-printed in the phone number boxes.
        features=[DocumentAnalysisFeature.OCR_HIGH_RESOLUTION],
        output_content_format=DocumentContentFormat.MARKDOWN,
    )
    result = poller.result(timeout=config.REQUEST_TIMEOUT_SECONDS)
    if not poller.done():
        raise TimeoutError("Document Intelligence did not finish in time")
    pages = result.pages or []
    logger.info("Document Intelligence returned %d pages, %d characters", len(pages), len(result.content or ""))

    content = result.content or ""
    ticked = [f"- page {page.page_number}: {label}" for page in pages for label in ticked_labels(page)]
    if ticked:
        # Drop the inline marks: their position in the flattened text is misleading.
        content = re.sub(r"[☒☐]", "", content)
        content += "\n\n## Ticked checkboxes (paired with labels by position on the page)\n" + "\n".join(ticked)
    return OcrResult(content, list(pages))


def _box(polygon) -> tuple[float, float, float, float]:
    xs, ys = polygon[0::2], polygon[1::2]
    return min(xs), min(ys), max(xs), max(ys)


def ticked_labels(page) -> list[str]:
    """Pair every selected mark with the nearest label on its row.

    The markdown output flattens right-to-left rows, which puts a tick next to the neighbouring
    option. Geometry is reliable: a Hebrew label is left of its box, an English label is right of it.
    """
    labels = []
    for mark in page.selection_marks or []:
        if mark.state != "selected":
            continue
        left, top, right, bottom = _box(mark.polygon)
        centre = (top + bottom) / 2
        candidates = []
        for line in page.lines or []:
            l_left, l_top, l_right, l_bottom = _box(line.polygon)
            if abs((l_top + l_bottom) / 2 - centre) > max(bottom - top, l_bottom - l_top) * 0.8:
                continue
            hebrew = re.search(r"[֐-׿]", line.content)
            gap = left - l_right if hebrew else l_left - right
            if len(line.content) <= MAX_LABEL_LENGTH and re.search(r"[^\W\d_]", line.content) and -(right - left) / 2 <= gap <= page.width * MAX_LABEL_GAP:
                candidates.append((abs(gap), line.content))
        if candidates:
            labels.append(min(candidates)[1])
    return labels
