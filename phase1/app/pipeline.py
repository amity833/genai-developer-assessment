"""Upload -> PDF -> blank page removal -> OCR (straightening tilted pages) -> LLM extraction -> validation.

Local use:  python -m app.pipeline path/to/file_or_folder [--output outputs]
"""
import argparse
import io
import json
import logging
import time
from pathlib import Path
from typing import Callable

import pymupdf
from PIL import Image, ImageOps

import app.config as config
import app.deskew as deskew
import app.document_ai as document_ai
import app.extraction as extraction
import app.locate as locate
import app.regions as regions
import app.validation as validation
from app.errors import InputError

logger = logging.getLogger(__name__)

SUPPORTED_SUFFIXES = (".pdf", ".jpg", ".jpeg", ".png")
BLANK_BRIGHTNESS = 0.99
BLANK_DPI = 50


def to_pdf_bytes(file_bytes: bytes, filename: str) -> bytes:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise InputError("unsupported_type", f"Unsupported file type '{suffix}'. "
                         f"Supported: {', '.join(SUPPORTED_SUFFIXES)}", suffix=suffix)
    if not file_bytes:
        raise InputError("empty_file", "The file is empty")
    if len(file_bytes) > config.MAX_FILE_SIZE_MB * 1024 * 1024:
        raise InputError("too_large", f"The file is larger than {config.MAX_FILE_SIZE_MB} MB",
                         limit=config.MAX_FILE_SIZE_MB)
    if suffix == ".pdf":
        return file_bytes
    # Phone photos carry their rotation in EXIF; apply it before building the PDF.
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(file_bytes))).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PDF", resolution=config.RENDER_DPI)
    return buffer.getvalue()


def is_page_blank(page: pymupdf.Page) -> bool:
    if page.get_text("text").strip():
        return False
    samples = page.get_pixmap(dpi=BLANK_DPI, colorspace=pymupdf.csGRAY).samples
    return sum(samples) / len(samples) / 255 >= BLANK_BRIGHTNESS


def remove_blank_pages(pdf_bytes: bytes) -> bytes:
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.needs_pass:
            raise InputError("password", "The PDF is password protected")
        keep = [i for i, page in enumerate(doc) if not is_page_blank(page)]
        if not keep:
            raise InputError("blank", "The document is blank")
        if len(keep) > config.MAX_PAGES:
            raise InputError("too_many_pages", f"The document has {len(keep)} pages; the limit is {config.MAX_PAGES}",
                             pages=len(keep), limit=config.MAX_PAGES)
        if len(keep) == len(doc):
            return pdf_bytes
        logger.info("Removed %d blank pages", len(doc) - len(keep))
        doc.select(keep)
        return doc.tobytes()


def execute(file_bytes: bytes, filename: str, on_step: Callable[[str], None] = lambda message: None) -> dict:
    """Process one document. Returns the extracted data, the validation report and the OCR text.

    on_step is called with the name of each stage as it starts: ocr, extract, zoom, validate.
    """
    started = time.perf_counter()
    logger.info("Processing a %s file", Path(filename).suffix.lower())
    pdf_bytes = remove_blank_pages(to_pdf_bytes(file_bytes, filename))
    on_step("ocr")
    ocr = document_ai.ocr_pdf(pdf_bytes)
    straightened = deskew.straighten(pdf_bytes, ocr.pages)
    if straightened:
        pdf_bytes = straightened
        ocr = document_ai.ocr_pdf(pdf_bytes)
    ocr_text = ocr.text
    on_step("extract")
    document = extraction.process_document(pdf_bytes, ocr_text)
    recovered = validation.complete_missing_fields(document, pdf_bytes, ocr_text)
    on_step("zoom")
    readings = regions.refine(document, pdf_bytes, ocr.pages)
    data = document.to_json()
    on_step("validate")
    report = validation.validate(data, ocr_text)
    report["recoveredOnSecondPass"] = recovered
    report["croppedReadings"] = readings
    logger.info("Finished in %.1fs, %d validation issues", time.perf_counter() - started, len(report["issues"]))
    return {"data": data, "validation": report, "ocrText": ocr_text,
            # The processed document and where each field sits on it, for highlighting.
            "pdf": pdf_bytes, "locations": locate.locate_fields(data, ocr.pages),
            "seconds": round(time.perf_counter() - started, 1)}


def main(path: str, output: str) -> int:
    source = Path(path)
    files = [source] if source.is_file() else sorted(
        p for p in source.glob("*") if p.suffix.lower() in SUPPORTED_SUFFIXES)
    if not files:
        logger.error("No supported files found in %s", source)
        return 1
    out_dir = Path(output)
    out_dir.mkdir(parents=True, exist_ok=True)
    failures = 0
    for file in files:
        try:
            result = execute(file.read_bytes(), file.name)
        except Exception:
            logger.exception("Failed to process %s", file.name)
            failures += 1
            continue
        for key, suffix in (("data", ".json"), ("validation", ".validation.json")):
            (out_dir / f"{file.stem}{suffix}").write_text(
                json.dumps(result[key], ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="A PDF/JPG file or a folder of them")
    parser.add_argument("--output", default="outputs")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("azure").setLevel(logging.WARNING)
    # The HTTP client logs full request URLs, including the endpoint name.
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    raise SystemExit(main(args.path, args.output))
