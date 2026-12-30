import copy
import unittest
from pathlib import Path

from pricing_engine.engine import calculate_quote
from pricing_engine.money import to_decimal
from pricing_engine.validators import load_config


CONFIG = load_config(
    Path(__file__).resolve().parent / "test_rules.json"
)

BOOKING = {
    "price_per_person": "12500",
    "travellers": 4,
    "booking_date": "01/01/2026",
    "travel_date": "15/02/2026",
    "coupon_code": "TRAVEL10",
}
TODAY = "01/01/2026"


class TestPricingCombinations(unittest.TestCase):

    def quote(self, config=None, booking=None, today=TODAY):
        return calculate_quote(
            booking or BOOKING,
            CONFIG if config is None else config,
            today=today,
        )

    def assert_pricing(self, quote, taxable, total, discounts, coupon):
        self.assertEqual(quote["taxable_amount"], to_decimal(taxable))
        self.assertEqual(quote["total"], to_decimal(total))
        self.assertEqual(
            [item["id"] for item in quote["applied_discounts"]],
            discounts,
        )
        self.assertEqual(
            None if quote["applied_coupon"] is None
            else quote["applied_coupon"]["code"],
            coupon,
        )

    def test_base_booking(self):
        self.assert_pricing(
            self.quote(), "38475.00", "43092.00",
            ["early_bird", "group_discount"], "TRAVEL10",
        )

    def test_coupon_usage_limit_reached(self):
        config = copy.deepcopy(CONFIG)
        config["coupons"][0]["used_count"] = 100
        quote = self.quote(config=config)
        self.assert_pricing(
            quote, "42750.00", "47880.00",
            ["early_bird", "group_discount"], None,
        )
        self.assertEqual(
            quote["skipped_rules"][-1]["reason"],
            "Coupon usage limit reached",
        )

    def test_coupon_not_yet_active(self):
        quote = self.quote(today="31/12/2025")
        self.assert_pricing(
            quote, "42750.00", "47880.00",
            ["early_bird", "group_discount"], None,
        )
        self.assertEqual(
            quote["skipped_rules"][-1]["reason"],
            "Coupon is not active yet",
        )

    def test_coupon_valid_on_last_day(self):
        self.assert_pricing(
            self.quote(today="31/12/2027"),
            "38475.00", "43092.00",
            ["early_bird", "group_discount"], "TRAVEL10",
        )

    def test_expired_coupon(self):
        quote = self.quote(today="01/01/2028")
        self.assert_pricing(
            quote, "42750.00", "47880.00",
            ["early_bird", "group_discount"], None,
        )
        self.assertEqual(
            quote["skipped_rules"][-1]["reason"],
            "Coupon has expired",
        )

    def test_unknown_coupon_code(self):
        booking = {**BOOKING, "coupon_code": "MISSING"}
        quote = self.quote(booking=booking)
        self.assert_pricing(
            quote, "42750.00", "47880.00",
            ["early_bird", "group_discount"], None,
        )
        self.assertEqual(quote["skipped_rules"][-1]["id"], "MISSING")
        self.assertEqual(
            quote["skipped_rules"][-1]["reason"], "Unknown coupon code"
        )

    def test_coupon_minimum_checked_after_discounts(self):
        config = copy.deepcopy(CONFIG)
        config["coupons"][0]["min_amount"] = "42750.01"
        quote = self.quote(config=config)
        self.assert_pricing(
            quote, "42750.00", "47880.00",
            ["early_bird", "group_discount"], None,
        )
        self.assertEqual(
            quote["skipped_rules"][-1]["reason"],
            "Minimum coupon amount not reached",
        )

    def test_coupon_code_is_case_insensitive_and_trimmed(self):
        booking = {**BOOKING, "coupon_code": " travel10 "}
        self.assert_pricing(
            self.quote(booking=booking),
            "38475.00", "43092.00",
            ["early_bird", "group_discount"], "TRAVEL10",
        )

    def test_exclusive_discount_wins(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"][2]["value"] = "20000"
        quote = self.quote(config=config)
        self.assert_pricing(
            quote, "30000.00", "33600.00", ["special_offer"], None
        )

    def test_exclusive_discount_loses(self):
        self.assert_pricing(
            self.quote(), "38475.00", "43092.00",
            ["early_bird", "group_discount"], "TRAVEL10",
        )

    def test_exclusive_discount_ties_stacked_price(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"][2]["value"] = "11525"
        self.assert_pricing(
            self.quote(config=config),
            "38475.00", "43092.00",
            ["early_bird", "group_discount"], "TRAVEL10",
        )

    def test_two_exclusive_offers_choose_lower_amount(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"] = [
            {
                "id": "exclusive_a", "type": "flat", "value": "10000",
                "priority": 1, "exclusive": True, "conditions": {},
            },
            {
                "id": "exclusive_b", "type": "flat", "value": "12000",
                "priority": 2, "exclusive": True, "conditions": {},
            },
        ]
        booking = {key: value for key, value in BOOKING.items()
                   if key != "coupon_code"}
        self.assert_pricing(
            self.quote(config=config, booking=booking),
            "38000.00", "42560.00", ["exclusive_b"], None,
        )

    def test_exclusive_coupon_competes_with_exclusive_discount(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"][2]["value"] = "5000"
        config["coupons"][0].update(exclusive=True, value="20")
        self.assert_pricing(
            self.quote(config=config),
            "40000.00", "44800.00", [], "TRAVEL10",
        )

    def test_losing_exclusive_coupon_has_noncombination_reason(self):
        config = copy.deepcopy(CONFIG)
        config["coupons"][0]["exclusive"] = True
        quote = self.quote(config=config)
        self.assertEqual(
            quote["skipped_rules"][-1]["reason"],
            "Not selected because an exclusive offer cannot be combined "
            "with other offers",
        )

    def test_one_traveller(self):
        booking = {**BOOKING, "travellers": 1}
        self.assert_pricing(
            self.quote(booking=booking),
            "11250.00", "12600.00", [], "TRAVEL10",
        )

    def test_two_travellers(self):
        booking = {**BOOKING, "travellers": 2}
        self.assert_pricing(
            self.quote(booking=booking),
            "20250.00", "22680.00", ["early_bird"], "TRAVEL10",
        )

    def test_three_travellers(self):
        booking = {**BOOKING, "travellers": 3}
        self.assert_pricing(
            self.quote(booking=booking),
            "30375.00", "34020.00", ["early_bird"], "TRAVEL10",
        )

    def test_four_travellers(self):
        self.assert_pricing(
            self.quote(), "38475.00", "43092.00",
            ["early_bird", "group_discount"], "TRAVEL10",
        )

    def test_exactly_30_days_before_travel(self):
        booking = {**BOOKING, "booking_date": "16/01/2026"}
        self.assert_pricing(
            self.quote(booking=booking),
            "38475.00", "43092.00",
            ["early_bird", "group_discount"], "TRAVEL10",
        )

    def test_29_days_before_travel(self):
        booking = {**BOOKING, "booking_date": "17/01/2026"}
        quote = self.quote(booking=booking)
        self.assert_pricing(
            quote, "42750.00", "47880.00",
            ["group_discount"], "TRAVEL10",
        )
        self.assertEqual(quote["skipped_rules"][0]["id"], "early_bird")

    def test_matching_travel_month(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"] = [{
            "id": "february", "type": "percent", "value": "7",
            "priority": 1, "exclusive": False,
            "conditions": {"travel_months": [2]},
        }]
        booking = {key: value for key, value in BOOKING.items()
                   if key != "coupon_code"}
        self.assert_pricing(
            self.quote(config=config, booking=booking),
            "46500.00", "52080.00", ["february"], None,
        )

    def test_nonmatching_travel_month(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"] = [{
            "id": "march", "type": "percent", "value": "7",
            "priority": 1, "exclusive": False,
            "conditions": {"travel_months": [3]},
        }]
        booking = {key: value for key, value in BOOKING.items()
                   if key != "coupon_code"}
        quote = self.quote(config=config, booking=booking)
        self.assert_pricing(
            quote, "50000.00", "56000.00", [], None
        )
        self.assertEqual(
            quote["skipped_rules"][0]["reason"],
            "Travel month condition not met",
        )

    def test_discount_moves_taxable_amount_to_lower_gst_slab(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"] = [{
            "id": "large_discount", "type": "flat", "value": "40000",
            "priority": 1, "exclusive": False, "conditions": {},
        }]
        booking = {key: value for key, value in BOOKING.items()
                   if key != "coupon_code"}
        quote = self.quote(config=config, booking=booking)
        self.assert_pricing(
            quote, "10000.00", "10500.00", ["large_discount"], None
        )
        self.assertEqual(quote["gst_rate"], to_decimal("5"))

    def quote_for_taxable(self, taxable, price_per_person=None):
        config = copy.deepcopy(CONFIG)
        config["discounts"] = []
        config["coupons"] = []
        booking = {key: value for key, value in BOOKING.items()
                   if key != "coupon_code"}
        if price_per_person is None:
            config["discounts"] = [{
                "id": "boundary_adjustment", "type": "flat",
                "value": str(to_decimal("50000") - to_decimal(taxable)),
                "priority": 1, "exclusive": False, "conditions": {},
            }]
        else:
            booking["price_per_person"] = price_per_person
        return self.quote(config=config, booking=booking)

    def test_exactly_10000_uses_first_slab(self):
        quote = self.quote_for_taxable("10000")
        self.assert_pricing(
            quote, "10000.00", "10500.00", ["boundary_adjustment"], None
        )
        self.assertEqual(quote["gst_rate"], to_decimal("5"))

    def test_10000_01_uses_second_slab(self):
        quote = self.quote_for_taxable("10000.01")
        self.assert_pricing(
            quote, "10000.01", "11200.01",
            ["boundary_adjustment"], None,
        )
        self.assertEqual(quote["gst_rate"], to_decimal("12"))

    def test_exactly_75000_uses_second_slab(self):
        quote = self.quote_for_taxable(
            "75000", price_per_person="18750"
        )
        self.assert_pricing(quote, "75000.00", "84000.00", [], None)
        self.assertEqual(quote["gst_rate"], to_decimal("12"))

    def test_75000_01_uses_third_slab(self):
        quote = self.quote_for_taxable(
            "75000.01", price_per_person="18750.0025"
        )
        self.assert_pricing(quote, "75000.01", "88500.01", [], None)
        self.assertEqual(quote["gst_rate"], to_decimal("18"))

    def test_zero_price(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"] = []
        config["coupons"] = []
        booking = {**BOOKING, "price_per_person": "0"}
        quote = self.quote(config=config, booking=booking)
        self.assert_pricing(quote, "0.00", "0.00", [], None)
        self.assertEqual(quote["gst_rate"], to_decimal("5"))

    def test_flat_discount_larger_than_amount_is_capped(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"] = [{
            "id": "oversized_flat", "type": "flat", "value": "60000",
            "priority": 1, "exclusive": False, "conditions": {},
        }]
        booking = {key: value for key, value in BOOKING.items()
                   if key != "coupon_code"}
        quote = self.quote(config=config, booking=booking)
        self.assert_pricing(
            quote, "0.00", "0.00", ["oversized_flat"], None
        )
        self.assertEqual(
            quote["applied_discounts"][0]["discount_amount"],
            to_decimal("50000.00"),
        )

    def test_discount_and_gst_round_to_paise(self):
        config = copy.deepcopy(CONFIG)
        config["discounts"] = [{
            "id": "small_percent", "type": "percent", "value": "5",
            "priority": 1, "exclusive": False, "conditions": {},
        }]
        booking = {
            **BOOKING,
            "price_per_person": "0.10",
            "travellers": 1,
        }
        quote = self.quote(config=config, booking=booking)
        self.assert_pricing(
            quote, "0.09", "0.09", ["small_percent"], None
        )
        self.assertEqual(
            quote["applied_discounts"][0]["discount_amount"],
            to_decimal("0.01"),
        )


if __name__ == "__main__":
    unittest.main()
