
import sys
from pathlib import Path

from pricing_engine.engine import calculate_quote
from pricing_engine.money import format_inr
from pricing_engine.validators import load_config


def main():
    """Run a sample travel pricing calculation."""

    # Support Indian currency symbol in Windows terminals
    sys.stdout.reconfigure(encoding="utf-8")

    config_path = (
        Path(__file__).resolve().parent
        / "config"
        / "pricing_rules.json"
    )

    try:
        config = load_config(config_path)

        # Sample booking details
        booking = {
            "price_per_person": "12500",
            "travellers": 4,
            "booking_date": "01/01/2026",
            "travel_date": "15/02/2026",
            "coupon_code": "TRAVEL10",
        }

        quote = calculate_quote(
            booking,
            config,
            today="01/01/2026"
        )

        print("\n===================================")
        print("       TRAVEL PRICING ENGINE")
        print("===================================")

        print("\nBOOKING DETAILS")
        print("-----------------------------------")
        print("Price per person :", format_inr(
            booking["price_per_person"]
        ))
        print("Travellers       :", booking["travellers"])
        print("Booking date     :", booking["booking_date"])
        print("Travel date      :", booking["travel_date"])

        print("\nPRICE BREAKDOWN")
        print("-----------------------------------")
        print("Subtotal         :", format_inr(quote["subtotal"]))

        print("\nAPPLIED DISCOUNTS")
        print("-----------------------------------")

        if quote["applied_discounts"]:
            for discount in quote["applied_discounts"]:
                print(
                    discount["id"],
                    ": -",
                    format_inr(discount["discount_amount"])
                )
        else:
            print("No discounts applied")

        if quote["applied_coupon"]:
            print(
                "Coupon",
                quote["applied_coupon"]["code"],
                ": -",
                format_inr(
                    quote["applied_coupon"]["discount_amount"]
                )
            )

        print("\nTAX DETAILS")
        print("-----------------------------------")
        print("Taxable amount   :", format_inr(
            quote["taxable_amount"]
        ))
        print("GST rate         :", f'{quote["gst_rate"]}%')
        print("GST amount       :", format_inr(quote["gst"]))

        print("\n===================================")
        print("FINAL TOTAL      :", format_inr(quote["total"]))
        print("===================================\n")

        if quote["skipped_rules"]:
            print("SKIPPED RULES")
            print("-----------------------------------")

            for rule in quote["skipped_rules"]:
                print(
                    rule["id"],
                    ":",
                    rule["reason"]
                )

    except (ValueError, KeyError) as error:
        print("Pricing error:", error)


if __name__ == "__main__":
    main()
