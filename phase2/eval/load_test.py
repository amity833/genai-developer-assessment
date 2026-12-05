"""Send parallel Q&A requests to a running backend and check that each user gets their own fund.

Run from phase2/:  python -m eval.load_test [--users 12] [--url http://localhost:8000]
"""
import argparse
import asyncio
import time

import httpx

FUNDS = {"מכבי": "3555", "מאוחדת": "3833", "כללית": "2700"}


async def ask(client: httpx.AsyncClient, fund: str) -> tuple[int, bool, float]:
    profile = {"first_name": "Test", "last_name": "User", "id_number": "123456789", "gender": "male", "age": 30,
               "hmo": fund, "hmo_card_number": "987654321", "tier": "זהב"}
    started = time.perf_counter()
    response = await client.post("/chat/qa", json={
        "profile": profile, "ui_language": "he",
        "messages": [{"role": "user", "content": "מה מספר הטלפון הקצר (עם כוכבית) לקביעת תור לרופא שיניים?"}]})
    seconds = time.perf_counter() - started
    answer = response.json().get("reply", "")
    others = [number for name, number in FUNDS.items() if name != fund]
    own_only = FUNDS[fund] in answer and not any(number in answer for number in others)
    return response.status_code, own_only, seconds


async def main(url: str, users: int) -> None:
    funds = [list(FUNDS)[i % len(FUNDS)] for i in range(users)]
    started = time.perf_counter()
    async with httpx.AsyncClient(base_url=url, timeout=180) as client:
        results = await asyncio.gather(*(ask(client, fund) for fund in funds))
    total = time.perf_counter() - started
    latencies = sorted(seconds for _, _, seconds in results)
    print(f"users: {users}, succeeded: {sum(s == 200 for s, _, _ in results)}, "
          f"own fund only: {sum(ok for _, ok, _ in results)}")
    print(f"total: {total:.1f}s, median: {latencies[len(latencies) // 2]:.1f}s, max: {latencies[-1]:.1f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--users", type=int, default=12)
    args = parser.parse_args()
    asyncio.run(main(args.url, args.users))
