from copy import deepcopy
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.models.decision_tracking import (
    DecisionRecommendationEvent,
    DecisionRecommendationState,
)


ALLOWED_TRANSITIONS = {
    "pending": {"accepted", "dismissed"},
    "accepted": {"completed", "dismissed"},
    "dismissed": {"accepted"},
    "completed": set(),
}


class InvalidDecisionStatusTransition(ValueError):
    pass


def get_decision_state(db: Session, *, business_id: UUID, recommendation_id: str):
    return db.scalar(
        select(DecisionRecommendationState).where(
            DecisionRecommendationState.business_id == business_id,
            DecisionRecommendationState.recommendation_id == recommendation_id,
        )
    )


def get_decision_states(
    db: Session, *, business_id: UUID, recommendation_ids: list[str]
) -> dict[str, DecisionRecommendationState]:
    if not recommendation_ids:
        return {}
    rows = db.scalars(
        select(DecisionRecommendationState).where(
            DecisionRecommendationState.business_id == business_id,
            DecisionRecommendationState.recommendation_id.in_(recommendation_ids),
        )
    ).all()
    return {row.recommendation_id: row for row in rows}


def get_all_decision_states(db: Session, *, business_id: UUID):
    return db.scalars(
        select(DecisionRecommendationState).where(
            DecisionRecommendationState.business_id == business_id
        )
    ).all()


def update_decision_status(
    db: Session,
    *,
    business_id: UUID,
    recommendation_id: str,
    rule_id: str,
    new_status: str,
    actor_user_id: UUID,
    note: str | None = None,
    recommendation_snapshot: dict | None = None,
) -> DecisionRecommendationState:
    """Serialize concurrent first inserts and keep evidence for tracked items."""
    state = db.scalar(
        select(DecisionRecommendationState)
        .where(
            DecisionRecommendationState.business_id == business_id,
            DecisionRecommendationState.recommendation_id == recommendation_id,
        )
        .with_for_update()
    )
    inserted = False

    if state is None:
        if new_status not in ALLOWED_TRANSITIONS["pending"]:
            raise InvalidDecisionStatusTransition(
                f"Cannot change recommendation from pending to {new_status}."
            )
        statement = (
            pg_insert(DecisionRecommendationState)
            .values(
                business_id=business_id,
                recommendation_id=recommendation_id,
                rule_id=rule_id,
                status=new_status,
                note=note,
                recommendation_snapshot=deepcopy(recommendation_snapshot),
            )
            .on_conflict_do_nothing(
                index_elements=[
                    DecisionRecommendationState.business_id,
                    DecisionRecommendationState.recommendation_id,
                ]
            )
            .returning(DecisionRecommendationState.id)
        )
        inserted_id = db.scalar(statement)
        inserted = inserted_id is not None
        state = db.scalar(
            select(DecisionRecommendationState)
            .where(
                DecisionRecommendationState.business_id == business_id,
                DecisionRecommendationState.recommendation_id == recommendation_id,
            )
            .with_for_update()
        )
        if state is None:
            db.rollback()
            raise RuntimeError("Could not load decision state after insert.")
        old_status = "pending" if inserted else state.status
    else:
        old_status = state.status

    if state.recommendation_snapshot is None and recommendation_snapshot:
        state.recommendation_snapshot = deepcopy(recommendation_snapshot)

    if new_status == old_status:
        if state.recommendation_snapshot is not None:
            db.commit()
            db.refresh(state)
        return state

    if new_status not in ALLOWED_TRANSITIONS.get(old_status, set()):
        db.rollback()
        raise InvalidDecisionStatusTransition(
            f"Cannot change recommendation from {old_status} to {new_status}."
        )

    if not inserted:
        state.status = new_status
        state.note = note
        state.rule_id = rule_id

    db.add(DecisionRecommendationEvent(
        business_id=business_id,
        state_id=state.id,
        recommendation_id=recommendation_id,
        from_status=None if old_status == "pending" else old_status,
        to_status=new_status,
        actor_user_id=actor_user_id,
        note=note,
    ))
    db.commit()
    db.refresh(state)
    return state


def get_decision_history(
    db: Session, *, business_id: UUID, recommendation_id: str
):
    state = get_decision_state(
        db, business_id=business_id, recommendation_id=recommendation_id
    )
    if state is None:
        return None
    events = db.scalars(
        select(DecisionRecommendationEvent)
        .where(
            DecisionRecommendationEvent.business_id == business_id,
            DecisionRecommendationEvent.state_id == state.id,
        )
        .order_by(
            DecisionRecommendationEvent.created_at.asc(),
            DecisionRecommendationEvent.id.asc(),
        )
    ).all()
    return state, events


def merge_open_tracked_recommendations(recommendations, states):
    """Keep accepted/dismissed decisions visible after their live rule disappears."""
    from copy import deepcopy

    merged = [deepcopy(item) for item in recommendations]
    present = {item.get("recommendation_id") for item in merged}
    for state in states:
        if (
            state.status not in {"accepted", "dismissed"}
            or not state.recommendation_snapshot
            or state.recommendation_id in present
        ):
            continue
        snapshot = deepcopy(state.recommendation_snapshot)
        # Historical decisions remain available in history, but cannot become
        # current purchasing or stock recommendations without verified data.
        if snapshot.get("rule_id") in {"INV-001", "INV-002", "INV-003"}:
            continue
        snapshot["lifecycle_status"] = state.status
        snapshot["lifecycle_updated_at"] = state.updated_at
        snapshot["lifecycle_note"] = state.note
        merged.append(snapshot)
        present.add(state.recommendation_id)
    merged.sort(key=lambda item: (
        {"high": 0, "medium": 1, "low": 2}.get(item.get("priority"), 9),
        item.get("rule_id", ""),
        item.get("title", "").casefold(),
        item.get("recommendation_id", ""),
    ))
    return merged
