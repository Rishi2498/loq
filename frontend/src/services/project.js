import api from "./api";

export async function generateProject(prompt) {

    const response = await fetch(
        "http://127.0.0.1:8000/generate-stream",
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                prompt: prompt,
            }),
        }
    );

    const reader = response.body.getReader();

    const decoder = new TextDecoder();

    let result = "";

    while (true) {

        const { done, value } = await reader.read();

        if (done) break;

        result += decoder.decode(value);

    }

    return {
        message: result,
        intent: "chat",
    };
}

export async function getProjects() {

    const response = await api.get("/projects");

    return response.data;

}

export async function getProject(id) {

    const response = await api.get(`/projects/${id}`);

    return response.data;

}