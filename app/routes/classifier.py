import logging
from fastapi import APIRouter, HTTPException, status
from google.genai.errors import APIError
from app.schemas import ClassifiyReq
from app.services.classifier import classifiy_ticker

logger = logging.getLogger("Origin.routes.classifier")
router = APIRouter(
    prefix="/classify",
    tags=["Classify"]
)

@router.post("/")
async def classify(req: ClassifiyReq):
    # logger.info("Received classification request")

    try:
        return await classifiy_ticker(req.text)
    except TimeoutError:
        # logger.exception("Request timed out")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LLM request timed out"
        )
    except APIError as exc:
        # logger.exception("API error")
        if getattr(exc, "code", None) == 429:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded"
            )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service unavailable"
        )