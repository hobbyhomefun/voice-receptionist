# Devpost Submission Pack — Twilio Voice AI Hackathon (Track 1)

Status: **built, not submitted.** Nothing here has been registered or
submitted. Deadline: **January 25, 2027, 5:00 PM PT / 7:00 PM CT.**
Prizes (Track 1): 1st $7,500 · 2nd $3,000 · Honorable Mention $1,500 ×6.

---

## Project title

**The Receptionist Who Never Sleeps**

## Tagline

A real-time voice AI receptionist for small stores — it answers product,
stock, order, and hours questions on a live phone call, and takes a
callback message whenever a human would do better.

## Description (paste into Devpost)

Small stores lose sales in a painfully ordinary way: the phone rings while
the owner is packing an order, driving, or asleep — and the caller hangs up
and buys from the store that answered. Big chains fix this with call
centers. A one-person shop can't.

**The Receptionist Who Never Sleeps** gives that shop a phone agent that
actually knows the store. Built on Twilio ConversationRelay, it picks up a
real phone call and holds a natural, interruptible conversation:

- **Product questions, answered truthfully.** Prices and live stock come
  from the store's own catalog data — including "only 6 left" urgency and
  an honest "sold out" instead of a made-up answer.
- **Order lookups without the phone tree.** Say "where's my order?" and it
  asks for the number; say the number in the same breath and it answers in
  one turn, with status and delivery estimate.
- **Hours that know what day it is.** It answers for today, tomorrow, or
  any weekday, knows whether the store is open right now, and changes its
  greeting after hours.
- **Policies in plain speech.** Shipping costs, free-shipping threshold,
  returns, gift cards — the questions every small store gets daily.
- **A human escape hatch that always works.** Ask for a person, press 0,
  or stump it three times, and it takes a callback message — name plus a
  phone number understood digit-by-digit or spelled out ("five five
  five…") — instead of leaving the caller in a dead end.
- **Barge-in friendly.** Interrupt mid-sentence and it stops talking and
  listens, the way a good receptionist does.

The demo store is Hobby Home Fun, a real one-person Square shop — but the
agent is data-driven: replace one JSON file with another store's hours,
catalog, and orders, and it answers for that store instead.

### How it maps to the judging criteria

- **Technological Implementation** — ConversationRelay end-to-end (TwiML
  webhook → WebSocket relay → session engine), real-time turn-taking with
  `interruptible="any"`, DTMF support, and an optional LLM fallback that is
  grounded in store facts and fails silently back to the deterministic
  engine. Zero-dependency Python: even the WebSocket layer is a small
  RFC 6455 implementation, and the full stack is covered by 45 automated
  tests, including a socket-level ConversationRelay session against the
  real server.
- **Design** — the call is the product: short spoken sentences, no menus,
  no "please listen carefully," honest stock answers, and a callback flow
  designed as a feature, not an error.
- **Potential Impact** — every small store with a phone number has this
  problem; the setup is one JSON file and one Twilio number.
- **Innovation** — the agent is *verifiable*: the exact production dialog
  engine ships with a terminal simulator, so anyone can run a scripted
  phone call and watch it think — no account, no keys, no phone required.

## Built with

Twilio Voice · Twilio ConversationRelay · Deepgram (transcription via
ConversationRelay) · ElevenLabs (TTS via ConversationRelay) · Python 3
(standard library only) · optional OpenAI-compatible LLM fallback

## Try it / testing instructions (for the submission form)

- **Phone number:** _[fill in after the Twilio number is claimed — judges
  dial this number for a live call]_
- **No-phone option:** clone the repo and run `python3 sim/simulate.py`
  for a full scripted call, or `python3 -m app.server` and POST to
  `/simulate`.

## Demo video script (target 2:30, hard cap 3:00)

Rules from the hackathon: public on YouTube, under 3 minutes, show a live
call working in the first 10–15 seconds. Record the actual phone call on
speaker; keep the terminal/server visible in a corner if possible.

| Time | Shot | Script / action |
|---|---|---|
| 0:00–0:12 | Phone dialing the Twilio number; agent answers | **Live call, no intro yet.** Agent: "Thanks for calling Hobby Home Fun! … What can I do for you?" |
| 0:12–0:25 | Title card over the call | Narrate: "This is The Receptionist Who Never Sleeps — a voice AI receptionist for small stores, built on Twilio ConversationRelay." |
| 0:25–0:50 | Call continues | Caller: "Do you sell a harmonica — and is it in stock?" Agent answers price + stock. Caller **interrupts mid-answer**: "Actually, what time do you close Saturday?" Agent stops, answers hours. (Shows barge-in.) |
| 0:50–1:20 | Call continues | Caller: "Where's my order?" Agent asks for the number. Caller: "HHF-1004." Agent gives status + ETA. |
| 1:20–1:50 | Call continues | Caller: "Can I just talk to a person?" Agent offers callback, takes name and a spelled-out number, reads it back. |
| 1:50–2:15 | Screen: repo + terminal | Narrate while `python3 sim/simulate.py` runs: "The same dialog engine runs offline — zero dependencies, 45 tests, one JSON file makes it answer for any store." |
| 2:15–2:30 | Back to the phone | Caller: "That's all, thanks — bye!" Agent signs off. End card: project name + "Built with Twilio ConversationRelay." |

## Submission checklist

- [x] Working agent code (ConversationRelay) — this repo
- [x] Text description, tagline, built-with — above
- [x] Architecture write-up (optional item) — ARCHITECTURE.md
- [ ] Public GitHub repo with the MIT LICENSE at the top level
- [ ] Twilio trial account + $25 promo code requested **by Jan 22, 2027
      12:00 PM PT** (ConversationRelay needs the upgraded account)
- [ ] Twilio number claimed; webhook pointed at the deployed/tunneled server
- [ ] Live call tested end-to-end from a real phone
- [ ] Demo video recorded, < 3 min, public on YouTube
- [ ] Phone number entered in the Devpost testing field
- [ ] Submit before Jan 25, 2027, 5:00 PM PT
