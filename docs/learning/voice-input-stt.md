# Learning Notes — Voice Input / Speech-to-Text (Phase 3A)

Commit: `22cf4de` — `feat(assistant): push-to-talk speech-to-text in personal mode`

## What problem does this feature solve?

Users should not have to type everything. Phase 3A adds push-to-talk
microphone input to Personal Assistant Mode: click the mic, speak, stop,
see the transcript appear in the chat input, edit it, and send it manually.
The assistant never acts on the transcript automatically — the user stays
in control.

## Why was this architecture chosen?

The repository already had a working speech-to-text stack:

- **Backend**: `POST /api/voice/speech-to-text` (in `backend/api/voice.py`)
  writing the upload to a temp file and running **faster-whisper** (the
  `WhisperProvider`, model `base`, CPU/int8, lazily loaded on first use).
- **Frontend**: `services/voice.js#speechToText` already posted
  `multipart/form-data` blobs to that endpoint.

Creating a second STT service would have been pure duplication, so Phase 3A
**hardened the existing endpoint** and built the missing Personal-Mode UI on
top of it.

## How the backend works

`speech_to_text()` in `api/voice.py`:

1. **Type gate** — the upload's `Content-Type` must start with `audio/`
   (browsers send `audio/webm`, `audio/ogg`, `audio/wav`...). Anything else
   → HTTP 415.
2. **Streaming size cap** — the upload is streamed to a temp file in 1 MB
   chunks with a hard limit of 10 MB (`MAX_AUDIO_BYTES`). An oversized
   upload → HTTP 413 and the partial temp file is still removed.
3. **Empty check** — zero bytes → HTTP 400.
4. **Transcription** — `asyncio.to_thread(get_stt().transcribe, temp_path)`
   keeps the FastAPI event loop free while the CPU-bound Whisper model
   works. Any provider crash → HTTP 502 with a generic message (the
   provider's internal error text never reaches the client).
5. **Cleanup** — a `finally` block removes the temp file on every path
   (success, provider failure, validation failure).

`get_stt()` creates the `WhisperProvider` on first request only, so
importing the API never loads the model at startup.

## How the frontend works

### The hook: `frontend/src/hooks/useVoiceRecorder.js`

One hook owns the whole push-to-talk state machine:

```
idle → requesting → recording → processing → idle
              │            │
              └── error ←──┘   (permission denied, no mic, STT failure)
```

- `supported` — false when `navigator.mediaDevices.getUserMedia` or
  `window.MediaRecorder` is missing; the UI hides the mic button entirely.
- `start()` — requests the microphone **only after a user click** (browser
  permission prompt), prevents duplicate sessions with a busy ref, then
  starts a `MediaRecorder` collecting chunks, starts a 0.5 s interval timer
  for the elapsed-seconds display, and arms a 120-second safety stop.
- `stop()` — stops the recorder; `onstop` assembles the chunks into a
  `Blob` and calls `speechToText`.
- `cancel()` — stops the recorder with a `cancelledRef` flag so the audio is
  **discarded, never transcribed**, and releases the tracks immediately.
- Track cleanup happens on stop, cancel, and unmount (`useEffect` return) —
  a leaked `MediaStreamTrack` keeps the microphone hardware active.
- Transcription results are delivered through the `onTranscript` callback —
  **the hook never sends the transcript to the assistant**.

### The component: `frontend/src/components/AssistantChat.jsx`

The Personal Assistant composer renders a mic button (`composer-mic`), a
cancel button while recording, and live status text ("Recording Ns",
"Transcribing…"). On transcript, it calls `setInput(text)` — the text lands
in the ordinary input where the user can edit and press Send. Normal typed
chat is untouched.

## Data flow

```
Browser mic → MediaRecorder (webm chunks)
  → Blob → axios POST multipart/form-data
    → POST /api/voice/speech-to-text      (backend/api/voice.py)
      → temp .wav → WhisperProvider.transcribe (faster-whisper)
      → {"text": "..."}
  → useVoiceRecorder.onTranscript → setInput() → user edits → Send
    → POST /api/assistant/chat (existing pipeline)
```

## Database and endpoints involved

- `POST /voice/speech-to-text`, `GET /voice/health` — no database tables;
  transcription is stateless.
- The chat endpoint `POST /api/assistant/chat` and the `AssistantSession` /
  `AssistantMessage` models are downstream and unchanged.

## Important functions and classes

| Name | File | Role |
|---|---|---|
| `speech_to_text` | `backend/api/voice.py` | hardened STT endpoint |
| `get_stt` | `backend/api/voice.py` | lazy `WhisperProvider` singleton |
| `WhisperProvider.transcribe` | `backend/voice/providers/whisper_provider.py` | faster-whisper call |
| `useVoiceRecorder` | `frontend/src/hooks/useVoiceRecorder.js` | recording state machine |
| `speechToText` | `frontend/src/services/voice.js` | multipart upload client |

## How to run and test

```powershell
# Backend tests (Whisper is mocked — no model needed)
cd C:\Users\rishikesh\loq\backend
python -m pytest tests/test_voice_stt.py -q

# Frontend tests (MediaRecorder and getUserMedia are mocked)
cd C:\Users\rishikesh\loq\frontend
npm run test:unit

# Manual run
python -m uvicorn api.app:app --port 8000     # backend
npm run dev                                   # frontend on :5173
```

## Common errors and how to debug them

- **415 Unsupported file type** — the request body was not an audio blob.
  Check that `FormData` field is a `Blob`/`File` and that no manual
  `Content-Type: multipart/form-data` header was set (the browser must add
  the boundary itself; `services/voice.js` deliberately omits the header).
- **413 too large** — recording longer than ~10 MB of compressed audio;
  the hook's 120-second safety stop normally prevents this.
- **"Microphone permission denied"** — the browser blocked `getUserMedia`;
  reset site permissions in the address bar. `NotAllowedError` and
  `NotFoundError` (no device) produce distinct friendly messages.
- **502 "Speech transcription failed"** — the Whisper model crashed on the
  temp file; run the backend with console output and reproduce with a real
  `.wav` upload via `curl` to see the provider traceback server-side.
- **Track leak (mic stays hot)** — every code path must call
  `stopTracks()`; the hook's unmount cleanup is the safety net.
