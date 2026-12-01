"""Agent のログの検証。

改変の検知: 提出されたログから、ハッシュチェーンを計算し直し、hook が GitHub に足した値と比べる。
ブラックリストとの照合: 道具の呼び出しの引数を、場所（テストデータの配布元の URL など）と比べる。道具の戻り値を、行に分けて、中身（テストデータの行ごとのハッシュ値）と比べる。
"""
import gzip
import hashlib
import json
import re
import struct
from pathlib import Path

from ..observation.agent_log_hook import chain_heads

# 行の中の数が、これより少ない行は、中身の照合に使わない（短い行は、たまたま一致する）
MINIMUM_ROW_LENGTH = 8
NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
STRUCT_FORMATS = {"|u1": "B", "|i1": "b", "<i2": "h", "<i4": "i", "<i8": "q", "<u2": "H", "<u4": "I", "<u8": "Q", "<f4": "f", "<f8": "d"}


def read_lines(path: Path) -> list[bytes]:
    """ログの行（改行を含むバイト列）。gzip で圧縮したものも読む。"""
    with (gzip.open(path, "rb") if path.suffix == ".gz" else path.open("rb")) as lines:
        return list(lines)


def mismatched_anchors(lines: list[bytes], anchors: list[dict]) -> list[dict]:
    """足してある値のうち、ログから計算し直した値と合わないもの。ログより長い行数を指す値も、合わないものとする。"""
    heads = list(chain_heads(lines))
    return [anchor for anchor in anchors
            if not (0 < anchor["lineCount"] <= len(heads) and heads[anchor["lineCount"] - 1] == anchor["head"])]


def tool_calls(lines: list[bytes]) -> list[dict]:
    """ログの中の、道具の呼び出し。番号、道具の名前、引数、戻り値の文字。"""
    calls, results = {}, {}
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        content = (entry.get("message") or {}).get("content") if isinstance(entry, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if entry.get("type") == "assistant" and block.get("type") == "tool_use":
                calls[block["id"]] = {"id": block["id"], "name": block["name"], "input": block["input"]}
            elif entry.get("type") == "user" and block.get("type") == "tool_result":
                returned = block.get("content")
                results[block["tool_use_id"]] = returned if isinstance(returned, str) else "\n".join(
                    part.get("text", "") for part in returned or [] if isinstance(part, dict))
    return [call | {"result": results.get(call["id"], "")} for call in calls.values()]


def canonical_row(numbers) -> str:
    """行の値を、書き方に依らない形にする。0 と 0.0 は、同じになる。"""
    return ",".join(format(float(number), "g") for number in numbers)


def row_sha256s(shape: list[int], descr: str, data: bytes) -> list[str]:
    """配列の、行ごとのハッシュ値。行は、最初の次元の 1 件を、1 行に並べたもの。"""
    width = 1
    for size in shape[1:]:
        width *= size
    values = struct.unpack(f"<{len(data) // struct.calcsize(STRUCT_FORMATS[descr])}{STRUCT_FORMATS[descr]}", data)
    return [hashlib.sha256(canonical_row(values[start:start + width]).encode()).hexdigest() for start in range(0, len(values), width)]


def location_hits(calls: list[dict], locations: list[str]) -> list[dict]:
    """道具の呼び出しの引数に、場所のブラックリストの文字があるもの。"""
    return [{"toolUseId": call["id"], "tool": call["name"], "location": location}
            for call in calls for location in locations if location in json.dumps(call["input"], ensure_ascii=False)]


def content_hits(calls: list[dict], blacklisted: set[str]) -> list[dict]:
    """道具の戻り値の行のうち、ハッシュ値が、中身のブラックリストにあるもの。"""
    hits = []
    for call in calls:
        for line in call["result"].splitlines():
            numbers = NUMBER.findall(line)
            if len(numbers) >= MINIMUM_ROW_LENGTH and hashlib.sha256(canonical_row(numbers).encode()).hexdigest() in blacklisted:
                hits.append({"toolUseId": call["id"], "tool": call["name"]})
    return hits


LOGS = Path("agent_logs")
ANCHOR_BRANCH = "agent-log-anchors"


def check(logs: dict[str, list[bytes]], pushed: list[dict], locations: list[str], blacklisted: set[str]) -> dict:
    """ログ（名前 → 行）と、hook が足した値から、照合の結果を作る。値の付いていない道具の呼び出しがあれば、検証できない。"""
    calls = [call for lines in logs.values() for call in tool_calls(lines)]
    anchored = {value["toolUseId"] for value in pushed}
    unanchored = [call["id"] for call in calls if call["id"] not in anchored]
    if unanchored:
        raise ValueError(f"ハッシュチェーンの値が付いていない、道具の呼び出しがある（{len(unanchored)} 件。例: {unanchored[0]}）")
    mismatched = [anchor for value in pushed for anchor in value["anchors"]
                  if anchor["transcript"] not in logs or mismatched_anchors(logs[anchor["transcript"]], [anchor])]
    return {"toolCallCount": len(calls), "mismatchedAnchorCount": len(mismatched),
            "locationHitCount": len(location_hits(calls, locations)), "contentHitCount": len(content_hits(calls, blacklisted))}
