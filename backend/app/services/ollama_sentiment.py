import json
import re
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.sentiment import SentimentModelOutput


SYSTEM_PROMPT = """
You are DAJIS, a customer feedback analysis engine.

Analyze only the review text supplied by the user.

Rules:
1. Overall sentiment must be positive, neutral, negative, or mixed.
2. Use mixed when the review contains both positive and negative opinions.
3. Neutral means there is no clear positive or negative opinion.
4. Identify specific aspects discussed in the review.
5. For every aspect, include a short exact evidence phrase copied
   from the review. Do not paraphrase evidence.
6. Aspect sentiment must be positive, neutral, or negative.
7. Do not infer facts that are not stated in the review.
8. Do not use star ratings to determine sentiment.
9. Confidence is a qualitative model estimate, not a calibrated
   statistical probability.
10. Main complaint and appreciation may be empty strings when absent.
11. Explanation must be a short summary grounded in the review.
12. Do not provide chain-of-thought or internal reasoning.

Return only the required structured JSON object.
""".strip()


class OllamaUnavailableError(Exception):
    """The local Ollama service or configured model is unavailable."""


class OllamaOutputError(Exception):
    """The model returned invalid or unsupported sentiment output."""


def _local_ollama_url() -> str:
    parsed = urlsplit(settings.OLLAMA_BASE_URL)

    allowed_hosts = {"127.0.0.1", "localhost", "::1"}

    if (
        parsed.scheme != "http"
        or parsed.hostname not in allowed_hosts
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise OllamaUnavailableError(
            "DAJIS is configured to use a local Ollama endpoint only."
        )

    return settings.OLLAMA_BASE_URL.rstrip("/")


def _normalize_evidence(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def validate_evidence(
    review_text: str,
    output: SentimentModelOutput,
) -> None:
    """Reject aspect evidence not found in the original review."""
    normalized_review = _normalize_evidence(review_text)

    for aspect in output.aspects:
        evidence = _normalize_evidence(aspect.evidence)

        if not evidence or evidence not in normalized_review:
            raise OllamaOutputError(
                "The model returned aspect evidence that does not "
                "match the original customer review."
            )

    normalized_aspects = [
        aspect.aspect.strip().casefold()
        for aspect in output.aspects
    ]

    if len(normalized_aspects) != len(set(normalized_aspects)):
        raise OllamaOutputError(
            "The model returned duplicate aspect names."
        )


def analyze_review_text(review_text: str) -> SentimentModelOutput:
    """
    Analyze one review using the local Ollama API.

    Customer review text is sent only to the configured loopback
    endpoint. Proxy environment variables are deliberately disabled.
    """
    if not review_text or not review_text.strip():
        raise OllamaOutputError("Review text cannot be empty.")

    base_url = _local_ollama_url()

    payload = {
        "model": settings.OLLAMA_MODEL,
        "stream": False,
        "think": False,
        "format": SentimentModelOutput.model_json_schema(),
        "options": {
            "temperature": 0,
        },
        "messages": [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": (
                    "Analyze this customer review:\n\n"
                    + review_text
                ),
            },
        ],
    }

    timeout = httpx.Timeout(
        settings.OLLAMA_TIMEOUT_SECONDS,
        connect=5.0,
    )

    try:
        with httpx.Client(
            timeout=timeout,
            trust_env=False,
        ) as client:
            response = client.post(
                f"{base_url}/api/chat",
                json=payload,
            )
            response.raise_for_status()

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise OllamaUnavailableError(
                "The configured Ollama model was not found. "
                "Check the model name and run ollama pull."
            ) from None

        raise OllamaUnavailableError(
            f"Ollama returned HTTP {exc.response.status_code}."
        ) from None

    except httpx.RequestError:
        raise OllamaUnavailableError(
            "Cannot connect to local Ollama. Ensure the Ollama "
            "application is running."
        ) from None

    try:
        body = response.json()
        content = body["message"]["content"]

        if not isinstance(content, str):
            raise ValueError("Ollama message content is not text.")

        decoded = json.loads(content)
        output = SentimentModelOutput.model_validate(decoded)

    except (ValueError, KeyError, TypeError, ValidationError):
        raise OllamaOutputError(
            "Ollama returned an invalid sentiment response. "
            "No analysis was saved."
        ) from None

    validate_evidence(review_text, output)

    return output
