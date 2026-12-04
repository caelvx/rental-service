from fastapi import FastAPI

from app.api.v1.router import api_router

app = FastAPI(title="Rental Service API")

app.include_router(api_router, prefix="/api/v1")

@app.get("/health", tags=["System"])
async def health_check():
    return {"status": "ok"}
