"""Re-read small, error-prone areas of the form from enlarged crops.

Phone digit boxes and the signing line are located relative to labels found by OCR.
The unit of length is the distance between the two phone labels, so the crops follow
the scale of the scan. If the labels are not found, the first-pass values are kept.
"""
import base64
import io
import logging
import math
import re
from dataclasses import dataclass

import pymupdf
from PIL import Image

import app.models as models
from app.utils import read_prompt

logger = logging.getLogger(__name__)

CROP_DPI = 400
MOBILE_LABEL, LANDLINE_LABEL, SIGNATURE_LABEL = "טלפון נייד", "טלפון קווי", "חתימה"
PHONE_PATTERNS = {"mobilePhone": r"05\d{8}", "landlinePhone": r"0[23489]\d{7}|07\d{8}"}
# A pixel is ink if it is this much darker than the paper.
INK_CONTRAST = 70
# Rows and columns darker than these shares are printed rules, not handwriting.
RULE_ROW_SHARE = 0.4
RULE_COLUMN_SHARE = 0.8
# Rows next to a rule hold its blurred edges.
RULE_EDGE_ROWS = 3
# Tilt of printed rules that is still recognised, in degrees. Larger tilts are straightened before OCR.
MAX_RULE_TILT = 1.5
TILT_STEP = 0.05
# Share of inked pixels above which the signing line counts as written on.
MIN_INK_SHARE = 0.003


@dataclass
class Region:
    page: int
    box: tuple[float, float, float, float]  # fractions of the page


def _bounds(polygon):
    xs, ys = polygon[0::2], polygon[1::2]
    return min(xs), min(ys), max(xs), max(ys)


def locate_regions(pages) -> dict[str, Region]:
    """Find the crop areas on the first page that carries both phone labels."""
    for index, page in enumerate(pages):
        lines = {line.content.strip(): _bounds(line.polygon) for line in page.lines or []}
        if MOBILE_LABEL not in lines or LANDLINE_LABEL not in lines:
            continue
        mobile, landline = lines[MOBILE_LABEL], lines[LANDLINE_LABEL]
        unit = landline[2] - mobile[2]
        if unit <= 0:
            continue

        def region(left, top, right, bottom):
            return Region(index, (max(left / page.width, 0), max(top / page.height, 0),
                                  min(right / page.width, 1), min(bottom / page.height, 1)))

        regions = {
            name: region(box[2] - 0.83 * unit, box[1] - 0.03 * unit, box[2] + 0.03 * unit, box[1] + 0.16 * unit)
            for name, box in (("mobilePhone", mobile), ("landlinePhone", landline))
        }
        for word in page.words or []:
            if SIGNATURE_LABEL in word.content:
                _, top, right, bottom = _bounds(word.polygon)
                middle = (top + bottom) / 2
                # Stops short of the "X" printed next to the label.
                regions["signature"] = region(right - 0.68 * unit, middle - 0.09 * unit,
                                              right - 0.165 * unit, middle + 0.025 * unit)
                break
        return regions
    return {}


def crop(pdf_bytes: bytes, region: Region) -> bytes:
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        page = doc[region.page]
        width, height = page.rect.width, page.rect.height
        left, top, right, bottom = region.box
        clip = pymupdf.Rect(left * width, top * height, right * width, bottom * height)
        return page.get_pixmap(dpi=CROP_DPI, clip=clip).tobytes("png")


def ink_share(png: bytes) -> float:
    """Share of pixels holding writing, ignoring printed rules, including slightly tilted ones.

    A rule fills most of a row or column. A tilted one is spread over several rows, so the crop is
    sheared over a small range of angles, and the angle that best lines the rules up is used.
    """
    image = Image.open(io.BytesIO(png)).convert("L")
    width, height = image.size
    histogram = image.histogram()
    paper = next(level for level in range(255, -1, -1) if sum(histogram[level:]) >= width * height / 2)
    mask = image.point(lambda p: 255 if p < paper - INK_CONTRAST else 0)
    # Vertical rules and page edges.
    for column in range(width):
        if mask.crop((column, 0, column + 1, height)).histogram()[255] >= RULE_COLUMN_SHARE * height:
            mask.paste(0, (column, 0, column + 1, height))
    # Room above and below, so that shearing does not push pixels out of the picture.
    margin = int(width * math.tan(math.radians(MAX_RULE_TILT))) + 1
    padded = Image.new("L", (width, height + 2 * margin), 0)
    padded.paste(mask, (0, margin))

    def writing(degrees: float) -> int:
        slope = math.tan(math.radians(degrees))
        pixels = padded.transform(padded.size, Image.Transform.AFFINE,
                                  (1, 0, 0, slope, 1, -slope * width / 2)).tobytes()
        rows = [pixels[start:start + width].count(255) for start in range(0, len(pixels), width)]
        rules = {near for row, count in enumerate(rows) if count >= RULE_ROW_SHARE * width
                 for near in range(row - RULE_EDGE_ROWS, row + RULE_EDGE_ROWS + 1)}
        return sum(count for row, count in enumerate(rows) if row not in rules)

    steps = round(MAX_RULE_TILT / TILT_STEP)
    return min(writing(step * TILT_STEP) for step in range(-steps, steps + 1)) / (width * height)


def _read_crop(png: bytes, prompt_name: str) -> str:
    url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    answer = models.generate_from_images([url], read_prompt(f"regions/{prompt_name}.md"),
                                         read_prompt("regions/system.md"))
    return str(answer.get("value") or "").strip()


def _read_phone(pdf_bytes: bytes, region: Region, name: str, current: str) -> tuple[str, dict]:
    reading = re.sub(r"\D", "", _read_crop(crop(pdf_bytes, region), "phone"))
    reading = "" if reading == "0" else reading
    valid = [v for v in (reading, current) if re.fullmatch(PHONE_PATTERNS[name], v)]
    # Prefer the enlarged read, but never replace a well-formed number with a malformed one.
    chosen = valid[0] if valid else (reading or current)
    return chosen, {"firstPass": current, "cropRead": reading, "used": chosen}


def _read_signature(pdf_bytes: bytes, region: Region, current: str) -> tuple[str, dict]:
    png = crop(pdf_bytes, region)
    share = ink_share(png)
    reading = ""
    if share >= MIN_INK_SHARE:
        reading = _read_crop(png, "signature") or "חתום"
    return reading, {"firstPass": current, "cropRead": reading, "used": reading, "inkShare": round(share, 4)}


def refine(document, pdf_bytes: bytes, pages) -> dict:
    """Update phone numbers and signature from enlarged crops. Returns what was read, per field."""
    regions = locate_regions(pages)
    if not regions:
        logger.warning("Form labels not found; skipping the cropped re-read")
    readings = {}
    for name, region in regions.items():
        current = document.data[name]
        try:
            if name == "signature":
                document.data[name], readings[name] = _read_signature(pdf_bytes, region, current)
            else:
                document.data[name], readings[name] = _read_phone(pdf_bytes, region, name, current)
        except Exception:
            logger.warning("Cropped re-read of %s failed; keeping the first-pass value", name, exc_info=True)
    return readings
