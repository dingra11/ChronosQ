# ChronosQ

**v1.1 — redesigned research terminal.** IBM Plex Sans and DM Mono are locally bundled with their OFL licenses; the interface uses a light data workspace, dark configuration rail, quote strip, linked replay chart/order book, frame playback, research sections, and responsive layout.
**Deterministic market replay and quantitative execution research.**

A research engineering project implementing a C++20 price-time FIFO matching core, independent Python reference model, configurable synthetic order flow, passive execution shadow simulation, and a responsive research dashboard. It does not connect to a broker, send orders, or claim predictive trading performance.

## Interface preview

![ChronosQ market replay workspace showing an active order book, bid/ask chart and research configuration](docs/interface.webp)

*Actual local application screenshot contributed by the project owner. The feed is synthetic; performance metrics shown are specific to that run and machine.*

## Quick start (macOS or Linux)

Requirements: Python 3.10+, a C++20 compiler (`g++` or `clang++`), and make. On macOS install Xcode Command Line Tools (`xcode-select --install`) if required.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
make
make test
./scripts/run.sh
```

Open **http://localhost:8765**. API documentation: **http://localhost:8765/docs**. For the HTTP smoke test, leave the server running in one terminal and execute `python scripts/smoke.py` in another. The optional Node 18+ contract test is `node scripts/ui_smoke.cjs` (runs against the server; stubs the canvas and DOM, not a browser-layout check). Override `PORT` and `CHRONOSQ_URL` if necessary.

## Architecture

```
Synthetic / uploaded CSV
         |
         +--> C++20 matching engine --> replay snapshots / trades / metrics
         |          |
         |     SPSC benchmark
         |
         +--> Python FIFO reference --> exact parity checks
         |             |
         |      passive shadow simulation
         |      latency jitter + queue stress
         |
    FastAPI service --> dashboard / JSON export / API
```

### C++ engine
- Integer tick prices and quantities; price-time FIFO with ordered price maps, list-backed queues and indexed order IDs.
- Add and full cancel messages, crossing limit orders, partial fills, maker-price execution, sequence/time validation, gap counting and rejected event counters.
- Book invariants and deterministic FNV-1a digest of resting orders. Trades and digest are checked against the Python reference.
- Bounded cache-line-aligned SPSC ring using acquire/release atomics; serial versus producer/consumer pipeline benchmark with identical final state, trade count and volume. It is a benchmark, not the main replay path. Two threads may be slower than the serial baseline.
- Per-event apply latency (p50/p99/p99.9), throughput estimate, and sampled depth.

### Quantitative research
- Independent reference model intentionally uses a simple algorithm rather than sharing optimized C++ internals.
- Synthetic orders/cancels with exponential interarrival times, price wandering, and configurable balanced/volatile/thin regimes; not calibrated market data.
- Passive shadow orders placed at decision time plus simulated communication latency, behind all visible FIFO orders at arrival. Observed cancellations and executions advance the visible queue; a trade at or through the limit after the queue clears is a hypothetical execution opportunity.
- A marketable-at-arrival probe is rejected rather than simulated as an aggressive order. Probes do not alter replay events or book state.
- Monte Carlo samples arrival-latency jitter only; conditional fill ratios are not forward-looking market probabilities.
- Queue stress adds 0, Q or 2Q hypothetical units ahead, producing sensitivity to extra queue depth. It does not estimate hidden orders from data.
- Randomized C++/Python parity, deterministic replay, hand-built FIFO and cancel fixture tests.

## Feed schema

```csv
ts_ns,seq,type,side,id,price,qty
0,1,A,S,1,101,10
1000,2,A,S,2,101,8
2000,3,A,B,3,101,12
3000,4,C,S,2,0,0
```

- `ts_ns`: nonnegative event timestamp in integer nanoseconds; nondecreasing.
- `seq`: positive strictly increasing sequence; gaps detected but not repaired. Equal timestamps are ordered by sequence.
- `type`: A adds a crossing or resting limit order; C cancels the entire remaining order.
- `side`: B (buy) or S (sell); ignored for cancel.
- `id`: positive ID unique among active orders. `price` and `qty`: positive integer ticks and units for A.
- Cancellation targets an active order ID; unknown IDs and invalid adds are rejected.
- Not a raw exchange-specific format (e.g. ITCH) and not suitable for L2 snapshots without an explicit conversion/model. For raw exchange data, implement a licensed feed adapter respecting message semantics, including separate executions and modifications. The bundled sample is generated, not historical.

## CLI

```bash
./build/chronosq selftest
./build/chronosq replay data/sample.csv 50 > replay.json
./build/chronosq bench 100000
python scripts/benchmark.py --events 100000 --repeats 5
```

The benchmark JSON records host/compiler details, samples, medians and correctness checks. `docs/benchmark.json` is one actual local run; repeat on your own hardware. Core apply timing excludes data decoding, HTTP, serialization, and network. The pipeline benchmark includes thread startup/handoff. Do not claim exchange-grade latency or compare these timings directly to production HFT.

## API

| Endpoint | Purpose |
|---|---|
| GET /health | Engine binary availability |
| GET /api/sample?count=1000&seed=42 | Synthetic CSV feed |
| POST /api/replay | Run replay, reference validation and execution experiments |
| GET /api/benchmark?count=100000 | Serial and SPSC benchmark |
| GET /docs | Interactive OpenAPI |
 
```bash
curl -X POST http://localhost:8765/api/replay \
  -H 'Content-Type: application/json' \
  -d '{"count":3000,"seed":42,"regime":"balanced","side":"B","qty":12,"latencies_us":[0,25,100,250,500],"trials":16}'
