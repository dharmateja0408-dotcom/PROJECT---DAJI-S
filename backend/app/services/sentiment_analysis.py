from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import CustomerFeedback, SentimentAnalysis
from app.schemas.sentiment import SentimentModelOutput
from app.services.aspect_normalization import normalize_aspect_name
from app.services.ollama_sentiment import (
    OllamaOutputError,
    analyze_review_text,
)


SENTIMENT_LABELS = (
    "positive",
    "neutral",
    "negative",
    "mixed",
)

PERCENT_QUANTUM = Decimal("0.01")


def _review_hash(review_text: str) -> str:
    return sha256(review_text.encode("utf-8")).hexdigest()


def _is_current(
    feedback: CustomerFeedback,
    analysis: SentimentAnalysis | None,
) -> bool:
    return bool(
        analysis is not None
        and analysis.review_sha256 == _review_hash(feedback.review_text)
        and analysis.model_name == settings.OLLAMA_MODEL
        and analysis.prompt_version == settings.SENTIMENT_PROMPT_VERSION
    )


def _build_fallback_explanation(
    output: SentimentModelOutput,
) -> str:
    """Create a transparent evidence summary if the model omits one."""
    statements = [
        (
            f"{aspect.aspect} was described as "
            f"{aspect.sentiment} using the phrase "
            f"'{aspect.evidence}'."
        )
        for aspect in output.aspects
    ]

    if output.main_complaint.strip():
        statements.append(
            f"The review's stated complaint is: "
            f"{output.main_complaint.strip()}."
        )

    if output.main_appreciation.strip():
        statements.append(
            f"The review's stated appreciation is: "
            f"{output.main_appreciation.strip()}."
        )

    if not statements:
        raise OllamaOutputError(
            "The model returned neither an explanation nor "
            "enough evidence to construct one."
        )

    return " ".join(statements)


def _read_result(
    feedback: CustomerFeedback,
    analysis: SentimentAnalysis,
) -> dict:
    return {
        "feedback_id": feedback.feedback_id,
        "submitted_at": feedback.submitted_at,
        "review_text": feedback.review_text,
        "overall_sentiment": analysis.overall_sentiment,
        "confidence_level": analysis.confidence_level,
        "aspects": analysis.aspects or [],
        "main_complaint": analysis.main_complaint,
        "main_appreciation": analysis.main_appreciation,
        "explanation": analysis.explanation,
        "explanation_source": analysis.explanation_source,
        "model_name": analysis.model_name,
        "analyzed_at": analysis.analyzed_at,
    }


def _feedback_analysis_statement(business_id):
    return (
        select(CustomerFeedback, SentimentAnalysis)
        .outerjoin(
            SentimentAnalysis,
            (
                SentimentAnalysis.business_id
                == CustomerFeedback.business_id
            )
            & (
                SentimentAnalysis.feedback_id
                == CustomerFeedback.feedback_id
            ),
        )
        .where(CustomerFeedback.business_id == business_id)
    )


