# What's in the data

The made-up retailer behind the [control tower](../README.md), the problems planted in it and how the files are kept honest.

## The company

40 stores in 8 districts, 120 products, and 90 days ending March 31, 2027. Each store carries 72 products, reorders once a week and receives the delivery within about a week.

## The planted problems

47 problems in the practice set:

| Problem | How many | Kinds |
|---|---|---|
| Missing shipment | 14 | Delivered but never received, stuck, returned to sender, partly received |
| Will run out before the next delivery | 20 | 10 can be fixed with a transfer from a nearby store, 10 need an order |
| Bad data | 13 | Stock that doesn't add up, a receipt entered twice, a late sales feed, an unknown product |

There are also **23 look-alikes**: things that look wrong but aren't. A box delivered yesterday isn't missing yet. A nearly empty shelf is fine if the delivery lands tomorrow. One big sale isn't a trend. Flagging one of these is a false alarm.

### What counts as a problem

These cut-offs are choices, and a different business might pick others.

- **Missing shipment:** delivered at least 4 days ago and not received, no carrier movement for at least 6 days, returned to sender, or received with units missing.
- **Will run out:** expected to be at least 3 units short before the next delivery. Shipments in trouble don't count as a delivery. Discontinued products are left out.
- **Can be fixed with a transfer:** a store in the same district has at least 10 units more than 45 days of sales.

## How the data is kept honest

- **The books balance.** For every store and product, opening stock plus receipts minus sales equals today's stock, except where a problem was planted.
- **The key is complete.** After planting, the generator works out from scratch what is truly wrong. If that differs from the key, it writes nothing.
- **A second opinion.** `check.py` shares no code with the generator and works only from the finished files.
- **It's repeatable.** The same seed gives byte-for-byte the same files.

## The files

In `practice`:

| File | One row per |
|---|---|
| `stores.csv`, `products.csv` | Store, product |
| `opening_stock.csv`, `stock_today.csv` | Store and product |
| `sales.csv` | Day, store and product with a sale |
| `orders.csv` | Product on an order, with the due date |
| `shipments.csv`, `shipment_lines.csv` | Shipment, and product in a shipment |
| `receipts.csv` | Product received |
| `answer_key.csv`, `look_alikes.csv` | Planted problem, planted look-alike |

The last two are for scoring only. `tower/find.py` never opens them, and a test deletes them to prove it. The settings are in `tower/settings.json`.
