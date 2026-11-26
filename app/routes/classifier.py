import logging
from fastapi import APIRouter, HTTPException
from google.genai.errors import APIError
from app.schemas import ClassifiyReq
from app.services.classifier import classifiy_ticker

logger = logging.getLogger("Origin.api")

router = APIRouter()

@router.post("/classify")
async def classify(req: ClassifiyReq):
    logger.info("Received classification request")

    try:
        return await classifiy_ticker(req.text)
    
    except TimeoutError:
        logger.exception("Gemini request timed out")
        raise HTTPException(
            status_code=503,
            detail="Gemini request timed out"
        )

    except APIError as exc:
        logger.exception("Gemini API error")
        if getattr(exc, "code", None) == 429:
            raise HTTPException(
                status_code=429,
                detail="Gemini rate limit exceeded"
            )
        raise HTTPException(
            status_code=503,
            detail="Gemini service unavailable"
        )