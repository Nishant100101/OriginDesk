import logging
from fastapi import FastAPI
from app.routes import chat, classifier

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="ORIGIN Support AI",
    description="AI-powered customer support API",
    version="1.0.0"
)

app.include_router(chat.router)
app.include_router(classifier.router)

@app.get("/health")
async def health_check():
    return {"status": "ok"}