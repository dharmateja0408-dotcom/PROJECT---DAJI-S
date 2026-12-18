import re

ASPECT_ALIASES = {
    "price": "Price",
    "prices": "Price",
    "pricing": "Price",
    "cost": "Price",
    "costs": "Price",
    "product price": "Price",
    "product prices": "Price",

    "delivery": "Delivery",
    "deliveries": "Delivery",
    "delivery time": "Delivery",
    "shipping": "Delivery",
    "shipping time": "Delivery",
    "shipment": "Delivery",

    "quality": "Product Quality",
    "product quality": "Product Quality",

    "service": "Service",
    "customer service": "Service",
    "staff service": "Service",

    "shopping": "Shopping Experience",
    "shopping experience": "Shopping Experience",
    "store experience": "Shopping Experience",
    "in store experience": "Shopping Experience",

    "package": "Packaging",
    "packaging": "Packaging",
    "packing": "Packaging",
}


def normalize_aspect_name(value: str) -> str:
    normalized = re.sub(
        r"[^a-z0-9]+",
        " ",
        value.casefold(),
    ).strip()

    if not normalized:
        return "Other"

    return ASPECT_ALIASES.get(normalized, normalized.title())
