import fastapi

app = fastapi.FastAPI()

@app.get('/')
def read_root():
    return {'message': 'Welcome to the Jarvis UI!'}