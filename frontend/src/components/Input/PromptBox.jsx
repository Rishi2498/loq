import "./Input.css";

export default function PromptBox({
    prompt,
    setPrompt,
    onSubmit,
}) {

    return (

        <textarea

            className="prompt-box"

            rows={3}

            value={prompt}

            placeholder="Describe your project... (Enter to send, Shift+Enter for newline)"

            onChange={(e)=>setPrompt(e.target.value)}

            onKeyDown={(e) => {
                if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    onSubmit
                ) {
                    e.preventDefault();
                    onSubmit();
                }
            }}

        />

    );

}
