# GenAI developer assessment: solution

| Part | What it does | Details |
|---|---|---|
| 1. [Field extraction](phase1/) | Reads National Insurance form BL/283 (PDF or image, Hebrew or English) into JSON, with a validation report | [phase1/README.md](phase1/README.md) |
| 2. [Medical services chatbot](phase2/) | Stateless FastAPI service and Streamlit chat that answers by the user's health fund and tier | [phase2/README.md](phase2/README.md) |

Both parts use the native Azure SDKs, with no LangChain or similar framework. The original task is in [ASSIGNMENT.md](ASSIGNMENT.md).

## Quickstart

Python 3.10 or newer. Each part has its own folder, environment and `.env` file.

```bash
# Part 1: http://localhost:8501
cd phase1
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # Document Intelligence and Azure OpenAI credentials
streamlit run ui.py
```

```bash
# Part 2, terminal 1: backend
cd phase2
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # Azure OpenAI credentials
uvicorn backend.main:app --port 8000

# Part 2, terminal 2: chat UI
cd phase2 && source .venv/bin/activate
streamlit run frontend/ui.py
```

If both parts run at once, Streamlit gives the second UI the next free port and prints its address.

Part 2 can also run in containers. This is optional and meant as a starting point for deployment; local development does not need Docker. See [phase2/README.md](phase2/README.md#docker-optional).

```bash
cd phase2 && docker compose up --build      # needs phase2/.env
```

## Part 1: field extraction

Azure Document Intelligence (layout) for OCR, GPT-4o for extraction from the OCR text and page images, a zoomed re-read of phone numbers and the signature, and deterministic validation. Tilted or rotated pages are straightened first.

![Extraction results with completeness, OCR grounding and flagged fields](docs/screenshots/extraction-results.png)

Selecting a row highlights the field on the document. Here the ID on the sample has 10 digits, so it is reported rather than silently corrected:

![A flagged ID number highlighted on the form](docs/screenshots/extraction-highlight.png)

## Part 2: medical services chatbot

The model collects the user's details in conversation and submits them through a function call after the user confirms. Questions are then answered from the knowledge of the user's own fund. The server keeps no user data between requests.

![Details collected in conversation, then confirmed](docs/screenshots/chat-confirm-en.png)

![Answers for the registered fund and tier](docs/screenshots/chat-qa-en.png)

![The same chat in Hebrew, right to left](docs/screenshots/chat-qa-he.png)

All personal details in the screenshots are made up, or come from the sample forms supplied with the task.

## Tests

```bash
cd phase1 && pytest           # offline, no Azure calls
cd phase2 && pytest           # offline, mocked model
```

Evaluation against the real models, with results and their limits, is described in each part's README.
