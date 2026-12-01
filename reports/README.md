# Reports

Curated write-ups of the study, in reading order. Numbers come from the scripts in `scripts/`; each report says
which ones. Figures live in `figures/`.

| Report | Question it answers |
|---|---|
| [`00-summary.md`](00-summary.md) | What did the study conclude, and what is the practical plan? |
| [`01-full-study.md`](01-full-study.md) | Do public Composer strategies survive realistic execution, tax and robustness tests? Which simple rules hold up, what do the 3x variants add, and do they end ahead of QQQ (telltale)? How should the sleeve be rebalanced? |
| [`02-blend4-optimization.md`](02-blend4-optimization.md) | Can Blend 4 be improved robustly? (No.) Can it be simplified into one rule set traded in TQQQ (M4UX)? |
| [`03-core-portfolio-m4ux.md`](03-core-portfolio-m4ux.md) | How large should an M4UX sleeve be next to a 55 GDE / 45 RSST core, and how should monthly contributions and transfers work? |
| [`04-brazilian-investor.md`](04-brazilian-investor.md) | What changes for someone contributing in BRL, and which Brazilian fixed income fits a third bucket? |
| [`05-daily-signal-validation.md`](05-daily-signal-validation.md) | Do the daily signal scripts (`m4ux_today`, `blend4_today`) reproduce the backtest, one session at a time and without look-ahead? |
| [`06-final-portfolio.md`](06-final-portfolio.md) | **Which portfolio was finally chosen?** 70% core (55 GDE / 45 RSST) + 30% M4UX, with its rules, the sweep from 0% to 100%, stress tests and optional bonds. |
| [`audit.md`](audit.md) | What did an independent technical audit find (bugs, biases, gaps), before the fixes that the current numbers include? |
