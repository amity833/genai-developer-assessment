"""Draw a field's location on a rendered page."""
import io

from PIL import Image, ImageDraw

HIGHLIGHT = (255, 140, 0)


def highlight(png: bytes, box) -> tuple[Image.Image, Image.Image]:
    """Return the page with the box drawn on it, and an enlarged view around the box."""
    page = Image.open(io.BytesIO(png)).convert("RGBA")
    width, height = page.size
    left, top, right, bottom = box[0] * width, box[1] * height, box[2] * width, box[3] * height

    overlay = Image.new("RGBA", page.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle((left, top, right, bottom), fill=(*HIGHLIGHT, 60), outline=(*HIGHLIGHT, 255),
                   width=max(width // 300, 2))
    marked = Image.alpha_composite(page, overlay).convert("RGB")

    pad_x, pad_y = width * 0.04, height * 0.02
    zoom_width = max(right - left + 2 * pad_x, width * 0.35)
    centre = (left + right) / 2
    zoom_left = min(max(centre - zoom_width / 2, 0), max(width - zoom_width, 0))
    zoom = marked.crop((int(zoom_left), int(max(top - pad_y, 0)),
                        int(min(zoom_left + zoom_width, width)), int(min(bottom + pad_y, height))))
    return marked, zoom
