# Phase 6 — Jarvis Experience: Voice, Browser Automation & Controlled Computer Interaction

This document explains the architecture and implementation of Phase 6 in LOQ: connecting voice interaction and Playwright-backed browser automation to the central agent orchestrator, tool registry, permission system, and approval gates.

## 1. Overview

Phase 6 transforms LOQ into a practical personal AI assistant ("Jarvis") capable of:
1. **Voice Interaction**: Push-to-talk microphone recording, speech-to-text transcription via `faster-whisper`, natural language processing, text-to-speech synthesis via `edge-tts`, and audio playback.
2. **Browser Automation**: Secure, Playwright-backed browser tasks integrated into the central `ToolRegistry` with user session isolation, SSRF protection, permissions, and explicit approval gating.
3. **Unified Experience**: Seamlessly orchestrating voice inputs and browser actions through the Phase 5 multi-step agent orchestrator.

## 2. Architecture & Workstreams

### A. Voice Interaction
- **Speech-to-Text (`/voice/speech-to-text`)**: Receives audio uploads (webm/wav/ogg), validates MIME type and size, and transcribes using `faster-whisper`.
- **Text-to-Speech (`/voice/text-to-speech`)**: Synthesizes assistant text replies into audio streams using `edge-tts`.
- **Frontend Hooks & Components**: `useVoice`, `useVoiceRecorder`, `useVoiceResponses`, `VoiceAssistant`, and `VoiceButton` manage microphone permissions, push-to-talk recording states, transcription display, audio playback, and visual states.

### B. Browser Automation & SSRF Protection
- **`backend/assistant/tools/browser_tools.py`**: Implements typed browser automation tools using Playwright (`chromium` headless):
  - `browser_open`: Navigates to target URL with SSRF validation.
  - `browser_read_page`: Reads page title and visible text.
  - `browser_extract_links`: Extracts page links.
  - `browser_screenshot`: Captures page screenshot.
  - `browser_click`: Clicks elements (requires approval).
  - `browser_fill_form`: Fills form inputs (requires approval).
  - `browser_submit_form`: Submits forms (requires approval).
  - `browser_close_session`: Closes browser context.
- **SSRF Prevention**: `validate_url()` rejects non-http/https schemes, localhost, loopback (`127.0.0.1`, `::1`), private IP ranges (`10.*`, `192.168.*`, `172.16-31.*`), link-local/metadata endpoints (`169.254.169.254`), and internal `.local` domains.

### C. ToolRegistry & Agent Integration
- Browser tools are registered in `assistant.tools.registry.registry` with appropriate permissions (`assistant:browser:read` / `assistant:browser:write`) and approval requirements.
- The Phase 5 Agent Orchestrator sequences browser operations alongside task and note tools.

## 3. API Endpoints

| Endpoint | Method | Description | Auth |
|----------|--------|-------------|------+ |
| `/voice/health` | GET | Check STT and TTS service readiness | None |
| `/voice/speech-to-text` | POST | Transcribe uploaded audio clip | JWT / Dev |
| `/voice/text-to-speech` | POST | Synthesize text to audio stream | JWT / Dev |
| `/api/assistant/agent/plans` | POST | Create multi-step plan (including browser tasks) | JWT / Dev |

## 4. Setup and Testing

Run the test suites using Windows PowerShell from `C:\Users\rishikesh\loq`:

```powershell
# Backend browser & agent tests
cd backend
python -m pytest tests/test_browser_tools.py tests/test_agent_orchestrator.py tests/test_agent_routes.py -q

# Frontend unit tests
cd ../frontend
npm run test:unit -- --run
```

## 5. Security Limitations

- Browser sessions are strictly isolated per authenticated user ID.
- Write operations (clicking, filling forms, submitting) require explicit user approval.
- SSRF checks prevent access to internal networks and local services.

## 6. Manual Verification Checklist

1. Open the LOQ web interface.
2. Use push-to-talk voice input to dictate a prompt or goal.
3. Observe real-time transcription and assistant processing.
4. Request a browser research task (e.g., "Open example.com and summarize the page").
5. Verify plan creation, execution, browser page reading, and final result output.