```

POST supports a CSV string in `csv` (maximum 10,000 events and 2 MB of text), an optional integer-tick `limit`, and optional `decision_ns`. By default the decision is at the 20% event index, and limit uses the same-side best as of decision. JSON returns sampled book snapshots, metrics, validation, scenarios, queue stress, Monte Carlo samples, and the last 100 trades. The CLI preserves the full trade list.

## Docker / deployment

```bash
docker compose up --build
# http://localhost:8765
```

Or push the source to a new GitHub repository and connect it to a Render Docker web service using the root Dockerfile (or import the provided `render.yaml` blueprint). Configure the service to use the platform's PORT variable and health endpoint `/health`. Replace the suggested free plan with an available plan if needed. Deploy from the repo root. GitHub Actions builds and tests on every push/PR.

**Deployment status:** code and HTTP integration tested locally; Docker image build and public Render deployment require a Docker-capable host and the owner's hosting account. No public URL is asserted. The API is a bounded research demo, not a hardened multi-tenant production service. Before public traffic, add host-level rate limits, authentication if private, request size limits at the gateway, monitoring and resource budgeting. No external market data credentials needed for synthetic runs.

## Limitations / honest CV claims

This is an educational research v1: no live exchange, real market feed adapter, partial cancellation/amend events, hidden-liquidity inference, market-impact response model or performance claims extrapolated to HFT production. `std::map` and `std::list` allocate; no custom arena/SIMD acceleration claimed. Digest is a deterministic state checksum, not cryptographic proof. Benchmark results are host-dependent. Shadow results are counterfactual scenarios under an unchanged observed stream, not realized P&L. For a research claim about real markets, add licensed historical message data, empirical fill labels, an out-of-sample evaluation, and calibration.

Suggested CV bullet (after you review, run and understand the code):
- Developed a deterministic C++20 order-book replay engine with FIFO matching and bounded SPSC pipeline; validated output against independent Python reference across seeded scenarios.
- Built latency-aware passive shadow execution and queue-depth sensitivity experiments with reproducible measurements.
- Report your own p99 and events/s measured on documented hardware; specify what is timed.
