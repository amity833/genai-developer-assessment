"""Where each field sits on the page, so the UI can highlight it.

The form layout is fixed. Each field has an area, measured on the blank form, which is placed on the
scanned page using two captions found by OCR (so shifted or resized scans still line up). Inside that
area the box is tightened to the matching OCR words, or to the ticked checkbox.
"""
import re

from app.regions import LANDLINE_LABEL, MOBILE_LABEL
from app.validation import display_value, flatten

# Reference positions in PDF points: right edge and top of the mobile caption,
# and the distance between the right edges of the two phone captions.
REF_RIGHT, REF_TOP, REF_UNIT = 296.6, 355.7, 257.0

# field: (left, top, right, bottom) on the blank form, in PDF points
AREAS = {
    "lastName": (398, 237, 550, 259), "firstName": (232, 237, 398, 259), "idNumber": (66, 237, 234, 259),
    "gender": (420, 277, 520, 297), "dateOfBirth": (166, 273, 284, 294),
    "address.street": (398, 333, 550, 355), "address.houseNumber": (346, 333, 398, 355),
    "address.entrance": (300, 333, 346, 355), "address.apartment": (232, 333, 300, 355),
    "address.city": (110, 333, 232, 355), "address.postalCode": (42, 333, 110, 355),
    "address.poBox": (398, 333, 550, 355),
    "landlinePhone": (355, 368, 505, 391), "mobilePhone": (98, 368, 252, 391),
    "dateOfInjury": (242, 163, 360, 184), "timeOfInjury": (308, 424, 392, 444),
    "jobType": (62, 424, 265, 446), "accidentLocation": (60, 454, 495, 475),
    "accidentAddress": (60, 482, 553, 506), "accidentDescription": (60, 507, 420, 544),
    "injuredBodyPart": (60, 545, 480, 568), "signature": (48, 640, 182, 668),
    "formFillingDate": (59, 82, 186, 102), "formReceiptDateAtClinic": (206, 85, 336, 106),
    "medicalInstitutionFields.healthFundMember": (195, 702, 548, 721),
    "medicalInstitutionFields.natureOfAccident": (160, 735, 550, 758),
    "medicalInstitutionFields.medicalDiagnoses": (160, 735, 550, 758),
}
CHECKBOX_FIELDS = ("gender", "accidentLocation", "medicalInstitutionFields.healthFundMember")
PADDING = 0.004  # fraction of the page


def _bounds(polygon):
    xs, ys = polygon[0::2], polygon[1::2]
    return min(xs), min(ys), max(xs), max(ys)


def _union(boxes):
    lefts, tops, rights, bottoms = zip(*boxes)
    return min(lefts), min(tops), max(rights), max(bottoms)


def _inside(box, area):
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return area[0] <= x <= area[2] and area[1] <= y <= area[3]


def _squash(text):
    return re.sub(r"[\W_]+", "", str(text)).lower()


def _words_matching(words, value, area):
    target = _squash(value)
    matches = []
    for word in words:
        text, box = _squash(word.content), _bounds(word.polygon)
        if text and _inside(box, area) and (text in target or target in text):
            matches.append(box)
    return matches


def _checkbox_boxes(page, value, area):
    """The ticked mark in the area, together with the caption of the chosen option."""
    marks = [_bounds(m.polygon) for m in page.selection_marks or []
             if m.state == "selected" and _inside(_bounds(m.polygon), area)]
    if not marks:
        return []
    captions = [_bounds(line.polygon) for line in page.lines or []
                if value and _squash(line.content) == _squash(value) and _inside(_bounds(line.polygon), area)]
    return marks + captions


def locate_fields(data: dict, pages) -> dict:
    """Return {field: {"page": index, "box": (left, top, right, bottom) as page fractions}}."""
    for index, page in enumerate(pages):
        lines = {line.content.strip(): _bounds(line.polygon) for line in page.lines or []}
        if MOBILE_LABEL not in lines or LANDLINE_LABEL not in lines:
            continue
        mobile = lines[MOBILE_LABEL]
        scale = (lines[LANDLINE_LABEL][2] - mobile[2]) / REF_UNIT
        if scale <= 0:
            continue

        flat = flatten(data)
        locations = {}
        for field, (left, top, right, bottom) in AREAS.items():
            area = (mobile[2] + (left - REF_RIGHT) * scale, mobile[1] + (top - REF_TOP) * scale,
                    mobile[2] + (right - REF_RIGHT) * scale, mobile[1] + (bottom - REF_TOP) * scale)
            value = display_value(flat.get(field))
            if field in CHECKBOX_FIELDS:
                found = _checkbox_boxes(page, value, area)
            else:
                found = _words_matching(page.words or [], value, area) if value else []
            box = _union(found) if found else area
            locations[field] = {"page": index, "box": (
                max(box[0] / page.width - PADDING, 0), max(box[1] / page.height - PADDING, 0),
                min(box[2] / page.width + PADDING, 1), min(box[3] / page.height + PADDING, 1))}
        return locations
    return {}
