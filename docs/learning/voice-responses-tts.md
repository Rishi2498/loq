# Learning Notes — Spoken Responses / Text-to-Speech (Phase 3B)

Commit: `c5c51af` — `feat(assistant): spoken responses with playback controls`

## What problem does this feature solve?

After Phase 3A users can *speak* to the assistant, but replies are text
only. Phase 3B lets users choose to hear replies: a toggle in the Personal
Assistant chat header enables spoken responses, each assistant reply is
synthesized with the existing **XTTS** voice service and played aloud, and
every message keeps a per-message Play/Stop control. Text replies always
remain visible — TTS is an addition, not a replacement.

## Why was this architecture chosen?

The backend already had everything needed: `POST /api/voice/text-to-speech`
forwards `{"text"}` to the voice service (`voice_service/app.py` →
`clone_voice`) and streams the WAV bytes back. So Phase 3B:

1. **Reused the endpoint** — no new synthesis stack, no client voice options
   (the voice is fixed server-side).
2. **Hardened it minimally** — added a `MAX_TTS_CHARS = 2000` request cap
   (400 on violation) and stopped the HTTPError handler from forwarding the
   upstream response body (it previously leaked internals like
   "CUDA out of memory"; now only the status code is reported).
3. **Kept all state on the frontend** — playback control is a pure UI
   concern; no database tables, no backend sessions.

## How the frontend works

### The hook: `frontend/src/hooks/useVoiceResponses.js`

One hook owns spoken-response state, exactly like `useVoiceRecorder` owns
recording. It is **off by default** and persists its on/off flag in
`localStorage` under `loq.voiceResponses`.

- `play(message)` — the single entry point. It prevents double-synthesis
  with a `genRef` in-flight guard (stopping a play cancels the in-flight
  generation: the result is dropped, never spoken later). It calls
  `textToSpeech(message.content)` → `Blob` → `URL.createObjectURL` →
  `new Audio(url)` → `audio.play()`.
- Blob URLs are cached in a ref keyed by message id, so replaying a message
  **never re-synthesizes** — one synthesis per reply, one API hit.
- If `audio.play()` rejects with `NotAllowedError` (browser autoplay
  policy), the message state becomes `ready` instead of `error` — the user
  sees a Play button and starts playback with a click, which browsers
  always allow.
- `revokeAll()` revokes every cached object URL. It runs on unmount and
  whenever the conversation changes (`sessionId`), so URLs never leak or
  play stale audio from an old conversation.
- `stop()` pauses the current audio.

### The component: `AssistantChat.jsx`

- **Header toggle**: Volume2/VolumeX icons, `aria-pressed` reflects state.
- **`VoiceControl` per assistant message**: states map to icons — spinner
  (synthesizing), Square (playing, click = stop), Play (ready), retry
  (error, click = try again).
- **`speakOnArrival`**: when a reply is appended, the message gets a flag
  captured *at send time* from a ref (`voiceEnabledRef`). An effect speaks
  messages with `speakOnArrival: true` once. This is the key to two
  guarantees: enabling the toggle never speaks older history, and a reply
  already being generated keeps the flag it was born with (so disabling
  mid-flight cannot interrupt a reply that was requested while enabled).
- The transcript still goes into the visible text area and the messages
  list — speech never replaces text.

## How the backend works

`text_to_speech()` in `backend/api/voice.py`:

1. Parse `{"text"}`; reject empty and > 2000 chars with HTTP 400.
2. `asyncio.to_thread(requests.post, VOICE_SERVICE, json={"text": text})` —
   only `text` is forwarded; extra client fields (voice/model) can never
   reach XTTS. Timeouts: 5 s connect, 300 s read.
3. On success, stream the WAV bytes back with `media_type="audio/wav"`
   (no temp files, no disk writes anywhere in the path).
4. Errors → HTTP 502 with a generic message; upstream bodies are never
   forwarded.

## Data flow

```
Assistant reply (text)
  → useVoiceResponses.play(message)
    → services/voice.js textToSpeech → POST /api/voice/text-to-speech {"text"}
      → voice_service POST /tts {"text"} → XTTS clone_voice → WAV bytes
    → Blob → createObjectURL → new Audio → play()
  → blob URL cached per message id → replay uses the cache
```

## Database and endpoints involved

- `POST /voice/text-to-speech` — the only endpoint touched. No database
  tables; synthesis is stateless.
- `AssistantMessage` is downstream and unchanged (replies are stored as
  text, exactly as before).

## Important functions and classes

| Name | File | Role |
|---|---|---|
| `text_to_speech` | `backend/api/voice.py` | hardened TTS endpoint + `MAX_TTS_CHARS` |
| `useVoiceResponses` | `frontend/src/hooks/useVoiceResponses.js` | playback state machine, blob cache |
| `VoiceControl` | `frontend/src/components/AssistantChat.jsx` | per-message play/stop/retry UI |
| `textToSpeech` | `frontend/src/services/voice.js` | JSON request → Blob |
| `clone_voice` | `voice_service/app.py` | XTTS synthesis (unchanged) |

## How to run and test

```powershell
# Backend tests (voice service mocked — no XTTS model needed)
cd C:\Users\rishikesh\loq\backend
python -m pytest tests/test_voice_tts.py -q

# Frontend tests (Audio, createObjectURL and services mocked)
cd C:\Users\rishikesh\loq\frontend
npm run test:unit
```

Manual run: start the voice service (`voice_service/app.py`, port 8001),
backend (`uvicorn api.app:app --port 8000`) and frontend (`npm run dev`),
then use the checklist in the phase report: toggle on → reply is spoken and
text stays visible → per-message replay without re-synthesis → stop →
voice service down → reply still renders with a retry control.

## Common errors and how to debug them

- **502 "Voice synthesis service returned HTTP {n}."** — the voice service
  is down, crashed, or the request failed there. The backend reports only
  the status; check the voice service console for the real error
  (CUDA out of memory is the classic XTTS failure on small GPUs).
- **400 "Text too long"** — over 2000 characters; deliberate cap, split the
  text if needed.
- **Reply not spoken after enabling the toggle** — that reply was created
  before enabling (`speakOnArrival` was captured at send time); press its
  Play button instead.
- **"Autoplay blocked" behavior** — browsers refuse `audio.play()` without
  a user gesture; the UI shows a Play button, this is by design, not a bug.
- **No audio on replay** — the blob URL cache is cleared whenever the
  conversation changes (by design, to avoid leaking URLs and playing stale
  audio); pressing Play re-synthesizes once for the new conversation.
- **Old audio plays for a new message** — blob URLs are keyed by message id
  (`Date.now()` based); if two messages ever share an id the cache collides.
  Report it — it has never been observed because sends are sequential.
