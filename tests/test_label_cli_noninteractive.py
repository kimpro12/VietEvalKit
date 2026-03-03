from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

from tools.utils import read_jsonl, validate_human_labels, validate_model_outputs, validate_prompts


def test_label_cli_noninteractive_creates_valid_label() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        prompts_path = tmp_path / "prompts.jsonl"
        outputs_path = tmp_path / "outputs.jsonl"
        labels_path = tmp_path / "labels.jsonl"

        prompts_path.write_text(
            "{\"id\":\"vi_0001\",\"domain\":\"email\",\"difficulty\":\"easy\",\"prompt\":\"Viết email xin lùi deadline.\","
            "\"constraints\":{\"format\":\"email\",\"length\":\"<=120 words\"},\"metadata\":{\"created_at\":\"2026-03-03\",\"source\":\"test\"}}\n",
            encoding="utf-8",
        )

        outputs_path.write_text(
            "{\"id\":\"vi_0001\",\"outputs\":["
            "{\"model\":\"modelA\",\"text\":\"A\"},"
            "{\"model\":\"modelB\",\"text\":\"B\"},"
            "{\"model\":\"modelC\",\"text\":\"C\"}"
            "]}\n",
            encoding="utf-8",
        )

        cmd = [
            sys.executable,
            "tools/label_cli.py",
            "--ids",
            "vi_0001",
            "--prompts",
            str(prompts_path),
            "--outputs",
            str(outputs_path),
            "--labels",
            str(labels_path),
            "--session-id",
            "sess_test",
            "--non-interactive",
        ]

        stdin = "\n".join(
            [
                "B,A,C",  # rank
                "4 4 4 4 4 5",  # modelA
                "5 5 5 5 5 5",  # modelB
                "1 2 1 2 2 5",  # modelC
                "verbosity_too_high",  # tags A
                "",  # tags B
                "format_violation, tone_mismatch",  # tags C
                "Rewrite tốt hơn.",
                "/done",
                "notes ok",
            ]
        )

        repo_root = Path(__file__).resolve().parents[1]
        proc = subprocess.run(
            cmd,
            input=stdin,
            text=True,
            cwd=str(repo_root),
            capture_output=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr

        labels = read_jsonl(labels_path)
        assert len(labels) == 1

        prompts = validate_prompts(read_jsonl(prompts_path))
        outputs_by_id = validate_model_outputs(prompts, read_jsonl(outputs_path))
        validate_human_labels(prompts, outputs_by_id, labels)
