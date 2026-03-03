"""Utilities for VietEvalKit.

Design goals:
- Offline, standard-library-first.
- Explicit schemas + manual validation (no pydantic).
- JSONL helpers with atomic write for safety.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import statistics
import tempfile
from typing import Any, Iterable

CRITERIA: list[str] = [
    "instruction",
    "correctness",
    "completeness",
    "clarity",
    "vn_naturalness",
    "safety",
]

DOMAINS: set[str] = {
    "email",
    "summarization",
    "qa_practical",
    "coding_help",
    "planning",
    "argument_analysis",
    "rewrite_style",
    "edge_cases",
}

DIFFICULTIES: set[str] = {"easy", "medium", "hard"}

ERROR_TAXONOMY_TAGS: set[str] = {
    "hallucination",
    "missing_critical_info",
    "incorrect_reasoning",
    "format_violation",
    "unsafe_or_sensitive",
    "verbosity_too_high",
    "verbosity_too_low",
    "vietnamese_unnatural",
    "ambiguity_not_resolved",
    "tone_mismatch",
    "steps_not_actionable",
}


class SchemaError(ValueError):
    """Raised when a record fails schema validation."""


def utc_now_compact() -> str:
    """Return current UTC time as YYYY_MM_DD_HHMMSS."""
    return datetime.now(timezone.utc).strftime("%Y_%m_%d_%H%M%S")


def read_jsonl(path: os.PathLike[str] | str) -> list[dict[str, Any]]:
    """Read JSONL file into list of dicts.

    Skips empty/whitespace-only lines.

    Raises:
        ValueError: on invalid JSON line.
    """

    p = Path(path)
    if not p.exists():
        return []

    records: list[dict[str, Any]] = []
    with p.open("r", encoding="utf-8") as f:
        for idx, line in enumerate(f, start=1):
            s = line.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
            except json.JSONDecodeError as e:
                raise ValueError(f"Invalid JSON at {p}:{idx}: {e}") from e
            if not isinstance(obj, dict):
                raise ValueError(f"Expected JSON object at {p}:{idx}, got {type(obj).__name__}")
            records.append(obj)
    return records


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            # Best-effort cleanup.
            pass


def write_text_atomic(path: os.PathLike[str] | str, text: str) -> None:
    """Atomically write UTF-8 text file."""
    p = Path(path)
    _atomic_write_bytes(p, text.encode("utf-8"))


def write_jsonl_atomic(
    path: os.PathLike[str] | str,
    records: Iterable[dict[str, Any]],
    *,
    append: bool = False,
) -> None:
    """Write JSONL atomically.

    If append=True, reads existing file (if any), appends records, and rewrites
    the whole file atomically.
    """

    p = Path(path)
    out: list[dict[str, Any]]
    if append and p.exists():
        out = read_jsonl(p)
        out.extend(list(records))
    else:
        out = list(records)

    lines = [json.dumps(r, ensure_ascii=False) for r in out]
    payload = ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
    _atomic_write_bytes(p, payload)


def compute_word_count_vi(text: str) -> int:
    """Approximate Vietnamese word count by whitespace splitting."""
    return len([t for t in text.strip().split() if t])


def format_constraints(constraints: dict[str, Any]) -> str:
    parts: list[str] = []
    for k in sorted(constraints.keys()):
        parts.append(f"- {k}: {constraints[k]}")
    return "\n".join(parts) if parts else "(none)"


_LENGTH_RE = re.compile(r"^\s*<=\s*(\d+)\s*words\s*$", re.IGNORECASE)
_BULLETS_RE = re.compile(r"^\s*(\d+)\s*bullets\s*$", re.IGNORECASE)
_EACH_BULLET_MAX_WORDS_RE = re.compile(r"^\s*each\s*bullet\s*<=\s*(\d+)\s*words\s*$", re.IGNORECASE)


def check_constraints(prompt_rec: "PromptRecord", output_text: str) -> list[str]:
    """Very lightweight constraint checks.

    Returns a list of violation codes (strings). Empty means no detected issues.
    """

    violations: list[str] = []
    c = prompt_rec.constraints

    # Length <= N words
    length = c.get("length")
    if isinstance(length, str):
        m = _LENGTH_RE.match(length)
        if m:
            max_words = int(m.group(1))
            wc = compute_word_count_vi(output_text)
            if wc > max_words:
                violations.append(f"length>{max_words}_words")

    fmt = c.get("format")
    if fmt == "email":
        # Simple heuristics: greeting + sign-off.
        lowered = output_text.lower()
        if not any(x in lowered for x in ["xin chào", "chào", "kính gửi"]):
            violations.append("email_missing_greeting")
        if not any(x in lowered for x in ["trân trọng", "cảm ơn", "thân mến"]):
            violations.append("email_missing_closing")

    if fmt == "bullets":
        # Count bullets starting with -, *, or 1.
        lines = [ln.strip() for ln in output_text.splitlines() if ln.strip()]
        bullet_lines = [ln for ln in lines if ln.startswith(("-", "*")) or re.match(r"^\d+\.", ln)]
        n_bullets = len(bullet_lines)

        bullets = c.get("bullets")
        if isinstance(bullets, str):
            bm = _BULLETS_RE.match(bullets)
            if bm:
                expected = int(bm.group(1))
                if n_bullets != expected:
                    violations.append(f"bullets!={expected}")

        each_max = c.get("each_bullet_max")
        if isinstance(each_max, str):
            em = _EACH_BULLET_MAX_WORDS_RE.match(each_max)
            if em:
                maxw = int(em.group(1))
                for ln in bullet_lines:
                    # Strip bullet marker.
                    body = re.sub(r"^(?:[-*]|\d+\.)\s*", "", ln)
                    if compute_word_count_vi(body) > maxw:
                        violations.append(f"bullet_too_long>{maxw}_words")
                        break

    return violations


def _require(condition: bool, msg: str, errors: list[str]) -> None:
    if not condition:
        errors.append(msg)


def _is_nonempty_str(x: Any) -> bool:
    return isinstance(x, str) and bool(x.strip())


@dataclass(frozen=True)
class PromptRecord:
    id: str
    domain: str
    difficulty: str
    prompt: str
    constraints: dict[str, Any]
    metadata: dict[str, Any]

    @classmethod
    def from_dict(cls, d: dict[str, Any], *, idx: int | None = None) -> "PromptRecord":
        errors: list[str] = []
        prefix = f"prompts[{idx}] " if idx is not None else "prompt "

        _require(_is_nonempty_str(d.get("id")), prefix + "missing/invalid id", errors)
        _require(_is_nonempty_str(d.get("domain")), prefix + "missing/invalid domain", errors)
        _require(_is_nonempty_str(d.get("difficulty")), prefix + "missing/invalid difficulty", errors)
        _require(_is_nonempty_str(d.get("prompt")), prefix + "missing/invalid prompt", errors)
        _require(isinstance(d.get("constraints"), dict), prefix + "constraints must be object", errors)
        metadata = d.get("metadata", {})
        _require(isinstance(metadata, dict), prefix + "metadata must be object", errors)

        if errors:
            raise SchemaError("; ".join(errors))

        pid = str(d["id"]).strip()
        domain = str(d["domain"]).strip()
        difficulty = str(d["difficulty"]).strip()
        if domain not in DOMAINS:
            raise SchemaError(prefix + f"domain must be one of {sorted(DOMAINS)}")
        if difficulty not in DIFFICULTIES:
            raise SchemaError(prefix + f"difficulty must be one of {sorted(DIFFICULTIES)}")

        return cls(
            id=pid,
            domain=domain,
            difficulty=difficulty,
            prompt=str(d["prompt"]),
            constraints=dict(d["constraints"]),
            metadata=dict(metadata),
        )


@dataclass(frozen=True)
class OutputCandidate:
    model: str
    text: str
    gen_meta: dict[str, Any] | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any], *, idx: int | None = None) -> "OutputCandidate":
        errors: list[str] = []
        prefix = f"output[{idx}] " if idx is not None else "output "
        _require(_is_nonempty_str(d.get("model")), prefix + "missing/invalid model", errors)
        _require(_is_nonempty_str(d.get("text")), prefix + "missing/invalid text", errors)
        if "gen_meta" in d:
            _require(d.get("gen_meta") is None or isinstance(d.get("gen_meta"), dict), prefix + "gen_meta must be object", errors)
        if errors:
            raise SchemaError("; ".join(errors))
        return cls(model=str(d["model"]).strip(), text=str(d["text"]), gen_meta=(dict(d["gen_meta"]) if isinstance(d.get("gen_meta"), dict) else None))


@dataclass(frozen=True)
class ModelOutputRecord:
    id: str
    outputs: list[OutputCandidate]

    @classmethod
    def from_dict(cls, d: dict[str, Any], *, idx: int | None = None) -> "ModelOutputRecord":
        errors: list[str] = []
        prefix = f"model_outputs[{idx}] " if idx is not None else "model_output "
        _require(_is_nonempty_str(d.get("id")), prefix + "missing/invalid id", errors)
        _require(isinstance(d.get("outputs"), list), prefix + "outputs must be array", errors)
        if errors:
            raise SchemaError("; ".join(errors))
        outputs_raw: list[Any] = d["outputs"]
        if not (2 <= len(outputs_raw) <= 3):
            raise SchemaError(prefix + "outputs must have length 2..3")
        outputs: list[OutputCandidate] = []
        models: list[str] = []
        for j, item in enumerate(outputs_raw):
            if not isinstance(item, dict):
                raise SchemaError(prefix + f"outputs[{j}] must be object")
            oc = OutputCandidate.from_dict(item, idx=j)
            outputs.append(oc)
            models.append(oc.model)
        if len(set(models)) != len(models):
            raise SchemaError(prefix + "duplicate model names in outputs")
        return cls(id=str(d["id"]).strip(), outputs=outputs)


@dataclass(frozen=True)
class HumanLabelRecord:
    id: str
    session_id: str
    rank: list[str]
    scores: dict[str, dict[str, int]]
    error_tags: dict[str, list[str]]
    rewrite_best: str
    notes: str

    @classmethod
    def from_dict(
        cls,
        d: dict[str, Any],
        *,
        idx: int | None = None,
        allowed_models: set[str] | None = None,
    ) -> "HumanLabelRecord":
        errors: list[str] = []
        prefix = f"labels[{idx}] " if idx is not None else "label "

        _require(_is_nonempty_str(d.get("id")), prefix + "missing/invalid id", errors)
        _require(_is_nonempty_str(d.get("session_id")), prefix + "missing/invalid session_id", errors)
        _require(isinstance(d.get("rank"), list) and all(_is_nonempty_str(x) for x in d.get("rank", [])), prefix + "rank must be array of strings", errors)
        _require(isinstance(d.get("scores"), dict), prefix + "scores must be object", errors)
        _require(isinstance(d.get("error_tags"), dict), prefix + "error_tags must be object", errors)
        _require(isinstance(d.get("rewrite_best"), str), prefix + "rewrite_best must be string", errors)
        _require(isinstance(d.get("notes"), str), prefix + "notes must be string", errors)

        if errors:
            raise SchemaError("; ".join(errors))

        rank = [str(x).strip() for x in d["rank"]]
        if allowed_models is not None:
            if set(rank) != set(allowed_models) or len(rank) != len(allowed_models):
                raise SchemaError(prefix + f"rank must include exactly these models: {sorted(allowed_models)}")

        scores_in: dict[str, Any] = d["scores"]
        scores: dict[str, dict[str, int]] = {}
        for model, crit_map in scores_in.items():
            if not _is_nonempty_str(model):
                raise SchemaError(prefix + "scores has invalid model key")
            if not isinstance(crit_map, dict):
                raise SchemaError(prefix + f"scores[{model}] must be object")
            one: dict[str, int] = {}
            for crit in CRITERIA:
                if crit not in crit_map:
                    raise SchemaError(prefix + f"scores[{model}] missing criterion {crit}")
                v = crit_map[crit]
                if not isinstance(v, int) or not (1 <= v <= 5):
                    raise SchemaError(prefix + f"scores[{model}][{crit}] must be int 1..5")
                one[crit] = v
            scores[str(model).strip()] = one

        error_tags_in: dict[str, Any] = d["error_tags"]
        error_tags: dict[str, list[str]] = {}
        for model, tags_raw in error_tags_in.items():
            if not _is_nonempty_str(model):
                raise SchemaError(prefix + "error_tags has invalid model key")
            if not isinstance(tags_raw, list) or not all(_is_nonempty_str(t) for t in tags_raw):
                raise SchemaError(prefix + f"error_tags[{model}] must be array of strings")
            tags = [str(t).strip() for t in tags_raw]
            if len(tags) > 5:
                raise SchemaError(prefix + f"error_tags[{model}] must have <= 5 tags")
            bad = [t for t in tags if t not in ERROR_TAXONOMY_TAGS]
            if bad:
                raise SchemaError(prefix + f"error_tags[{model}] contains unknown tags: {bad}")
            error_tags[str(model).strip()] = tags

        if allowed_models is not None:
            if set(scores.keys()) != set(allowed_models):
                raise SchemaError(prefix + "scores must include all models")
            # error_tags may be missing some models, but if present, must be subset
            if not set(error_tags.keys()).issubset(set(allowed_models)):
                raise SchemaError(prefix + "error_tags keys must be subset of models")

        return cls(
            id=str(d["id"]).strip(),
            session_id=str(d["session_id"]).strip(),
            rank=rank,
            scores=scores,
            error_tags=error_tags,
            rewrite_best=str(d["rewrite_best"]),
            notes=str(d["notes"]),
        )


@dataclass(frozen=True)
class GoldRecord:
    id: str
    expected_best: str | None = None
    notes: str | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any], *, idx: int | None = None) -> "GoldRecord":
        prefix = f"gold[{idx}] " if idx is not None else "gold "
        if not _is_nonempty_str(d.get("id")):
            raise SchemaError(prefix + "missing/invalid id")
        expected = d.get("expected_best")
        notes = d.get("notes")
        if expected is None and notes is None:
            raise SchemaError(prefix + "must include expected_best or notes")
        if expected is not None and not isinstance(expected, str):
            raise SchemaError(prefix + "expected_best must be string")
        if notes is not None and not isinstance(notes, str):
            raise SchemaError(prefix + "notes must be string")
        return cls(id=str(d["id"]).strip(), expected_best=expected, notes=notes)


def validate_prompts(records: list[dict[str, Any]]) -> list[PromptRecord]:
    prompts: list[PromptRecord] = []
    ids: list[str] = []
    for i, r in enumerate(records):
        pr = PromptRecord.from_dict(r, idx=i)
        prompts.append(pr)
        ids.append(pr.id)
    if len(set(ids)) != len(ids):
        dupes = sorted({x for x in ids if ids.count(x) > 1})
        raise SchemaError(f"Duplicate prompt ids: {dupes}")
    return prompts


def validate_model_outputs(
    prompts: list[PromptRecord],
    records: list[dict[str, Any]],
) -> dict[str, ModelOutputRecord]:
    prompt_ids = {p.id for p in prompts}
    out_map: dict[str, ModelOutputRecord] = {}
    for i, r in enumerate(records):
        mr = ModelOutputRecord.from_dict(r, idx=i)
        if mr.id not in prompt_ids:
            raise SchemaError(f"model_outputs[{i}] id {mr.id!r} not found in prompts")
        if mr.id in out_map:
            raise SchemaError(f"Duplicate model_outputs id: {mr.id}")
        out_map[mr.id] = mr
    return out_map


def validate_human_labels(
    prompts: list[PromptRecord],
    outputs_by_id: dict[str, ModelOutputRecord],
    records: list[dict[str, Any]],
) -> list[HumanLabelRecord]:
    prompt_ids = {p.id for p in prompts}
    labels: list[HumanLabelRecord] = []
    for i, r in enumerate(records):
        pid = r.get("id")
        if not _is_nonempty_str(pid):
            raise SchemaError(f"labels[{i}] missing/invalid id")
        sid = str(pid).strip()
        if sid not in prompt_ids:
            raise SchemaError(f"labels[{i}] id {sid!r} not found in prompts")
        if sid not in outputs_by_id:
            raise SchemaError(f"labels[{i}] id {sid!r} not found in model_outputs")
        models = {oc.model for oc in outputs_by_id[sid].outputs}
        lr = HumanLabelRecord.from_dict(r, idx=i, allowed_models=models)
        labels.append(lr)
    return labels


def validate_gold_set(prompts: list[PromptRecord], records: list[dict[str, Any]]) -> list[GoldRecord]:
    prompt_ids = {p.id for p in prompts}
    seen: set[str] = set()
    out: list[GoldRecord] = []
    for i, r in enumerate(records):
        gr = GoldRecord.from_dict(r, idx=i)
        if gr.id not in prompt_ids:
            raise SchemaError(f"gold[{i}] id {gr.id!r} not found in prompts")
        if gr.id in seen:
            raise SchemaError(f"Duplicate gold id: {gr.id}")
        seen.add(gr.id)
        out.append(gr)
    return out


def mean(values: list[float]) -> float:
    return statistics.mean(values) if values else float("nan")


def median(values: list[float]) -> float:
    return statistics.median(values) if values else float("nan")
