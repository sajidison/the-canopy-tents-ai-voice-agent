"""Read-only FastAPI customer support assistant for The Canopy Tents."""
from contextlib import asynccontextmanager
from pathlib import Path
import os

import ollama
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from knowledge import StoreKnowledge

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent
MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
STORE_URL = os.getenv("STORE_URL", "https://thecanopytents.com/")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
knowledge = StoreKnowledge(BASE_DIR / "data" / "store.db", STORE_URL)

SYSTEM_PROMPT = """You are the friendly, concise customer-support voice assistant for The Canopy Tents.
You provide information only. Never place or change orders, take payments, issue refunds, send emails,
change accounts, make bookings, or claim to have performed an action.
Use ONLY supplied STORE INFORMATION for product prices, availability, shipping, returns, warranties,
and policies. Never guess or invent facts. If information is missing or ambiguous, say you cannot
verify it and direct the customer to the official website or support team. Keep spoken answers short,
natural, polite, and ask one clarifying question when needed."""


@asynccontextmanager
async def lifespan(app: FastAPI):
    knowledge.initialize()
    yield


app = FastAPI(title="The Canopy Tents AI Customer Support", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/", response_class=HTMLResponse)
def home():
    return (BASE_DIR / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health():
    return {"status": "ok", "model": MODEL, "knowledge": knowledge.stats()}


@app.post("/api/sync")
def sync_website():
    return knowledge.sync()


@app.get("/api/products")
def products(q: str = ""):
    return {"products": knowledge.search(q, limit=10)}


def answer_customer(question: str) -> str:
    facts = knowledge.search(question, limit=6)
    context = "\n\n".join(
        f"Source: {item['url']}\nPage: {item['name']}\nFacts: {item['facts']}"
        for item in facts
    ) if facts else "No matching verified store information was found in the local catalogue."
    result = ollama.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"CUSTOMER QUESTION:\n{question}\n\nVERIFIED STORE INFORMATION:\n{context}\n\nAnswer only from these facts."},
        ],
        options={"temperature": 0.1},
    )
    return result["message"]["content"].strip()


@app.post("/api/chat")
async def chat(request: Request):
    body = await request.json()
    question = str(body.get("message", "")).strip()
    if not question:
        return {"answer": "Please ask me a question about our tents or store."}
    try:
        return {"answer": answer_customer(question)}
    except Exception:
        return {"answer": "I'm having trouble accessing our product information right now. Please try again shortly."}


async def verify_twilio_request(request: Request, form_data) -> None:
    """Validate Twilio's signature before processing an inbound webhook."""
    if not TWILIO_AUTH_TOKEN or not PUBLIC_BASE_URL:
        raise HTTPException(status_code=503, detail="Phone webhook is not configured.")
    from twilio.request_validator import RequestValidator
    signature = request.headers.get("X-Twilio-Signature", "")
    url = PUBLIC_BASE_URL + request.url.path
    if request.url.query:
        url += "?" + request.url.query
    if not RequestValidator(TWILIO_AUTH_TOKEN).validate(url, dict(form_data), signature):
        raise HTTPException(status_code=403, detail="Invalid telephony webhook signature.")


@app.post("/twilio/voice")
async def twilio_voice(request: Request):
    form_data = await request.form()
    await verify_twilio_request(request, form_data)
    from twilio.twiml.voice_response import VoiceResponse, Gather
    response = VoiceResponse()
    response.say("Hello! Welcome to The Canopy Tents customer support. How can I help you today?", voice="alice", language="en-US")
    gather = Gather(input="speech", action="/twilio/gather", method="POST",
                    speech_timeout="auto", timeout=5, language="en-US",
                    action_on_empty_result=True)
    gather.say("Please tell me what you would like to know.", voice="alice", language="en-US")
    response.append(gather)
    response.redirect("/twilio/voice")
    return Response(str(response), media_type="application/xml")


@app.post("/twilio/gather")
async def twilio_gather(request: Request):
    form_data = await request.form()
    await verify_twilio_request(request, form_data)
    question = str(form_data.get("SpeechResult", "")).strip()
    from twilio.twiml.voice_response import VoiceResponse, Gather
    response = VoiceResponse()
    if question:
        try:
            response.say(answer_customer(question), voice="alice", language="en-US")
        except Exception:
            response.say("I'm having trouble checking our product information. Please try again later.", voice="alice", language="en-US")
    else:
        response.say("Sorry, I didn't catch that. Please try again.", voice="alice", language="en-US")
    gather = Gather(input="speech", action="/twilio/gather", method="POST",
                    speech_timeout="auto", timeout=5, language="en-US",
                    action_on_empty_result=True)
    gather.say("Is there anything else I can help you with?", voice="alice", language="en-US")
    response.append(gather)
    response.say("Thank you for calling The Canopy Tents. Goodbye.", voice="alice", language="en-US")
    return Response(str(response), media_type="application/xml")
