import { useCallback, useEffect, useRef, useState } from "react";

import { textToSpeech } from "../services/voice";

// Spoken responses for Personal Assistant Mode.
//
// Per assistant message lifecycle: idle → loading → playing → idle,
// or loading → error (retry re-enters loading), or loading → ready
// when browser autoplay was blocked (user presses play manually).
//
// Generated audio blobs are cached per message id so replay never
// re-requests synthesis; all object URLs are revoked on unmount or
// conversation change.

const STORAGE_KEY = "loq.voiceResponses";

function readStoredEnabled() {
    try {
        return window.localStorage.getItem(STORAGE_KEY) === "on";
    } catch {
        return false; // disabled by default (and in private modes)
    }
}

export default function useVoiceResponses() {
    const [enabled, setEnabledState] = useState(readStoredEnabled);
    // messageId -> { status, url?, error? }
    const [items, setItems] = useState({});
    const audioRef = useRef(null); // currently playing Audio
    const urlRef = useRef(new Map()); // messageId -> object URL
    const genRef = useRef(0); // bumped on stop: in-flight generations are dropped

    const setItem = useCallback((id, patch) => {
        setItems((prev) => ({
            ...prev,
            [id]: { ...(prev[id] || { status: "idle" }), ...patch },
        }));
    }, []);

    const stopAudio = useCallback(() => {
        if (audioRef.current) {
            try {
                audioRef.current.pause();
            } catch { /* ignore */ }
            audioRef.current = null;
        }
    }, []);

    const stop = useCallback(() => {
        genRef.current += 1;
        stopAudio();
        setItems((prev) => {
            const next = {};
            for (const [id, item] of Object.entries(prev)) {
                next[id] =
                    item.status === "playing" || item.status === "loading"
                        ? { ...item, status: item.url ? "idle" : "ready" }
                        : item;
            }
            return next;
        });
    }, [stopAudio]);

    const play = useCallback(
        (messageId, text) => {
            if (!text || !String(text).trim()) return;
            stopAudio();

            // Serve the cached blob when we already synthesized it.
            const existing = urlRef.current.get(messageId);
            if (existing) {
                startPlayback(messageId, existing);
                return;
            }

            setItem(messageId, { status: "loading", error: null });
            const generation = genRef.current;
            textToSpeech(String(text).trim())
                .then((blob) => {
                    // The user pressed stop while we were generating.
                    if (genRef.current !== generation) {
                        setItem(messageId, { status: "idle" });
                        return;
                    }
                    if (!blob || blob.size === 0) {
                        throw new Error("empty audio response");
                    }
                    const url = URL.createObjectURL(blob);
                    urlRef.current.set(messageId, url);
                    startPlayback(messageId, url);
                })
                .catch((err) => {
                    if (genRef.current !== generation) return;
                    setItem(messageId, {
                        status: "error",
                        error:
                            err?.response?.data?.detail ||
                            "Speech synthesis failed. Is the voice service running?",
                    });
                });
        },
        [setItem, stopAudio]
    );

    function startPlayback(messageId, url) {
        const audio = new Audio(url);
        audioRef.current = audio;
        audio.onended = () => {
            if (audioRef.current === audio) audioRef.current = null;
            setItem(messageId, { status: "idle" });
        };
        audio.play()
            .then(() => setItem(messageId, { status: "playing" }))
            .catch((err) => {
                // Browser autoplay policy: keep the audio ready behind
                // an explicit play button instead of failing.
                if (err?.name === "NotAllowedError") {
                    setItem(messageId, { status: "ready" });
                } else {
                    setItem(messageId, {
                        status: "error",
                        error: "Audio playback failed.",
                    });
                }
            });
    }

    const retry = useCallback(
        (messageId, text) => {
            setItem(messageId, { status: "loading", error: null });
            // Drop any cached failure state; play() synthesizes anew.
            play(messageId, text);
        },
        [play, setItem]
    );

    const setEnabled = useCallback((next) => {
        setEnabledState(next);
        try {
            window.localStorage.setItem(STORAGE_KEY, next ? "on" : "off");
        } catch { /* ignore */ }
        if (!next) stop();
    }, [stop]);

    // Conversation change or unmount: stop playback, release audio and
    // revoke every object URL so generated audio never accumulates.
    useEffect(() => {
        return () => {
            stopAudio();
            for (const url of urlRef.current.values()) {
                URL.revokeObjectURL(url);
            }
            urlRef.current = new Map();
        };
    }, [stopAudio]);

    return { enabled, setEnabled, items, play, stop, retry };
}
