
import copy
import unittest
from pathlib import Path

from pricing_engine.money import (
    to_decimal,
    round_money,
    calculate_percentage,
    format_inr,
)
from pricing_engine.validators import load_config, validate_config
from pricing_engine.rules import (
    check_discount_conditions,
    apply_discount,
    get_eligible_discounts,
    validate_coupon,
    apply_coupon,
)
from pricing_engine.engine import (
    calculate_quote,
    calculate_subtotal,
    find_gst_slab,
    calculate_gst,
    validate_booking,
)


CONFIG_PATH = (
    Path(__file__).resolve().parents[1]
    / "tests"
    / "test_rules.json"
)

CONFIG = load_config(CONFIG_PATH)

BOOKING = {
    "price_per_person": "12500",
    "travellers": 4,
    "booking_date": "01/01/2026",
    "travel_date": "15/02/2026",
}


class TestMoney(unittest.TestCase):

    def test_to_decimal_string(self):
        self.assertEqual(to_decimal("100"), 100)

    def test_to_decimal_integer(self):
        self.assertEqual(to_decimal(100), 100)

    def test_to_decimal_rejects_float(self):
        with self.assertRaises(ValueError):
            to_decimal(10.5)

    def test_to_decimal_rejects_boolean(self):
        with self.assertRaises(ValueError):
            to_decimal(True)

    def test_to_decimal_rejects_invalid(self):
        with self.assertRaises(ValueError):
            to_decimal("abc")

    def test_to_decimal_rejects_infinity(self):
        with self.assertRaises(ValueError):
            to_decimal("Infinity")

    def test_to_decimal_rejects_values_over_one_trillion(self):
        self.assertEqual(to_decimal("1000000000000"), 1000000000000)
        with self.assertRaisesRegex(ValueError, "1e12"):
            to_decimal("1000000000000.01")
        with self.assertRaisesRegex(ValueError, "1e12"):
            to_decimal("-1000000000001")

    def test_round_money(self):
        self.assertEqual(
            round_money("123.455"),
            to_decimal("123.46")
        )

    def test_calculate_percentage(self):
        self.assertEqual(
            calculate_percentage("50000", "10"),
            to_decimal("5000.00")
        )

    def test_indian_currency_format(self):
        self.assertEqual(
            format_inr("10000000"),
            "₹1,00,00,000.00"
        )


