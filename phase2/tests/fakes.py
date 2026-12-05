"""A mocked Azure OpenAI client and shared test data."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from backend import config

KNOWLEDGE_DIR = Path(__file__).resolve().parents[2] / "phase2_data"

PROFILE = {"first_name": "Dana", "last_name": "Testname", "id_number": "123456789", "gender": "female",
           "age": 15, "hmo": "מכבי", "hmo_card_number": "987654321", "tier": "כסף"}


def reply(text=None, tool_arguments=None, finish_reason="stop"):
    calls = None
    if tool_arguments is not None:
        arguments = tool_arguments if isinstance(tool_arguments, str) else json.dumps(tool_arguments)
        calls = [SimpleNamespace(id="call_1", function=SimpleNamespace(name="submit_profile", arguments=arguments))]
    message = SimpleNamespace(content=text, tool_calls=calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason=finish_reason)], usage=None)


class FakeOpenAI:
    """Returns the scripted replies in order, or the result of `respond(kwargs)`."""

    def __init__(self, *replies, respond=None, delay=0.0):
        self.replies, self.respond, self.delay = list(replies), respond, delay
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        await asyncio.sleep(self.delay)
        item = self.respond(kwargs) if self.respond else self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def settings(log_dir: Path) -> config.Settings:
    return config.Settings(openai_endpoint="https://example.invalid", openai_key="test", openai_api_version="x",
                           collection_deployment="collect-model", qa_deployment="qa-model",
                           knowledge_dir=KNOWLEDGE_DIR, log_dir=log_dir, max_concurrent_calls=4)
