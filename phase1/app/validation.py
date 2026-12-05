"""Accuracy and completeness validation of an extracted form.

1. complete_missing_fields - second LLM read of critical fields that came back empty.
2. validate - deterministic checks: completeness, formats, ID checksum,
   date consistency and grounding of values in the OCR text.
The extracted JSON is never "corrected" by the checks; they only report.
"""
import json
import logging
import re
from datetime import date

import app.models as models
from app.utils import digits_only, read_prompt

logger = logging.getLogger(__name__)

CRITICAL_FIELDS = ("lastName", "firstName", "idNumber", "dateOfInjury", "accidentDescription")
# Normally left empty by the applicant, so they do not count against completeness.
OPTIONAL_FIELDS = {
    "address.entrance", "address.apartment", "address.poBox", "address.postalCode", "landlinePhone",
    "formReceiptDateAtClinic", "medicalInstitutionFields.healthFundMember",
    "medicalInstitutionFields.natureOfAccident", "medicalInstitutionFields.medicalDiagnoses",
}
DATE_FIELDS = ("dateOfBirth", "dateOfInjury", "formFillingDate", "formReceiptDateAtClinic")
FREE_TEXT_FIELDS = ("lastName", "firstName", "jobType", "address.street", "address.city",
                    "accidentAddress", "accidentDescription", "injuredBodyPart")
NUMBER_FIELDS = ("idNumber", "landlinePhone", "mobilePhone", "address.postalCode")
FORM_MARKERS = ("ביטוח לאומי", "לביטוח לאומי", "National Insurance")


def flatten(data: dict, prefix: str = "") -> dict:
    """Flatten to dot-notation fields. A date counts as a single field."""
    flat = {}
    for key, value in data.items():
        path = f"{prefix}{key}"
        if isinstance(value, dict) and path not in DATE_FIELDS:
            flat.update(flatten(value, f"{path}."))
        else:
            flat[path] = value
    return flat


def is_empty(value) -> bool:
    return not any(value.values()) if isinstance(value, dict) else not value


def complete_missing_fields(document, pdf_bytes: bytes, ocr_text: str) -> list[str]:
    """Re-read critical fields that are empty. Existing values are never overwritten."""
    missing = [f for f in CRITICAL_FIELDS if is_empty(document.data[f])]
    if not missing:
        return []
    requested = [f"{f}.{part}" if f in DATE_FIELDS else f for f in missing
                 for part in (("day", "month", "year") if f in DATE_FIELDS else ("",))]
    prompt = read_prompt("validation/missing_fields.md").replace("{fields}", json.dumps(requested))
    try:
        answer = models.generate(pdf_bytes, prompt, read_prompt("validation/system.md"), ocr_text=ocr_text)
    except Exception:
        logger.warning("Second pass for missing fields failed; keeping first-pass result", exc_info=True)
        return []

    candidate = {}
    for key, value in answer.items():
        field, _, part = key.partition(".")
        if part:
            if not isinstance(candidate.get(field), dict):
                candidate[field] = {}
            candidate[field][part] = value
        elif not isinstance(candidate.get(field), dict):
            candidate[field] = value
    cleaned = document.clean_data(candidate)

    recovered = [f for f in missing if not is_empty(cleaned[f])]
    for field in recovered:
        document.data[field] = cleaned[field]
    logger.info("Second pass recovered %d of %d missing fields", len(recovered), len(missing))
    return recovered


def validate_israeli_id_number(id_number: str) -> bool:
    """Israeli ID check digit: 9 digits, weights alternate 1,2, digit sum divisible by 10."""
    if len(id_number) != 9 or not id_number.isdigit():
        return False
    total = sum(sum(divmod(int(d) * (i % 2 + 1), 10)) for i, d in enumerate(id_number))
    return total % 10 == 0


def to_date(value: dict) -> date | None:
    if len(value.get("year", "")) != 4:
        return None
    try:
        return date(int(value["year"]), int(value["month"]), int(value["day"]))
    except (ValueError, KeyError):
        return None


def display_value(value) -> str:
    """A field value as shown in the report: dates as DD/MM/YYYY, anything missing as ""."""
    if isinstance(value, dict):
        return "/".join(value.get(k, "") for k in ("day", "month", "year")) if any(value.values()) else ""
    return value or ""


def make_issue(field: str, severity: str, code: str, message: str, **params) -> dict:
    """message is the English text; code and params let the UI translate it."""
    return {"field": field, "severity": severity, "code": code, "message": message, "params": params}


