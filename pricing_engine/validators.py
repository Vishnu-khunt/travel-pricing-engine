
import json
from pathlib import Path
from datetime import datetime

from .money import to_decimal


ALLOWED_CONDITIONS = {
    "min_travellers",
    "min_days_before_travel",
    "travel_months"
}

ALLOWED_RULE_KEYS = {
    "discounts": {
        "id", "type", "value", "priority", "exclusive", "conditions",
    },
    "coupons": {
        "code", "type", "value", "exclusive", "valid_from", "valid_to",
        "min_amount", "usage_limit", "used_count",
    },
    "gst_slabs": {"min_amount", "max_amount", "rate"},
}


def _reject_unknown_keys(item, section):
    for key in sorted(set(item) - ALLOWED_RULE_KEYS[section]):
        raise ValueError(f"Unknown key '{key}' in {section}")


def load_config(file_path):
    """Load and validate the pricing JSON configuration."""
    path = Path(file_path)

    try:
        with path.open("r", encoding="utf-8") as file:
            config = json.load(file)
    except FileNotFoundError:
        raise ValueError(
            f"Configuration file not found: {path}"
        ) from None
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON: {error}") from None

    validate_config(config)
    return config


def validate_config(config):
    """Check the structure and values of pricing rules."""

    if not isinstance(config, dict):
        raise ValueError("Configuration must be a JSON object")

    for key in ("discounts", "coupons", "gst_slabs"):
        if key not in config or not isinstance(config[key], list):
            raise ValueError(f"'{key}' must be a list")

    # Validate discounts
    discount_ids = set()

    for discount in config["discounts"]:
        if not isinstance(discount, dict):
            raise ValueError("Each discount must be an object")
        _reject_unknown_keys(discount, "discounts")

        discount_id = discount.get("id")

        if not isinstance(discount_id, str) or not discount_id.strip():
            raise ValueError("Discount ID must be a non-empty string")

        if discount_id in discount_ids:
            raise ValueError(f"Duplicate discount ID: {discount_id}")

        discount_ids.add(discount_id)

        if discount.get("type") not in ("percent", "flat"):
            raise ValueError(f"Invalid discount type: {discount_id}")

        value = to_decimal(discount.get("value"))

        if value < 0:
            raise ValueError(f"Negative discount value: {discount_id}")

        if discount["type"] == "percent" and value > 100:
            raise ValueError(
                f"Percentage discount exceeds 100: {discount_id}"
            )

        if (
            not isinstance(discount.get("priority"), int)
            or isinstance(discount.get("priority"), bool)
        ):
            raise ValueError(f"Invalid priority: {discount_id}")

        if not isinstance(discount.get("exclusive"), bool):
            raise ValueError(f"Invalid exclusive flag: {discount_id}")

        if not isinstance(discount.get("conditions"), dict):
            raise ValueError(f"Invalid conditions: {discount_id}")

        # Validate condition names and values
        for name, limit in discount["conditions"].items():

            if name not in ALLOWED_CONDITIONS:
                raise ValueError(
                    f"Unknown condition '{name}': {discount_id}"
                )

            if name == "travel_months":
                valid = (
                    isinstance(limit, list)
                    and len(limit) > 0
                    and all(
                        type(month) is int and 1 <= month <= 12
                        for month in limit
                    )
                )
            else:
                valid = type(limit) is int and limit >= 0

            if not valid:
                raise ValueError(f"Invalid {name}: {discount_id}")

    # Validate coupons
    coupon_codes = set()

    for coupon in config["coupons"]:
        if not isinstance(coupon, dict):
            raise ValueError("Each coupon must be an object")
        _reject_unknown_keys(coupon, "coupons")

        code = coupon.get("code")

        if not isinstance(code, str) or not code.strip():
            raise ValueError("Coupon code must be a non-empty string")

        normalized_code = code.upper()

        if normalized_code in coupon_codes:
            raise ValueError(f"Duplicate coupon code: {code}")

        coupon_codes.add(normalized_code)

        if coupon.get("type") not in ("percent", "flat"):
            raise ValueError(f"Invalid coupon type: {code}")

        value = to_decimal(coupon.get("value"))

        if value < 0:
            raise ValueError(f"Negative coupon value: {code}")

        if coupon["type"] == "percent" and value > 100:
            raise ValueError(f"Coupon percentage exceeds 100: {code}")

        if to_decimal(coupon.get("min_amount")) < 0:
            raise ValueError(f"Negative minimum amount: {code}")

        if not isinstance(coupon.get("exclusive"), bool):
            raise ValueError(f"Invalid coupon exclusive flag: {code}")

        for field in ("usage_limit", "used_count"):
            number = coupon.get(field)

            if (
                not isinstance(number, int)
                or isinstance(number, bool)
                or number < 0
            ):
                raise ValueError(f"Invalid {field}: {code}")

        if coupon["used_count"] > coupon["usage_limit"]:
            raise ValueError(f"Used count exceeds usage limit: {code}")

        # Validate coupon dates
        dates = {}

        for field in ("valid_from", "valid_to"):
            try:
                dates[field] = datetime.strptime(
                    coupon.get(field), "%d/%m/%Y"
                ).date()
            except (TypeError, ValueError):
                raise ValueError(
                    f"Invalid {field} (use DD/MM/YYYY): {code}"
                ) from None

        if dates["valid_from"] > dates["valid_to"]:
            raise ValueError(f"valid_from is after valid_to: {code}")

    # Validate GST slabs
    if not config["gst_slabs"]:
        raise ValueError("At least one GST slab is required")

    previous_max = None

    for index, slab in enumerate(config["gst_slabs"]):

        if not isinstance(slab, dict):
            raise ValueError("Each GST slab must be an object")
        _reject_unknown_keys(slab, "gst_slabs")

        if "max_amount" not in slab:
            raise ValueError("GST slab is missing max_amount")

        minimum = to_decimal(slab.get("min_amount"))
        maximum = slab.get("max_amount")
        rate = to_decimal(slab.get("rate"))

        if minimum < 0 or rate < 0 or rate > 100:
            raise ValueError("Invalid GST slab values")

        if maximum is not None:
            maximum = to_decimal(maximum)

            if maximum <= minimum:
                raise ValueError("GST maximum must exceed minimum")

        if index == 0 and minimum != 0:
            raise ValueError("First GST slab must start at zero")

        if previous_max is not None and minimum != previous_max:
            raise ValueError(
                "GST slabs must have continuous boundaries"
            )

        if previous_max is None and index > 0:
            raise ValueError(
                "GST slabs cannot follow an unlimited slab"
            )

        previous_max = maximum

    if config["gst_slabs"][-1]["max_amount"] is not None:
        raise ValueError("Last GST slab must have no maximum")
