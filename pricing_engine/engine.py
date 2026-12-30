
from datetime import datetime, date

from .money import (
    to_decimal,
    round_money,
    calculate_percentage,
)

from .rules import (
    get_eligible_discounts,
    apply_discount,
    validate_coupon,
    apply_coupon,
    IST,
)

def parse_date(value):
    """Convert a date string or datetime into a date object."""
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(IST).date()
        return value.date()

    if isinstance(value, date):
        return value

    if isinstance(value, str):
        try:
            return datetime.strptime(value, "%d/%m/%Y").date()
        except ValueError:
            raise ValueError(
                "Date must use DD/MM/YYYY format"
            ) from None

    raise ValueError("Invalid date value")


def validate_booking(booking):
    """Validate booking details before calculating prices."""
    required_fields = (
        "price_per_person",
        "travellers",
        "booking_date",
        "travel_date",
    )

    for field in required_fields:
        if field not in booking:
            raise ValueError(f"Missing booking field: {field}")

    price = to_decimal(booking["price_per_person"])
    travellers = booking["travellers"]

    if price < 0:
        raise ValueError("Price per person cannot be negative")

    if type(travellers) is not int or travellers < 1:
        raise ValueError(
            "Travellers must be a whole number, at least 1"
        )

    booking_date = parse_date(booking["booking_date"])
    travel_date = parse_date(booking["travel_date"])

    if travel_date < booking_date:
        raise ValueError(
            "Travel date cannot be before booking date"
        )

    return {
        **booking,
        "price_per_person": price,
        "booking_date": booking_date,
        "travel_date": travel_date,
    }


def calculate_subtotal(booking):
    """Calculate total booking price before discounts."""
    subtotal = (
        to_decimal(booking["price_per_person"])
        * booking["travellers"]
    )

    return round_money(subtotal)


def apply_discount_list(amount, discounts):
    """Apply discounts sequentially in priority order."""
    current_amount = to_decimal(amount)
    applied = []

    for discount in discounts:
        current_amount, discount_amount = apply_discount(
            current_amount, discount
        )

        applied.append({
            "id": discount["id"],
            "type": discount["type"],
            "value": discount["value"],
            "discount_amount": discount_amount,
            "remaining_amount": current_amount,
        })

    return round_money(current_amount), applied


def find_gst_slab(amount, gst_slabs):
    """Find the GST slab for the taxable amount."""
    amount = to_decimal(amount)

    for index, slab in enumerate(gst_slabs):
        minimum = to_decimal(slab["min_amount"])
        maximum = slab["max_amount"]

        if index == 0 and amount == minimum:
            return slab

        above_minimum = amount > minimum

        if maximum is None:
            if above_minimum:
                return slab
        else:
            maximum = to_decimal(maximum)

            if above_minimum and amount <= maximum:
                return slab

    raise ValueError(
        f"No GST slab found for taxable amount: {amount}"
    )


def calculate_gst(amount, gst_slabs):
    """Calculate GST using the matching slab."""
    slab = find_gst_slab(amount, gst_slabs)

    rate = to_decimal(slab["rate"])
    gst_amount = calculate_percentage(amount, rate)

    return gst_amount, rate


def _find_requested_coupon(coupons, booking):
    requested_code = booking.get("coupon_code")

    if requested_code is None:
        return requested_code, None, None

    if not isinstance(requested_code, str):
        raise ValueError("Coupon code must be text")

    requested_code = requested_code.strip()
    if not requested_code:
        return requested_code, None, None

    selected_coupon = next(
        (
            item for item in coupons
            if item["code"].upper() == requested_code.upper()
        ),
        None,
    )
    reason = None if selected_coupon is not None else "Unknown coupon code"
    return requested_code, selected_coupon, reason


