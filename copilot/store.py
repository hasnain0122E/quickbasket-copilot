"""Store rules: order IDs, orders, products, refunds and tickets (R1 to R18).

Plain Python only: no model and no AI.
"""

import json
import re
import sqlite3
import threading
from contextlib import closing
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


# R9: the allowed refund reasons.
REASONS = ("damaged", "wrong_item", "missing", "expired", "not_working", "changed_mind")

# R10: which categories each reason fits.
ALL_CATEGORIES = ("fresh", "grocery", "household", "electronics")
REASONS_BY_CATEGORY = {
    "damaged": ALL_CATEGORIES,
    "wrong_item": ALL_CATEGORIES,
    "missing": ALL_CATEGORIES,
    "expired": ("fresh", "grocery"),
    "not_working": ("electronics",),
    "changed_mind": ("grocery", "household"),
}

# R11: days allowed after the delivery day (day 0). Fresh 1 day, all others 7.
DAY_LIMITS = {"fresh": 1}
DEFAULT_DAY_LIMIT = 7

# R15: a ticket summary has 1 to 200 characters.
SUMMARY_MAX = 200

# R16: the allowed ticket categories and priorities.
TICKET_CATEGORIES = (
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
)
TICKET_PRIORITIES = ("low", "normal", "high", "urgent")

# X3: the tables of a store with a file. The UNIQUE rule is R13: the database itself refuses
# a second refund of an item, also when two programs pay at the same moment.
_TABLES = (
    """CREATE TABLE IF NOT EXISTS refunds (
        number INTEGER PRIMARY KEY,
        order_id TEXT NOT NULL,
        sku TEXT NOT NULL,
        reason TEXT NOT NULL,
        amount INTEGER NOT NULL,
        UNIQUE (order_id, sku)
    )""",
    """CREATE TABLE IF NOT EXISTS staff_tickets (
        number INTEGER PRIMARY KEY,
        summary TEXT NOT NULL,
        category TEXT NOT NULL,
        priority TEXT NOT NULL,
        order_id TEXT
    )""",
)
DB_WAIT_SECONDS = 30  # how long to wait while another program writes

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


def normalize_reason(reason: str) -> str | None:
    """Turn "Wrong item" or "not-working" into "wrong_item" etc., or None (R9)."""
    # R9: any capitals, and spaces or dashes instead of "_".
    cleaned = re.sub(r"[\s-]+", "_", reason.strip().lower())
    if cleaned in REASONS:
        return cleaned
    return None


def _refused(message: str) -> dict[str, Any]:
    """The answer for a refund check that fails: not eligible, amount 0 (R7 to R13)."""
    return {"eligible": False, "amount": 0, "message": message}


def _already_refunded(order_id: str, sku: str) -> str:
    """The message for an item that was refunded before (R13)."""
    return f"Item {sku} in order {order_id} was already refunded."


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


def _open_database(db_path: str) -> sqlite3.Connection:
    """Open the SQLite file and make the store's tables when they are missing (X3)."""
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    database = sqlite3.connect(db_path, timeout=DB_WAIT_SECONDS, check_same_thread=False)
    database.row_factory = sqlite3.Row
    with database:
        for table in _TABLES:
            database.execute(table)
    return database


