"""Upgrade 8 — Natural Multilingual Voice Companion Service.

Supports English (en), Telugu (te), and Hindi (hi) push-to-talk queries.
Uses zero-cost browser Web Speech API as default STT/TTS provider with clean
abstraction for optional local Whisper or external providers. Routes business
queries through Advisor 2.0 (grounded strictly in real backend calculations).
"""

import re
import uuid
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import VoiceSession
from app.services.advisor_v2 import ask_advisor_v2

SUPPORTED_LANGUAGES = {
    "en": {"label": "English", "speech_locale": "en-IN"},
    "te": {"label": "Telugu (తెలుగు)", "speech_locale": "te-IN"},
    "hi": {"label": "Hindi (हिन्दी)", "speech_locale": "hi-IN"},
}


def detect_language(text: str, requested: str = "auto") -> str:
    """Script-based language identification for English, Telugu, and Hindi."""
    if requested in ("en", "te", "hi"):
        return requested
    # Unicode ranges: Telugu U+0C00–U+0C7F, Devanagari (Hindi) U+0900–U+097F
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    return "en"


def _localize_prefix(lang: str) -> str:
    if lang == "te":
        return "DAJIS వ్యాపార విశ్లేషణ సారాంశం: "
    if lang == "hi":
        return "DAJIS व्यापार विश्लेषण सारांश: "
    return ""


def process_voice_query(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID | None,
    transcript_text: str,
    language_code: str = "auto",
    user_role: str = "owner",
    stt_provider: str | None = None,
    tts_provider: str | None = None,
    duration_ms: int | None = None,
) -> dict[str, Any]:
    """Process a transcribed spoken business query, answer via Advisor 2.0, and persist history."""
    cleaned = transcript_text.strip()
    if not cleaned:
        raise ValueError("Transcript text cannot be empty.")

    detected = detect_language(cleaned, language_code)
    advisor_res = ask_advisor_v2(
        db,
        business_id=business_id,
        user_id=user_id,
        question=cleaned,
        user_role=user_role,
    )

    structured = advisor_res.get("structured_answer") or {}
    spoken = f"{_localize_prefix(detected)}{structured.get('1_what_happened', advisor_res['unified_answer'])}"
    if structured.get("5_recommended_actions"):
        spoken += f" Top action: {structured['5_recommended_actions'][0]}"
    # Strip markdown for clean TTS playback
    spoken_plain = re.sub(r"[*_`#]", "", spoken)[:1800]

    session = VoiceSession(
        business_id=business_id,
        user_id=user_id,
        language_code=language_code if language_code in ("en", "te", "hi", "auto") else "auto",
        detected_language=detected,
        transcript_text=cleaned,
        response_text=spoken_plain,
        stt_provider=stt_provider or settings.VOICE_STT_PROVIDER,
        tts_provider=tts_provider or settings.VOICE_TTS_PROVIDER,
        status="completed",
        duration_ms=duration_ms,
        metadata_json={
            "run_id": advisor_res["run_id"],
            "intent": advisor_res["intent"],
            "confidence": advisor_res["confidence_label"],
            "speech_locale": SUPPORTED_LANGUAGES.get(detected, SUPPORTED_LANGUAGES["en"])["speech_locale"],
        },
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    return {
        "session_id": str(session.id),
        "language_code": session.language_code,
        "detected_language": detected,
        "speech_locale": SUPPORTED_LANGUAGES[detected]["speech_locale"],
        "transcript_text": cleaned,
        "response_text": spoken_plain,
        "full_answer": advisor_res["unified_answer"],
        "structured_answer": structured,
        "confidence_label": advisor_res["confidence_label"],
        "run_id": advisor_res["run_id"],
        "stt_provider": session.stt_provider,
        "tts_provider": session.tts_provider,
        "created_at": session.created_at.isoformat(),
    }


def list_voice_sessions(db: Session, *, business_id: uuid.UUID, user_id: uuid.UUID, limit: int = 30) -> list[VoiceSession]:
    return list(
        db.execute(
            select(VoiceSession)
            .where(VoiceSession.business_id == business_id, VoiceSession.user_id == user_id)
            .order_by(desc(VoiceSession.created_at))
            .limit(min(max(limit, 1), 100))
        ).scalars().all()
    )
