/**
 * Layout regression tests for the workspace shell.
 *
 * These cover the defect where the interface stopped responding:
 * `.workspace` sized its single implicit grid row with `auto`, so the
 * row was sized to the sidebar's max-content height. Once the recent
 * project list held enough entries, that content exceeded the viewport,
 * the shell row grew past `height: 100dvh`, and `.workspace-main`
 * (height: 100%) was stretched with it. The composer row was pushed to
 * roughly y=1478 in a 900px viewport and clipped by the shell's
 * `overflow: hidden`, so the submit control was off screen and
 * unreachable.
 *
 * A second defect sat in the composer: `.composer` carried the flex row
 * that belonged to `.composer-surface`, so the surface was squeezed to
 * its min-content width, the hint and quick prompts sat beside the
 * input, and the positioned `.composer` box painted over the static
 * welcome chips and swallowed their clicks.
 *
 * Every assertion is made against a real layout, so it drives a real
 * browser over the DevTools Protocol using Node's built-in WebSocket.
 * No test framework and no dependency are added, matching the existing
 * scripts/verify-voice-urls.mjs and scripts/verify-sse.mjs.
 *
 * Requires the dev server (npm run dev) and a Chrome or Edge install.
 *
 * Run with: npm.cmd run test:layout
 */
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const APP_URL = process.env.APP_URL || "http://127.0.0.1:5173/";
const CDP_PORT = Number(process.env.CDP_PORT || 9350);

let passed = 0;
let failed = 0;

async function test(name, fn) {
    try {
        await fn();

        passed += 1;
        console.log(`  ok   ${name}`);
    } catch (error) {
        failed += 1;
        console.error(`  FAIL ${name}`);
        console.error(`       ${error.message}`);
    }
}

// ============================================================
// Browser discovery
// ============================================================

const BROWSER_CANDIDATES = [
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
];

const browserPath = BROWSER_CANDIDATES.find((p) => existsSync(p));

if (!browserPath) {
    console.log("  skip no Chrome or Edge install found; layout tests need a real browser");
    process.exit(0);
}

console.log(`browser: ${browserPath}`);
console.log(`app    : ${APP_URL}\n`);

// ============================================================
// Minimal DevTools Protocol client
// ============================================================

let ws;
let nextId = 1;
const pending = new Map();

function send(method, params = {}, sessionId) {
    const id = nextId++;

    ws.send(JSON.stringify(sessionId ? { id, method, params, sessionId } : { id, method, params }));

    return new Promise((resolve, reject) => {
        pending.set(id, { resolve, reject });

        setTimeout(() => {
            if (pending.has(id)) {
                pending.delete(id);
                reject(new Error(`${method} timed out`));
            }
        }, 30000);
    });
}

const browser = spawn(browserPath, [
    "--headless=new",
    "--disable-gpu",
    "--no-sandbox",
    "--no-first-run",
    "--disable-extensions",
    `--remote-debugging-port=${CDP_PORT}`,
    `--user-data-dir=${process.env.CDP_PROFILE || "C:\\Users\\rishikesh\\AppData\\Local\\Temp\\opencode\\verify-layout-profile"}`,
    "about:blank",
], { stdio: "ignore" });

let sessionId;

async function connect() {
    let wsUrl = null;

    for (let attempt = 0; attempt < 40; attempt += 1) {
        try {
            const res = await fetch(`http://127.0.0.1:${CDP_PORT}/json/version`);
            wsUrl = (await res.json()).webSocketDebuggerUrl;
            break;
        } catch {
            await sleep(250);
        }
    }

    assert.ok(wsUrl, "the browser never exposed a DevTools endpoint");

    ws = new WebSocket(wsUrl);

    await new Promise((resolve, reject) => {
        ws.addEventListener("open", resolve, { once: true });
        ws.addEventListener("error", reject, { once: true });
    });

    ws.addEventListener("message", (event) => {
        const msg = JSON.parse(event.data);

        if (msg.id && pending.has(msg.id)) {
            const { resolve, reject } = pending.get(msg.id);

            pending.delete(msg.id);

            if (msg.error) reject(new Error(JSON.stringify(msg.error)));
            else resolve(msg.result);
        }
    });

    const { targetId } = await send("Target.createTarget", { url: "about:blank" });
    const attached = await send("Target.attachToTarget", { targetId, flatten: true });

    sessionId = attached.sessionId;

    await send("Runtime.enable", {}, sessionId);
    await send("Page.enable", {}, sessionId);
}

