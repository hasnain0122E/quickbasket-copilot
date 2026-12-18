"""Hand check for Feature 01: prints the 6 calls from the assignment (Part 7).

Run with: uv run python -m scripts.try_store

Each call is printed with its result as JSON, then the expected result, so you
can compare them by eye. The store uses today from the settings (STORE_TODAY).
"""

import json
from typing import Any

from copilot.safety import mask_pii
from copilot.store import Store


def show(call: str, result: Any, expected: str) -> None:
    """Print a call, its result as readable JSON, and the expected result."""
    print(f"CALL:     {call}")
    print("RESULT:")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"EXPECTED: {expected}")
    print("-" * 60)


def main() -> None:
    """Run the 6 hand-check calls."""
    store = Store()
    print(f"Store today: {store._today.isoformat()}")
    print("-" * 60)

    show(
        'get_order("qb1001")',
        store.get_order("qb1001"),
        "order QB-1001, delivered, total 3,020, phone 0300-*****67",
    )
    show(
        'get_order("QB-1018")',
        store.get_order("QB-1018"),
        "the note shows [PHONE], not the number",
    )
    show(
        'check_refund("QB-1003", "E-401", "damaged")',
        store.check_refund("QB-1003", "E-401", "damaged"),
        "eligible, amount 6,500 (day 7)",
    )
    show(
        'check_refund("QB-1004", "H-301", "damaged")',
        store.check_refund("QB-1004", "H-301", "damaged"),
        "not eligible (day 8)",
    )
    show(
        'check_refund("QB-1002", "F-104", "damaged")',
        store.check_refund("QB-1002", "F-104", "damaged"),
        "not eligible (fresh, day 2)",
    )
    show(
        'mask_pii("Call 0300-1234567")',
        mask_pii("Call 0300-1234567"),
        "Call [PHONE]",
    )


if __name__ == "__main__":
    main()
