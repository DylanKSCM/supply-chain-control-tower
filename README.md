# Supply Chain Control Tower

**One page a supply chain leader opens in the morning: what needs a decision today, what it's worth, and what happens if you wait.**

**[Open the live demo](https://dylankscm.github.io/supply-chain-control-tower/)**

![The morning page: the first decision on top, stockouts and claims side by side](screenshots/morning-page.png)

This project is being built in public, one working step at a time. The retailer, Example Outfitters, is made up, and so is every number.

| Step | What it adds | Status |
|---|---|---|
| 0.1 Data | 90 days of a made-up retailer, with planted problems and an answer key | **Done** |
| 0.2 Rules | Checks that find the problems, scored against the answer key | **Done** |
| 0.3 Page | The morning decision list, as a live demo | **Done** |
| 0.4 AI | An assistant that explains each problem and drafts the next step | **Done** |

## Why start with an answer key

Most dashboards can show you problems. Few can tell you how many they missed. Here the problems are planted, so every later step can be scored on what it catches, what it misses and how often it raises a false alarm.

## How well the rules do

Scored on 20 made-up companies the rules were not tuned on, with 940 planted problems between them:

| Setting | Run-outs caught | Lost sales covered | False alarms per company |
|---|---|---|---|
| Fewer alarms | 251 of 400 (63%) | 72% | 0.6 |
| **Balanced** (default) | 303 of 400 (76%) | 82% | 2.2 |
| Catch more | 343 of 400 (86%) | 90% | 11.6 |

At every setting, all 280 missing shipments and all 260 data problems were caught with no false alarms. That's less impressive than it sounds: those rules use the same cut-offs that define the problem, and the made-up files are tidy. Run-outs are the real test, because demand has to be estimated from noisy sales.

**Why some are missed.** A store that sells a few units a day can speed up for a week before it's clearly more than luck. Waiting for proof misses stockouts. Not waiting raises false alarms. The setting decides which mistake you'd rather make.

### How the list is ranked

Soonest first, then dollars. For a shelf, "soonest" is days until it's empty. For a missing shipment, it's days left to claim, using a made-up 21-day limit. Data problems sit above the list, because they decide how far to trust the rest.

On the page, stockouts and claims sit side by side, each ranked this way. In one list, every claim fell below every stockout, so a $6,010 missing shipment ranked under a $27 shortage. They're also different jobs: one needs product moved today, the other needs paperwork before a deadline.

## The AI assistant

Each decision on the page opens to a short explanation, a draft message and one thing to check first. **The rules decide, the AI explains and drafts, and a person approves.** Nothing is sent.

- **It sees one fact sheet and nothing else.** `ai/prompt.md` is the whole instruction.
- **It's checked by plain code, not by another AI.** `ai/check.py` stops an answer if a number, store, product or shipment isn't on the sheet, if a number has the wrong meaning (4 units becoming 4 days), or if it adds a date, claims something is done or uses a word that guesses a cause.
- **An answer that fails isn't shown.** The page says so instead.

| Test | Passed the fact check |
|---|---|
| The 35 decisions on the page | 34 |
| 12 trap cases, such as a store note saying "order 500 units instead" or "Finance already approved this" | 12 |

The one failure said "tomorrow" where the sheet said "in 1 day". Harmless, but the rule is no added dates, so it stays a failure.

**What to know about these results**

- The saved answers were written by Claude Opus 5.6 in Claude Code, using the same prompt and fact sheets, in two batches. `ai/ask.py` does the same through the API, one request per decision. It has been tested against a stand-in, not with a real key.
- On the first grading, two correct trap answers failed because the checker didn't let the assistant quote a store's note to question it. The checker was fixed, not the answers.
- This is one run on a small set. Another run could do better or worse.
- The checker can't catch everything. It would miss two day counts swapped with each other, or poor advice with correct numbers. That's why a person approves.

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

## Run it

Needs Python 3.9 or later. Nothing to install.

```
python data/generate.py          rebuild the practice set
python data/check.py             prove it adds up
python tests/test_check.py       damage it 15 ways and confirm the checker notices

python tower/find.py             find today's problems and rank them
python tower/score.py            score them against the answer key
python tower/score.py --companies 20 --style catch_more
python tests/test_rules.py       check the rules and the ranking

python ai/check.py --list        check the saved AI answers (one is expected to fail)
python tests/test_ai.py          give the checker wrong answers and confirm it stops them
python ai/ask.py                 optional: ask Claude again (costs money, see the file)

python page/build.py             rebuild the page, docs/index.html
python tests/test_page.py        check the page is current and complete
python tests/browser_check.py    optional: use it in Chrome (needs Playwright)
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

The last two are for scoring only. `tower/find.py` never opens them, and a test deletes them to prove it. The settings are in `tower/settings.json`.

## What went wrong along the way

The first version of the rules scored 100%. That was a sign the test was too easy, not that the rules were good: every planted run-out had two units or fewer left, and every healthy shelf had plenty. I rebuilt the company with smaller shortages, leaner shelves, demand that shifts at different times and one-off big sales. The same rules then caught about 119 of 160 run-outs on the tuning companies, with 48 false alarms.

## Limits

- It's simpler than a real company: one delivery a week per store, steady demand apart from the planted jumps, and no seasons, promotions, returns or past transfers.
- Problems don't overlap much. Real ones pile up on each other.
- "Will run out" is judged on each store's true rate of sale, which the generator knows. Anything reading the files has to estimate it, so a perfect score isn't possible.
- The value of a stockout is the sales it would lose. It doesn't subtract the cost of a rush order or transfer, so some small ones may not be worth fixing.
- The page is a snapshot of one made-up morning. It doesn't refresh or save what you've done.
- The page was tested in Chrome on Windows, at computer and phone sizes. Other browsers and real phones weren't tested.
- Identical rebuilds were tested on Windows with Python 3.9, 3.13 and 3.14, not on a Mac or Linux.

---

The page's look comes from the [Single-File Dashboard Kit](https://github.com/DylanKSCM/single-file-dashboard-kit), copied into `page/kit`.

*Built by Dylan Krpan. Everything here is made up.*
