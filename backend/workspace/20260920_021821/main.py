from fastapi import FastAPI, HTTPException

app = FastAPI()

@app.get('/')
def read_root():
    return {'message': 'Hello, I am a senior software engineer.'}

# Minimal test file with GET / endpoint verification
import pytest

@pytest.mark.asyncio
async def test_read_root(client):
    response = await client.get('/')
    assert response.status_code == 200
    assert response.json() == {'message': 'Hello, I am a senior software engineer.'}