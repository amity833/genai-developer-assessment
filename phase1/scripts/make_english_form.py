"""Fill the blank BL/283 form with fictional English data, and write the matching true values.

Usage (from phase1/):  python scripts/make_english_form.py
"""
import json
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
BLANK = ROOT.parent / "phase1_data" / "283_raw.pdf"
OUT = ROOT / "test_forms"
NAME = "283_english"


def date(digits):
    return {"day": digits[:2], "month": digits[2:4], "year": digits[4:]}


# Checkbox values stay in Hebrew: the entries are English, but the printed labels of this form are not.
TRUTH = {
    "lastName": "Miller", "firstName": "Daniel", "idNumber": "123456782", "gender": "זכר",
    "dateOfBirth": date("14031988"),
    "address": {"street": "Herzl", "houseNumber": "27", "entrance": "2", "apartment": "8",
                "city": "Tel Aviv", "postalCode": "6423806", "poBox": ""},
    "landlinePhone": "036123456", "mobilePhone": "0523456789", "jobType": "Carpentry workshop",
    "dateOfInjury": date("09062025"), "timeOfInjury": "10:45", "accidentLocation": "במפעל",
    "accidentAddress": "14 HaMasger Street, Tel Aviv",
    "accidentDescription": "I cut my hand while operating an electric saw.",
    "injuredBodyPart": "Right hand", "signature": "D. Miller",
    "formFillingDate": date("10062025"), "formReceiptDateAtClinic": date("12062025"),
    "medicalInstitutionFields": {"healthFundMember": "מכבי", "natureOfAccident": "", "medicalDiagnoses": ""},
}

# Positions in PDF points: (first digit box x, baseline y, distance between boxes)
DIGIT_BOXES = {
    "formFillingDate": (63, 97, 15.7), "formReceiptDateAtClinic": (211, 100, 15.6),
    "dateOfInjury": (247, 178, 14.3), "idNumber": (71, 253, 17.3), "dateOfBirth": (171, 288, 14.2),
    "landlinePhone": (361, 383, 14.4), "mobilePhone": (103, 383, 14.7),
}
TEXTS = {  # field: (x, baseline y, font size)
    "lastName": (420, 253, 12), "firstName": (240, 253, 12),
    "address.street": (420, 349, 12), "address.houseNumber": (351, 349, 12),
    "address.entrance": (320, 349, 12), "address.apartment": (250, 349, 12),
    "address.city": (170, 349, 12), "address.postalCode": (48, 349, 12),
    "timeOfInjury": (319, 439, 12), "jobType": (130, 439, 11),
    "accidentAddress": (350, 499, 11), "accidentDescription": (150, 521, 11),
    "injuredBodyPart": (380, 559, 12),
}
TICKS = [(510, 287), (488, 464), (316, 712)]  # male, factory, Maccabi


def lookup(path):
    value = TRUTH
    for key in path.split("."):
        value = value[key]
    return value


def main():
    OUT.joinpath("golden").mkdir(parents=True, exist_ok=True)
    with pymupdf.open(BLANK) as doc:
        page = doc[0]
        for field, (x, y, step) in DIGIT_BOXES.items():
            value = lookup(field)
            digits = "".join(value.values()) if isinstance(value, dict) else value
            for i, digit in enumerate(digits):
                page.insert_text((x + i * step, y), digit, fontname="cour", fontsize=13)
        for field, (x, y, size) in TEXTS.items():
            page.insert_text((x, y), lookup(field), fontname="helv", fontsize=size)
        injury = TRUTH["dateOfInjury"]
        page.insert_text((423, 439), "{day}.{month}.{year}".format(**injury), fontname="helv", fontsize=12)
        page.insert_text((434, 661), f"{TRUTH['firstName']} {TRUTH['lastName']}", fontname="helv", fontsize=11)
        page.insert_text((80, 661), TRUTH["signature"], fontname="tiit", fontsize=14)
        for x, y in TICKS:
            page.draw_polyline([(x - 4, y), (x - 1, y + 4), (x + 6, y - 6)], color=(0, 0, 0), width=1.6)
        doc.save(OUT / f"{NAME}.pdf", garbage=3, deflate=True)
    (OUT / "golden" / f"{NAME}.json").write_text(json.dumps(TRUTH, ensure_ascii=False, indent=2) + "\n",
                                                 encoding="utf-8")
    print(f"Wrote {OUT / NAME}.pdf")


if __name__ == "__main__":
    main()
