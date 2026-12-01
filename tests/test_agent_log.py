"""Agent のログの検証の確かめ。作り物のログを使う。"""
import hashlib
import json
import struct

from formal_first_verification.observation.agent_log_hook import chain_heads
from formal_first_verification.verifiers import agent_log


def entry(kind, block):
    return (json.dumps({"type": kind, "message": {"content": [block]}}) + "\n").encode()


def log(result_text="total 0"):
    return [entry("assistant", {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls data"}}),
            entry("user", {"type": "tool_result", "tool_use_id": "t1", "content": result_text}),
            entry("assistant", {"type": "tool_use", "id": "t2", "name": "WebFetch", "input": {"url": "https://example.org/paper"}}),
            entry("user", {"type": "tool_result", "tool_use_id": "t2", "content": [{"type": "text", "text": "a page"}]})]


def anchors(lines, counts):
    heads = list(chain_heads(lines))
    return [{"lineCount": count, "head": heads[count - 1]} for count in counts]


def test_an_untouched_log_matches_its_anchors():
    lines = log()
    assert agent_log.mismatched_anchors(lines, anchors(lines, [1, 3, 4])) == []


def test_rewriting_deleting_inserting_or_rebuilding_a_line_is_detected():
    lines = log()
    recorded = anchors(lines, [1, 3, 4])
    rewritten = [lines[0], entry("user", {"type": "tool_result", "tool_use_id": "t1", "content": "edited"}), *lines[2:]]
    assert [a["lineCount"] for a in agent_log.mismatched_anchors(rewritten, recorded)] == [3, 4]
    assert [a["lineCount"] for a in agent_log.mismatched_anchors(lines[:1] + lines[2:], recorded)] == [3, 4]
    assert [a["lineCount"] for a in agent_log.mismatched_anchors([lines[0], lines[0], *lines[1:]], recorded)] == [3, 4]
    assert [a["lineCount"] for a in agent_log.mismatched_anchors(log("another run"), recorded)] == [3, 4]


def test_a_tool_call_naming_a_blacklisted_location_is_a_hit():
    calls = agent_log.tool_calls(log())
    assert agent_log.location_hits(calls, ["https://example.org/test.npz"]) == []
    assert agent_log.location_hits(calls, ["https://example.org/paper"]) == [{"toolUseId": "t2", "tool": "WebFetch", "location": "https://example.org/paper"}]


def test_a_returned_line_equal_to_a_test_row_is_a_hit_in_any_format():
    rows = [[5, 0, 255, 17, 3, 9, 200, 41], [1, 2, 3, 4, 5, 6, 7, 8]]
    blacklisted = set(agent_log.row_sha256s([2, 8], "|u1", struct.pack("16B", *rows[0], *rows[1])))
    seen = lambda text: [hit["toolUseId"] for hit in agent_log.content_hits(agent_log.tool_calls(log(text)), blacklisted)]
    assert seen("5,0,255,17,3,9,200,41") == ["t1"]
    assert seen("row: [5.0, 0.0, 255.0, 17.0, 3.0, 9.0, 200.0, 41.0]") == ["t1"]
    assert seen("1 2 3 4 5 6 7 8\n5 0 255 17 3 9 200 41") == ["t1", "t1"]
    assert seen("5,0,255,17,3,9,200,42") == []
    assert seen("5,0,255,17") == []


def test_row_hashes_use_the_first_dimension_as_rows():
    data = struct.pack("<12f", *range(12))
    assert agent_log.row_sha256s([2, 2, 3], "<f4", data) == [
        hashlib.sha256(b"0,1,2,3,4,5").hexdigest(), hashlib.sha256(b"6,7,8,9,10,11").hexdigest()]


def pushed(lines, tool_use_ids, name="session.jsonl"):
    heads = list(chain_heads(lines))
    return [{"toolUseId": tool, "anchors": [{"transcript": name, "lineCount": count, "head": heads[count - 1]}]}
            for count, tool in zip(range(1, len(lines) + 1, 2), tool_use_ids)]


def test_check_counts_mismatches_and_hits():
    lines = log()
    result = agent_log.check({"session.jsonl": lines}, pushed(lines, ["t1", "t2"]), ["https://example.org/paper"], set())
    assert result == {"toolCallCount": 2, "mismatchedAnchorCount": 0, "locationHitCount": 1, "contentHitCount": 0}
    edited = [lines[0], entry("user", {"type": "tool_result", "tool_use_id": "t1", "content": "edited"}), *lines[2:]]
    assert agent_log.check({"session.jsonl": edited}, pushed(lines, ["t1", "t2"]), [], set())["mismatchedAnchorCount"] == 1


def test_check_cannot_verify_when_a_tool_call_has_no_anchor():
    lines = log()
    try:
        agent_log.check({"session.jsonl": lines}, pushed(lines, ["t1"]), [], set())
    except ValueError as error:
        assert "t2" in str(error)
    else:
        raise AssertionError("値の付いていない呼び出しがあるのに、結果が出た")


def run_hook(event, project, home, wait=True):
    import subprocess
    import sys

    from formal_first_verification.observation import agent_log_hook

    process = subprocess.Popen([sys.executable, agent_log_hook.__file__], stdin=subprocess.PIPE, text=True,
                               env={"HOME": str(home), "PATH": "/usr/bin:/bin", "CLAUDE_PROJECT_DIR": str(project)})
    process.stdin.write(json.dumps(event))
    process.stdin.close()
    if wait:
        assert process.wait() == 0
    return process


def make_project(tmp_path):
    """agent が動くプロジェクトと、その origin（手元に作ったリポジトリ）。"""
    import subprocess

    remote, project = tmp_path / "remote.git", tmp_path / "project"
    subprocess.run(["git", "init", "--quiet", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "--quiet", str(project)], check=True)
    subprocess.run(["git", "-C", str(project), "remote", "add", "origin", str(remote)], check=True)
    return remote, project


def pushed_values(remote):
    import subprocess

    messages = subprocess.run(["git", "-C", str(remote), "log", "--reverse", "--format=%s", "agent-log-anchors"], check=True, capture_output=True, text=True).stdout
    return [json.loads(line) for line in messages.splitlines()]


def test_the_hook_pushes_the_chain_head_to_the_origin_of_the_project(tmp_path, monkeypatch):
    """hook を、本物と同じ入力で動かす。足す先は、プロジェクトの origin（手元に作ったリポジトリ）。そのあと、ログを集めて、照合する。"""
    from formal_first_verification.observation import agent_log_hook

    remote, project = make_project(tmp_path)
    home = tmp_path / "home"
    transcript = tmp_path / "session.jsonl"
    subagent = tmp_path / "session" / "subagents" / "agent-a1.jsonl"
    subagent.parent.mkdir(parents=True)
    lines = log()
    transcript.write_bytes(b"".join(lines[:1]))
    subagent.write_bytes(lines[2])
    for tool, agent in [("t1", None), ("t2", "a1")]:
        run_hook({"session_id": "s", "transcript_path": str(transcript), "hook_event_name": "PreToolUse", "tool_use_id": tool, "agent_id": agent}, project, home)
        transcript.write_bytes(b"".join(lines[:3]))
    values = pushed_values(remote)
    assert [value["toolUseId"] for value in values] == ["t1", "t2"]
    assert values[0]["anchors"] == [{"transcript": "session.jsonl", "lineCount": 1, "head": list(chain_heads(lines[:1]))[-1]}]
    assert [anchor["transcript"] for anchor in values[1]["anchors"]] == ["session.jsonl", "agent-a1.jsonl"]
    assert values[1]["anchors"][0] == {"transcript": "session.jsonl", "lineCount": 3, "head": list(chain_heads(lines[:3]))[-1]}

    monkeypatch.setenv("HOME", str(home))
    written = agent_log_hook.collect(project)
    assert [path.name for path in written] == ["session.jsonl.gz", "agent-a1.jsonl.gz"]
    logs = {path.name.removesuffix(".gz"): agent_log.read_lines(path) for path in written}
    assert logs["session.jsonl"] == lines[:3]
    assert agent_log.check(logs, values, [], set())["mismatchedAnchorCount"] == 0


def test_hooks_running_at_the_same_time_all_push(tmp_path):
    """道具の呼び出しが並んで走ると、hook も並んで走る。どの値も、足される。"""
    remote, project = make_project(tmp_path)
    transcript = tmp_path / "session.jsonl"
    transcript.write_bytes(b"".join(log()))
    processes = [run_hook({"session_id": "s", "transcript_path": str(transcript), "hook_event_name": "PreToolUse", "tool_use_id": f"t{number}"},
                          project, tmp_path / "home", wait=False) for number in range(5)]
    assert [process.wait() for process in processes] == [0] * 5
    assert sorted(value["toolUseId"] for value in pushed_values(remote)) == [f"t{number}" for number in range(5)]
