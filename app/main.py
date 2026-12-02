from fastapi import FastAPI

app = FastAPI(title="Rental Service API")


@app.get("/health", tags=["System"])
async def health_check():
    return {"status": "ok"}