def _check_formats(flat: dict, issues: list) -> None:
    def add(field, code, message, severity="error", **params):
        issues.append(make_issue(field, severity, code, message, **params))

    id_number = flat["idNumber"]
    if id_number and len(id_number) != 9:
        add("idNumber", "id_length", f"Israeli ID must have 9 digits, got {len(id_number)}", got=len(id_number))
    elif id_number and not validate_israeli_id_number(id_number):
        add("idNumber", "check_digit", "Check digit does not match", "warning")

    mobile = flat["mobilePhone"]
    if mobile and not re.fullmatch(r"05\d{8}", mobile):
        add("mobilePhone", "mobile_format", "Expected 10 digits starting with 05")
    landline = flat["landlinePhone"]
    if landline and not re.fullmatch(r"0[23489]\d{7}|07\d{8}", landline):
        add("landlinePhone", "landline_format", "Not a valid Israeli landline number", "warning")

    postal = flat["address.postalCode"]
    if postal and not re.fullmatch(r"\d{5}|\d{7}", postal):
        add("address.postalCode", "postal_format", "Israeli postal codes have 7 digits (5 in the old format)", "warning")

    time_value = flat["timeOfInjury"]
    if time_value and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time_value):
        add("timeOfInjury", "time_format", "Expected HH:MM")


def _check_dates(flat: dict, issues: list) -> None:
    dates = {}
    for field in DATE_FIELDS:
        if is_empty(flat[field]):
            continue
        parsed = to_date(flat[field])
        if parsed is None:
            issues.append(make_issue(field, "error", "date_invalid", "Not a complete, valid date"))
        elif parsed > date.today():
            issues.append(make_issue(field, "error", "date_future", "Date is in the future"))
        else:
            dates[field] = parsed

    order = (("dateOfBirth", "dateOfInjury"), ("dateOfInjury", "formFillingDate"),
             ("dateOfInjury", "formReceiptDateAtClinic"), ("formFillingDate", "formReceiptDateAtClinic"))
    for earlier, later in order:
        if earlier in dates and later in dates and dates[earlier] > dates[later]:
            issues.append(make_issue(later, "warning", "date_order", f"Is earlier than {earlier}", earlier=earlier))


def _check_grounding(flat: dict, ocr_text: str) -> tuple[int, list]:
    """Check that extracted text and numbers really occur in the OCR output."""
    def squash(text):
        return re.sub(r"[\W_]+", "", text).lower()

    text, digits = squash(ocr_text), digits_only(ocr_text)
    checks = {}
    for field in FREE_TEXT_FIELDS:
        if flat[field]:
            words = [squash(w) for w in flat[field].split() if squash(w)]
            checks[field] = sum(w in text for w in words) >= 0.8 * len(words)
    for field in NUMBER_FIELDS:
        if flat[field]:
            checks[field] = flat[field] in digits
    for field in DATE_FIELDS:
        if not is_empty(flat[field]):
            value = flat[field]
            checks[field] = value["day"] + value["month"] + value["year"] in digits
    return len(checks), [field for field, found in checks.items() if not found]


def validate(data: dict, ocr_text: str) -> dict:
    flat = flatten(data)
    issues = []
    if ocr_text and not any(marker in ocr_text for marker in FORM_MARKERS):
        issues.append(make_issue("document", "warning", "not_form",
                                 "This does not look like a National Insurance form"))
    _check_formats(flat, issues)
    _check_dates(flat, issues)

    checked, ungrounded = _check_grounding(flat, ocr_text)
    issues.extend(make_issue(f, "warning", "not_in_ocr", "Value not found in the OCR text - verify manually")
                  for f in ungrounded)

    for issue in issues:
        issue["value"] = display_value(flat.get(issue["field"]))

    expected = [f for f in flat if f not in OPTIONAL_FIELDS]
    missing = [f for f in expected if is_empty(flat[f])]
    return {
        "completeness": {
            "filledFields": sum(not is_empty(v) for v in flat.values()),
            "totalFields": len(flat),
            "expectedFieldsScore": round(1 - len(missing) / len(expected), 3),
            "missingExpectedFields": missing,
        },
        "accuracy": {
            "groundedInOcrScore": round(1 - len(ungrounded) / checked, 3) if checked else None,
            "fieldsCheckedAgainstOcr": checked,
        },
        "issues": issues,
        "isValid": not any(i["severity"] == "error" for i in issues),
    }
