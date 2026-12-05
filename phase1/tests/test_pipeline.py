"""Offline tests: both Azure services are replaced with fakes."""
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pymupdf
import pytest
from PIL import Image, ImageDraw

import app.deskew as deskew
import app.document_ai as document_ai
import app.i18n as i18n
import app.locate as locate
import app.models as models
import app.pipeline as pipeline
import app.regions as regions
from app.extraction.documents import NationalInsurance283
from app.hebrew import to_hebrew_keys
from app.validation import complete_missing_fields, validate, validate_israeli_id_number

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT.parent / "phase1_data"


def golden(name):
    return json.loads((ROOT / "golden_set" / f"{name}.json").read_text(encoding="utf-8"))


def image_bytes(color):
    buffer = io.BytesIO()
    Image.new("RGB", (200, 200), color).save(buffer, format="JPEG")
    return buffer.getvalue()


def test_schema_is_enforced():
    cleaned = NationalInsurance283().clean_data(
        {"lastName": None, "landlinePhone": "0", "mobilePhone": "050-247 4947", "timeOfInjury": "9.05",
         "dateOfBirth": {"day": 2, "month": "2", "year": "1995"}, "extra": "x"})
    assert "extra" not in cleaned
    assert cleaned["lastName"] == cleaned["landlinePhone"] == cleaned["address"]["city"] == ""
    assert cleaned["mobilePhone"] == "0502474947"
    assert cleaned["timeOfInjury"] == "09:05"
    assert cleaned["dateOfBirth"] == {"day": "02", "month": "02", "year": "1995"}


def test_empty_id_is_not_padded():
    assert NationalInsurance283().clean_data({})["idNumber"] == ""


def test_id_checksum():
    assert validate_israeli_id_number("000000018")
    assert not validate_israeli_id_number("000000019")
    assert not validate_israeli_id_number("8775245631")


def test_validation_reports_problems():
    report = validate(golden("283_ex1"), "המוסד לביטוח לאומי")
    flagged = {(i["field"], i["severity"]) for i in report["issues"]}
    assert ("idNumber", "error") in flagged
    assert ("formReceiptDateAtClinic", "warning") in flagged
    assert not report["isValid"]
    values = {i["field"]: i["value"] for i in report["issues"]}
    assert values["idNumber"] == "8775245631"
    assert values["formReceiptDateAtClinic"] == "02/02/1999"
    assert values["lastName"] == "טננהוים"
    assert report["accuracy"]["groundedInOcrScore"] == 0


def test_hebrew_keys():
    assert to_hebrew_keys(golden("283_ex1"))["תאריך לידה"]["שנה"] == "1995"


def test_bad_inputs():
    with pytest.raises(ValueError, match="Unsupported"):
        pipeline.to_pdf_bytes(b"x", "a.docx")
    with pytest.raises(ValueError, match="blank"):
        pipeline.remove_blank_pages(pipeline.to_pdf_bytes(image_bytes("white"), "a.jpg"))


def test_end_to_end_with_second_pass(monkeypatch):
    truth = golden("283_ex1")
    answers = [{**truth, "firstName": ""}, {"firstName": truth["firstName"], "lastName": "must not overwrite"}]
    monkeypatch.setattr(document_ai, "ocr_pdf", lambda pdf: document_ai.OcrResult("ביטוח לאומי"))
    monkeypatch.setattr(models, "generate", lambda *a, **k: answers.pop(0))
    result = pipeline.execute((SAMPLES / "283_ex1.pdf").read_bytes(), "283_ex1.pdf")
    assert result["data"] == truth
    assert result["validation"]["recoveredOnSecondPass"] == ["firstName"]


def test_pages_render_for_vision():
    urls = models.render_pages((SAMPLES / "283_ex1.pdf").read_bytes(), dpi=50)
    assert len(urls) == 2 and urls[0].startswith("data:image/png;base64,")


@pytest.mark.parametrize("labels, mark_x, expected", [
    ([("מאוחדת", 4.5, 5.0), ("כללית", 5.3, 5.6), ("הנפגע חבר", 5.9, 7.2)], 5.7, "כללית"),
    ([("Male", 2.0, 2.4), ("Female", 3.0, 3.5)], 1.8, "Male"),
])
def test_checkbox_is_paired_by_position(labels, mark_x, expected):
    def polygon(left, right):
        return [left, 1.0, right, 1.0, right, 1.15, left, 1.15]

    page = SimpleNamespace(
        width=8.5,
        selection_marks=[SimpleNamespace(state="selected", polygon=polygon(mark_x, mark_x + 0.15))],
        lines=[SimpleNamespace(content=text, polygon=polygon(left, right)) for text, left, right in labels],
    )
    assert document_ai.ticked_labels(page) == [expected]


def ocr_line(content, left, top, right, bottom):
    return SimpleNamespace(content=content, polygon=[left, top, right, top, right, bottom, left, bottom])


def form_page():
    """Label positions on the real form, in inches."""
    return SimpleNamespace(
        width=8.5, height=11.0,
        lines=[ocr_line("טלפון נייד", 3.59, 4.94, 4.12, 5.09), ocr_line("טלפון קווי", 7.16, 4.94, 7.69, 5.09)],
        words=[ocr_line("חתימהX", 2.52, 9.08, 3.07, 9.26)],
    )


