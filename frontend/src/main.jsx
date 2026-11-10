import React from "react";

import ReactDOM from "react-dom/client";

import App from "./App";

import { ChatProvider } from "./context/ChatContext";

import { ProjectProvider } from "./context/ProjectContext";

import { VoiceProvider } from "./context/VoiceContext";

import { AssistantProvider } from "./context/AssistantContext";

ReactDOM.createRoot(

document.getElementById("root")

).render(

<React.StrictMode>

<ProjectProvider>

<ChatProvider>

<VoiceProvider>

<AssistantProvider>

<App/>

</AssistantProvider>

</VoiceProvider>

</ChatProvider>

</ProjectProvider>

</React.StrictMode>

);