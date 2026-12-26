# AI Providers (Settings -> AI Providers)

Open the app, click **Settings**, and use the **AI Providers** section. Supported:
Ollama (local, no key), OpenAI, Anthropic, Google Gemini.

Per provider: **Configure** -> (API key, where required) -> **Test connection**
-> choose a model -> optionally "Use as the default provider for chat" -> **Save**.
Replace a key by saving a new one; **Remove key** deletes it (two clicks). No `.env`
edit or restart is needed.

## How it works
- `GET/PUT /api/ai-providers...` (`backend/api/ai_providers.py`), persisted in the
  `ai_provider_config` table (Alembic revision `ai_provider_config`).
- Keys are encrypted with Fernet (`backend/services/secret_box.py`). Master key:
  `LOQAI_SECRETS_KEY` if set, else a git-ignored `.loqai_secrets.key` created next
  to the assistant database. Keys are write-only: the API returns only `configured`
  and a masked hint (last 4 characters).
- `LLMService` asks `provider_config.get_active()` for every call. With no saved
  default (or Ollama as default) behaviour is unchanged and per-agent Ollama models
  are preserved; only calls that use the default model name follow a model chosen
  for Ollama. With a cloud default, **all** calls (including per-agent ones) use
  that provider's selected model, because per-agent Ollama model names do not exist
  there. Removing the key returns chat to Ollama. If the key can't be decrypted,
  chat fails with a clear message instead of silently switching provider.

## Limitations
- Configuration is installation-wide, not per user; any authenticated user can change it.
- Encryption at rest protects a leaked DB/backup, not someone who can read both the
  database and the key file. Losing the key file means re-entering keys.
- Cloud calls are verified only with mocked responses; they have not been run
  against the live OpenAI/Anthropic/Gemini APIs.
- Per-agent model specialisation (e.g. a separate coder model) is not available on
  cloud providers. `json_schema` is downgraded to JSON mode on cloud providers.
- Base URLs for cloud providers are fixed; custom endpoints are not supported.