class TestConfiguration(unittest.TestCase):

    def test_load_valid_config(self):
        self.assertEqual(len(CONFIG["discounts"]), 3)

    def test_missing_config_file(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            load_config("missing_config.json")

    def test_invalid_config_root(self):
        with self.assertRaises(ValueError):
            validate_config([])

    def test_missing_config_section(self):
        with self.assertRaises(ValueError):
            validate_config({"discounts": []})

    def test_duplicate_discount_id(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"].append(
            copy.deepcopy(config["discounts"][0])
        )
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate_config(config)

    def test_invalid_discount_type(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"][0]["type"] = "unknown"
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_discount_over_100_percent(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"][0]["value"] = "101"
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_invalid_coupon_usage(self):
        config = copy.deepcopy(CONFIG)
        config["coupons"][0]["used_count"] = 101
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_invalid_gst_rate(self):
        config = copy.deepcopy(CONFIG)
        config["gst_slabs"][0]["rate"] = "101"
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_unknown_discount_key(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"][0]["unexpected"] = True
        with self.assertRaisesRegex(ValueError, "Unknown key 'unexpected'"):
            validate_config(config)

    def test_unknown_coupon_key(self):
        config = copy.deepcopy(CONFIG)
        config["coupons"][0]["unexpected"] = True
        with self.assertRaisesRegex(ValueError, "Unknown key 'unexpected'"):
            validate_config(config)

    def test_unknown_gst_slab_key(self):
        config = copy.deepcopy(CONFIG)
        config["gst_slabs"][0]["unexpected"] = True
        with self.assertRaisesRegex(ValueError, "Unknown key 'unexpected'"):
            validate_config(config)


class TestDiscountRules(unittest.TestCase):

    def test_eligible_discount(self):
        result, reason = check_discount_conditions(
            CONFIG["discounts"][0],
            BOOKING
        )
        self.assertTrue(result)

    def test_ineligible_traveller_count(self):
        discount = copy.deepcopy(CONFIG["discounts"][1])
        booking = {**BOOKING, "travellers": 2}

        result, reason = check_discount_conditions(
            discount,
            booking
        )
        self.assertFalse(result)

    def test_ineligible_advance_booking(self):
        discount = copy.deepcopy(CONFIG["discounts"][0])
        booking = {
            **BOOKING,
            "booking_date": "01/02/2026",
            "travel_date": "15/02/2026",
        }

        result, reason = check_discount_conditions(
            discount,
            booking
        )
        self.assertFalse(result)

    def test_apply_percentage_discount(self):
        discount = {
            "type": "percent",
            "value": "10"
        }

        remaining, amount = apply_discount(
            "50000",
            discount
        )

        self.assertEqual(
            remaining,
            to_decimal("45000.00")
        )
        self.assertEqual(
            amount,
            to_decimal("5000.00")
        )

    def test_apply_flat_discount_rule(self):
        discount = {
            "type": "flat",
            "value": "2000"
        }

        remaining, amount = apply_discount(
            "50000",
            discount
        )

        self.assertEqual(
            remaining,
            to_decimal("48000.00")
        )
        self.assertEqual(
            amount,
            to_decimal("2000.00")
        )

    def test_get_eligible_discounts(self):
        eligible, skipped = get_eligible_discounts(
            CONFIG["discounts"],
            BOOKING
        )
        self.assertGreaterEqual(len(eligible), 1)

    def test_coupon_valid(self):
        valid, reason = validate_coupon(
            CONFIG["coupons"][0],
            BOOKING,
            "50000",
            today="01/01/2026"
        )
        self.assertTrue(valid)

    def test_coupon_expired(self):
        valid, reason = validate_coupon(
            CONFIG["coupons"][0],
            BOOKING,
            "50000",
            today="01/01/2028"
        )
        self.assertFalse(valid)

    def test_coupon_minimum_amount(self):
        valid, reason = validate_coupon(
            CONFIG["coupons"][0],
            BOOKING,
            "100",
            today="01/01/2026"
        )
        self.assertFalse(valid)

    def test_apply_coupon(self):
        amount, discount = apply_coupon(
            "50000",
            CONFIG["coupons"][0]
        )

        self.assertEqual(
            amount,
            to_decimal("45000.00")
        )


class TestPricingEngine(unittest.TestCase):

    def test_validate_booking(self):
        result = validate_booking(BOOKING)
        self.assertEqual(result["travellers"], 4)

    def test_invalid_travellers(self):
        booking = {
            **BOOKING,
            "travellers": 0
        }

        with self.assertRaises(ValueError):
            validate_booking(booking)

    def test_negative_price(self):
        booking = {
            **BOOKING,
            "price_per_person": "-100"
        }

        with self.assertRaises(ValueError):
            validate_booking(booking)

    def test_calculate_subtotal(self):
        result = calculate_subtotal(
            validate_booking(BOOKING)
        )

        self.assertEqual(
            result,
            to_decimal("50000.00")
        )

    def test_find_gst_slab(self):
        slab = find_gst_slab(
            "50000",
            CONFIG["gst_slabs"]
        )

        self.assertEqual(slab["rate"], "12")

    def test_calculate_gst(self):
        gst, rate = calculate_gst(
            "50000",
            CONFIG["gst_slabs"]
        )

        self.assertEqual(
            gst,
            to_decimal("6000.00")
        )
        self.assertEqual(
            rate,
            to_decimal("12")
        )

    def test_complete_quote(self):
        booking = {
            **BOOKING,
            "coupon_code": "TRAVEL10"
        }

        quote = calculate_quote(
            booking,
            CONFIG,
            today="01/01/2026"
        )

        self.assertEqual(
            quote["subtotal"],
            to_decimal("50000.00")
        )
        self.assertEqual(
            quote["taxable_amount"],
            to_decimal("38475.00")
        )
        self.assertEqual(
            quote["gst"],
            to_decimal("4617.00")
        )
        self.assertEqual(
            quote["total"],
            to_decimal("43092.00")
        )


class TestGstBoundaries(unittest.TestCase):

    def check(self, amount, rate):
        slab = find_gst_slab(
            amount,
            CONFIG["gst_slabs"]
        )
        self.assertEqual(slab["rate"], rate)

    def test_at_10000(self):
        self.check("10000", "5")

    def test_above_10000(self):
        self.check("10000.01", "12")

    def test_at_75000(self):
        self.check("75000", "12")

    def test_above_75000(self):
        self.check("75000.01", "18")


if __name__ == "__main__":
    unittest.main()
