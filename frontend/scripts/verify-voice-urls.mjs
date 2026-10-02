// Focused voice-URL tests. Run: npm run test:voice-urls
// Plain node, no test framework or browser needed.
import assert from "node:assert";

import { BACKEND_URL, resolveBackendUrl } from "../src/services/api.js";
import { backendUrl } from "../src/services/voice.js";

// 1. Default backend URL when no env is present.
assert.strictEqual(
    resolveBackendUrl(undefined),
    "http://127.0.0.1:8000"
);
assert.strictEqual(
    resolveBackendUrl({}),
    "http://127.0.0.1:8000"
);
assert.strictEqual(typeof BACKEND_URL, "string");

// 2. VITE_BACKEND_URL override (e.g. LOQAI_FASTAPI_PORT=8010 launch).
assert.strictEqual(
    resolveBackendUrl({ VITE_BACKEND_URL: "http://127.0.0.1:8010" }),
    "http://127.0.0.1:8010"
);
assert.strictEqual(
    resolveBackendUrl({ VITE_BACKEND_URL: "  http://127.0.0.1:8010/  " }),
    "http://127.0.0.1:8010/"
);

// 3. backendUrl() is absolute and never depends on page origin.
const stt = backendUrl("/voice/speech-to-text");
assert.ok(
    stt.startsWith("http://") || stt.startsWith("https://"),
    `STT URL must be absolute, got: ${stt}`
);
assert.ok(
    !stt.includes("//voice/"),
    `no double slash, got: ${stt}`
);

// 4. No invalid `new URL()` construction: empty/relative bases fail
// with a clear backend-configuration error, never a cryptic TypeError.
for (const bad of ["", "   ", "/relative", "notaurl"]) {
    assert.throws(
        () => backendUrl("/voice/speech-to-text", bad),
        /Backend URL misconfigured/
    );
}
assert.strictEqual(
    backendUrl("/voice/speech-to-text", "http://127.0.0.1:8010/"),
    "http://127.0.0.1:8010/voice/speech-to-text"
);
console.log("STT URL under test:", stt);
console.log("voice URL checks passed");
