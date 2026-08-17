from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router


app = FastAPI(
    title="LoqAI API",
    version="1.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# API routes
app.include_router(router)



@app.get("/health")
def health():

    return {
        "status": "running",
        "model": "qwen3:8b"
    }



@app.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket
):

    await websocket.accept()


    await websocket.send_json(
        {
            "type": "connected",
            "message": "LoqAI Connected"
        }
    )


    try:

        while True:

            data = await websocket.receive_text()


            await websocket.send_json(
                {
                    "type": "message",
                    "message": data
                }
            )


    except Exception:

        print("Websocket disconnected")