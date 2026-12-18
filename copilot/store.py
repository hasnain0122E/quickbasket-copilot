"""Store rules: order IDs, orders, products, refunds and tickets (R1 to R18).

Plain Python only: no model and no AI.
"""

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from copilot.config import store_today
from copilot.safety import mask_pii

# R1: optional "#", "QB" in any case, optional dash or space, exactly 4 digits.
_ORDER_ID = re.compile(r"#?QB[- ]?([0-9]{4})", re.IGNORECASE)


def normalize_order_id(text: str) -> str | None:
    """Turn the way a customer typed an order ID into "QB-1001", or None (R1)."""
    # R1: spaces around the text are fine; the whole text must be the ID.
    match = _ORDER_ID.fullmatch(text.strip())
    if match is None:
        return None
    return f"QB-{match.group(1)}"


# R6: a product search gives at most 5 results.
MAX_PRODUCT_RESULTS = 5


def _product_summary(product: dict[str, Any]) -> dict[str, Any]:
    """Keep only the fields a product search shows (R6)."""
    return {
        "sku": product["sku"],
        "name": product["name"],
        "category": product["category"],
        "price": product["price"],
        "in_stock": product["in_stock"],
    }


def mask_phone(phone: str) -> str:
    """Hide a phone number: first 4 digits, a dash, stars, last 2 digits (R3)."""
    # R3: 0300-1234567 shows as 0300-*****67.
    digits = re.sub(r"\D", "", phone)
    return f"{digits[:4]}-{'*' * (len(digits) - 6)}{digits[-2:]}"


def _find_data_dir(data_dir: str) -> Path:
    """Return the data folder, also when the program starts in another folder."""
    path = Path(data_dir)
    if path.is_dir():
        return path
    # Fall back to the data/ folder next to the copilot/ package.
    return Path(__file__).resolve().parent.parent / "data"


def _read_json(path: Path) -> list[dict[str, Any]]:
    """Read a JSON file that holds a list of records."""
    with path.open(encoding="utf-8") as file:
        return json.load(file)


class Store:
    """The store: orders, products, refunds and tickets. Plain Python, no AI."""

    def __init__(self, data_dir: str = "data", today: str | None = None) -> None:
        """Load the data once. Refunds and tickets start empty (R18)."""
        folder = _find_data_dir(data_dir)
        self._orders = {o["order_id"]: o for o in _read_json(folder / "orders.json")}
        self._products = {p["sku"]: p for p in _read_json(folder / "products.json")}
        # Dates are compared as date values, never as text.
        self._today = date.fromisoformat(today or store_today())
        # R18: each store keeps its own lists. Nothing is shared between stores.
        self._refunds: list[dict[str, Any]] = []
        self._tickets: list[dict[str, Any]] = []

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        """Look up an order by an ID in any form. Gives None when not found (R1, R2)."""
        # R1: any way of typing the ID is accepted.
        canonical = normalize_order_id(order_id)
        # R2: an unknown order, or text that is not an order ID, gives nothing.
        if canonical is None or canonical not in self._orders:
            return None
        order = self._orders[canonical]
        return {
            "order_id": order["order_id"],
            "customer_name": order["customer_name"],
            "phone": mask_phone(order["phone"]),  # R3
            "area": order["area"],
            "note": mask_pii(order["note"]),  # R4: notes are written by customers
            "status": order["status"],
            "placed_on": order["placed_on"],
            "delivered_on": order["delivered_on"],
            "items": [self._join_item(item) for item in order["items"]],
            "delivery_fee": order["delivery_fee"],
            "total": order["total"],
        }

    def _join_item(self, item: dict[str, Any]) -> dict[str, Any]:
        """Add the product name and category and the line total to an order item (R2)."""
        product = self._products[item["sku"]]
        return {
            "sku": item["sku"],
            "name": product["name"],
            "category": product["category"],
            "qty": item["qty"],
            "price": item["price"],
            "line_total": item["qty"] * item["price"],  # R2: quantity x price
        }

    def find_products(self, query: str) -> list[dict[str, Any]]:
        """Find up to 5 products whose name or SKU contains the text (R6)."""
        text = query.strip().lower()
        # R6: an empty search, or one with only spaces, finds nothing.
        if not text:
            return []
        found: list[dict[str, Any]] = []
        for product in self._products.values():
            # R6: the match is on the name or the SKU, not case-sensitive.
            if text in product["name"].lower() or text in product["sku"].lower():
                found.append(_product_summary(product))
        # R6: at most 5 results.
        return found[:MAX_PRODUCT_RESULTS]
