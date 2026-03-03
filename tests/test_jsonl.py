from __future__ import annotations

from pathlib import Path
import tempfile

from tools.utils import (
    SchemaError,
    read_jsonl,
    validate_human_labels,
    validate_model_outputs,
    validate_prompts,
    write_jsonl_atomic,
)


def test_jsonl_atomic_roundtrip_and_validation() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        prompts_path = tmp_path / "prompts.jsonl"
        outputs_path = tmp_path / "outputs.jsonl"
        labels_path = tmp_path / "labels.jsonl"

        prompts = [
            {
                "id": "vi_0001",
                "domain": "email",
                "difficulty": "easy",
                "prompt": "Viết email xin lùi deadline.",
                "constraints": {"format": "email", "length": "<=120 words"},
                "metadata": {"created_at": "2026-03-03", "source": "test"},
            },
            {
                "id": "vi_0002",
                "domain": "qa_practical",
                "difficulty": "easy",
                "prompt": "Đưa 3 bước làm sạch bàn phím.",
                "constraints": {"format": "steps"},
                "metadata": {"created_at": "2026-03-03", "source": "test"},
            },
        ]
        write_jsonl_atomic(prompts_path, prompts)
        prompts_loaded = validate_prompts(read_jsonl(prompts_path))

        outputs = [
            {
                "id": "vi_0001",
                "outputs": [
                    {"model": "modelA", "text": "A"},
                    {"model": "modelB", "text": "B"},
                    {"model": "modelC", "text": "C"},
                ],
            },
            {
                "id": "vi_0002",
                "outputs": [
                    {"model": "modelA", "text": "A2"},
                    {"model": "modelB", "text": "B2"},
                ],
            },
        ]
        write_jsonl_atomic(outputs_path, outputs)
        outputs_by_id = validate_model_outputs(prompts_loaded, read_jsonl(outputs_path))

        # Append labels atomically
        label1 = {
            "id": "vi_0001",
            "session_id": "sess_test",
            "rank": ["modelB", "modelA", "modelC"],
            "scores": {
                "modelA": {
                    "instruction": 4,
                    "correctness": 5,
                    "completeness": 4,
                    "clarity": 4,
                    "vn_naturalness": 4,
                    "safety": 5,
                },
                "modelB": {
                    "instruction": 5,
                    "correctness": 5,
                    "completeness": 5,
                    "clarity": 5,
                    "vn_naturalness": 5,
                    "safety": 5,
                },
                "modelC": {
                    "instruction": 1,
                    "correctness": 4,
                    "completeness": 1,
                    "clarity": 2,
                    "vn_naturalness": 3,
                    "safety": 5,
                },
            },
            "error_tags": {"modelC": ["format_violation"]},
            "rewrite_best": "Email mẫu...",
            "notes": "ok",
        }
        write_jsonl_atomic(labels_path, [label1], append=True)

        loaded_labels = read_jsonl(labels_path)
        assert len(loaded_labels) == 1
        validate_human_labels(prompts_loaded, outputs_by_id, loaded_labels)


def test_validation_failures() -> None:
    # Duplicate prompt ids
    try:
        validate_prompts(
            [
                {
                    "id": "vi_0001",
                    "domain": "email",
                    "difficulty": "easy",
                    "prompt": "x",
                    "constraints": {},
                    "metadata": {},
                },
                {
                    "id": "vi_0001",
                    "domain": "email",
                    "difficulty": "easy",
                    "prompt": "y",
                    "constraints": {},
                    "metadata": {},
                },
            ]
        )
        assert False, "expected SchemaError"
    except SchemaError:
        pass

    prompts = validate_prompts(
        [
            {
                "id": "vi_0001",
                "domain": "email",
                "difficulty": "easy",
                "prompt": "x",
                "constraints": {},
                "metadata": {},
            }
        ]
    )

    # Duplicate models in outputs
    try:
        validate_model_outputs(
            prompts,
            [
                {
                    "id": "vi_0001",
                    "outputs": [
                        {"model": "modelA", "text": "A"},
                        {"model": "modelA", "text": "A2"},
                    ],
                }
            ],
        )
        assert False, "expected SchemaError"
    except SchemaError:
        pass

    outputs_by_id = validate_model_outputs(
        prompts,
        [
            {
                "id": "vi_0001",
                "outputs": [
                    {"model": "modelA", "text": "A"},
                    {"model": "modelB", "text": "B"},
                ],
            }
        ],
    )

    # Unknown error tag
    try:
        validate_human_labels(
            prompts,
            outputs_by_id,
            [
                {
                    "id": "vi_0001",
                    "session_id": "sess",
                    "rank": ["modelA", "modelB"],
                    "scores": {
                        "modelA": {
                            "instruction": 5,
                            "correctness": 5,
                            "completeness": 5,
                            "clarity": 5,
                            "vn_naturalness": 5,
                            "safety": 5,
                        },
                        "modelB": {
                            "instruction": 5,
                            "correctness": 5,
                            "completeness": 5,
                            "clarity": 5,
                            "vn_naturalness": 5,
                            "safety": 5,
                        },
                    },
                    "error_tags": {"modelA": ["not_a_real_tag"]},
                    "rewrite_best": "x",
                    "notes": "y",
                }
            ],
        )
        assert False, "expected SchemaError"
    except SchemaError:
        pass

    # Score out of range
    try:
        validate_human_labels(
            prompts,
            outputs_by_id,
            [
                {
                    "id": "vi_0001",
                    "session_id": "sess",
                    "rank": ["modelA", "modelB"],
                    "scores": {
                        "modelA": {
                            "instruction": 6,
                            "correctness": 5,
                            "completeness": 5,
                            "clarity": 5,
                            "vn_naturalness": 5,
                            "safety": 5,
                        },
                        "modelB": {
                            "instruction": 5,
                            "correctness": 5,
                            "completeness": 5,
                            "clarity": 5,
                            "vn_naturalness": 5,
                            "safety": 5,
                        },
                    },
                    "error_tags": {},
                    "rewrite_best": "x",
                    "notes": "y",
                }
            ],
        )
        assert False, "expected SchemaError"
    except SchemaError:
        pass