async function evaluate(fnSource) {
    const res = await send(
        "Runtime.evaluate",
        { expression: `(${fnSource})()`, returnByValue: true, awaitPromise: true },
        sessionId
    );

    if (res.exceptionDetails) {
        throw new Error(res.exceptionDetails.exception?.description || "evaluation failed");
    }

    return res.result.value;
}

// Browser-side probes, serialized with Function.prototype.toString so no
// nested-template escaping can go wrong.

// Reports the shell geometry, every button's hit-test result, and the
// composer surface width.
function probe() {
    const box = (el) => {
        if (!el) return null;
        const r = el.getBoundingClientRect();
        return {
            x: Math.round(r.left),
            y: Math.round(r.top),
            w: Math.round(r.width),
            h: Math.round(r.height),
            bottom: Math.round(r.bottom),
            right: Math.round(r.right),
        };
    };

    // A button scrolled out of a scrolling ancestor is not click
    // interception, so it is reported apart from a genuine overlay.
    function scrollClip(el) {
        const r = el.getBoundingClientRect();
        let n = el.parentElement;

        while (n && n !== document.documentElement) {
            const cs = getComputedStyle(n);

            if (/(hidden|auto|scroll|clip)/.test(cs.overflow + cs.overflowX + cs.overflowY)) {
                const nr = n.getBoundingClientRect();

                if (r.top >= nr.bottom || r.bottom <= nr.top) return n.className || n.tagName;
            }

            n = n.parentElement;
        }

        return null;
    }

    const buttons = [];

    for (const b of document.querySelectorAll("button")) {
        const r = b.getBoundingClientRect();
        const label = b.getAttribute("aria-label") || b.textContent.trim().slice(0, 30);

        if (!r.width || !r.height) {
            buttons.push({ label, cls: b.className, state: "zero-size" });
            continue;
        }

        if (scrollClip(b)) {
            buttons.push({ label, cls: b.className, state: "scrolled-out" });
            continue;
        }

        const cx = Math.min(Math.max(r.left + r.width / 2, 1), innerWidth - 1);
        const cy = Math.min(Math.max(r.top + r.height / 2, 1), innerHeight - 1);
        const hit = document.elementFromPoint(cx, cy);
        const reachable = hit === b || b.contains(hit);

        buttons.push({
            label,
            cls: b.className,
            disabled: b.disabled,
            state: reachable ? "ok" : "blocked",
            blockedBy: reachable
                ? null
                : (hit ? hit.tagName + "." + hit.className : "null"),
            rect: box(b),
        });
    }

    const shell = document.querySelector(".workspace");
    const composer = document.querySelector(".composer");
    const surface = document.querySelector(".composer-surface");
    const sidebar = document.querySelector(".sidebar");
    const sidebarBody = document.querySelector(".sidebar-body");

    return {
        viewport: { width: innerWidth, height: innerHeight },
        shellRows: getComputedStyle(shell).gridTemplateRows,
        shellHeight: Math.round(shell.getBoundingClientRect().height),
        shellScrollHeight: shell.scrollHeight,
        composer: box(composer),
        surface: box(surface),
        sidebar: box(sidebar),
        sidebarScrolls: sidebarBody
            ? getComputedStyle(sidebarBody).overflowY
            : null,
        buttons,
    };
}

function fillDraft() {
    const ta = document.querySelector("textarea.composer-input");

    if (!ta) return false;

    const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;

    setter.call(ta, "Build a React dashboard with a dark theme");
    ta.dispatchEvent(new Event("input", { bubbles: true }));

    return true;
}

const VIEWPORTS = [
    { name: "desktop 1440x900", width: 1440, height: 900 },
    { name: "laptop 1280x720", width: 1280, height: 720 },
    { name: "small laptop 1024x640", width: 1024, height: 640 },
    { name: "tablet 768x1024", width: 768, height: 1024 },
    { name: "mobile 390x844", width: 390, height: 844 },
];

