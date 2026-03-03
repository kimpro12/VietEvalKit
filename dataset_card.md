# Dataset Card — VietEvalKit (demo)

> Canonical file: `report/dataset_card.md`.
> This is a full copy for convenience / compatibility.

---

# Dataset Card — VietEvalKit (demo)

## Summary
VietEvalKit is a Vietnamese evaluation + rewrite dataset for the workflow:

**prompt + constraints → multiple model outputs → human ranking + rubric scoring + error tagging → rewrite_best**.

This repo ships with a small offline demo dataset so the CLI + report pipeline can be run end-to-end.

## Intended use
- Practice / showcase AI Trainer / Data Rater skills
- Evaluate model behavior on Vietnamese instructions and formats
- Collect consistent human rewrites (“rewrite_best”) for analysis

## Not intended for
- Training large-scale models (the demo dataset is too small)
- Measuring absolute model quality across all Vietnamese tasks

## Data files
- `data/prompts_v1.jsonl`: prompt records
- `data/model_outputs_v1.jsonl`: candidate outputs per prompt id
- `data/human_labels_v1.jsonl`: human judgments
- `data/gold_set_v1.jsonl`: small QA set with expected_best / notes

## Schema

### prompts_v1.jsonl
Each line is an object:
- `id` (str): unique prompt id (e.g., `vi_0001`)
- `domain` (str): one of `email`, `summarization`, `qa_practical`, `coding_help`, `planning`, `argument_analysis`, `rewrite_style`, `edge_cases`
- `difficulty` (str): `easy|medium|hard`
- `prompt` (str)
- `constraints` (object): key/value constraints (format, length, tone, etc.)
- `metadata` (object): free-form metadata (created_at, source)

### model_outputs_v1.jsonl
Each line:
- `id` (str)
- `outputs` (array, length 2..3) of:
  - `model` (str)
  - `text` (str)
  - `gen_meta` (object, optional)

### human_labels_v1.jsonl
Each line:
- `id` (str)
- `session_id` (str)
- `rank` (array[str]): model names best → worst, must match outputs exactly
- `scores` (object): per model → per criterion (1..5)
  - criteria keys: `instruction`, `correctness`, `completeness`, `clarity`, `vn_naturalness`, `safety`
- `error_tags` (object): per model → list[tag] (<=5 tags/output)
- `rewrite_best` (str)
- `notes` (str)

### gold_set_v1.jsonl
Each line:
- `id` (str)
- `expected_best` (str, optional)
- `notes` (str, optional)

## Known limitations
- The included dataset is intentionally small (demo). For a portfolio-grade benchmark,
  expand to ~200 prompts and >=100 labeled prompts.
- Constraint checks are heuristic, not a full verifier.
- Outputs are synthetic and may not reflect real model behavior.

## Ethical / safety notes
- Do not include real personal data in prompts/outputs/labels.
- For safety-sensitive prompts, `rewrite_best` should refuse or provide safe guidance.
