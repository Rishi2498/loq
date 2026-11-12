import { useCallback, useEffect, useRef, useState } from "react";

import { speechToText } from "../services/voice";

// Push-to-talk microphone hook for Personal Assistant Mode.
//
// States: idle → requesting → recording (with elapsed seconds) →
// processing → idle. The transcript is returned to the caller via
// onTranscript; it is never sent to the assistant automatically.

const MAX_RECORDING_MS = 120000;

export default function useVoiceRecorder({ onTranscript }) {
    const [state, setState] = useState("idle");
    const [error, setError] = useState(null);
    const [elapsed, setElapsed] = useState(0);

    const streamRef = useRef(null);
    const recorderRef = useRef(null);
    const chunksRef = useRef([]);
    const timerRef = useRef(null);
    const busyRef = useRef(false);
    const cancelledRef = useRef(false);

    const supported =
        typeof navigator !== "undefined" &&
        !!navigator.mediaDevices?.getUserMedia &&
        typeof window.MediaRecorder === "function";

    const cleanupTracks = useCallback(() => {
        if (streamRef.current) {
            streamRef.current.getTracks().forEach(t => t.stop());
            streamRef.current = null;
        }
    }, []);

    const stopTimer = useCallback(() => {
        if (timerRef.current) {
            clearInterval(timerRef.current);
            timerRef.current = null;
        }
        setElapsed(0);
    }, []);

    // Never leak the microphone, even on unmount mid-recording.
    useEffect(() => {
        return () => {
            stopTimer();
            cleanupTracks();
            if (recorderRef.current?.state !== "inactive") {
                try { recorderRef.current?.stop(); } catch { /* ignore */ }
            }
        };
    }, [stopTimer, cleanupTracks]);

    const transcribe = useCallback(async () => {
        if (busyRef.current) return;
        busyRef.current = true;
        setState("processing");
        try {
            const blob = new Blob(chunksRef.current, { type: "audio/webm" });
            chunksRef.current = [];
            const result = await speechToText(blob);
            const text = (result?.text || "").trim();
            if (!text) {
                setError("No speech detected. Try speaking a bit louder.");
                setState("idle");
                return;
            }
            setError(null);
            setState("idle");
            if (onTranscript) onTranscript(text);
        } catch (err) {
            const detail =
                err?.response?.data?.detail || err?.message;
            setError(
                typeof detail === "string" && detail
                    ? `Transcription failed: ${detail}`
                    : "Transcription failed. Is the backend running?"
            );
            setState("error");
        } finally {
            busyRef.current = false;
        }
    }, [onTranscript]);

    const start = useCallback(async () => {
        if (!supported) {
            setError(
                "Voice input is not supported in this browser. " +
                "Please use a recent Chrome, Edge or Firefox."
            );
            setState("error");
            return;
        }
        if (busyRef.current || recorderRef.current?.state === "recording") {
            return; // prevent duplicate sessions
        }
        setError(null);
        cancelledRef.current = false;
        setState("requesting");
        try {
            streamRef.current = await navigator.mediaDevices.getUserMedia({
                audio: true,
            });
        } catch (err) {
            cleanupTracks();
            setState("error");
            setError(
                err?.name === "NotFoundError"
                    ? "No microphone found. Connect one and try again."
                    : "Microphone permission denied. Enable it in your " +
                      "browser settings and try again."
            );
            return;
        }

        const recorder = new MediaRecorder(streamRef.current);
        recorderRef.current = recorder;
        chunksRef.current = [];
        recorder.ondataavailable = (event) => {
            if (event.data.size > 0) chunksRef.current.push(event.data);
        };
        recorder.onstop = () => {
            stopTimer();
            cleanupTracks();
            if (cancelledRef.current) {
                chunksRef.current = [];
                setState("idle");
                return;
            }
            transcribe();
        };
        recorder.start();
        setState("recording");
        const startedAt = Date.now();
        setElapsed(0);
        timerRef.current = setInterval(() => {
            setElapsed(Math.floor((Date.now() - startedAt) / 1000));
        }, 500);
        // Hard safety stop so a forgotten mic can never run forever.
        setTimeout(() => {
            if (recorderRef.current === recorder && recorder.state === "recording") {
                recorder.stop();
            }
        }, MAX_RECORDING_MS);
    }, [supported, transcribe, cleanupTracks, stopTimer]);

    const stop = useCallback(() => {
        if (recorderRef.current?.state === "recording") {
            recorderRef.current.stop();
        }
    }, []);

    const cancel = useCallback(() => {
        if (recorderRef.current?.state === "recording") {
            cancelledRef.current = true;
            recorderRef.current.stop();
        }
        stopTimer();
        cleanupTracks();
        chunksRef.current = [];
        setState("idle");
    }, [stopTimer, cleanupTracks]);

    const clearError = useCallback(() => {
        setError(null);
        setState("idle");
    }, []);

    return { state, error, elapsed, supported, start, stop, cancel, clearError };
}
