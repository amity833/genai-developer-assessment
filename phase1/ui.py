import hashlib
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pymupdf
import streamlit as st

import app.pipeline as pipeline
from app.errors import InputError
from app.hebrew import to_hebrew_keys
from app.highlight import highlight
from app.i18n import INPUT_ERRORS, LANGUAGES, TEXT, field_label, issue_message
from app.validation import display_value, flatten

ROOT = Path(__file__).resolve().parent
SAMPLES = {path.name: path for path in
           [*sorted((ROOT.parent / "phase1_data").glob("*_ex*.pdf")), *sorted((ROOT / "test_forms").glob("*.pdf"))]}
PREVIEW_DPI = 150

# Tall rows let the data grid wrap long notes and values (up to four lines).
ROW_HEIGHT = 88
# Fields in the order they appear on the paper form.
FIELD_ORDER = [
    "lastName", "firstName", "idNumber", "gender", "dateOfBirth",
    "address.street", "address.houseNumber", "address.entrance", "address.apartment", "address.city",
    "address.postalCode", "address.poBox", "landlinePhone", "mobilePhone",
    "dateOfInjury", "timeOfInjury", "jobType", "accidentLocation", "accidentAddress", "accidentDescription",
    "injuredBodyPart", "signature", "formFillingDate", "formReceiptDateAtClinic",
    "medicalInstitutionFields.healthFundMember", "medicalInstitutionFields.natureOfAccident",
    "medicalInstitutionFields.medicalDiagnoses",
]


@st.cache_resource
def setup_logging() -> None:
    log_dir = ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(),
                  RotatingFileHandler(log_dir / "app.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8")],
    )
    # The Azure SDK logs every HTTP request at INFO level.
    logging.getLogger("azure").setLevel(logging.WARNING)
    # The HTTP client logs full request URLs, including the endpoint name.
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)


@st.cache_data(show_spinner=False, max_entries=10)
def preview_pages(file_bytes: bytes, filename: str) -> list[bytes]:
    pdf_bytes = pipeline.to_pdf_bytes(file_bytes, filename)
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        return [page.get_pixmap(dpi=PREVIEW_DPI).tobytes("png") for page in doc.pages(0, min(len(doc), 5))]


def apply_style(lang: str) -> None:
    t = TEXT[lang]
    # The file uploader's built-in texts cannot be translated through Streamlit, so they are replaced here.
    css = f"""
    [data-testid="stFileUploaderDropzoneInstructions"] {{ display: none; }}
    [data-testid="stFileUploaderDropzone"] button {{ font-size: 0; }}
    [data-testid="stFileUploaderDropzone"] button * {{ display: none; }}
    [data-testid="stFileUploaderDropzone"] button::after {{ content: "{t['upload_button']}"; font-size: 1rem; }}
    """
    if lang == "he":
        css += """
    .stApp { direction: rtl; }
    .stApp p, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp label { text-align: right; }
    .stMarkdown ol, .stMarkdown ul { padding-right: 1.2rem; padding-left: 0; }
    /* The data grid is drawn left to right; its columns are reversed instead. JSON and OCR text stay as is. */
    [data-testid="stDataFrame"], [data-testid="stJson"], [data-testid="stButtonGroup"] { direction: ltr; }
    """
    st.html(f"<style>{css}</style>")


def isolate(name: str) -> str:
    """Keep a left-to-right file name readable inside Hebrew text."""
    return f"\u2066{name}\u2069"


def ordered(rows: list[dict], lang: str) -> list[dict]:
    return [dict(reversed(list(row.items()))) for row in rows] if lang == "he" else rows


def field_problems(report: dict, lang: str) -> dict:
    problems = {f: ("missing", issue_message({"code": "missing_field"}, lang))
                for f in report["completeness"]["missingExpectedFields"]}
    # Errors are applied last so they win over warnings on the same field.
    for issue in sorted(report["issues"], key=lambda i: i["severity"] == "error"):
        previous = problems.get(issue["field"], ("", ""))[1]
        message = issue_message(issue, lang)
        problems[issue["field"]] = (issue["severity"], f"{previous}; {message}" if previous else message)
    return problems


