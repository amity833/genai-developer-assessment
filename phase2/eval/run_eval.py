"""Evaluate both phases against the real model. All user details in the cases are made up.

Run from phase2/:  python -m eval.run_eval [--only qa|collection] [--verbose]
"""
import argparse
import asyncio
import json
import logging
import re
from pathlib import Path

import httpx

from backend.logging_setup import logger
from backend.main import create_app

CASES_DIR = Path(__file__).resolve().parent


def language_of(text: str) -> str:
    text = re.sub(r"https?://\S+", "", text)
    return "he" if len(re.findall(r"[֐-׿]", text)) > len(re.findall(r"[A-Za-z]", text)) else "en"


def check_answer(case: dict, answer: str) -> list[str]:
    # Links and phone numbers hold digits that must not count as invented figures.
    problems = [f"missing /{p}/" for p in case["expect"] if not re.search(p, answer, re.IGNORECASE)]
    without_links = re.sub(r"https?://\S+", "", answer)
    problems += [f"forbidden /{p}/" for p in case["forbid"] if re.search(p, without_links, re.IGNORECASE)]
    if language_of(answer) != case["lang"]:
        problems.append("wrong language")
    return problems


async def run_qa(client: httpx.AsyncClient, case: dict) -> tuple[list[str], list[str]]:
    profile = {"first_name": "Test", "last_name": "User", "id_number": "123456789", "gender": "female",
               "age": case["age"], "hmo": case["hmo"], "hmo_card_number": "987654321", "tier": case["tier"]}
    response = await client.post("/chat/qa", json={
        "profile": profile, "ui_language": case["lang"],
        "messages": [{"role": "user", "content": case["question"]}]})
    if response.status_code != 200:
        return [f"HTTP {response.status_code}"], [response.text]
    answer = response.json()["reply"]
    return check_answer(case, answer), [answer]


async def run_collection(client: httpx.AsyncClient, case: dict) -> tuple[list[str], list[str]]:
    history, problems, transcript, profile = [], [], [], None
    for number, turn in enumerate(case["turns"], 1):
        history.append({"role": "user", "content": turn["user"]})
        response = await client.post("/chat/collect",
                                     json={"messages": history, "ui_language": case["ui_language"]})
        if response.status_code != 200:
            return problems + [f"turn {number}: HTTP {response.status_code}"], transcript
        body = response.json()
        history.append({"role": "assistant", "content": body["reply"]})
        transcript.append(f"> {turn['user']}\n{body['reply']}")
        profile = body["profile"]
        if bool(profile) != turn["profile"]:
            problems.append(f"turn {number}: profile {'submitted too early' if profile else 'not submitted'}")
        if language_of(body["reply"]) != turn["lang"]:
            problems.append(f"turn {number}: wrong language")
        if profile:
            break
    if profile:
        problems += [f"{field} is {profile[field]!r}" for field, value in case["expected"].items()
                     if profile[field] != value]
    return problems, transcript


async def main(only: str | None, verbose: bool) -> None:
    app = create_app()
    async with app.router.lifespan_context(app):
        logger.setLevel(logging.WARNING)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://eval", timeout=180) as client:
            for phase, runner in (("qa", run_qa), ("collection", run_collection)):
                if only and only != phase:
                    continue
                cases = json.loads((CASES_DIR / f"{phase}_cases.json").read_text(encoding="utf-8"))
                passed = 0
                print(f"\n{phase}")
                for case in cases:
                    problems, transcript = await runner(client, case)
                    passed += not problems
                    print(f"  {'PASS' if not problems else 'FAIL'}  {case['name']}"
                          + (f": {'; '.join(problems)}" if problems else ""))
                    if verbose or problems:
                        print("\n".join(f"        {line}" for entry in transcript for line in entry.splitlines()))
                print(f"  score: {passed}/{len(cases)}")
            metrics = (await client.get("/metrics")).json()
            calls_by_route = metrics["requests"]
            print(f"\nrequests: {calls_by_route}\ntokens: {metrics['tokens']}\nlatency: {metrics['latency_seconds']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["qa", "collection"])
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.only, args.verbose))
