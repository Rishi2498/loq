from fastapi import FastAPI

app = FastAPI(title="LOQ AI")


@app.get("/")
def root():
    return {
        "status": "running",
        "message": "LOQ AI Backend"
    }