async function loadAt(viewport) {
    await send(
        "Emulation.setDeviceMetricsOverride",
        { width: viewport.width, height: viewport.height, deviceScaleFactor: 1, mobile: viewport.width < 700 },
        sessionId
    );
    await send("Page.navigate", { url: APP_URL }, sessionId);
    await sleep(3000);
    await evaluate(fillDraft.toString());
    await sleep(600);
}

// ============================================================
// Tests
// ============================================================

await connect();

// The dev server has to be serving the app under test.
try {
    const res = await fetch(APP_URL, { signal: AbortSignal.timeout(10000) });

    assert.ok(res.ok, `the app at ${APP_URL} answered ${res.status}`);
} catch (error) {
    console.error(`\nThe dev server is not reachable at ${APP_URL}.`);
    console.error("Start it with `npm run dev` in another terminal, then re-run this suite.\n");
    console.error(`       ${error.message}`);
    browser.kill();
    process.exit(1);
}

for (const viewport of VIEWPORTS) {
    console.log(`--- ${viewport.name} ---`);

    await loadAt(viewport);

    const state = await evaluate(probe.toString());

    await test("the shell row does not grow past the viewport", () => {
        // The regression: the row was sized to the sidebar's
        // max-content, so it measured far more than the container.
        const tallest = Math.max(...state.shellRows.split(" ").map((v) => parseFloat(v) || 0));

        assert.ok(
            tallest <= state.viewport.height + 1,
            `the shell row is ${tallest}px inside a ${state.viewport.height}px viewport, ` +
            "so the composer row is pushed off screen"
        );
        assert.equal(state.shellHeight, state.viewport.height);
        assert.equal(state.shellScrollHeight, state.viewport.height);
    });

    await test("the composer is fully inside the viewport", () => {
        assert.ok(state.composer, "no .composer was rendered");
        assert.ok(
            state.composer.bottom <= state.viewport.height,
            `the composer ends at y=${state.composer.bottom} in a ${state.viewport.height}px viewport`
        );
        assert.ok(
            state.composer.y >= 0 && state.composer.y < state.viewport.height,
            `the composer starts at y=${state.composer.y}, outside the viewport`
        );
    });

    await test("the composer surface spans the composer width", () => {
        // The regression: `.composer` held the flex row, squeezing the
        // surface to roughly 151px regardless of the viewport width.
        assert.ok(state.surface, "no .composer-surface was rendered");
        assert.ok(
            state.surface.w > state.composer.w * 0.6,
            `.composer-surface is only ${state.surface.w}px inside a ${state.composer.w}px composer`
        );
    });

    await test("the submit control is reachable", () => {
        const submit = state.buttons.find((b) => b.label === "Submit task to LoqAI");

        assert.ok(submit, "no submit button was found");
        assert.notEqual(submit.state, "blocked", `the submit button is covered by ${submit.blockedBy}`);
        assert.notEqual(submit.state, "scrolled-out", "the submit button is scrolled out of the viewport");
        assert.notEqual(submit.state, "offscreen", "the submit button is off screen");
        assert.equal(submit.state, "ok");
        assert.equal(
            submit.disabled,
            false,
            "the submit button is disabled even though the draft has text"
        );
    });

    await test("no button is covered by another element", () => {
        const blocked = state.buttons.filter((b) => b.state === "blocked");

        assert.deepEqual(
            blocked.map((b) => `"${b.label}" covered by ${b.blockedBy}`),
            [],
            "a real click would miss these controls"
        );
    });

    await test("the sidebar scrolls inside the shell", () => {
        assert.equal(state.sidebarScrolls, "auto", ".sidebar-body is not the scrolling region");
        assert.ok(
            state.sidebar.h <= state.viewport.height + 1,
            `.sidebar is ${state.sidebar.h}px inside a ${state.viewport.height}px viewport`
        );
    });

    console.log("");
}

// ============================================================
// Summary
// ============================================================

console.log(`${passed} passed, ${failed} failed`);

ws.close();
browser.kill();

if (failed > 0) process.exit(1);