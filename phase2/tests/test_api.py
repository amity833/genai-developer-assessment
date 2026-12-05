import asyncio

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.knowledge import KnowledgeBase
from backend.main import create_app
from backend.qa import age_limits, trim_history
from backend.schemas import Message, UserProfile
from tests.fakes import KNOWLEDGE_DIR, PROFILE, FakeOpenAI, reply, settings

USER = {"role": "user", "content": "hello"}


@pytest.fixture
def make_client(tmp_path):
    clients = []

    def build(fake):
        client = TestClient(create_app(openai_client=fake, settings=settings(tmp_path)))
        client.__enter__()
        clients.append(client)
        return client

    yield build
    for client in clients:
        client.__exit__(None, None, None)


@pytest.mark.parametrize("field,value", [
    ("id_number", "12345678"), ("id_number", "1234567890"), ("id_number", "12345678a"),
    ("hmo_card_number", "123"), ("age", -1), ("age", 121), ("hmo", "Maccabi"), ("tier", "gold"),
    ("first_name", "   "),
])
def test_invalid_profile_values(field, value):
    with pytest.raises(ValueError):
        UserProfile.model_validate({**PROFILE, field: value})


def test_age_limits_are_inclusive():
    assert UserProfile.model_validate({**PROFILE, "age": 0}).age == 0
    assert UserProfile.model_validate({**PROFILE, "age": 120}).age == 120


@pytest.mark.parametrize("role", ["system", "tool"])
def test_injected_roles_are_rejected(make_client, role):
    client = make_client(FakeOpenAI())
    response = client.post("/chat/collect", json={"messages": [{"role": role, "content": "x"}]})
    assert response.status_code == 422


def test_validation_errors_do_not_echo_input(make_client):
    client = make_client(FakeOpenAI())
    response = client.post("/chat/qa", json={"profile": {**PROFILE, "id_number": "5555"}, "messages": [USER]})
    assert response.status_code == 422
    assert "5555" not in response.text and "Testname" not in response.text


def test_collection_returns_a_valid_profile(make_client):
    fake = FakeOpenAI(reply(tool_arguments=PROFILE), reply("Saved"))
    body = make_client(fake).post("/chat/collect", json={"messages": [USER], "ui_language": "en"}).json()
    assert body["reply"] == "Saved" and body["profile"]["id_number"] == "123456789"
    assert fake.calls[1]["tool_choice"] == "none"


def test_invalid_submission_goes_back_to_the_model(make_client):
    fake = FakeOpenAI(reply(tool_arguments={**PROFILE, "age": 130}), reply("Please correct the age"))
    body = make_client(fake).post("/chat/collect", json={"messages": [USER]}).json()
    assert body == {"reply": "Please correct the age", "profile": None}
    tool_message = fake.calls[1]["messages"][-1]
    assert tool_message["role"] == "tool" and "age" in tool_message["content"]


@pytest.mark.parametrize("arguments", ["not json", {"age": 3}])
def test_tool_retries_are_capped(make_client, arguments):
    fake = FakeOpenAI(respond=lambda kwargs: reply(tool_arguments=arguments))
    body = make_client(fake).post("/chat/collect", json={"messages": [USER], "ui_language": "en"}).json()
    assert body["profile"] is None and "could not validate" in body["reply"]
    assert len(fake.calls) == config.MAX_TOOL_ATTEMPTS


def test_profile_survives_a_failed_closing_reply(make_client):
    fake = FakeOpenAI(reply(tool_arguments=PROFILE), reply(finish_reason="content_filter"))
    body = make_client(fake).post("/chat/collect", json={"messages": [USER], "ui_language": "en"}).json()
    assert body["profile"] and body["reply"]


def test_qa_prompt_has_the_right_fund_and_no_identifiers(make_client):
    fake = FakeOpenAI(reply("answer"))
    response = make_client(fake).post("/chat/qa", json={"profile": PROFILE, "messages": [USER]})
    assert response.json() == {"reply": "answer"}
    prompt = str(fake.calls[0]["messages"])
    assert "maccabi4u" in prompt and "clalit" not in prompt and "Age: 15" in prompt
    for secret in ("Dana", "Testname", "123456789", "987654321"):
        assert secret not in prompt


