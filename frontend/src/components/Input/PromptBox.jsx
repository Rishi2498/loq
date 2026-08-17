import "./Input.css";

export default function PromptBox({
    prompt,
    setPrompt
}) {

    return (

        <textarea

            className="prompt-box"

            rows={3}

            value={prompt}

            placeholder="Describe your project..."

            onChange={(e)=>setPrompt(e.target.value)}

        />

    );

}