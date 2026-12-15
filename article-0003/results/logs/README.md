# results/logs/

Paste **redacted** CLI and harness transcripts here after each run. Used by:

- `python -m harness.gen_evidence` → `assets/terminal-*.svg`
- `record_run --harness-log` → pointer in raw JSON

## Chunk JSONL format

File: `chunks_B_10000000_1.jsonl`

```json
{"chunk_id": 0, "wall_s": 42.318}
{"chunk_id": 1, "wall_s": 41.902, "error": false}
{"chunk_id": 2, "wall_s": 0.0, "error": true}
```

`wall_s` must come from worker timestamps written during the AWS job, not generated offline for publication.