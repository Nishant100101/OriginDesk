import logging
from fastapi import FastAPI
from app.routes import assistant, chat, classifier, extract, tenant

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="ORIGIN Support AI",
    description="Multi-tenant AI support backend with streaming chat, structured ticket extraction, and tool-calling.",
    version="1.0.0"
)

app.include_router(chat.router)
app.include_router(extract.router)
app.include_router(classifier.router)
app.include_router(tenant.router)
app.include_router(assistant.router)

@app.get("/health")
async def health_check():
    return {"status": "ok"}