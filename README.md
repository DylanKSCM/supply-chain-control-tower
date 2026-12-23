# Supply Chain Control Tower

**One page a supply chain leader opens in the morning: what needs a decision today, what it's worth, and what happens if you wait.**

This project is being built in public, one working step at a time. The retailer, Example Outfitters, is made up, and so is every number.

| Step | What it adds | Status |
|---|---|---|
| 0.1 Data | 90 days of a made-up retailer, with planted problems and an answer key | **Done** |
| 0.2 Rules | Checks that find the problems, scored against the answer key | Next |
| 0.3 Page | The morning decision list, as a live demo | Planned |
| 0.4 AI | An assistant that explains each problem and drafts the next step | Planned |

## Why start with an answer key

Most dashboards can show you problems. Few can tell you how many they missed. Here the problems are planted, so every later step can be scored on what it catches, what it misses and how often it raises a false alarm.

## The company

40 stores in 8 districts, 120 products, and 90 days ending March 31, 2027. Each store carries 72 products, reorders once a week and receives the delivery within about a week.

## The planted problems

47 problems in the practice set:

| Problem | How many | Kinds |
|---|---|---|
| Missing shipment | 14 | Delivered but never received, stuck, returned to sender, partly received |
| Will run out before the next delivery | 20 | 10 can be fixed with a transfer from a nearby store, 10 need an order |
| Bad data | 13 | Stock that doesn't add up, a receipt entered twice, a late sales feed, an unknown product |

There are also **17 look-alikes**: things that look wrong but aren't. A box delivered yesterday isn't missing yet. A nearly empty shelf is fine if the delivery lands tomorrow. Flagging one of these is a false alarm.

### What counts as a problem

These cut-offs are choices, and a different business might pick others.

- **Missing shipment:** delivered at least 4 days ago and not received, no carrier movement for at least 6 days, returned to sender, or received with units missing.
- **Will run out:** expected to be at least 3 units short before the next delivery. Shipments in trouble don't count as a delivery. Discontinued products are left out.
- **Can be fixed with a transfer:** a store in the same district has at least 10 units more than 45 days of sales.

## Run it

Needs Python 3.9 or later. Nothing to install.

```
python data/generate.py          rebuild the practice set
python data/check.py             prove it adds up
python tests/test_check.py       damage it 15 ways and confirm the checker notices
```

To make a different company with different problems, for testing rules on data they weren't tuned to:

```
python data/generate.py --seed 2 --out holdout
python data/check.py holdout
```

## How the data is kept honest

- **The books balance.** For every store and product, opening stock plus receipts minus sales equals today's stock, except where a problem was planted.
- **The key is complete.** After planting, the generator works out from scratch what is truly wrong. If that differs from the key, it writes nothing.
- **A second opinion.** `check.py` shares no code with the generator and works only from the finished files.
- **It's repeatable.** The same seed gives byte-for-byte the same files.

## The files

In `data/practice`:

| File | One row per |
|---|---|
| `stores.csv`, `products.csv` | Store, product |
| `opening_stock.csv`, `stock_today.csv` | Store and product |
| `sales.csv` | Day, store and product with a sale |
| `orders.csv` | Product on an order, with the due date |
| `shipments.csv`, `shipment_lines.csv` | Shipment, and product in a shipment |
| `receipts.csv` | Product received |
| `answer_key.csv`, `look_alikes.csv` | Planted problem, planted look-alike |

The last two are for scoring only. Nothing that looks for problems may read them.

## Limits

- It's simpler than a real company: one delivery a week per store, steady demand apart from the planted jumps, and no seasons, promotions, returns or past transfers.
- Problems don't overlap much. Real ones pile up on each other.
- "Will run out" is judged on each store's true rate of sale, which the generator knows. Anything reading the files has to estimate it, so a perfect score isn't expected.
- Identical rebuilds were tested on Windows with Python 3.9, 3.13 and 3.14, not on a Mac or Linux.

---

*Built by Dylan Krpan. Everything here is made up.*
