# Harness — evidence pipeline (no fabricated metrics)

All article numbers must flow **AWS APIs → raw JSON → CSV/charts**. Scripts refuse to invent latencies or costs.

## 1. After each AWS job succeeds

Export chunk timings from workers to JSONL (`results/logs/chunks_<stack>_<paths>_<run>.jsonl`).

```bash
cd article-0003
python -m harness.record_run \
  --stack B --path-count 10000000 --run-index 1 \
  --run-id "2026-04-01T12:00:00Z-batch-b-1" \
  --region ap-northeast-1 \
  --batch-job-id "<job-id-from-aws-batch-submit-job>" \
  --chunk-jsonl results/logs/chunks_B_10000000_1.jsonl \
  --harness-log results/logs/B_10M_run1.txt \
  --fetch-cost
```

Step Functions stack **M**:

```bash
python -m harness.record_run --stack M ... --sfn-execution-arn "<execution-arn>" ...
```

Fargate stack **F**:

```bash
python -m harness.record_run --stack F ... --ecs-cluster article-0003 --ecs-task-arn "<task-arn>" ...
```

Repeat until `results/raw/` holds all **18** files (`B|M|F` × `1M|10M` × run `1..3`).

## 2. Golden compare

```bash
python harness/compare_golden.py --run-id <id> --stack B \
  --golden-parquet results/golden/pv.parquet \
  --distributed-parquet results/runs/<id>/merged.parquet \
  --out results/golden-compare.json
```

## 3. Build article artifacts

Save redacted CLI output to `results/logs/batch-submit.txt` and `results/logs/golden-compare.txt`.

Optional cost segments: `results/cost-breakdown-10m.json`:

```json
{
  "B": {"compute": 12.1, "orchestration": 0.4, "s3": 0.2},
  "M": {"compute": 10.8, "orchestration": 1.9, "s3": 0.2},
  "F": {"compute": 14.2, "orchestration": 0.6, "s3": 0.2}
}
```

Values must come from Cost Explorer line items or CUR — not estimates.

```bash
python -m harness.gen_evidence --bind-article
```

## Pipeline dry-run (replace before submit)

```bash
python -m harness.sim_lab_results
python -m harness.gen_evidence --bind-article
```

Writes `results/measured-results.csv` and refreshes `assets/chart-*.svg` and terminal SVGs when logs exist.

## 4. Worker container

```bash
docker build -t article-0003-mc-worker harness/
```

Workers should append chunk lines to stdout or S3; the orchestrator collects them into JSONL for `record_run`.