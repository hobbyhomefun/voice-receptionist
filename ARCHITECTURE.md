# Architecture

```
 Caller ──PSTN──► Twilio Voice ──► POST /voice (TwiML webhook)
                                     │  <Connect><ConversationRelay
                                     │   url="wss://…/relay"
                                     │   transcriptionProvider=Deepgram
                                     │   ttsProvider=ElevenLabs
                                     │   interruptible="any" dtmfDetection="true">
                                     ▼
                              WS /relay  (app/relay.py + app/wsutil.py)
                                     │  JSON protocol messages:
                                     │  setup / prompt / interrupt / dtmf
                                     ▼
                              CallSession (app/dialog.py)
                                │                 │
                     KnowledgeBrain (intents)     LLMBrain (optional,
                                │                  grounded fallback)
                                ▼
                        KnowledgeBase (app/knowledge.py)
                                │
                        data/business.json
                        (hours, catalog, orders, policies)
```

Design choices that matter for a phone call:

- **One code path.** The simulator and the tests feed CallSession the same
  message dicts Twilio sends, so what is tested is what ships.
- **Latency.** The knowledge brain is in-process and deterministic —
  answers are computed in microseconds; ConversationRelay streams the
  speech. No database, no external call on the hot path. The optional LLM
  is only consulted for questions the knowledge brain cannot answer, with
  an 8-second timeout and silent fallback.
- **Interruptions.** `interruptible="any"` plus the session's interrupt
  handler: playback stops, the partial utterance is kept as context, and
  the next prompt is answered fresh.
- **Graceful failure.** Empty transcripts re-prompt; unknown questions
  re-scope once, then offer a human callback; the callback flow (name +
  spoken-digit number parsing) is the universal escape hatch, also
  reachable any time via DTMF 0.
- **Zero dependencies.** Standard-library Python only, including a small
  RFC 6455 implementation — the repo runs anywhere Python 3.11+ does.
