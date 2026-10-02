import { Mic, Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { speechToText } from "../../services/voice";
import {
    JARVIS_IDLE,
    JARVIS_LISTENING,
    JARVIS_THINKING,
    JARVIS_TRANSCRIBING,
    useVoiceContext,
} from "../../context/VoiceContext";

export default function VoiceButton({

    onResult,
    onSend,

}) {

    const [recording, setRecording] = useState(false);
    const [processing, setProcessing] = useState(false);

    const recorderRef = useRef(null);
    const streamRef = useRef(null);
    const chunksRef = useRef([]);

    const { setStatus } = useVoiceContext();

    function stopTracks() {
        if (streamRef.current) {
            streamRef.current.getTracks().forEach(
                track => track.stop()
            );
            streamRef.current = null;
        }
    }

    // Never leak microphone tracks, even on unmount.
    useEffect(() => {
        return () => {
            stopTracks();
        };
    }, []);

    async function startRecording() {

        try {

            streamRef.current = await navigator.mediaDevices.getUserMedia({
                audio: true,
            });

            const recorder = new MediaRecorder(streamRef.current);

            recorderRef.current = recorder;
            chunksRef.current = [];

            recorder.ondataavailable = (event) => {

                if (event.data.size > 0) {
                    chunksRef.current.push(event.data);
                }

            };

            recorder.onstop = async () => {

                setProcessing(true);
                setStatus(JARVIS_TRANSCRIBING);

                try {

                    const audioBlob = new Blob(chunksRef.current, {
                        type: "audio/webm",
                    });

                    console.log("Uploading audio...");

                    const result = await speechToText(audioBlob);

                    console.log("Whisper Result:", result);

                    const text = result.text?.trim() || "";

                    if (!text) {
                        console.warn("No speech detected.");
                        setStatus(JARVIS_IDLE);
                        return;
                    }

                    if (onResult) {
                        onResult(text);
                    }

                    if (onSend) {
                        setStatus(JARVIS_THINKING);
                        await onSend(text);
                    } else {
                        setStatus(JARVIS_IDLE);
                    }

                } catch (error) {

                    console.error("Speech-to-Text Error:", error);
                    setStatus(JARVIS_IDLE);

                } finally {

                    setProcessing(false);
                    stopTracks();

                }

            };

            recorder.start();

            setRecording(true);
            setStatus(JARVIS_LISTENING);

        } catch (error) {

            console.error("Microphone Error:", error);

        }

    }

    function stopRecording() {

        if (recorderRef.current &&
            recorderRef.current.state !== "inactive") {

            recorderRef.current.stop();

        }

        setRecording(false);

    }

    const micLabel = processing
        ? "Understanding your voice"
        : recording
            ? "Stop recording"
            : "Start voice input — click and speak";

    return (

        <button
            className={`tool-button ${recording ? "recording" : ""}`}
            disabled={processing}
            aria-label={micLabel}
            title={micLabel}
            onClick={() => {

                if (processing) return;

                if (recording) {
                    stopRecording();
                } else {
                    startRecording();
                }

            }}
        >

            {
                processing
                    ? <Loader2 size={20} className="animate-spin" />
                    : <Mic
                        size={20}
                        color={recording ? "#ef4444" : "white"}
                    />
            }

        </button>

    );

}
