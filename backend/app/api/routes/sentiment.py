import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.sentiment import (
    SentimentAnalyzeBatchRead,
    SentimentSummaryRead,
)
from app.services.ollama_sentiment import (
    OllamaOutputError,
    OllamaUnavailableError,
)
from app.services.sentiment_analysis import (
    analyze_feedback_batch,
    get_sentiment_summary,
)


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Sentiment Analysis"],
)


@router.post(
    "/{business_id}/sentiment/analyze",
    response_model=SentimentAnalyzeBatchRead,
)
def run_sentiment_analysis(
    business_id: uuid.UUID,
    limit: int = Query(default=10, ge=1, le=50),
    membership: BusinessMembership = Depends(
        require_business_roles(
            "owner",
            "manager",
            "analyst",
        )
    ),
    db: Session = Depends(get_db),
):
    business = db.get(Business, business_id)

    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found.",
        )

    try:
        result = analyze_feedback_batch(
            db,
            business_id=business_id,
            limit=limit,
        )
        db.commit()
        return result

    except OllamaUnavailableError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Local AI is unavailable. Start Ollama and verify "
                "that the configured model is installed."
            ),
        ) from None

    except OllamaOutputError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "The local AI returned an invalid sentiment result. "
                "No results from this batch were saved."
            ),
        ) from None

    except Exception:
        db.rollback()
        raise


@router.get(
    "/{business_id}/sentiment/summary",
    response_model=SentimentSummaryRead,
)
def read_sentiment_summary(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(
        require_business_roles(
            "owner",
            "manager",
            "analyst",
            "viewer",
        )
    ),
    db: Session = Depends(get_db),
):
    business = db.get(Business, business_id)

    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found.",
        )

    return get_sentiment_summary(
        db,
        business_id=business_id,
    )
