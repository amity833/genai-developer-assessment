"""Straighten tilted or rotated pages before the position-based steps.

Checkbox pairing, cropped re-reads and highlighting all assume upright pages. Document Intelligence
reports the angle of each page; pages that are off are turned back, and the caller runs OCR again.
"""
import io
import logging

import pymupdf
from PIL import Image

import app.config as config

logger = logging.getLogger(__name__)

# Smaller tilts do not move text far enough to matter.
MIN_ANGLE = 1.0


def straighten(pdf_bytes: bytes, pages) -> bytes | None:
    """Return a PDF with the tilted pages turned upright, or None if no page needs it."""
    angles = {index: page.angle for index, page in enumerate(pages)
              if abs(getattr(page, "angle", None) or 0) >= MIN_ANGLE}
    if not angles:
        return None
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as source, pymupdf.open() as result:
        for index, page in enumerate(source):
            if index not in angles:
                result.insert_pdf(source, from_page=index, to_page=index)
                continue
            png = page.get_pixmap(dpi=config.RENDER_DPI).tobytes("png")
            # The reported angle is clockwise; PIL turns counter-clockwise.
            image = Image.open(io.BytesIO(png)).convert("RGB").rotate(
                angles[index], resample=Image.Resampling.BICUBIC, expand=True, fillcolor="white")
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=92)
            scale = 72 / config.RENDER_DPI
            upright = result.new_page(width=image.width * scale, height=image.height * scale)
            upright.insert_image(upright.rect, stream=buffer.getvalue())
        logger.info("Straightened %d tilted pages", len(angles))
        return result.tobytes(garbage=3, deflate=True)
