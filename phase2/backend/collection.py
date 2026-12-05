"""Information collection phase: the model runs the dialogue and submits the profile as a tool call."""
import json
import logging

from pydantic import ValidationError

from backend import config
from backend.llm import LLMClient, LLMError
from backend.logging_setup import Metrics, log_event
from backend.schemas import CollectRequest, CollectResponse, UserProfile

TOOL_NAME = "submit_profile"
LANGUAGE_NAMES = {"he": "Hebrew", "en": "English"}

CAP_MESSAGES = {
    "he": "לא הצלחתי לאמת את הפרטים. אנא בדקו אותם ושלחו שוב את הפרט שברצונכם לתקן.",
    "en": "I could not validate your details. Please check them and send the one you want to correct again.",
}
SAVED_MESSAGES = {
    "he": "הפרטים נשמרו. אפשר לשאול שאלות על שירותי קופת החולים.",
    "en": "Your details are saved. You can now ask about your health fund services.",
}


def _tool_definition() -> dict:
    schema = UserProfile.model_json_schema()
    return {
        "type": "function",
        "function": {
            "name": TOOL_NAME,
            "description": "Save the user's details. Call only after the user has explicitly confirmed "
                           "a summary of all of them.",
            "parameters": {
                "type": "object",
                "properties": schema["properties"],
                "required": schema["required"],
                "additionalProperties": False,
            },
        },
    }


TOOL = _tool_definition()


def _validate(arguments: str) -> tuple[UserProfile | None, dict]:
    """Return (profile, tool result). Error details never echo the submitted values."""
    try:
        data = json.loads(arguments or "{}")
        profile = UserProfile.model_validate(data)
    except json.JSONDecodeError:
        return None, {"status": "invalid", "errors": [{"field": "arguments", "problem": "not valid JSON"}]}
    except ValidationError as error:
        problems = [{"field": ".".join(str(part) for part in e["loc"]) or "arguments", "problem": e["msg"]}
                    for e in error.errors(include_input=False, include_url=False)]
        return None, {"status": "invalid", "errors": problems}
    return profile, {"status": "saved"}


def build_messages(request: CollectRequest) -> list[dict]:
    system = (f"{config.read_prompt('collection.md')}\n\n"
              f"Fallback language: {LANGUAGE_NAMES[request.ui_language]}.")
    return [{"role": "system", "content": system}] + [m.model_dump() for m in request.messages]


async def collect(request: CollectRequest, llm: LLMClient, metrics: Metrics, deployment: str) -> CollectResponse:
    messages = build_messages(request)
    for attempt in range(1, config.MAX_TOOL_ATTEMPTS + 1):
        choice = await llm.chat(deployment=deployment, messages=messages, phase="collection",
                                temperature=0.2, tools=[TOOL], tool_choice="auto")
        calls = choice.message.tool_calls
        if not calls:
            return CollectResponse(reply=choice.message.content)

        messages.append({
            "role": "assistant",
            "content": choice.message.content,
            "tool_calls": [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name, "arguments": c.function.arguments}}
                           for c in calls],
        })
        profile = None
        for call in calls:
            metrics.events["tool_call"] += 1
            log_event("tool_call", phase="collection", attempt=attempt)
            if call.function.name == TOOL_NAME:
                candidate, result = _validate(call.function.arguments)
            else:
                candidate, result = None, {"status": "invalid", "errors": [{"problem": "unknown function"}]}
            if candidate is None:
                metrics.events["validation_failed"] += 1
                log_event("validation_failed", logging.WARNING, phase="collection",
                          fields_failed=[e.get("field", "function") for e in result["errors"]])
            profile = profile or candidate
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result, ensure_ascii=False)})

        if profile:
            metrics.events["profile_submitted"] += 1
            log_event("profile_submitted", phase="collection")
            log_event("phase_transition", from_phase="collection", to_phase="qa")
            reply = await _closing_reply(messages, request, llm, deployment)
            return CollectResponse(reply=reply, profile=profile)

    metrics.events["tool_cap_reached"] += 1
    log_event("tool_cap_reached", logging.WARNING, phase="collection", attempts=config.MAX_TOOL_ATTEMPTS)
    return CollectResponse(reply=CAP_MESSAGES[request.ui_language])


async def _closing_reply(messages: list[dict], request: CollectRequest, llm: LLMClient, deployment: str) -> str:
    """Let the model announce the transition; a failure here must not lose a valid profile."""
    try:
        choice = await llm.chat(deployment=deployment, messages=messages, phase="collection",
                                temperature=0.2, tools=[TOOL], tool_choice="none")
        return choice.message.content or SAVED_MESSAGES[request.ui_language]
    except LLMError:
        return SAVED_MESSAGES[request.ui_language]