def show_fields(result: dict, lang: str, key: str) -> str | None:
    """The field table. Returns the field of the selected row."""
    t = TEXT[lang]
    flat = flatten(result["data"])
    problems = field_problems(result["validation"], lang)
    rows = []
    for field in FIELD_ORDER:
        value = display_value(flat[field])
        severity, note = problems.get(field, ("ok" if value else "empty", ""))
        rows.append({t["field"]: field_label(field, lang), t["value"]: value or '""', t["status"]: t[severity],
                     t["note"]: note})
    # Narrow enough to fit the results panel without sideways scrolling; the grid stretches them on wide screens.
    widths = {"field": 100, "value": 110, "status": 80, "note": 160}
    columns = {t[name]: st.column_config.TextColumn(width=width) for name, width in widths.items()}
    st.caption(t["click_row"])
    event = st.dataframe(ordered(rows, lang), hide_index=True, width="stretch", height=720,
                         row_height=ROW_HEIGHT, column_config=columns, on_select="rerun", selection_mode="single-row", key=f"fields-{key}-{lang}")
    if not event.selection.rows:
        return None
    return FIELD_ORDER[event.selection.rows[0]]


def show_results(result: dict, filename: str, lang: str, key: str) -> str | None:
    t = TEXT[lang]
    data, report = result["data"], result["validation"]
    errors = sum(i["severity"] == "error" for i in report["issues"])
    warnings = len(report["issues"]) - errors
    if errors:
        st.error(t["has_errors"].format(errors=errors, warnings=warnings))
    elif warnings:
        st.warning(t["has_warnings"].format(warnings=warnings))
    else:
        st.success(t["clean"])

    completeness, grounding, duration = st.columns(3)
    completeness.metric(t["completeness"], f"{report['completeness']['expectedFieldsScore']:.0%}",
                        help=t["completeness_help"], border=True)
    score = report["accuracy"]["groundedInOcrScore"]
    grounding.metric(t["grounded"], t["na"] if score is None else f"{score:.0%}", help=t["grounded_help"],
                     border=True)
    duration.metric(t["time"], t["seconds"].format(n=round(result["seconds"])), border=True)

    fields_tab, json_tab, validation_tab, ocr_tab = st.tabs(
        [t["tab_fields"], t["tab_json"], t["tab_validation"], t["tab_ocr"]])
    with fields_tab:
        selected = show_fields(result, lang, key)
    with json_tab:
        hebrew = st.toggle(t["hebrew_keys"], value=lang == "he", key=f"hebrew-keys-{lang}")
        shown = to_hebrew_keys(data) if hebrew else data
        st.download_button(t["download"], json.dumps(shown, ensure_ascii=False, indent=2),
                           file_name=f"{Path(filename).stem}.json", mime="application/json", icon="⬇️")
        st.json(shown)
    with validation_tab:
        issues = report["issues"] + [{"field": f, "severity": "missing", "code": "missing_field", "value": ""}
                                     for f in report["completeness"]["missingExpectedFields"]]
        if issues:
            rows = [{t["field"]: field_label(i["field"], lang), t["value"]: i.get("value") or '""',
                     t["severity"]: t[i["severity"]], t["message"]: issue_message(i, lang)} for i in issues]
            st.table(ordered(rows, lang))
        else:
            st.success(t["no_issues"])
        with st.expander(t["full_report"]):
            st.json(report)
    with ocr_tab:
        with st.container(height=600):
            st.text(result["ocrText"])
    return selected


