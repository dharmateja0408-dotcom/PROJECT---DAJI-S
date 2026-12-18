import pytest

from app.services.aspect_normalization import normalize_aspect_name


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("price", "Price"),
        ("prices", "Price"),
        ("pricing", "Price"),
        ("cost", "Price"),
        ("product prices", "Price"),
        ("delivery", "Delivery"),
        ("shipping", "Delivery"),
        ("delivery time", "Delivery"),
        ("shipment", "Delivery"),
        ("product quality", "Product Quality"),
        ("quality", "Product Quality"),
        ("service", "Service"),
        ("customer service", "Service"),
        ("shopping experience", "Shopping Experience"),
        ("store experience", "Shopping Experience"),
        ("packaging", "Packaging"),
        ("packing", "Packaging"),
    ],
)
def test_known_aspects(value, expected):
    assert normalize_aspect_name(value) == expected


def test_unknown_aspect_is_preserved():
    assert normalize_aspect_name("Wi-Fi connectivity") == "Wi Fi Connectivity"


def test_punctuation_and_whitespace():
    assert normalize_aspect_name(" Product---Quality ") == "Product Quality"


def test_empty_aspect():
    assert normalize_aspect_name("  ") == "Other"
