# Design Note: Config-Driven Travel Pricing Engine

## 1. Data model
Rules live in `config/pricing_rules.json`. Money and rates are strings, read as `Decimal`.

| Object | Fields |
|---|---|
| Booking | price_per_person, travellers, booking_date, travel_date, coupon_code (optional) |
| Discount | id, type (percent/flat), value, priority, exclusive, conditions |
| Coupon | code, type, value, exclusive, valid_from, valid_to, min_amount, usage_limit, used_count |
| GST slab | min_amount, max_amount (null = no limit), rate |
| Quote | subtotal, applied discounts, skipped rules with reasons, taxable, gst, total |

Supported conditions: `min_travellers`, `min_days_before_travel`, `travel_months`.

## 2. Key algorithms
1. Load the JSON and validate all of it before pricing. Fail with a clear message.
2. Subtotal = price_per_person x travellers.
3. Keep discounts whose conditions match.
4. Sort non-exclusive discounts by priority (1 applies first), then by id to break ties. Priority has no effect on exclusive offers.
5. Exclusivity: an exclusive offer is never combined. Price the booking once with all non-exclusive offers stacked, and once with each eligible exclusive offer alone. Pick the lowest taxable amount. On a tie, pick the stacked option.
6. Discounts apply sequentially to the running amount. The coupon applies after the discounts.
7. Round each discount to paise with ROUND_HALF_UP. Never go below zero.
8. GST: choose the slab by the taxable amount (min exclusive, max inclusive; the first slab includes zero). The rate applies to the whole taxable amount. Total = taxable + GST.

GST rates are illustrative only and are not tax advice.

Unknown keys in discount, coupon or GST slab objects are rejected during configuration validation.

## 3. India locale
- Display `₹1,00,000.00` (lakh/crore grouping).
- Dates are entered and shown as DD/MM/YYYY.
- "Today" is taken in Asia/Kolkata. A coupon is valid through the end of its `valid_to` date in IST.

## 4. Edge cases
| Case | Behaviour |
|---|---|
| Unknown, expired or not-yet-valid coupon | Price without it and report the reason |
| Minimum amount not met (checked on the amount after discounts) | Skip the coupon and report it |
| Usage limit reached | Skip the coupon and report it |
| Two exclusive offers | Only the one giving the lower price applies |
| Discount larger than the amount | Cap at the amount |
| No matching GST slab, or overlapping slabs | Configuration error |
| Invalid JSON, duplicate ids, negative values, percent over 100 | Configuration error |
| Zero price | Allowed, total is ₹0.00 |
| Zero or negative travellers, travel date before booking date | Booking error |

The engine only reads `used_count`. Updating it after a sale is outside this project.
