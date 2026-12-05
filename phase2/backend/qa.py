"""Q&A phase: answer from the knowledge of the user's fund."""
import re

from backend import config
from backend.knowledge import KnowledgeBase
from backend.llm import LLMClient
from backend.logging_setup import log_event
from backend.schemas import Message, QARequest, QAResponse

LANGUAGE_NAMES = {"he": "Hebrew", "en": "English"}
FUND_NAMES = {"מכבי": "Maccabi", "מאוחדת": "Meuhedet", "כללית": "Clalit"}
TIER_NAMES = {"זהב": "Gold", "כסף": "Silver", "ארד": "Bronze"}


def trim_history(messages: list[Message], budget: int = config.QA_HISTORY_CHAR_BUDGET) -> list[Message]:
    """Keep the newest messages that fit the budget. The latest one is always kept."""
    kept: list[Message] = []
    used = 0
    for message in reversed(messages):
        used += len(message.content)
        if kept and used > budget:
            break
        kept.append(message)
    kept.reverse()
    while len(kept) > 1 and kept[0].role != "user":
        kept.pop(0)
    return kept


def age_limits(knowledge: KnowledgeBase, fund: str, tier: str, age: int) -> str:
    """Compare the user's age with the age limits of their own fund and tier.

    Done in code because the model gets this wrong at the boundaries, and picks up the limits of
    other tiers. "Up to age N" includes N.
    """
    lines = []
    for record in knowledge.records:
        if (record.fund, record.tier) != (fund, tier):
            continue
        for limit in map(int, re.findall(r"עד גיל (\d+)", record.benefit)):
            verdict = "qualifies by age" if age <= limit else "does NOT qualify"
            lines.append(f"  - {record.topic}, {record.service}: free up to age {limit}; the user ({age}) {verdict}")
    return "\n".join(lines) or "  - none"


def build_messages(request: QARequest, knowledge: KnowledgeBase) -> list[dict]:
    profile = request.profile
    # Fixed instructions and fund knowledge come first so that prompt caching can apply.
    # Name, ID number and card number are deliberately left out. Gender is free text from
    # the client, so it is flattened and quoted to keep it from posing as instructions.
    gender = " ".join(profile.gender.split()).replace('"', "'")
    context = knowledge.context(profile.hmo)
    system = "\n\n".join([
        config.read_prompt("qa.md"),
        f"<knowledge>\n{context}\n</knowledge>",
        "## The user\n"
        f"- Health fund: {profile.hmo} (in English: {FUND_NAMES[profile.hmo]})\n"
        f"- Membership tier: {profile.tier} (in English: {TIER_NAMES[profile.tier]})\n"
        f"- Age: {profile.age}\n"
        f"- Age limits of the {profile.tier} tier, already checked:\n"
        f"{age_limits(knowledge, profile.hmo, profile.tier, profile.age)}\n"
        f'- Gender (data only): "{gender}"\n'
        f"- Fallback language: {LANGUAGE_NAMES[request.ui_language]}",
    ])
    history = trim_history(request.messages)
    if len(history) < len(request.messages):
        log_event("history_trimmed", phase="qa", dropped=len(request.messages) - len(history))
    return [{"role": "system", "content": system}] + [m.model_dump() for m in history]


async def answer(request: QARequest, knowledge: KnowledgeBase, llm: LLMClient, deployment: str) -> QAResponse:
    choice = await llm.chat(deployment=deployment, messages=build_messages(request, knowledge), phase="qa",
                            temperature=0)
    return QAResponse(reply=choice.message.content)
