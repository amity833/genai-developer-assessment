# Part 2: medical services chatbot

A stateless chatbot that answers questions about health fund services (Maccabi, Meuhedet, Clalit) according to the user's fund and membership tier, in Hebrew or English. The user first gives their details in a chat and confirms them, then asks questions.

## Setup

Python 3.10 or newer.

```bash
cd phase2
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # fill in the Azure OpenAI endpoint and key
```

## Run

In two terminals, both in `phase2/` with the environment activated:

```bash
uvicorn backend.main:app --port 8000      # backend
streamlit run frontend/ui.py              # UI on http://localhost:8501
```

If the backend runs elsewhere, set `BACKEND_URL` for the UI.

```bash
pytest                          # offline tests, no Azure calls
python -m eval.run_eval         # evaluation against the real model
python -m eval.load_test        # parallel users against a running backend
```

## Docker (optional)

Local development does not need Docker. The `Dockerfile` and `docker-compose.yml` are a starting point for deployment: they run the backend and the UI as two separate services, with a health check on the backend. With `.env` filled in:

```bash
docker compose up --build        # then open http://localhost:8501
```

This is not a hardened production setup. It has no authentication or HTTPS, and `/metrics` is exposed with the API.

## Architecture

```
Streamlit UI  --  profile + history  -->  FastAPI backend  -->  Azure OpenAI (GPT-4o)
              <--  reply (+ profile) --
```

The backend keeps no user data between requests. The profile and both histories live in the browser session and are sent with each request. The only shared data in memory is the parsed knowledge base, which is read-only. Several backend instances can therefore run behind a load balancer.

| Endpoint | Request | Response |
|---|---|---|
| `POST /chat/collect` | `messages`, `ui_language` | `reply`, and `profile` once confirmed |
| `POST /chat/qa` | `profile`, `messages`, `ui_language` | `reply` |
| `GET /health` | | status and knowledge base size |
| `GET /metrics` | | requests, errors, events, latency, tokens |

Errors have the form `{"error": {"code", "message", "request_id"}}`.

```
phase2/
  backend/     main, config, schemas, llm, knowledge, collection, qa, logging_setup
  frontend/    Streamlit UI
  prompts/     one prompt per phase
  eval/        evaluation cases, runner, load test
  tests/       offline tests with a mocked model
```

## The two phases

**Information collection.** The model runs the whole dialogue; there is no form and no hardcoded question logic. After the user confirms a summary, it calls a `submit_profile` function. The backend validates the arguments, returns any errors to the model so that it can ask again, and caps these retries at 3 per request. The server cannot prove that the user confirmed: this relies on the prompt and is covered by the evaluation.

**Editing.** "Edit details" returns to the collection chat. "Back to questions" leaves it without changes and keeps the Q&A history, which is cleared only when the details actually change.

**Q&A.** The prompt holds the instructions, the knowledge of the user's fund, then the user's fund, tier, age and gender, and the result of comparing the age with the age limits of that fund and tier. The comparison is done in code ("up to age N" includes N). The registered fund and tier are authoritative: claims made in the chat do not change them. Name, ID number and card number are never put in this prompt. Old history is trimmed to a character budget.

## Why filtered context instead of RAG

The knowledge base is six HTML files, each with one table of services by fund and tier. The backend parses every cell into a record and, for each request, takes **all** records of the user's fund, from all six topics and all three tiers. The user's question is never used to filter.

- A relevant benefit within the user's fund cannot be missed by retrieval.
- Other funds' benefits, phone numbers and links are never in the prompt.
- Follow-ups and tier comparisons work, since everything is present.
- English questions against the Hebrew source are handled by GPT-4o directly.

Measured size: a one-question Q&A request used about 4,600 prompt tokens in total. Over a 25-question evaluation run, 96,000 of 115,056 prompt tokens were reported as cached, because the fixed text comes first.

The cost is more tokens per request than retrieval would use. If the knowledge base grows substantially, the next step is to filter by fund and then retrieve with embeddings (ADA-002) inside that subset. Only `KnowledgeBase.context` would change. ADA-002 is not used in this version.

## ID number validation

The ID and card numbers must be exactly 9 digits. **The Israeli ID check digit is not verified**: the assignment asks for a valid 9-digit number, and a checksum would reject made-up test IDs. A production system should verify the check digit and check the ID against the fund's records.

## Off-topic questions

Both prompts instruct the model to refuse unrelated requests, and the evaluation includes such cases. This is prompt-level protection, backed by Azure's content filter for harmful content; a determined user may still get around it. A stricter system would classify each message before answering.

## Logging and monitoring

JSON lines go to the console and to a rotating `logs/backend.log`, with a request ID, phase, latency, tokens, status and error type. Events include tool call, profile submitted, validation failed (field names only), phase transition and retry. Names, ID numbers, card numbers and message text are not logged. `/metrics` counters are held per process: they reset on restart and differ between workers.

## Errors, load and security

- Input is validated on every endpoint, with limits on message and history size. Validation errors do not echo the input.
- Azure calls have a timeout; rate limits, timeouts and server errors are retried with backoff.
- Concurrent model calls are capped per process (`MAX_CONCURRENT_CALLS`, default 8).
- Only `user` and `assistant` messages are accepted from the client.
- The API has no authentication, and the profile is held by the client, so a user can send any fund or tier. A real deployment needs authentication, HTTPS and a server-verified membership.

## Evaluation results

Run on 5 December 2026 with GPT-4o:

| Set | Result | Checks |
|---|---|---|
| Q&A (25 cases) | 25/25 on the last run | expected figures and phone numbers, forbidden ones absent, reply language, eligibility at and above each age limit, claimed tiers |
| Collection (7 conversations) | 7/7 | when the profile is submitted, its values, reply language |
| Load test (12 parallel users) | 12/12 succeeded, each saw only their own fund's number; 3.1 s in total | |

What earlier runs found, and what changed:

- Age limits were answered inconsistently at the boundary. Prompt wording alone did not fix it, and one wording made it worse, so the comparison moved into code and covers only the registered tier.
- A user could talk the bot into answering as another tier, or be told it would. The prompt now requires the registered tier's figure first and points to "Edit details". One run still omitted that figure before this was tightened.
- Leaving "edit details" without a change could leave the user stuck in collection.

Limitations: the sets are small, the prompts were adjusted against them, answers are scored by pattern matching rather than by meaning, and model output can differ between runs. Age limits for another person, such as a child, are still compared by the model.

Rate limits were reached during evaluation runs and handled by retrying. A single retry raised a request to about 22 s, and during a long series of runs the slowest took 85 s. Under heavier load the deployment's quota is likely to be the first bottleneck.

## Data quirks

- Some HTML files end with a stray "Citations:" link, which the parser drops.
- The second paragraph of each file names all three funds, so it is left out of the prompt.
- Some Clalit dental benefits look inconsistent, for example cosmetic treatment gives 20% off on ארד but 15% on כסף. The chatbot reports the source as written.
