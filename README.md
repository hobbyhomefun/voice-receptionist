# The Receptionist Who Never Sleeps — a Twilio Voice AI for small stores

**Track 1: The Voice AI Agent** — Twilio Voice AI Hackathon

A real-time voice receptionist for a small online store (the demo store is
**Hobby Home Fun**, a real Square shop). A caller dials the store's Twilio
number and talks to an agent that:

- answers **product questions** with real prices and live stock levels
  ("Only 6 left" when stock runs low; honest "sold out" when it's gone),
- **looks up orders** by number — in one turn, or by asking for the number
  and remembering why you called,
- gives **store hours** for today, tomorrow, or any day, and knows whether
  the store is open *right now* (the greeting changes when it's closed),
- explains **shipping, returns, and payment** policies in plain speech,
- takes a **callback message** (name + number, spoken digit-by-digit or
  spelled out) whenever a caller asks for a human — or after three
  questions it can't answer, so nobody ever hits a dead end,
- handles **barge-in**: interrupt it mid-sentence and it stops and listens,
- also accepts **DTMF** (press 0 for a human, 9 to wrap up).

Twilio **ConversationRelay** handles the phone call, speech recognition,
text-to-speech and turn-taking. This repo is the brain behind it.

## Why it's built this way

The whole app is **Python standard library only — zero dependencies.**
The dialog engine consumes and produces the exact ConversationRelay
message shapes (`setup`, `prompt`, `interrupt`, `dtmf` → `text`, `end`),
so the *same code path* that runs in production is exercised by the test
suite and by a terminal simulator. You can evaluate the entire agent with
no Twilio account, no API keys, and no network:

```bash
python3 -m unittest discover -s tests     # 45 tests, incl. a live socket-level relay session
python3 sim/simulate.py                   # a scripted phone call in your terminal
```

An optional LLM fallback (`app/brain.py::LLMBrain`) can answer free-form
questions when `OPENAI_API_KEY` is set — it is grounded in the store's own
facts and every failure falls back to the deterministic knowledge brain,
so a call never dead-ends because an API is down.

## Project layout

```
app/knowledge.py   Store data access: hours, product search, order lookup, policies
app/brain.py       Intent detection + optional grounded LLM fallback
app/dialog.py      CallSession — the ConversationRelay state machine
app/wsutil.py      Minimal RFC 6455 WebSocket framing (stdlib)
app/relay.py       ConversationRelay WebSocket endpoint
app/server.py      HTTP: POST /voice (TwiML), WS /relay, POST /simulate, GET /health
data/business.json The store: hours, catalog with prices/stock, orders, policies, FAQs
sim/simulate.py    Scripted-call harness (supports !interrupt and !dtmf events)
tests/             Unit tests + a full server/WebSocket integration test
SUBMISSION.md      The Devpost submission pack, incl. the demo-video script
ARCHITECTURE.md    How the voice stack connects (the optional write-up)
```

## Run it locally (no Twilio)

```bash
python3 -m app.server            # listens on :8080
curl localhost:8080/health
curl -X POST localhost:8080/simulate -d '{"turns":["What are your Saturday hours?","Track order HHF-1001"]}'
```

## Go live with a real phone call — what Jayden needs to do

1. **Register** for the hackathon on Devpost (twilio.devpost.com → Join
   Hackathon) so the entry is eligible for the Twilio promo code.
2. **Create a free Twilio trial account** at twilio.com/try-twilio
   (no credit card; trial includes ~75 voice minutes and expires in 30
   days, so create it close to when you'll record the demo).
3. **Request the hackathon's $25 Twilio promo code** using the credit
   request form linked in the official rules — deadline **January 22,
   2027, 12:00 PM PT**. Important: **ConversationRelay is not available on
   trial accounts**; the promo code is what you apply when upgrading
   (Billing → Add Funds → Promo Code) to unlock it.
4. **Buy/claim a Twilio phone number** in the console (trial credit covers
   this) — this becomes the number judges dial.
5. **Expose this server**: run `python3 -m app.server` and tunnel it, e.g.
   `ngrok http 8080`. In the Twilio console, set the number's voice
   webhook ("A call comes in") to `https://<your-ngrok-host>/voice`
   (HTTP POST).
6. **Call the number** and talk to it. Then record the demo video
   (script in `SUBMISSION.md`), push this repo to a public GitHub repo
   (MIT license included), and submit on Devpost with the phone number in
   the testing field — before **January 25, 2027, 5:00 PM PT**.

## Make it yours

Swap `data/business.json` for any store's real hours, catalog, and orders
and the same agent answers for that business. Nothing else changes.
