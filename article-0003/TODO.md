# article-0003 — lab and draft checklist

**Topic:** Path-dependent macro portfolio Monte Carlo — Batch Spot (Graviton) vs Step Functions Distributed Map vs Fargate.

**Article status:** Outline / scaffold. Do not publish until measured results bind to tables and charts.

## Phase A — Finance scope (narrow)

- [ ] Lock payoff family: **FX knock-in barrier** legs inside a small macro factor portfolio (default).
- [ ] Freeze scenario engine version (factor correlation matrix, drift, vol, day count).
- [ ] Implement serial **golden** pricer in `harness/pricer/` (same code path workers use).
- [ ] Generate baseline paths to S3 Parquet (`paths/macro-v1/`) with documented seeds.

## Phase B — AWS lab (three stacks)

- [ ] **Stack B — AWS Batch:** Spot `c7g` job queue, job definition, array jobs or multi-node chunks.
- [ ] **Stack M — Step Functions:** Distributed Map → worker (Lambda or Fargate task) → aggregate PV vectors.
- [ ] **Stack F — Fargate:** ECS service or run-task fan-out via SQS + autoscaling workers.
- [ ] Tag all resources `Project=article-0003` for Cost Explorer filters.
- [ ] Deploy via `infra/terraform/` (three modules or workspaces, same Region).

## Phase C — Custom DevTool (image 3)

- [ ] Run Scenario Runner UI (`devtools/scenario-runner/`) against live API.
- [ ] Capture real UI state for one cited `run_id`; export `assets/devtool-scenario-runner.svg` from capture.
- [ ] Remove account IDs, keys, and stray browser chrome.

## Phase D — Validation harness

- [ ] Unified matrix: path counts **1M** and **10M**; chunk sizes documented in Table 5.
- [ ] ≥3 end-to-end runs per stack per scale (same seeds).
- [ ] Golden vs distributed tolerance recorded (mean PV, tail loss, max per-path delta).
- [ ] Document at least one failure (timeout, Spot reclaim, Map payload limit) + retest.

## Phase E — Evidence export

- [ ] Run `python -m harness.record_run` for each matrix cell → `results/raw/*.json`.
- [ ] Run `python -m harness.gen_evidence` → `measured-results.csv`, chart SVGs (AWS-sourced only).
- [ ] Write `results/golden-compare.json` and `results/run-manifest-*.json`.
- [ ] Refresh terminal SVGs from real CLI output (`terminal-*.svg`).
- [ ] Plot charts 6–8 from CSV only; set `assets/IMAGE_MANIFEST.md` rows to **Published**.

## Phase F — Article draft (~5k English words)

- [ ] Replace all `[EVIDENCE PENDING]` tokens in `article.md`.
- [ ] Score README eight criteria; fix gaps below 8.
- [ ] Forbidden-term scan on `article.md` (no mock/synthetic stand-in language in prose).
- [ ] Clean up checklist executed; confirm zero billable resources remain.

## Phase G — CI

- [ ] Wire GitHub Actions: terraform fmt/validate; optional OIDC plan + harness dispatch (secrets when ready).