def analyze_feedback_batch(
    db: Session,
    *,
    business_id,
    limit: int = 10,
) -> dict:
    """
    Analyze the oldest pending or outdated feedback records first.

    Existing results are reused only when the review hash, model name,
    and prompt version still match. This makes repeated calls resumable.
    """
    statement = (
        _feedback_analysis_statement(business_id)
        .order_by(
            CustomerFeedback.submitted_at.asc(),
            CustomerFeedback.feedback_id.asc(),
        )
    )

    selected_pending: list[
        tuple[CustomerFeedback, SentimentAnalysis | None]
    ] = []

    total_reviews = 0
    cached_count = 0
    pending_total = 0

    rows = db.execute(
        statement.execution_options(stream_results=True)
    ).yield_per(500)

    for feedback, analysis in rows:
        total_reviews += 1

        if _is_current(feedback, analysis):
            cached_count += 1
            continue

        pending_total += 1

        if len(selected_pending) < limit:
            selected_pending.append((feedback, analysis))

    results = []

    for feedback, analysis in selected_pending:
        output = analyze_review_text(feedback.review_text)

        explanation = output.explanation.strip()
        explanation_source = "model"

        if not explanation:
            explanation = _build_fallback_explanation(output)
            explanation_source = "evidence_summary"

        now = datetime.now(timezone.utc)

        if analysis is None:
            analysis = SentimentAnalysis(
                business_id=business_id,
                feedback_id=feedback.feedback_id,
                review_sha256=_review_hash(feedback.review_text),
                model_name=settings.OLLAMA_MODEL,
                prompt_version=settings.SENTIMENT_PROMPT_VERSION,
                overall_sentiment=output.overall_sentiment,
                confidence_level=output.confidence_level,
                aspects=[
                    item.model_dump()
                    for item in output.aspects
                ],
                main_complaint=output.main_complaint.strip() or None,
                main_appreciation=(
                    output.main_appreciation.strip() or None
                ),
                explanation=explanation,
                explanation_source=explanation_source,
                analyzed_at=now,
            )
            db.add(analysis)
        else:
            analysis.review_sha256 = _review_hash(feedback.review_text)
            analysis.model_name = settings.OLLAMA_MODEL
            analysis.prompt_version = settings.SENTIMENT_PROMPT_VERSION
            analysis.overall_sentiment = output.overall_sentiment
            analysis.confidence_level = output.confidence_level
            analysis.aspects = [
                item.model_dump()
                for item in output.aspects
            ]
            analysis.main_complaint = (
                output.main_complaint.strip() or None
            )
            analysis.main_appreciation = (
                output.main_appreciation.strip() or None
            )
            analysis.explanation = explanation
            analysis.explanation_source = explanation_source
            analysis.analyzed_at = now

        db.flush()
        results.append(_read_result(feedback, analysis))

    return {
        "business_id": business_id,
        "requested_limit": limit,
        "analyzed_count": len(results),
        "cached_count": cached_count,
        "remaining_count": max(
            pending_total - len(selected_pending),
            0,
        ),
        "results": results,
    }


def get_sentiment_summary(
    db: Session,
    *,
    business_id,
) -> dict:
    """Aggregate only current, persisted sentiment analyses."""
    statement = (
        _feedback_analysis_statement(business_id)
        .order_by(
            SentimentAnalysis.analyzed_at.desc().nullslast(),
            CustomerFeedback.submitted_at.desc(),
        )
    )

    total_reviews = 0
    analyzed_reviews = 0
    sentiment_counts = {
        label: 0 for label in SENTIMENT_LABELS
    }

    aspect_counts: dict[str, dict] = {}
    recent_analyses = []

    rows = db.execute(statement)

    for feedback, analysis in rows:
        total_reviews += 1

        if not _is_current(feedback, analysis):
            continue

        analyzed_reviews += 1
        sentiment_counts[analysis.overall_sentiment] += 1

        for item in analysis.aspects or []:
            aspect_name = str(item.get("aspect", "")).strip()

            if not aspect_name:
                continue

            canonical_aspect = normalize_aspect_name(aspect_name)
            key = canonical_aspect.casefold()

            if key not in aspect_counts:
                aspect_counts[key] = {
                    "aspect": canonical_aspect,
                    "mention_count": 0,
                    "positive_count": 0,
                    "neutral_count": 0,
                    "negative_count": 0,
                }

            bucket = aspect_counts[key]
            bucket["mention_count"] += 1

            aspect_sentiment = item.get("sentiment")
            if aspect_sentiment in (
                "positive",
                "neutral",
                "negative",
            ):
                bucket[f"{aspect_sentiment}_count"] += 1

        if len(recent_analyses) < 10:
            recent_analyses.append(
                _read_result(feedback, analysis)
            )

    distribution = []

    for label in SENTIMENT_LABELS:
        count = sentiment_counts[label]

        percentage = (
            float(
                (
                    Decimal(count) * Decimal("100")
                    / Decimal(analyzed_reviews)
                ).quantize(
                    PERCENT_QUANTUM,
                    rounding=ROUND_HALF_UP,
                )
            )
            if analyzed_reviews
            else 0.0
        )

        distribution.append(
            {
                "sentiment": label,
                "review_count": count,
                "percentage": percentage,
            }
        )

    sorted_aspects = sorted(
        aspect_counts.values(),
        key=lambda item: (
            -item["mention_count"],
            item["aspect"].casefold(),
        ),
    )

    return {
        "business_id": business_id,
        "total_reviews": total_reviews,
        "analyzed_reviews": analyzed_reviews,
        "pending_reviews": max(
            total_reviews - analyzed_reviews,
            0,
        ),
        "sentiment_distribution": distribution,
        "aspect_summary": sorted_aspects,
        "recent_analyses": recent_analyses,
    }