def _price_coupon_option(
    selected_coupon, booking, normal_amount, subtotal, today,
    coupon_skip_reason,
):
    normal_coupon_applied = None
    exclusive_candidate = None

    if selected_coupon is None:
        return (
            normal_amount,
            normal_coupon_applied,
            exclusive_candidate,
            coupon_skip_reason,
        )

    amount_to_validate = (
        subtotal if selected_coupon["exclusive"] else normal_amount
    )
    coupon_valid, coupon_skip_reason = validate_coupon(
        selected_coupon, booking, amount_to_validate, today
    )

    if not coupon_valid:
        return (
            normal_amount,
            normal_coupon_applied,
            exclusive_candidate,
            coupon_skip_reason,
        )

    coupon_skip_reason = None

    if selected_coupon["exclusive"]:
        amount, coupon_discount = apply_coupon(
            subtotal, selected_coupon
        )
        exclusive_candidate = {
            "name": "exclusive_coupon",
            "amount": amount,
            "discounts": [],
            "coupon": {
                "code": selected_coupon["code"],
                "discount_amount": coupon_discount,
            },
        }
    else:
        normal_amount, coupon_discount = apply_coupon(
            normal_amount, selected_coupon
        )
        normal_coupon_applied = {
            "code": selected_coupon["code"],
            "discount_amount": coupon_discount,
        }

    return (
        normal_amount,
        normal_coupon_applied,
        exclusive_candidate,
        coupon_skip_reason,
    )


def _select_best_offer(candidates):
    return min(candidates, key=lambda candidate: candidate["amount"])


def calculate_quote(booking, config, today=None):
    """Calculate the complete travel booking price."""

    booking = validate_booking(booking)

    subtotal = calculate_subtotal(booking)

    discounts = config["discounts"]
    coupons = config["coupons"]
    gst_slabs = config["gst_slabs"]

    if today is None:
        today = datetime.now(IST).date()
    else:
        today = parse_date(today)

    # Find eligible discounts.
    eligible, skipped = get_eligible_discounts(
        discounts, booking
    )

    normal_discounts = [
        item for item in eligible
        if not item["exclusive"]
    ]

    exclusive_discounts = [
        item for item in eligible
        if item["exclusive"]
    ]

    requested_code, selected_coupon, coupon_skip_reason = (
        _find_requested_coupon(coupons, booking)
    )

    # Apply normal stacked discounts.
    normal_amount, normal_applied = apply_discount_list(
        subtotal, normal_discounts
    )

    (
        normal_amount,
        normal_coupon_applied,
        exclusive_coupon_candidate,
        coupon_skip_reason,
    ) = _price_coupon_option(
        selected_coupon, booking, normal_amount, subtotal, today,
        coupon_skip_reason,
    )

    # Build pricing candidates.
    candidates = [{
        "name": "stacked",
        "amount": normal_amount,
        "discounts": normal_applied,
        "coupon": normal_coupon_applied,
    }]

    # Compare each exclusive discount individually.
    for discount in exclusive_discounts:

        amount, discount_amount = apply_discount(
            subtotal, discount
        )

        candidates.append({
            "name": discount["id"],
            "amount": amount,
            "discounts": [{
                "id": discount["id"],
                "type": discount["type"],
                "value": discount["value"],
                "discount_amount": discount_amount,
                "remaining_amount": amount,
            }],
            "coupon": None,
        })

    if exclusive_coupon_candidate is not None:
        candidates.append(exclusive_coupon_candidate)

    # Lowest taxable amount wins.
    # Stacked discounts win ties because they are first.
    best = _select_best_offer(candidates)

    # Report eligible but unused discounts.
    applied_ids = {
        item["id"] for item in best["discounts"]
    }

    for discount in eligible:
        if discount["id"] not in applied_ids:
            skipped.append({
                "id": discount["id"],
                "reason": (
                    "Not selected because another offer gave "
                    "a lower price or was preferred in a tie"
                ),
            })

    # Report coupon status.
    if selected_coupon is not None:

        if best["coupon"] is None:
            skipped.append({
                "id": selected_coupon["code"],
                "reason": coupon_skip_reason or (
                    "Not selected because an exclusive offer "
                    "cannot be combined with other offers"
                ),
            })

    elif requested_code and coupon_skip_reason:

        skipped.append({
            "id": requested_code,
            "reason": coupon_skip_reason,
        })

    # Calculate GST.
    taxable_amount = round_money(best["amount"])

    gst_amount, gst_rate = calculate_gst(
        taxable_amount, gst_slabs
    )

    total = round_money(taxable_amount + gst_amount)

    return {
        "subtotal": subtotal,
        "applied_discounts": best["discounts"],
        "applied_coupon": best["coupon"],
        "skipped_rules": skipped,
        "taxable_amount": taxable_amount,
        "gst_rate": gst_rate,
        "gst": gst_amount,
        "total": total,
    }