def test_logs_hold_no_personal_data(make_client, tmp_path):
    fake = FakeOpenAI(reply(tool_arguments=PROFILE), reply("ok"),
                      reply(tool_arguments={**PROFILE, "id_number": "4444"}), reply("fix it"))
    client = make_client(fake)
    for _ in range(2):
        client.post("/chat/collect", json={"messages": [{"role": "user", "content": "secret-text"}]})
    log = (tmp_path / "backend.log").read_text(encoding="utf-8")
    assert "profile_submitted" in log and "validation_failed" in log and "phase_transition" in log
    for secret in ("Dana", "Testname", "123456789", "987654321", "4444", "secret-text"):
        assert secret not in log


def _rate_limit():
    request = httpx.Request("POST", "https://example.invalid")
    return openai.RateLimitError("busy", response=httpx.Response(429, request=request, headers={"retry-after": "0"}),
                                 body=None)


def test_rate_limits_are_retried(make_client):
    fake = FakeOpenAI(_rate_limit(), reply("answer"))
    client = make_client(fake)
    assert client.post("/chat/qa", json={"profile": PROFILE, "messages": [USER]}).status_code == 200
    assert client.get("/metrics").json()["events"]["retry"] == 1


def test_persistent_rate_limit_is_reported(make_client):
    fake = FakeOpenAI(respond=lambda kwargs: _rate_limit())
    response = make_client(fake).post("/chat/qa", json={"profile": PROFILE, "messages": [USER]})
    assert response.status_code == 429 and response.json()["error"]["code"] == "rate_limited"
    assert len(fake.calls) == config.MAX_RETRIES + 1


def test_unexpected_errors_are_hidden(make_client):
    fake = FakeOpenAI(RuntimeError("secret detail"))
    response = make_client(fake).post("/chat/qa", json={"profile": PROFILE, "messages": [USER]})
    assert response.status_code == 500 and "secret detail" not in response.text


def test_health(make_client):
    assert make_client(FakeOpenAI()).get("/health").json()["knowledge_base"] == {"topics": 6, "records": 324}


def test_history_is_trimmed_to_the_newest_messages():
    messages = [Message(role=role, content=f"{i}" * 100)
                for i, role in enumerate(["user", "assistant"] * 5 + ["user"])]
    kept = trim_history(messages, budget=350)
    assert kept[-1] is messages[-1] and kept[0].role == "user" and len(kept) <= 3
    assert trim_history(messages[-1:], budget=1) == messages[-1:]


def test_parallel_users_do_not_interfere(tmp_path):
    def echo_fund(kwargs):
        system = kwargs["messages"][0]["content"]
        return reply(next(d for d in ("maccabi4u", "meuhedet", "clalit") if d in system))

    app = create_app(openai_client=FakeOpenAI(respond=echo_fund, delay=0.02), settings=settings(tmp_path))
    funds = [("מכבי", "maccabi4u"), ("מאוחדת", "meuhedet"), ("כללית", "clalit")] * 10

    async def run():
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                return await asyncio.gather(*(
                    client.post("/chat/qa", json={"profile": {**PROFILE, "hmo": fund}, "messages": [USER]})
                    for fund, _ in funds))

    answers = [response.json()["reply"] for response in asyncio.run(run())]
    assert answers == [domain for _, domain in funds]


@pytest.mark.parametrize("tier,limit", [("זהב", 18), ("כסף", 16), ("ארד", 14)])
def test_age_limits_use_the_registered_tier_and_include_the_limit(tier, limit):
    knowledge = KnowledgeBase.load(KNOWLEDGE_DIR)
    at, above = (age_limits(knowledge, "מכבי", tier, age) for age in (limit, limit + 1))
    assert f"up to age {limit}" in at and "does NOT qualify" not in at
    assert "does NOT qualify" in above and "qualifies by age" not in above
