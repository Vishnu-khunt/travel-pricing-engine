
from datetime import datetime, date, timedelta, timezone

from .money import to_decimal, round_money, calculate_percentage


# Indian Standard Time (UTC + 5:30)
IST = timezone(timedelta(hours=5, minutes=30))


def check_discount_conditions(discount, booking):
    """Check whether a discount's booking conditions are satisfied."""
    conditions = discount.get("conditions", {})

    travellers = booking["travellers"]

    booking_date = booking["booking_date"]
    travel_date = booking["travel_date"]

    if isinstance(booking_date, str):
        booking_date = datetime.strptime(
            booking_date, "%d/%m/%Y"
        ).date()

    if isinstance(travel_date, str):
        travel_date = datetime.strptime(
            travel_date, "%d/%m/%Y"
        ).date()

    # Validate booking details
    if type(travellers) is not int or travellers < 1:
        raise ValueError(
            "Travellers must be a whole number, at least 1"
        )

    if travel_date < booking_date:
        raise ValueError(
            "Travel date cannot be before booking date"
        )

    days_before_travel = (travel_date - booking_date).days

    # Check minimum traveller requirement
    if travellers < conditions.get("min_travellers", 0):
        return False, "Minimum travellers requirement not met"

    # Check advance booking requirement
    if days_before_travel < conditions.get(
        "min_days_before_travel", 0
    ):
        return False, "Minimum advance booking requirement not met"

    # Check travel month requirement
    travel_months = conditions.get("travel_months")

    if travel_months and travel_date.month not in travel_months:
        return False, "Travel month condition not met"

    return True, "Eligible"


def apply_discount(amount, discount):
    """Apply a percentage or flat discount accurately."""
    amount = to_decimal(amount)
    value = to_decimal(discount["value"])

    if discount["type"] == "percent":
        discount_amount = calculate_percentage(amount, value)
    else:
        discount_amount = value

    # Round the discount before subtracting it
    discount_amount = round_money(min(amount, discount_amount))

    remaining_amount = round_money(amount - discount_amount)

    return remaining_amount, discount_amount


def get_eligible_discounts(discounts, booking):
    """Find eligible discounts and sort them by priority."""
    eligible = []
    skipped = []

    for discount in discounts:
        is_eligible, reason = check_discount_conditions(
            discount, booking
        )

        if is_eligible:
            eligible.append(discount)
        else:
            skipped.append({
                "id": discount["id"],
                "reason": reason
            })

    # Lower priority number means higher priority
    eligible.sort(
        key=lambda item: (item["priority"], item["id"])
    )

    return eligible, skipped


def validate_coupon(coupon, booking, amount, today=None):
    """Check whether a coupon can be applied using IST."""
    if today is None:
        today = datetime.now(IST).date()
    elif isinstance(today, datetime):
        # Convert timezone-aware datetime to IST
        today = today.astimezone(IST).date()

    if isinstance(today, str):
        today = datetime.strptime(
            today, "%d/%m/%Y"
        ).date()

    valid_from = datetime.strptime(
        coupon["valid_from"], "%d/%m/%Y"
    ).date()

    valid_to = datetime.strptime(
        coupon["valid_to"], "%d/%m/%Y"
    ).date()

    if today < valid_from:
        return False, "Coupon is not active yet"

    if today > valid_to:
        return False, "Coupon has expired"

    if coupon["used_count"] >= coupon["usage_limit"]:
        return False, "Coupon usage limit reached"

    if to_decimal(amount) < to_decimal(coupon["min_amount"]):
        return False, "Minimum coupon amount not reached"

    return True, "Coupon is valid"


def apply_coupon(amount, coupon):
    """Apply a coupon using the same accurate discount logic."""
    return apply_discount(amount, coupon)
