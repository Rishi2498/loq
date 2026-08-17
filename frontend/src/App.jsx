
import { useState } from "react";

import Sidebar from "./components/Sidebar/Sidebar";
import ChatWindow from "./components/Chat/ChatWindow";

import PromptBox from "./components/Input/PromptBox";
import VoiceButton from "./components/Input/VoiceButton";
import AttachmentButton from "./components/Input/AttachmentButton";
import SendButton from "./components/Input/SendButton";

import AgentPanel from "./components/Agents/AgentPanel";
import FileExplorer from "./components/Workspace/FileExplorer";
import VoiceAssistant from "./components/Voice/VoiceAssistant";

import PlannerCard from "./components/Planner/PlannerCard";
import PhaseTimeline from "./components/Planner/PhaseTimeline";
import TaskProgress from "./components/Planner/TaskProgress";

import ProjectCard from "./components/Dashboard/ProjectCard";
import HealthCard from "./components/Dashboard/HealthCard";
import StatsCard from "./components/Dashboard/StatsCard";

import useChat from "./hooks/useChat";

import "./styles/globals.css";
import "./styles/theme.css";
import "./styles/animations.css";

export default function App() {

    const [prompt, setPrompt] = useState("");

    const [plan, setPlan] = useState(null);

    const {

        messages,

        loading,

        send

    } = useChat();

    async function generate(customPrompt = null) {

        const text = customPrompt || prompt;

        if (!text.trim()) return;

        const response = await send(text);

        if (response?.plan) {

            setPlan(response.plan);

        }

        setPrompt("");

    }

    return (

        <div className="app">

            <Sidebar />

            <div className="center">

                <ChatWindow

                    messages={messages}

                    loading={loading}

                />

                {

                    plan &&

                    <>

                        <PlannerCard

                            plan={plan}

                        />

                        <PhaseTimeline

                            phases={plan.phases || []}

                        />

                        <TaskProgress

                            phases={plan.phases || []}

                        />

                    </>

                }

                <div className="input-area">

                    <AttachmentButton />

                    <PromptBox

                        prompt={prompt}

                        setPrompt={setPrompt}

                    />

                    <VoiceButton

                        onResult={(text) => {

                            setPrompt(text);

                        }}

                        onSend={(text) => {

                            generate(text);

                        }}

                    />

                    <SendButton

                        onClick={() => generate()}

                    />

                </div>

            </div>

            <div className="right">

                <VoiceAssistant />

                <AgentPanel />

                <ProjectCard

                    project={{

                        name: "LoqAI",

                        framework: "FastAPI",

                        language: "Python",

                        files: 378

                    }}

                />

                <HealthCard

                    health={{

                        status: "Healthy",

                        tests: "9 / 9 Passed",

                        coverage: "96%"

                    }}

                />

                <StatsCard

                    stats={{

                        tasks: 27,

                        agents: 6,

                        runtime: "2m 18s"

                    }}

                />

                <FileExplorer />

            </div>

        </div>

    );

}
