"""Server HTTP pembanding (FastAPI, port 8000)."""
from fastapi import FastAPI, Request

app = FastAPI()


@app.post("/telemetry", status_code=201)
async def telemetry(request: Request) -> dict:
    await request.body()
    return {"ok": True}
