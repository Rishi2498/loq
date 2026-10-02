from fastapi import FastAPI, HTTPException

app = FastAPI()

@app.get('/')
def read_root():
    return {'message': 'Hello, world!'}

# Minimal test file
from fastapi.testclient import TestClient

client = TestClient(app)

def test_read_root():
    response = client.get('/')
    assert response.status_code == 200
    assert response.json() == {'message': 'Hello, world!'}