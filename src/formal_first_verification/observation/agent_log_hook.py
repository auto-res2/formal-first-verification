"""Agent のログの hook。agent が道具を使う前に、そこまでのログのハッシュチェーンの値を、GitHub に足す。

agent の実行環境の設定から、道具を使う前（と、終わるとき）に呼ばれる。このファイルだけで動く（Python の標準の機能と、git だけを使う）。
ハッシュチェーンは、ログの 1 行ごとに、前の値と合わせて、ハッシュ値を取ったもの。後からログを書き換えると、足してある値と合わなくなる。

使い方: python agent_log_hook.py <GitHub のリポジトリ（owner/name）> <値を足すブランチ>   （hook の入力は、標準入力の JSON）
"""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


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


def push(repository: str, branch: str, message: str) -> None:
    """値を、中身の無い commit の文として、ブランチに足す。作業の置き場は、ホームの下に持つ。"""
    clone = Path.home() / ".cache" / "formal-first-verification" / "anchors" / repository.replace("/", "__")
    git = lambda *arguments: subprocess.run(["git", "-C", str(clone), *arguments], check=True, capture_output=True, text=True)
    if not (clone / ".git").exists():
        clone.mkdir(parents=True, exist_ok=True)
        git("init", "--quiet")
        # 「owner/name」は GitHub のリポジトリ。それ以外（パス、URL）は、そのまま使う（確かめ用）
        git("remote", "add", "origin", repository if repository.startswith(("/", "file:", "https:")) else f"https://github.com/{repository}.git")
    fetched = subprocess.run(["git", "-C", str(clone), "fetch", "--quiet", "--depth", "1", "origin", branch], capture_output=True)
    git("checkout", "--quiet", "-B", branch, *(["FETCH_HEAD"] if fetched.returncode == 0 else []))
    git("-c", "user.name=agent-log-hook", "-c", "user.email=agent-log-hook@users.noreply.github.com", "commit", "--quiet", "--allow-empty", "-m", message)
    git("push", "--quiet", "origin", f"HEAD:{branch}")


def anchors(event: dict) -> list[dict]:
    """hook の入力から、値を取るログを決めて、値を取る。subagent の中の呼び出しなら、その subagent のログも取る。"""
    main = Path(event["transcript_path"])
    logs = [main]
    if event.get("agent_id"):
        logs.append(main.with_suffix("") / "subagents" / f"agent-{event['agent_id']}.jsonl")
    return [anchor(log) for log in logs if log.exists()]


if __name__ == "__main__":
    event = json.load(sys.stdin)
    value = {"session": event["session_id"], "event": event["hook_event_name"], "toolUseId": event.get("tool_use_id"),
             "agentId": event.get("agent_id"), "time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "anchors": anchors(event)}
    try:
        push(sys.argv[1], sys.argv[2], json.dumps(value))
    except subprocess.CalledProcessError as error:
        # 足せなかったときは、道具を止めない。値が途切れるので、検証の側で、検証不能になる
        print(f"agent_log_hook: 値を足せなかった: {error.stderr}", file=sys.stderr)
