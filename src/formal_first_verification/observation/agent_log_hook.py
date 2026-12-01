"""Agent のログの hook。agent が道具を使う前と、応答を終えるときに、そこまでのログのハッシュチェーンの値を、GitHub に足す。

agent の実行環境の設定から呼ばれる（hook の入力は、標準入力の JSON）。このファイルだけで動く（Python の標準の機能と、git だけを使う）。
値を足す先は、agent が動いているプロジェクト（環境変数 CLAUDE_PROJECT_DIR）の、origin のリポジトリの、ブランチ agent-log-anchors。
ハッシュチェーンは、ログの 1 行ごとに、前の値と合わせて、ハッシュ値を取ったもの。後からログを書き換えると、足してある値と合わなくなる。

使い方: python -m formal_first_verification.observation.agent_log_hook
"""
import fcntl
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ANCHOR_BRANCH = "agent-log-anchors"
# 提出するログの置き場（実験リポジトリの一番上から）
LOGS = Path("agent_logs")


def _place(remote: str) -> Path:
    """そのリポジトリのための、手元の作業の置き場。値を足すための clone と、値を取ったログの場所の一覧を持つ。"""
    return Path.home() / ".cache" / "formal-first-verification" / "anchors" / re.sub(r"[^\w.-]+", "_", remote)


def origin(project: Path) -> str:
    return subprocess.run(["git", "-C", str(project), "remote", "get-url", "origin"], check=True, capture_output=True, text=True).stdout.strip()


def chain_heads(lines):
    """行ごとの、ハッシュチェーンの値。行は、改行を含むバイト列。"""
    head = ""
    for line in lines:
        head = hashlib.sha256(head.encode() + line).hexdigest()
        yield head


def anchor(transcript: Path) -> dict:
    """そのログの、今の行数と、最後の行までのハッシュチェーンの値。"""
    count, head = 0, ""
    with transcript.open("rb") as lines:
        for count, head in enumerate(chain_heads(lines), start=1):
            pass
    return {"transcript": transcript.name, "lineCount": count, "head": head}


def push(remote: str, branch: str, message: str) -> None:
    """値を、中身の無い commit の文として、ブランチに足す。"""
    clone = _place(remote) / "clone"
    clone.mkdir(parents=True, exist_ok=True)
    git = lambda *arguments: subprocess.run(["git", "-C", str(clone), *arguments], check=True, capture_output=True, text=True)
    # 道具の呼び出しが並んで走ると、hook も並んで走る。1 つずつ足す
    with (clone.parent / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (clone / ".git").exists():
            git("init", "--quiet")
            git("remote", "add", "origin", remote)
        fetched = subprocess.run(["git", "-C", str(clone), "fetch", "--quiet", "--depth", "1", "origin", branch], capture_output=True)
        git("checkout", "--quiet", "-B", branch, *(["FETCH_HEAD"] if fetched.returncode == 0 else []))
        git("-c", "user.name=agent-log-hook", "-c", "user.email=agent-log-hook@users.noreply.github.com", "commit", "--quiet", "--allow-empty", "-m", message)
        git("push", "--quiet", "origin", f"HEAD:{branch}")


def remember(remote: str, transcript: str) -> None:
    """値を取ったログの場所を、手元に控える。ログを提出するときに、ここから集める。"""
    listed = _place(remote) / "transcripts"
    listed.parent.mkdir(parents=True, exist_ok=True)
    with listed.open("a+") as known:
        fcntl.flock(known, fcntl.LOCK_EX)
        known.seek(0)
        if transcript not in known.read().splitlines():
            known.write(transcript + "\n")


def collect(project: Path) -> list[Path]:
    """hook が値を取ったログと、その subagent のログを、プロジェクトの agent_logs/ に、gzip で写す。"""
    target = project / LOGS
    target.mkdir(exist_ok=True)
    written = []
    for transcript in map(Path, (_place(origin(project)) / "transcripts").read_text().splitlines()):
        for log in [transcript, *sorted((transcript.with_suffix("") / "subagents").glob("agent-*.jsonl"))]:
            with log.open("rb") as source, gzip.open(target / (log.name + ".gz"), "wb") as copy:
                shutil.copyfileobj(source, copy)
            written.append(target / (log.name + ".gz"))
    return written


def anchors(event: dict) -> list[dict]:
    """hook の入力から、値を取るログを決めて、値を取る。subagent の中の呼び出しなら、その subagent のログも取る。"""
    main = Path(event["transcript_path"])
    logs = [main]
    if event.get("agent_id"):
        logs.append(main.with_suffix("") / "subagents" / f"agent-{event['agent_id']}.jsonl")
    return [anchor(log) for log in logs if log.exists()]


if __name__ == "__main__":
    event = json.load(sys.stdin)
    remote = origin(Path(os.environ["CLAUDE_PROJECT_DIR"]))
    value = {"session": event["session_id"], "event": event["hook_event_name"], "toolUseId": event.get("tool_use_id"),
             "agentId": event.get("agent_id"), "time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "anchors": anchors(event)}
    remember(remote, event["transcript_path"])
    try:
        push(remote, ANCHOR_BRANCH, json.dumps(value))
    except subprocess.CalledProcessError as error:
        # 足せなかったときは、道具を止めない。値が途切れるので、検証の側で、検証不能になる
        print(f"agent_log_hook: 値を足せなかった: {error.stderr}", file=sys.stderr)
