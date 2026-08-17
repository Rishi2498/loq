
import { Mic, Loader2 } from "lucide-react";
import { useState, useRef } from "react";
import { speechToText } from "../../services/voice";

export default function VoiceButton({

    onResult,
    onSend,

}) {

    const [recording, setRecording] = useState(false);
    const [processing, setProcessing] = useState(false);

    const recorderRef = useRef(null);
    const streamRef = useRef(null);
    const chunksRef = useRef([]);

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
                        return;
                    }

                    if (onResult) {
                        onResult(text);
                    }

                    if (onSend) {
                        await onSend(text);
                    }

                } catch (error) {

                    console.error("Speech-to-Text Error:", error);

                } finally {

                    setProcessing(false);

                    if (streamRef.current) {

                        streamRef.current.getTracks().forEach(track => track.stop());

                    }

                }

            };

            recorder.start();

            setRecording(true);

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

    return (

        <button
            className={`tool-button ${recording ? "recording" : ""}`}
            disabled={processing}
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

