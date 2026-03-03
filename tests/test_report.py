from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile


def test_report_generates_files() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        data = tmp_path / "data"
        report = tmp_path / "report"
        data.mkdir()

        (data / "prompts_v1.jsonl").write_text(
            "{\"id\":\"vi_0001\",\"domain\":\"email\",\"difficulty\":\"easy\",\"prompt\":\"Viết email xin lùi deadline.\",\"constraints\":{\"format\":\"email\"},\"metadata\":{}}\n"
            "{\"id\":\"vi_0002\",\"domain\":\"qa_practical\",\"difficulty\":\"easy\",\"prompt\":\"Nêu 3 bước.\",\"constraints\":{\"format\":\"steps\"},\"metadata\":{}}\n",
            encoding="utf-8",
        )

        (data / "model_outputs_v1.jsonl").write_text(
            "{\"id\":\"vi_0001\",\"outputs\":[{\"model\":\"modelA\",\"text\":\"A\"},{\"model\":\"modelB\",\"text\":\"B\"}]}\n"
            "{\"id\":\"vi_0002\",\"outputs\":[{\"model\":\"modelA\",\"text\":\"A2\"},{\"model\":\"modelB\",\"text\":\"B2\"}]}\n",
            encoding="utf-8",
        )

        (data / "human_labels_v1.jsonl").write_text(
            "{\"id\":\"vi_0001\",\"session_id\":\"sess\",\"rank\":[\"modelB\",\"modelA\"],\"scores\":{\"modelA\":{\"instruction\":3,\"correctness\":4,\"completeness\":3,\"clarity\":3,\"vn_naturalness\":3,\"safety\":5},\"modelB\":{\"instruction\":5,\"correctness\":5,\"completeness\":5,\"clarity\":5,\"vn_naturalness\":5,\"safety\":5}},\"error_tags\":{\"modelA\":[\"verbosity_too_high\"]},\"rewrite_best\":\"Rewrite\",\"notes\":\"ok\"}\n",
            encoding="utf-8",
        )

        (data / "gold_set_v1.jsonl").write_text("", encoding="utf-8")

        cmd = [
            sys.executable,
            "tools/report.py",
            "--prompts",
            str(data / "prompts_v1.jsonl"),
            "--outputs",
            str(data / "model_outputs_v1.jsonl"),
            "--labels",
            str(data / "human_labels_v1.jsonl"),
            "--gold",
            str(data / "gold_set_v1.jsonl"),
            "--outdir",
            str(report),
        ]

        repo_root = Path(__file__).resolve().parents[1]
        proc = subprocess.run(
            cmd,
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr

        results = report / "results.md"
        samples = report / "samples_before_after.md"

        assert results.exists() and results.read_text(encoding="utf-8")
        assert samples.exists() and samples.read_text(encoding="utf-8")

        text = results.read_text(encoding="utf-8")
        assert "Dataset overview" in text
        assert "Score summary" in text