def sidebar(lang: str) -> None:
    """File selection. The chosen document is kept in the session, so switching language does not lose it."""
    t = TEXT[lang]

    def choose_upload():
        uploaded = st.session_state[f"upload-{lang}"]
        st.session_state["document"] = (uploaded.getvalue(), uploaded.name) if uploaded else None

    def choose_sample():
        name = st.session_state[f"sample-{lang}"]
        st.session_state["document"] = (SAMPLES[name].read_bytes(), name) if name else None

    with st.sidebar:
        st.header(t["choose"])
        st.file_uploader(t["upload"], type=[s.lstrip(".") for s in pipeline.SUPPORTED_SUFFIXES],
                         key=f"upload-{lang}", on_change=choose_upload)
        st.caption(t["upload_hint"])
        current = st.session_state.get("document")
        names = list(SAMPLES)
        st.selectbox(t["sample"], names, placeholder=t["sample_placeholder"], key=f"sample-{lang}",
                     format_func=isolate, index=names.index(current[1]) if current and current[1] in names else None,
                     on_change=choose_sample)
        if current:
            st.caption(f"📎 {isolate(current[1])}")
        st.divider()
        st.header(t["how"])
        st.markdown(t["how_steps"])
        st.caption(t["privacy"])


def run_extraction(content: bytes, filename: str, key: str, lang: str) -> None:
    t = TEXT[lang]
    st.session_state.pop("result", None)
    try:
        with st.status(t["processing"], expanded=True) as status:
            result = pipeline.execute(content, filename, on_step=lambda step: st.write(t[f"step_{step}"]))
            status.update(label=t["done"], state="complete", expanded=False)
        st.session_state["result"] = (key, result)
    except InputError as e:
        logging.warning("Rejected request: %s", e)
        st.error(INPUT_ERRORS[lang][e.code].format(**e.params))
    except RuntimeError as e:
        logging.error("Configuration problem: %s", e)
        st.error(t["config_error"].format(detail=e))
    except Exception:
        logging.exception("Extraction failed")
        st.error(t["failed"])


def main() -> None:
    st.set_page_config(page_title="National Insurance Form Reader", page_icon="📄", layout="wide")
    setup_logging()

    _, switch = st.columns([5, 1])
    with switch:
        lang = st.segmented_control("Language / שפה", list(LANGUAGES), format_func=LANGUAGES.get, default="en",
                                    key="language", label_visibility="collapsed") or "en"
    t = TEXT[lang]
    apply_style(lang)
    st.title(f"📄 {t['title']}")
    st.markdown(t["intro"])
    sidebar(lang)

    chosen = st.session_state.get("document")
    if not chosen:
        st.info(t["start"])
        return

    content, filename = chosen
    key = hashlib.sha256(content).hexdigest()
    try:
        pages = preview_pages(content, filename)
    except InputError as e:
        st.error(INPUT_ERRORS[lang][e.code].format(**e.params))
        return
    except Exception:
        logging.warning("Could not open the file for preview", exc_info=True)
        st.error(t["bad_file"])
        return

    preview, results = st.columns([1, 2], gap="medium")
    selected, result = None, None
    # Results come first in the code because the selected row decides what the preview highlights.
    with results:
        st.subheader(t["results"])
        if st.button(t["extract"], type="primary", width="stretch"):
            run_extraction(content, filename, key, lang)
        stored = st.session_state.get("result")
        if stored and stored[0] == key:
            result = stored[1]
            selected = show_results(result, filename, lang, key[:12])
        else:
            st.caption(t["press"])

    with preview:
        st.subheader(t["document"])
        if result:
            # Blank pages are removed before OCR, so highlight on the processed document.
            pages = preview_pages(result["pdf"], "processed.pdf")
        location = result["locations"].get(selected) if result and selected else None
        shown = list(pages)
        if location:
            marked, zoom = highlight(pages[location["page"]], location["box"])
            shown[location["page"]] = marked
            st.markdown(f"**{t['selected']}: {field_label(selected, lang)}**")
            # The full value, in case the table row is too small for it.
            st.text(display_value(flatten(result["data"])[selected]) or '""')
            st.image(zoom, width="stretch")
        elif selected:
            st.warning(t["no_location"])
        with st.container(height=750):
            for page in shown:
                st.image(page, width="stretch")


main()
