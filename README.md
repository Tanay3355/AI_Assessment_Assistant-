# AI Assessment Assistant

Conversational API that recommends SHL **Individual Test Solutions** from the official product catalog. Built for the SHL AI Intern assignment.
LINK - https://ai-assessment-assistant.onrender.com/docs

## What it does

- Clarifies vague queries before recommending.
- Recommends 1–10 SHL assessments (catalog‑only URLs).
- Refines results when user constraints change.
- Compares two assessments using catalog data.
- Refuses legal / general hiring questions.

## Tech

- Python 3, FastAPI, Uvicorn.
- Catalog stored as `data/catalog.json` (Individual Test Solutions).
- Stateless `POST /chat` + `GET /health`.
- Deployed on Render as a Web Service.

## API

- `GET /health` → `{"status":"ok"}`.
- `POST /chat` → body:
  - `messages: [{role: "user" | "assistant", content: str}, ...]`
- Response:
  - `reply: str`
  - `recommendations: [{name, url, test_type}]`
  - `end_of_conversation: bool`

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\Activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Swagger UI: http://127.0.0.1:8000/docs