@pytest.mark.parametrize("sample, signed", [("283_ex1", False), ("283_ex2", False), ("283_ex3", True)])
def test_signing_line_ink(sample, signed):
    area = regions.locate_regions([form_page()])["signature"]
    share = regions.ink_share(regions.crop((SAMPLES / f"{sample}.pdf").read_bytes(), area))
    assert (share >= regions.MIN_INK_SHARE) == signed


def test_crop_read_never_replaces_a_valid_number_with_a_malformed_one(monkeypatch):
    document = NationalInsurance283()
    document.data.update(mobilePhone="0523456789", landlinePhone="8975423541")
    monkeypatch.setattr(models, "generate_from_images", lambda *a, **k: {"value": "0975423541"})
    regions.refine(document, (SAMPLES / "283_ex3.pdf").read_bytes(), [form_page()])
    assert document.data["mobilePhone"] == "0523456789"
    assert document.data["landlinePhone"] == "0975423541"


def test_field_locations_follow_the_scan():
    page = form_page()
    page.selection_marks = []
    page.words.append(ocr_line("0502474947", 1.4, 5.15, 3.4, 5.35))
    found = locate.locate_fields(golden("283_ex1"), [page])
    assert set(found) == set(locate.AREAS)
    left, top, right, bottom = found["mobilePhone"]["box"]
    assert left == pytest.approx(1.4 / 8.5 - locate.PADDING) and right == pytest.approx(3.4 / 8.5 + locate.PADDING)
    assert found["lastName"]["box"][0] > found["firstName"]["box"][0] > found["idNumber"]["box"][0]
    assert locate.locate_fields(golden("283_ex1"), []) == {}


def test_every_text_exists_in_both_languages():
    for table in (i18n.TEXT, i18n.ISSUES, i18n.INPUT_ERRORS):
        assert table["en"].keys() == table["he"].keys()
    for issue in validate(golden("283_ex1"), "x")["issues"]:
        assert i18n.issue_message(issue, "he") != issue["message"]


@pytest.mark.parametrize("value, expected", [
    ("מאוחדת", "מאוחדת"), ("קופת חולים מכבי", "מכבי"), ("Clalit", "Clalit"),
    ("הנפגע אינו חבר בקופת חולים", "הנפגע אינו חבר בקופת חולים"),
    ("הנפגע חבר בקופת חולים", ""), ("כללית / מכבי", ""), ("", ""),
])
def test_health_fund_accepts_only_a_fund_or_not_a_member(value, expected):
    cleaned = NationalInsurance283().clean_data({"medicalInstitutionFields": {"healthFundMember": value}})
    assert cleaned["medicalInstitutionFields"]["healthFundMember"] == expected


@pytest.mark.parametrize("value", ["+972-50-123-4567", "+972-050-123-4567", "050-1234567"])
def test_country_code_is_replaced_by_one_zero(value):
    assert NationalInsurance283().clean_data({"mobilePhone": value})["mobilePhone"] == "0501234567"


@pytest.mark.parametrize("answer", [
    {"dateOfInjury": "", "dateOfInjury.day": "14", "dateOfInjury.month": "04", "dateOfInjury.year": "1999"},
    {"dateOfInjury.day": "14", "dateOfInjury.month": "04", "dateOfInjury.year": "1999", "dateOfInjury": ""},
])
def test_second_pass_tolerates_mixed_date_keys(monkeypatch, answer):
    monkeypatch.setattr(models, "generate", lambda *a, **k: answer)
    document = NationalInsurance283()
    assert "dateOfInjury" in complete_missing_fields(document, b"", "")
    assert document.data["dateOfInjury"] == {"day": "14", "month": "04", "year": "1999"}


def test_upright_pages_are_left_alone():
    pdf = (SAMPLES / "283_ex1.pdf").read_bytes()
    assert deskew.straighten(pdf, [SimpleNamespace(angle=0.3), SimpleNamespace(angle=None)]) is None


def test_rotated_page_is_turned_upright():
    pdf = (SAMPLES / "283_ex1.pdf").read_bytes()
    result = deskew.straighten(pdf, [SimpleNamespace(angle=90.0), SimpleNamespace(angle=0.0)])
    with pymupdf.open(stream=pdf, filetype="pdf") as before, pymupdf.open(stream=result, filetype="pdf") as after:
        assert len(after) == len(before)
        assert after[0].rect.width == pytest.approx(before[0].rect.height, abs=1)
        assert after[1].rect == before[1].rect


@pytest.mark.parametrize("tilt", [-0.8, -0.3, 0.3, 0.8])
def test_a_tilted_signing_line_is_not_a_signature(tilt):
    image = Image.new("L", (740, 165), 255)
    ImageDraw.Draw(image).rectangle((40, 120, 739, 123), fill=40)
    image = image.rotate(tilt, fillcolor=255, resample=Image.Resampling.BICUBIC)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    assert regions.ink_share(buffer.getvalue()) < regions.MIN_INK_SHARE
