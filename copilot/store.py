"""Store rules: order IDs, orders, products, refunds and tickets (R1 to R18).

Plain Python only: no model and no AI.
"""

import re

# R1: optional "#", "QB" in any case, optional dash or space, exactly 4 digits.
_ORDER_ID = re.compile(r"#?QB[- ]?([0-9]{4})", re.IGNORECASE)


def normalize_order_id(text: str) -> str | None:
    """Turn the way a customer typed an order ID into "QB-1001", or None (R1)."""
    # R1: spaces around the text are fine; the whole text must be the ID.
    match = _ORDER_ID.fullmatch(text.strip())
    if match is None:
        return None
    return f"QB-{match.group(1)}"
