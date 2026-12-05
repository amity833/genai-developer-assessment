"""Streamlit chat. All user data and history live here, in the browser session.

Run:  streamlit run frontend/ui.py
"""
import os
import re

import httpx
import streamlit as st

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000").rstrip("/")
# The backend may retry a slow model call, so the client waits longer than a single call.
TIMEOUT_SECONDS = 180
MAX_INPUT_CHARS = 4000
QA_HISTORY_LIMIT = 100

TEXT = {
    "he": {
        "title": "צ'אט שירותי קופות החולים", "input": "כתבו הודעה", "thinking": "חושב...",
        "details": "הפרטים שלך", "edit": "עריכת פרטים", "restart": "שיחה חדשה", "retry": "ניסיון חוזר",
        "edit_prompt": "מה תרצו לשנות בפרטים?", "back": "חזרה לשאלות",
        "collect_phase": "שלב 1: איסוף פרטים", "qa_phase": "שלב 2: שאלות ותשובות",
        "rate_limited": "השירות עמוס כרגע. נסו שוב בעוד מספר שניות.",
        "content_filter": "ההודעה נחסמה על ידי מסנן התוכן. נסחו אותה מחדש.",
        "timeout": "המענה התעכב. נסו שוב.",
        "backend_down": "לא ניתן להתחבר לשרת. ודאו שהוא פועל ונסו שוב.",
        "invalid_request": "הבקשה לא התקבלה. ייתכן שהשיחה ארוכה מדי; התחילו שיחה חדשה.",
        "generic": "אירעה שגיאה. נסו שוב.",
        "labels": {"first_name": "שם פרטי", "last_name": "שם משפחה", "id_number": "מספר זהות", "gender": "מין",
                   "age": "גיל", "hmo": "קופת חולים", "hmo_card_number": "מספר כרטיס", "tier": "מסלול"},
    },
    "en": {
        "title": "Health fund services chat", "input": "Type a message", "thinking": "Thinking...",
        "details": "Your details", "edit": "Edit details", "restart": "New conversation", "retry": "Retry",
        "edit_prompt": "What would you like to change in your details?", "back": "Back to questions",
        "collect_phase": "Step 1: your details", "qa_phase": "Step 2: questions and answers",
        "rate_limited": "The service is busy. Please try again in a few seconds.",
        "content_filter": "The message was blocked by the content filter. Please rephrase it.",
        "timeout": "The answer took too long. Please try again.",
        "backend_down": "Cannot reach the server. Make sure it is running and try again.",
        "invalid_request": "The request was not accepted. The conversation may be too long; start a new one.",
        "generic": "Something went wrong. Please try again.",
        "labels": {"first_name": "First name", "last_name": "Last name", "id_number": "ID number", "gender": "Gender",
                   "age": "Age", "hmo": "Health fund", "hmo_card_number": "Card number", "tier": "Tier"},
    },
}


def init_state() -> None:
    defaults = {"phase": "collection", "profile": None, "collect_history": [], "qa_history": [],
                "notice": None, "error": None}
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def restart() -> None:
    for key in ("phase", "profile", "collect_history", "qa_history", "notice", "error", "edit_mark"):
        st.session_state.pop(key, None)


def edit_details() -> None:
    state = st.session_state
    state.phase, state.notice, state.error = "collection", None, None
    # Remembered so that an abandoned edit can be removed from the conversation.
    state.edit_mark = len(state.collect_history)
    state.collect_history.append({"role": "assistant", "content": TEXT[state.language]["edit_prompt"]})


def cancel_edit() -> None:
    """Return to the questions with the saved details and the Q&A history unchanged."""
    state = st.session_state
    del state.collect_history[state.edit_mark:]
    state.phase, state.error = "qa", None


def change_language() -> None:
    """Ask for the greeting again in the new language, as long as the user has not written anything."""
    state = st.session_state
    if not any(message["role"] == "user" for message in state.collect_history):
        state.collect_history, state.error = [], None


def is_hebrew(text: str) -> bool:
    return len(re.findall(r"[֐-׿]", text)) > len(re.findall(r"[A-Za-z]", re.sub(r"https?://\S+", "", text)))


def show_message(key: str, role: str, content: str) -> None:
    # The container key becomes a CSS class, which sets the direction without injecting message text into HTML.
    with st.chat_message(role):
        with st.container(key=f"{'rtl' if is_hebrew(content) else 'ltr'}-{key}"):
            st.markdown(content)