class Store:
    """The store: orders, products, refunds and tickets. Plain Python, no AI."""

    def __init__(
        self, data_dir: str = "data", today: str | None = None, db_path: str | None = None
    ) -> None:
        """Load the data once. Refunds and tickets start empty (R18), or come from a file (X3)."""
        folder = _find_data_dir(data_dir)
        self._orders = {o["order_id"]: o for o in _read_json(folder / "orders.json")}
        self._products = {p["sku"]: p for p in _read_json(folder / "products.json")}
        # Dates are compared as date values, never as text.
        self._today = date.fromisoformat(today or store_today())
        # R18: each store keeps its own lists. Nothing is shared between stores.
        self._refunds: list[dict[str, Any]] = []
        self._tickets: list[dict[str, Any]] = []
        # X3: with a file, the two lists above are not used; everything is read from the file.
        self._database = _open_database(db_path) if db_path is not None else None
        self._lock = threading.RLock()  # one connection, used by one thread at a time

    @property
    def today(self) -> str:
        """The store's today, like "2026-12-21" (read only)."""
        return self._today.isoformat()  # R11: refunds and the instructions share this date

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

    def check_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        """Check one item line against the refund rules R7 to R13.

        The first rule that fails is reported, in the order R7, R8, R9, R10, R11, R13.
        """
        canonical = normalize_order_id(order_id)
        order = self._orders.get(canonical) if canonical else None
        if order is None:
            return _refused("Order not found.")
        # R7: only delivered orders can get a refund.
        if order["status"] != "delivered":
            return _refused(f"Order {canonical} is {order['status']}; only delivered orders can be refunded.")
        # R8: the item must be in the order. SKUs are not case-sensitive.
        wanted = sku.strip().upper()
        line = next((i for i in order["items"] if i["sku"].upper() == wanted), None)
        if line is None:
            return _refused(f"Item {wanted} is not in order {canonical}.")
        # R9: the reason must be an allowed one.
        clean_reason = normalize_reason(reason)
        if clean_reason is None:
            return _refused(f"The reason {reason!r} is not allowed.")
        # R10: the reason must fit the product category.
        category = self._products[line["sku"]]["category"]
        if category not in REASONS_BY_CATEGORY[clean_reason]:
            return _refused(f"The reason {clean_reason} does not fit a {category} item.")
        # R11: time limit, counted from the delivery day (day 0).
        day = (self._today - date.fromisoformat(order["delivered_on"])).days
        limit = DAY_LIMITS.get(category, DEFAULT_DAY_LIMIT)
        if day > limit:
            return _refused(f"Too late: {category} items can be refunded within {limit} day(s), this is day {day}.")
        # R13: each item line can be refunded only once.
        if self._is_refunded(canonical, line["sku"]):
            return _refused(_already_refunded(canonical, line["sku"]))
        # R12: the amount is quantity x price of that line. The delivery fee is never refunded.
        amount = line["qty"] * line["price"]
        return {"eligible": True, "amount": amount, "message": f"Eligible for a refund of Rs {amount}."}

    def _is_refunded(self, order_id: str, sku: str) -> bool:
        """Tell whether this item line already has a refund (R13)."""
        return any(r["order_id"] == order_id and r["sku"] == sku for r in self.list_refunds())

    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        """Pay a refund after checking every refund rule again (R14)."""
        # R14: all refund rules (R7 to R13) are checked again; the AI is never trusted alone.
        check = self.check_refund(order_id, sku, reason)
        if not check["eligible"]:
            # R14: a refused attempt records nothing and uses no number.
            return {"ok": False, "error": check["message"]}
        # The check passed, so these values are valid.
        canonical = normalize_order_id(order_id)
        clean_reason = normalize_reason(reason)
        values = {
            "order_id": canonical,
            "sku": sku.strip().upper(),
            "reason": clean_reason,
            "amount": check["amount"],
        }
        try:
            number = self._save("refunds", self._refunds, "refund_id", "RF", values)
        except sqlite3.IntegrityError:  # R13: another program paid it after our check
            return {"ok": False, "error": _already_refunded(values["order_id"], values["sku"])}
        return {"ok": True, "refund_id": number, "amount": values["amount"]}

    def list_refunds(self) -> list[dict[str, Any]]:
        """Give a copy of the refunds paid by this store (R14)."""
        return self._saved("refunds", self._refunds, "refund_id", "RF")

    def create_ticket(
        self, summary: str, category: str, priority: str, order_id: str | None = None
    ) -> dict[str, Any]:
        """Create a support ticket after checking R15 and R16."""
        # R15: the summary has 1 to 200 characters (spaces around do not count).
        clean_summary = summary.strip()
        if not clean_summary:
            return {"ok": False, "error": "The summary is empty."}
        if len(clean_summary) > SUMMARY_MAX:
            return {"ok": False, "error": f"The summary is longer than {SUMMARY_MAX} characters."}
        # R16: any capitals and spaces around are accepted; stored in small letters.
        clean_category = category.strip().lower()
        if clean_category not in TICKET_CATEGORIES:
            return {"ok": False, "error": f"The category {category!r} is not allowed."}
        clean_priority = priority.strip().lower()
        if clean_priority not in TICKET_PRIORITIES:
            return {"ok": False, "error": f"The priority {priority!r} is not allowed."}
        # R15: an order ID is optional, but if given the order must exist.
        canonical = None
        if order_id is not None:
            canonical = normalize_order_id(order_id)
            if canonical is None or canonical not in self._orders:
                return {"ok": False, "error": f"Order {order_id!r} was not found."}
        values = {
            "summary": clean_summary,
            "category": clean_category,
            "priority": clean_priority,
            "order_id": canonical,
        }
        # R17: refused attempts never get here, so they use no number.
        number = self._save("staff_tickets", self._tickets, "ticket_id", "T", values)
        return {"ok": True, "ticket_id": number}

    def list_tickets(self) -> list[dict[str, Any]]:
        """Give a copy of the tickets created in this store (R17, R18)."""
        return self._saved("staff_tickets", self._tickets, "ticket_id", "T")

    def _save(
        self, table: str, rows: list[dict[str, Any]], key: str, prefix: str, values: dict[str, Any]
    ) -> str:
        """Add a record to the file, or to the list in memory. Returns RF-0001, T-0001 (R14, R17)."""
        if self._database is None:
            number = f"{prefix}-{len(rows) + 1:04d}"
            rows.append({key: number, **values})
            return number
        names, marks = ", ".join(values), ", ".join("?" * len(values))
        with self._lock, self._database:  # X3: saved completely or not at all
            done = self._database.execute(
                f"INSERT INTO {table} ({names}) VALUES ({marks})", list(values.values())
            )
        return f"{prefix}-{done.lastrowid:04d}"

    def _saved(
        self, table: str, rows: list[dict[str, Any]], key: str, prefix: str
    ) -> list[dict[str, Any]]:
        """Give a copy of the records, from the file (X3) or from the list in memory (R18)."""
        if self._database is None:
            return [dict(row) for row in rows]
        with self._lock, closing(self._database.cursor()) as cursor:
            found = cursor.execute(f"SELECT * FROM {table} ORDER BY number").fetchall()
        return [
            {
                key: f"{prefix}-{row['number']:04d}",
                **{name: row[name] for name in row.keys() if name != "number"},
            }
            for row in found
        ]
