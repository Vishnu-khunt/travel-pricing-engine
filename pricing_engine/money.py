from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

PAISA = Decimal("0.01")


def to_decimal(value):
    """Convert a string, int or Decimal; reject anything unsafe."""
    if isinstance(value, (float, bool)):
        raise ValueError(f"Use a string, int or Decimal, not {value!r}")
    try:
        result = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"Invalid number: {value!r}") from None
    if not result.is_finite():
        raise ValueError(f"Number must be finite: {value!r}")
    return result


def round_money(amount):
    """Round to paise, with halves rounded up."""
    return to_decimal(amount).quantize(PAISA, rounding=ROUND_HALF_UP)


def calculate_percentage(amount, rate):
    """Calculate a percentage discount or tax."""
    return round_money(to_decimal(amount) * to_decimal(rate) / 100)


def apply_flat_discount(amount, discount):
    """Subtract a fixed discount without going below zero."""
    amount, discount = to_decimal(amount), to_decimal(discount)
    if discount < 0:
        raise ValueError("Discount cannot be negative")
    return round_money(max(Decimal("0"), amount - discount))


def format_inr(amount):
    """Format with Indian grouping, e.g. ₹1,00,000.00."""
    value = round_money(amount)
    sign = "-" if value < 0 else ""
    whole, paise = f"{abs(value):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return f"{sign}₹{','.join(groups + [tail])}.{paise}"