def apply_style(language: str) -> None:
    direction, align = ("rtl", "right") if language == "he" else ("ltr", "left")
    st.markdown(f"""<style>
    [data-testid="stMain"] h1, [data-testid="stMain"] [data-testid="stCaptionContainer"],
    [data-testid="stSidebarUserContent"] {{ direction: {direction}; text-align: {align}; }}
    [data-testid="stChatInput"] textarea {{ direction: {direction}; }}
    [class*="st-key-rtl-"] {{ direction: rtl; text-align: right; }}
    [class*="st-key-ltr-"] {{ direction: ltr; text-align: left; }}
    [class*="st-key-rtl-"] :is(p, li, h1, h2, h3, h4, th, td) {{ text-align: right; }}
    [class*="st-key-rtl-"] :is(ul, ol) {{ padding: 0; margin-left: 0; margin-right: 1.5rem; }}
    [class*="st-key-rtl-"] li {{ margin-left: 0; padding-left: 0; }}
    </style>""", unsafe_allow_html=True)


def call_backend(path: str, payload: dict) -> tuple[dict | None, str | None]:
    """Return (response body, error code)."""
    try:
        response = httpx.post(f"{BACKEND_URL}{path}", json=payload, timeout=TIMEOUT_SECONDS)
    except httpx.TimeoutException:
        return None, "timeout"
    except httpx.HTTPError:
        return None, "backend_down"
    try:
        body = response.json()
    except ValueError:
        return None, "generic"
    if response.is_success:
        return body, None
    return None, body.get("error", {}).get("code", "generic")


def active_history() -> list[dict]:
    state = st.session_state
    return state.collect_history if state.phase == "collection" else state.qa_history


def needs_reply() -> bool:
    history = active_history()
    if st.session_state.phase == "collection":
        return not history or history[-1]["role"] == "user"
    return bool(history) and history[-1]["role"] == "user"


def request_reply() -> None:
    state = st.session_state
    history = active_history()
    if state.phase == "collection":
        body, error = call_backend("/chat/collect", {"messages": history, "ui_language": state.language})
    else:
        body, error = call_backend("/chat/qa", {"profile": state.profile, "ui_language": state.language,
                                                "messages": history[-QA_HISTORY_LIMIT:]})
    if error:
        state.error = error
        # A blocked message would be blocked again, so it is removed from the history.
        if error == "content_filter" and history and history[-1]["role"] == "user":
            history.pop()
        return

    history.append({"role": "assistant", "content": body["reply"]})
    if state.phase == "collection" and body.get("profile"):
        # Earlier answers may not apply to new details, so the Q&A then starts clean.
        if body["profile"] != state.profile:
            state.qa_history = []
        state.profile, state.phase = body["profile"], "qa"
        state.notice = body["reply"]


def sidebar(text: dict) -> None:
    with st.sidebar:
        st.radio("שפה / Language", ["he", "en"], key="language", horizontal=True,
                 format_func={"he": "עברית", "en": "English"}.get, on_change=change_language)
        if st.session_state.phase == "qa":
            st.subheader(text["details"])
            for field, label in text["labels"].items():
                st.text(f"{label}: {st.session_state.profile[field]}")
            st.button(text["edit"], on_click=edit_details)
        elif st.session_state.profile:
            st.button(text["back"], on_click=cancel_edit)
        st.button(text["restart"], on_click=restart)


def main() -> None:
    st.set_page_config(page_title="Health fund chat", page_icon="💬")
    init_state()
    st.session_state.setdefault("language", "he")
    text = TEXT[st.session_state.language]
    apply_style(st.session_state.language)

    # The input is read first so that a new message appears in the same run.
    prompt = st.chat_input(text["input"], max_chars=MAX_INPUT_CHARS)
    if prompt and prompt.strip():
        active_history().append({"role": "user", "content": prompt.strip()})
        st.session_state.error = None

    sidebar(text)
    state = st.session_state
    st.title(text["title"])
    st.caption(text["qa_phase" if state.phase == "qa" else "collect_phase"])
    if state.phase == "qa" and state.notice:
        show_message("notice", "assistant", state.notice)
    for index, message in enumerate(active_history()):
        show_message(f"{state.phase}-{index}", message["role"], message["content"])

    if state.error:
        st.error(text.get(state.error, text["generic"]))
        if needs_reply() and st.button(text["retry"]):
            state.error = None
            st.rerun()
    elif needs_reply():
        with st.spinner(text["thinking"]):
            request_reply()
        st.rerun()


main()
