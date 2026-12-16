# Research protocol: arrival latency and queue uncertainty

## Question
Under fixed synthetic event streams, how sensitive are passive shadow fills to arrival latency and additional assumed queue volume ahead?

## Procedure
1. Fix a seed, regime, count, side, decision event and quantity. Record the input CSV.
2. Validate full C++ trade sequence, final book digest and counts against independent Python FIFO matching.
3. Fix the same limit from the decision-time best. Replay scenarios with different arrival delays.
4. At arrival, record visible queue ahead; invalidate marketable-at-arrival cases. Later observed executions at or through the limit provide hypothetical fill opportunities only after volume ahead is removed.
5. Vary latency with seeded Gaussian jitter (clamped at zero); report conditional fraction of full fills and mean fill ratio. Do not label them population estimates of real market probabilities.
6. At the central latency, add 0, Q or 2Q assumed units ahead to stress the fill model. Repeat across different seeds/regimes and order quantities, retaining nonfills and marketable cases.
7. Benchmark C++ with serial and bounded SPSC runs on same generated workload. Preserve host/compiler, repeats, medians and tail latency (apply-only).
8. Report failure cases, assumptions, and benchmark conditions. No investment recommendation is implied.

## Extension
A future empirical study requires order-level feed events with actual execution/cancel semantics, license-compliant data, timestamp normalization, a calibration/train split and held-out fill labels. Compare predicted versus observed fills using Brier score, reliability curves and censored fill-time statistics. A full counterfactual engine would need a market-response model; unchanged historical replay does not measure market impact.
