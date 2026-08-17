class LoqSocket{

    socket=null;

    connect(onMessage){

        this.socket=new WebSocket(

            "ws://127.0.0.1:8000/ws"

        );

        this.socket.onopen=()=>{

            console.log("Connected");

        };

        this.socket.onmessage=(event)=>{

            const data=JSON.parse(event.data);

            onMessage(data);

        };

        this.socket.onclose=()=>{

            console.log("Disconnected");

        };

    }

    send(message){

        if(this.socket){

            this.socket.send(

                JSON.stringify(message)

            );

        }

    }

}

export default new LoqSocket();