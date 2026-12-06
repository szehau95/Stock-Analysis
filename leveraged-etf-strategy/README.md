# The leveraged ETF strategy: when to switch, and why

A plain-English edition of *20/30/50 across 26 years: every correction, action by action (2000–2026)*, dated 16 Nov 2026. It centres on v3, the leveraged-ETF part of the 20/30/50 plan, which moves between TQQQ, QQQ, cash and a PSQ hedge.

The rules, results, tables and action logs are the same as in the original. The explanations, the layout and every chart are new, and part 2 shows seven real moments since 2000 when v3 switched, with the market readings that triggered each switch.

| File | What it is |
|---|---|
| `index.html` | The guide. Open it in any browser. It has no scripts, and the charts are inline SVG. |
| `Leveraged-ETF-Strategy-Guide.pdf` | The same guide on A4 (74 pages), with every action log opened. |
| `v3-only/index.html` | A second, shorter guide on v3 alone, measured against buying and holding QQQ, QLD and TQQQ. |
| `v3-only/V3-Strategy-vs-QQQ-QLD-TQQQ.pdf` | The v3-only guide on A4 (67 pages), with every action log opened. |
| `build/` | The scripts and templates that make all four files. |

## What is in the guide

1. **The strategy in plain English**: the 20/30/50 plan, v3's rules, and how to place the trades.
2. **When to switch, and why**: seven dated examples from 2000 to 2026, each with the chart and readings behind the switch.
3. **Scorecard**: the worst falls, year-by-year returns, the post-2008 period, and every v3 trade.
4. **Every drill at a glance**: each re-entry since 2000 and how it ended.
5. **The sharpest moves**: the fastest falls and rallies across all drills.
6. **The eleven drills, action by action**: a chart, the reasons for each switch, and the full action log for every drill.
7. **What every drawdown has in common**: why to stick with the plan, a checklist, and data notes.

Everything is a backtest of one set of rules, written up for study. It is not a forecast and not personal financial advice.

## The v3-only guide

`v3-only/` leaves out the 20/30/50 plan, the gold and index sleeves and the TQQQ 2-close comparison. Its rules and every v3 number are the original's "100% v3". What is new is the yardstick: the same money put into QQQ (1×), QLD (2×) or TQQQ (3×) on the same day and held, with dividends reinvested and no trading costs or taxes. QLD before 21 Jun 2006 and TQQQ before 11 Feb 2010 are simulated from QQQ's daily moves, less fees and borrowing costs, tuned so the model ends where each real fund ends over the years it has existed.

It has six parts: the rules and the benchmarks, seven dated switches, a scorecard against the three funds, every drill at a glance, the eleven drills with fund values beside every action, and why to stick with v3.

## Rebuilding

The QQQ prices behind the charts are not stored here. Download them first:

```sh
cd build
python3 fetch_qqq.py      # QQQ daily prices and indicators -> data/qqq_ind.json
python3 build.py          # -> ../index.html
node render_pdf.js        # -> ../Leveraged-ETF-Strategy-Guide.pdf (needs Playwright with Chromium)
python3 fetch_benchmarks.py   # QQQ, QLD, TQQQ and T-bill prices -> data/bench_raw.json
python3 build_v3.py           # -> ../v3-only/index.html (add --facts to print the computed figures)
node render_pdf.js --v3       # -> ../v3-only/V3-Strategy-vs-QQQ-QLD-TQQQ.pdf
```

Both builders only use prices up to 17 Nov 2026, the original's last trading day, so a later download gives the same guides.

`data/drills.json` holds every action-log row of the original document. It was made from the original PDF, which is not in this repository:

```sh
python3 extract_tables.py original.pdf tables_raw.json   # needs pdfplumber
python3 data.py tables_raw.json data/drills.json
```

The page text is in `build/tpl/` (and `build/tpl_v3/` for the v3-only guide). The files are joined in name order, and each `{{name}}` is filled with a chart or table from `build.py` and `charts.py`.
