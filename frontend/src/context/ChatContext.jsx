import { createContext, useContext, useState } from "react";

const ChatContext = createContext();

export const ChatProvider = ({ children }) => {

    const [messages, setMessages] = useState([]);

    const addMessage = (role, content) => {

        setMessages(prev => [

            ...prev,

            {
                id: Date.now(),
                role,
                content,
                time: new Date().toLocaleTimeString()
            }

        ]);

    };

    const clearChat = () => {

        setMessages([]);

    };

    return (

        <ChatContext.Provider

            value={{

                messages,

                addMessage,

                clearChat

            }}

        >

            {children}

        </ChatContext.Provider>

    );

};

export const useChatContext = () => useContext(ChatContext);