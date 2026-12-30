# Config-Driven Pricing Engine: Travel

A Python pricing engine for a boutique travel agency that sells group tours. It applies stacked discounts, coupons and GST slabs defined in a JSON file.

## Features

- Percentage and flat discounts, stacked in priority order
- Exclusive discounts and coupons
- Coupon validity dates, minimum amount and usage limit
- Configurable GST slabs
- Exact money arithmetic with `Decimal`
- India locale: ₹ with lakh/crore grouping, DD/MM/YYYY dates, IST
- Validation with clear error messages

## Requirements

Python 3.10 or newer. No external packages are needed.

## Setup

```
git clone https://github.com/Vishnu-khunt/travel-pricing-engine.git
cd travel-pricing-engine
```

## Run the demo

```
python main.py
```

`main.py` prices a fixed sample booking: ₹12,500 per person, 4 travellers, booked 01/01/2026, travelling 15/02/2026, coupon `TRAVEL10`.

| Description | Amount |
|---|---|
| Subtotal | ₹50,000.00 |
| Early bird discount (10%) | -₹5,000.00 |
| Group discount (5%) | -₹2,250.00 |
| Coupon TRAVEL10 (10%) | -₹4,275.00 |
| Taxable amount | ₹38,475.00 |
| GST (12%) | ₹4,617.00 |
| **Final total** | **₹43,092.00** |

`special_offer` is skipped because the stacked offers give a lower price.

## Configuration

Rules are in `config/pricing_rules.json`. Money and rates are written as strings.

A discount rule:

```json
{"id": "group_discount", "type": "percent", "value": "5", "priority": 2,
 "exclusive": false, "conditions": {"min_travellers": 4}}
```

| Section | Fields |
|---|---|
| `discounts` | `id`, `type` (percent/flat), `value`, `priority` (lower applies first), `exclusive`, `conditions` |
| `coupons` | `code`, `type`, `value`, `exclusive`, `valid_from`, `valid_to`, `min_amount`, `usage_limit`, `used_count` |
| `gst_slabs` | `min_amount`, `max_amount` (`null` for the last slab), `rate` |

Unknown keys in discounts, coupons or GST slabs are rejected. Priority orders stacked discounts only; it has no effect on exclusive offers.

Supported conditions: `min_travellers`, `min_days_before_travel`, `travel_months`.

### Changing pricing rules

Edit the JSON file to add or change discounts, coupons or slabs. No code change is needed. A new kind of condition (for example, by destination) does need a code change.

The tests and the demo result above use the sample rules, so changing those rules can change expected values.

## Pricing logic

1. Validate the booking and calculate the subtotal.
2. Find eligible discounts and sort them by priority, then by id.
3. Apply non-exclusive discounts one after another, then a non-exclusive coupon.
4. Price each exclusive discount or coupon on its own.
5. Choose the lowest taxable amount. The stacked option wins ties.
6. Apply the matching GST slab and add GST.

GST slab minimums are exclusive and maximums inclusive; the first slab includes zero. Amounts are rounded to paise with `ROUND_HALF_UP`.

GST rates are illustrative only and are not tax advice.

## Limitations

- No interactive booking input.
- `used_count` is read but not updated after a booking.

## Tests

```
python -m unittest discover -s tests -v
```

78 tests cover money handling, configuration validation, discount and coupon rules, GST boundaries, priority, exclusivity, IST expiry and invalid JSON.

![Test report](test-results.png)

## Design

See [DESIGN.md](DESIGN.md).