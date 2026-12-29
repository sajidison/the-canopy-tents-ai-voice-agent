# The Canopy Tents — AI Voice Customer Support Agent

A learning-focused, read-only customer-support assistant for [The Canopy Tents](https://thecanopytents.com/). It uses a local Ollama model, imports public store pages into SQLite, provides a browser chat/voice demo, and includes an optional Twilio inbound-call webhook.

## Safety boundary
This application is information-only. It exposes no order, payment, refund, email, account-change, or booking tools. It must not claim to have performed any such action. A system prompt is not a security boundary; the application architecture deliberately omits action endpoints.

## Architecture
```mermaid
flowchart TD
  A[Customer] --> B{Channel}
  B -->|Browser| C[Browser voice input]
  B -->|Phone| D[Twilio inbound webhook]
  C --> E[FastAPI]
  D --> E
  E --> F[SQLite store knowledge]
  F --> G[Relevant public page facts]
  G --> H[Ollama Llama 3.2 3B]
  H --> I[Answer]
  I --> J[Browser speech or Twilio voice]
```

## Requirements
- Windows 10/11 and Python 3.12
- [Ollama](https://ollama.com/) installed and running
- `llama3.2:3b` pulled locally
- Internet access for the initial public website sync
- Optional: Twilio account, voice-capable phone number, and public HTTPS hosting/tunnel for real calls. Telephony and speech services may cost money; local Ollama is free.

## Install (PowerShell)
```powershell
uv sync
Copy-Item .env.example .env
ollama pull llama3.2:3b
```
If `uv` is not on PATH, use your installed uv executable or install dependencies with `python -m pip install -r requirements.txt`.

## Run locally
Ensure Ollama is running, then:
```powershell
uv run uvicorn app:app --reload
```
Open http://127.0.0.1:8000, click **Sync store catalogue**, then ask questions. Health check: http://127.0.0.1:8000/api/health.

Example questions:
- What types of canopy tents do you sell?
- What is the listed price of the 10x10 tent?
- What shipping information is published?
- Can you place an order for me?

The importer reads publicly accessible sitemap pages (up to 80 pages) and extracts page text plus available Product JSON-LD. It does not connect to the private website database or customer/order records. Prices and availability must be verified against the live product page; if data is absent or ambiguous, the assistant should say it cannot verify.

## Incoming phone calls (optional)
1. Configure a Twilio account and voice-enabled number.
2. Deploy the FastAPI app on a public HTTPS host (or use a secure tunnel for development).
3. Set `PUBLIC_BASE_URL` and `TWILIO_AUTH_TOKEN` in `.env`.
4. Set the Twilio number's **Voice / A call comes in** webhook to `https://YOUR_HOST/twilio/voice` using HTTP POST.
5. Keep the app running and call the number.

The webhook validates Twilio request signatures. Use the exact public HTTPS base URL configured in `PUBLIC_BASE_URL`. Twilio's speech recognition and voice generation are used for phone calls, so charges may apply.

## How the code works
- `knowledge.py`: reads same-domain sitemap files, fetches public pages, extracts Product JSON-LD and readable text, stores pages in SQLite, and retrieves relevant pages with simple keyword overlap.
- `app.py`: FastAPI routes receive chat/call requests, retrieve matching facts, send those facts to Ollama, and return a short spoken-style answer.
- `static/index.html`: browser chat UI with optional browser-native speech recognition and speech synthesis.

This is a deliberately simple baseline, not vector-search RAG. Keyword retrieval can miss relevant pages. Browser speech features vary by browser and may use browser-vendor services.

## Production checklist
- Test every product-price and policy question against the live site.
- Keep the Ollama service and app behind appropriate network controls.
- Keep secrets in `.env`; never commit it.
- Use HTTPS and retain Twilio signature validation.
- Add rate limiting, monitoring, human escalation, and privacy/recording disclosures required by applicable law.
- Do not log caller phone numbers or transcripts without a documented need and appropriate notice/consent.
- Do not expose the app publicly until deployment security and privacy checks are complete.

## Learning order
1. Run `/api/health`.
2. Sync public store pages and inspect the SQLite database.
3. Read `StoreKnowledge.search()` to understand retrieval.
4. Read `answer_customer()` to understand retrieval-augmented generation.
5. Test the browser voice interface.
6. Configure Twilio only after local tests pass.

## License
Educational portfolio project. Check the store website's terms before reusing its content.
