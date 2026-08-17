import {useEffect,useState} from "react";

import socket from "../services/websocket";

export default function useWebSocket(){

    const [events,setEvents]=useState([]);

    useEffect(()=>{

        socket.connect((data)=>{

            setEvents(prev=>[

                ...prev,

                data

            ]);

        });

    },[]);

    return{

        events,

        socket

    };

}