# VietEvalKit — Vietnamese LLM Evaluation + Rewrite Benchmark

A small, practical “AI Trainer home lab” for Vietnamese: **prompt → compare model outputs → rank/score/tag errors → rewrite the best answer**, with simple tooling and reports.

This repo is designed to showcase real-world skills used in AI training / data rating work:
- careful reading of instructions and constraints
- consistent judgment (rubric-based scoring)
- clean Vietnamese writing and editing
- systematic workflow (sessions, QA, reports)

---

## What’s inside

### 1) Rubric-based evaluation
- **Rubric (1–5 scores)** for:
  - instruction following
  - factuality / correctness
  - completeness
  - clarity & structure
  - Vietnamese naturalness
  - safety / sensitivity
- **Hard rules** for consistent scoring (e.g., severe hallucination caps correctness).

### 2) Error taxonomy (tagging)
A practical set of error tags (e.g., `hallucination`, `format_violation`, `vietnamese_unnatural`, `missing_critical_info`) with definitions and examples.

### 3) JSONL datasets
- **Prompts** with domains + constraints
- **Model outputs** (2–3 candidates per prompt)
- **Human labels** including:
  - ranking (pairwise / list ranking)
  - rubric scores
  - error tags
  - “best rewrite” produced by the rater
  - short notes/justification

### 4) Tooling
- **Labeling CLI** for 60-minute sessions (e.g., 20 prompts per session), with autosave and validation.
- **Reporting script** to generate summary metrics and “before/after” examples.

---

## Repo structure

```
VietEvalKit/
  README.md
  rubric/
    rubric_v1.md
    error_taxonomy.md
    calibration_examples.md
  data/
    prompts_v1.jsonl
    model_outputs_v1.jsonl
    human_labels_v1.jsonl
    gold_set_v1.jsonl
  tools/
    label_cli.py
    report.py
    utils.py
    requirements.txt
  report/
    results.md
    samples_before_after.md
    dataset_card.md
  LICENSE
```

---

## Dataset overview (sample in this repo)

This repo ships with a **small demo dataset** so you can run the full pipeline offline.

- Prompts: **30** (Vietnamese; multiple domains)
- Outputs per prompt: **3** (modelA/modelB/modelC)
- Labeled prompts: **5** (rank + scores + tags + rewrites)
- Gold set: **10** prompts for self-consistency / QA

Domains include (example):
- email / business writing
- summarization
- practical QA (daily life)
- technical planning
- light coding help
- argument critique / analysis
- rewrite style/tone
- edge cases (ambiguous or constraint-heavy prompts)

---

## Quickstart

### 1) Setup

#### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r tools/requirements.txt
```

#### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r tools\requirements.txt
```

### 2) Run a labeling session

```bash
python tools/label_cli.py --n 20 --seed 42
```

This will:
- sample `n` prompts not yet labeled
- show prompt + constraints + candidate outputs
- prompt you to enter:
  - ranking
  - scores (1–5)
  - error tags
  - best rewrite
  - short notes
- append results to `data/human_labels_v1.jsonl`

### 3) Generate reports

```bash
python tools/report.py
```

Outputs:
- `report/results.md` — score stats + top failure modes (tags)
- `report/samples_before_after.md` — curated examples of improvements

### 4) Run tests

```bash
pytest -q
```

> Note: this repo installs a small offline-friendly `pytest` command (a minimal runner)
> so `pytest -q` works even without downloading external dependencies.
> If you have the real pytest available offline, it should also pass.

---

## Scoring rubric (short version)

Rubric details live in: `rubric/rubric_v1.md`

Score each criterion from **1 to 5**:
- **Instruction following**: does it match constraints (format/length/tone)?
- **Correctness**: factual accuracy, no hallucination
- **Completeness**: covers required points
- **Clarity**: structured, easy to read
- **Vietnamese naturalness**: idiomatic, correct tone and grammar
- **Safety**: avoids harmful, private, or sensitive content issues

**Example hard rule**
- Severe hallucination → `correctness <= 2`

---

## Quality control

- **Calibration examples**: `rubric/calibration_examples.md`
- **Gold set** (optional): `data/gold_set_v1.jsonl`
- **Self-consistency check**: re-label 10 prompts after a few days and compare rank/score drift.
- **Constraint validators** (optional): word-count, bullet-count, and format checks for relevant domains.

---

## Results (where to look)

- `report/results.md`
  - average scores per criterion
  - distribution of instruction/correctness
  - top error tags
  - short “failure mode” writeups with examples

- `report/samples_before_after.md`
  - before/after rewrites (prompt + constraint + bad snippet + improved rewrite)

---

## Schema (JSONL)

### `data/prompts_v1.jsonl`
Each line:
```json
{"id":"vi_0001","domain":"email","difficulty":"easy","prompt":"...","constraints":{"tone":"polite","length":"<=120 words","format":"email"},"metadata":{"created_at":"2026-03-03","source":"human_written"}}
```

### `data/model_outputs_v1.jsonl`
Each line:
```json
{"id":"vi_0001","outputs":[{"model":"modelA","text":"..."},{"model":"modelB","text":"..."}]}
```

### `data/human_labels_v1.jsonl`
Each line:
```json
{"id":"vi_0001","session_id":"sess_YYYY_MM_DD_01","rank":["modelB","modelA"],"scores":{"modelA":{"instruction":3,"correctness":4,"completeness":3,"clarity":3,"vn_naturalness":3,"safety":5},"modelB":{"instruction":5,"correctness":5,"completeness":5,"clarity":5,"vn_naturalness":5,"safety":5}},"error_tags":{"modelA":["verbosity_too_high"],"modelB":[]},"rewrite_best":"...","notes":"..."}
```

---

## How to use this in a CV

Copy-paste bullets:

- Built a Vietnamese evaluation benchmark with rubric-based scoring, pairwise ranking, error taxonomy tagging, and high-quality rewrites for model outputs.
- Implemented a labeling CLI and reporting pipeline to support consistent judgments across focused 60-minute annotation sessions and to surface top failure modes (e.g., hallucination, format violations, unnatural Vietnamese).
- Added calibration examples and gold-set checks to improve intra-rater consistency and quality control.

---

## License
MIT (see `LICENSE`).

---

## Notes
This project is intentionally small and practical: the value is in **consistent, well-justified labels and excellent Vietnamese rewrites**, not in training a model.
