"""Deterministic cleanup of values returned by the model."""
import re

from app.utils import digits_only

_EMPTY_MARKERS = {"null", "none", "n/a"}
_HEALTH_FUNDS = ("כללית", "מאוחדת", "מכבי", "לאומית", "Clalit", "Meuhedet", "Maccabi", "Leumit")
_NOT_A_MEMBER = ("אינו חבר", "not a member")


def normalize_text(value) -> str:
    if value is None or isinstance(value, (bool, dict, list)):
        return ""
    text = re.sub(r"\s+", " ", str(value)).strip().strip("_").strip()
    return "" if text.lower() in _EMPTY_MARKERS else text


def normalize_id(value) -> str:
    """Digits only. No padding or truncation: a wrong length must stay visible to validation."""
    return digits_only(value)


def normalize_health_fund(value) -> str:
    """Section 5 holds one fund or "not a member". Anything else, such as a bare "member" caption, is dropped."""
    text = normalize_text(value)
    if any(marker in text.lower() for marker in _NOT_A_MEMBER):
        return text
    funds = [fund for fund in _HEALTH_FUNDS if fund.lower() in text.lower()]
    return funds[0] if len(funds) == 1 else ""


def normalize_phone(value) -> str:
    digits = digits_only(value)
    if digits.startswith("972"):
        # "+972-050..." keeps the local zero after the country code.
        digits = "0" + digits[3:].lstrip("0")
    # A lone "0" is the mark pre-printed on the form.
    return "" if digits in ("", "0") else digits


def normalize_date(value) -> dict:
    value = value if isinstance(value, dict) else {}
    day, month, year = (digits_only(value.get(k)) for k in ("day", "month", "year"))
    return {"day": day.zfill(2) if day else "", "month": month.zfill(2) if month else "", "year": year}


def normalize_time(value) -> str:
    text = normalize_text(value)
    match = re.fullmatch(r"(\d{1,2})[:.](\d{2})", text) or re.fullmatch(r"(\d{2})(\d{2})", text)
    return f"{int(match[1]):02d}:{match[2]}" if match else text
