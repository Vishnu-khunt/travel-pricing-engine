
import copy
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from pricing_engine.engine import calculate_quote
from pricing_engine.money import to_decimal
from pricing_engine.validators import load_config


CONFIG = load_config(
    Path(__file__).resolve().parents[1]
    / "config"
    / "pricing_rules.json"
)

BOOKING = {
    "price_per_person": "12500",
    "travellers": 4,
    "booking_date": "01/01/2026",
    "travel_date": "15/02/2026",
}


def stacked_taxable(percent_priority, flat_priority):
    config = copy.deepcopy(CONFIG)

    base = {
        "exclusive": False,
        "conditions": {}
    }

    config["discounts"] = [
        {
            **base,
            "id": "b_percent",
            "type": "percent",
            "value": "10",
            "priority": percent_priority
        },
        {
            **base,
            "id": "a_flat",
            "type": "flat",
            "value": "2000",
            "priority": flat_priority
        },
    ]

    return calculate_quote(
        BOOKING,
        config,
        today="01/01/2026"
    )["taxable_amount"]


def exclusive_coupon_quote(value):
    config = copy.deepcopy(CONFIG)

    config["coupons"][0].update(
        exclusive=True,
        value=value
    )

    booking = {
        **BOOKING,
        "coupon_code": "TRAVEL10"
    }

    return calculate_quote(
        booking,
        config,
        today="01/01/2026"
    )


class TestEdgeCases(unittest.TestCase):

    def test_priority_changes_result(self):
        self.assertEqual(
            stacked_taxable(1, 2),
            to_decimal("43000.00")
        )

    def test_priority_tie_uses_id(self):
        self.assertEqual(
            stacked_taxable(1, 1),
            to_decimal("43200.00")
        )

    def test_exclusive_coupon_wins_alone(self):
        quote = exclusive_coupon_quote("20")

        self.assertEqual(
            quote["taxable_amount"],
            to_decimal("40000.00")
        )

        self.assertEqual(
            quote["applied_discounts"],
            []
        )

    def test_weaker_exclusive_coupon_loses(self):
        quote = exclusive_coupon_quote("10")

        self.assertEqual(
            quote["taxable_amount"],
            to_decimal("42750.00")
        )

        self.assertIsNone(
            quote["applied_coupon"]
        )

    def test_coupon_expiry_uses_ist(self):
        # 19:00 UTC on 31/12/2027 is already
        # 01/01/2028 in India.

        now = datetime(
            2027, 12, 31, 19, 0,
            tzinfo=timezone.utc
        )

        booking = {
            **BOOKING,
            "coupon_code": "TRAVEL10"
        }

        quote = calculate_quote(
            booking,
            CONFIG,
            today=now
        )

        self.assertIsNone(
            quote["applied_coupon"]
        )

    def test_invalid_json_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"

            path.write_text(
                "{bad",
                encoding="utf-8"
            )

            with self.assertRaisesRegex(
                ValueError,
                "Invalid JSON"
            ):
                load_config(path)


if __name__ == "__main__":
    unittest.main()
