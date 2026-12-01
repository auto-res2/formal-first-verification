"""OS の観測の確かめ。見られる側のプログラムを、見張り役の下で動かし、誰が書いたかが取れるかを見る。Linux で、ptrace が使えることが要る。"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

TARGET = Path(__file__).parent / "os_trace_target"


def traced(tmp_path, *steps):
    output = tmp_path / "observed_writes.json"
    subprocess.run([sys.executable, "-m", "formal_first_verification.observation.os_trace", "--output", str(output),
                    "--process-id-file", str(tmp_path / "process_id"), "--watch", str(tmp_path / "results/metrics.json"),
                    "--code", str(TARGET), "--", sys.executable, str(TARGET / "experiment.py"), *steps], cwd=tmp_path, check=True)
    return json.loads(output.read_text())


def writers(record):
    return sorted({event["writer"] for event in record["events"]}, key=str)


def test_the_declared_function_is_the_only_writer(tmp_path):
    record = traced(tmp_path)
    assert writers(record) == ["experiment.write_metrics"]
    assert {event["operation"] for event in record["events"]} == {"open", "write"}
    assert {event["path"] for event in record["events"]} == {"results/metrics.json"}


@pytest.mark.parametrize("step", ["overwrite", "write_from_thread", "replace_by_rename", "write_with_c_function"])
def test_another_writer_is_seen(tmp_path, step):
    expected = "overwrite" if step == "write_from_thread" else step
    assert writers(traced(tmp_path, step)) == sorted(["experiment.write_metrics", f"experiment.{expected}"])


def test_a_child_process_is_followed(tmp_path):
    record = traced(tmp_path, "write_from_child_process")
    processes = {event["process"] for event in record["events"]}
    assert len(processes) == 2
    # 子プロセスの中の呼び出しは、実験コードの関数ではないので、書いた関数は付かない
    assert writers(record) == sorted(["experiment.write_metrics", None], key=str)
