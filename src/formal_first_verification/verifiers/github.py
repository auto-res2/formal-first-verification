"""検証器。確かめてから値を返す。claims の形は知らない。

問い合わせは (repository, mode, 変数名, **args) を受ける。mode は "full"（本番）か "sanity"（試運転）。
値の元になる run は、その mode の成功した最新の run。番号は claims に書かない。
"""
import functools
import hashlib
import io
import json
import subprocess
import zipfile
from fractions import Fraction
from pathlib import Path

from .. import npz
from ..observation import agent_log_hook
from . import agent_log

BRANCH = "main"
EXPERIMENT_WORKFLOW = "run_experiment.yml"
ARTIFACT = "run-output"
OUTPUT_PATH = "outputs/results/metrics.json"
OBSERVED_CALLS_PATH = "observed_calls.json"
PREPARED_PATH = "prepared.json"
OBSERVED_WRITES_PATH = "observed_writes.json"
SCHEMA_PATH = "formal/claims.json"


def _gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


@functools.cache
def _runs(repository: str, mode: str) -> list[dict]:
    """実験のワークフローの、その mode の run（失敗したものも含む）。新しい順。mode は起動時の入力で、run の名前の末尾に入っている。"""
    # ponytail: run が 100 件を超えたら、ページをめくる必要がある
    runs = json.loads(_gh("api", f"repos/{repository}/actions/workflows/{EXPERIMENT_WORKFLOW}/runs?branch={BRANCH}&per_page=100"))
    return [run for run in runs["workflow_runs"] if run["display_title"].split()[-1] == mode]


def _evidence_run(repository: str, mode: str) -> dict:
    succeeded = [run for run in _runs(repository, mode) if run["conclusion"] == "success"]
    if not succeeded:
        raise ValueError(f"成功した {mode} の run が無い")
    return succeeded[0]


@functools.cache
def _artifact_record(repository: str, run: int) -> dict:
    """その run の artifact について、GitHub が記録しているもの（番号、digest）。"""
    artifacts = json.loads(_gh("api", f"repos/{repository}/actions/runs/{run}/artifacts"))["artifacts"]
    matches = [a for a in artifacts if a["name"] == ARTIFACT and not a["expired"]]
    if len(matches) != 1:
        raise ValueError(f"run {run} に artifact {ARTIFACT!r} が {len(matches)} 個ある")
    return matches[0]


@functools.cache
def _archive(repository: str, run: int) -> bytes:
    """その run の artifact を、GitHub から取得したもの（zip）。"""
    return subprocess.run(["gh", "api", f"repos/{repository}/actions/artifacts/{_artifact_record(repository, run)['id']}/zip"],
                          check=True, capture_output=True).stdout


def _digest(archive: bytes) -> str:
    return "sha256:" + hashlib.sha256(archive).hexdigest()


@functools.cache
def _artifact(repository: str, run: int) -> zipfile.ZipFile:
    """artifact がその run のもので、中身が GitHub の記録した digest と一致することを確かめて開く。"""
    archive = _archive(repository, run)
    if _digest(archive) != _artifact_record(repository, run)["digest"]:
        raise ValueError(f"artifact {ARTIFACT!r} の中身が、GitHub の記録した digest と一致しない")
    return zipfile.ZipFile(io.BytesIO(archive))


def _read(repository: str, mode: str, path: str) -> bytes:
    return _artifact(repository, _evidence_run(repository, mode)["id"]).read(path)


def _at(value, keys: list):
    for key in keys:
        value = value[key]
    return value


def _calls(repository: str, mode: str, function: str) -> list[dict]:
    """実験のプロセスの中で記録された、その関数の呼び出し。"""
    return [call for call in json.loads(_read(repository, mode, OBSERVED_CALLS_PATH)) if call["function"] == function]


def _call(repository: str, mode: str, function: str, call: int | None = None) -> dict:
    """その関数の呼び出しの記録。call を指定しなければ、1 回だけ呼ばれた関数のもの。指定すれば、その順番（0 から）の呼び出しのもの。"""
    calls = _calls(repository, mode, function)
    if call is None and len(calls) != 1:
        raise ValueError(f"{function} の呼び出しが {len(calls)} 回ある")
    if call is not None and not call < len(calls):
        raise ValueError(f"{function} の {call} 番目の呼び出しが無い（{len(calls)} 回）")
    return calls[call or 0]


def artifact_digest(repository: str, mode: str, variable: str) -> dict:
    """値を読む artifact を指すもの。GitHub が記録した digest。"""
    return {"digest": _artifact_record(repository, _evidence_run(repository, mode)["id"])["digest"]}


def downloaded_artifact_digest(repository: str, mode: str, variable: str) -> str:
    """取得した artifact（zip）から計算した digest。GitHub が記録した digest（artifact_digest）と、Lean が比べる。"""
    return _digest(_archive(repository, _evidence_run(repository, mode)["id"]))


def _declaration_checksum(schema_text: str) -> str:
    """スキーマの宣言の部分（検証の結果を除いたもの）の SHA-256。"""
    record = json.loads(schema_text)
    for claim in record["claims"]:
        claim.pop("result", None)
    for variable in record["variables"].values():
        variable.pop("verified", None)
    return hashlib.sha256(json.dumps(record, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def declaration_checksum(repository: str, mode: str, variable: str, at_experiment_run_commit: bool) -> str:
    """宣言のチェックサム。実験の run が起動された commit（GitHub が run に記録したもの）にあるスキーマか、検証するスキーマのもの。"""
    if not at_experiment_run_commit:
        return _declaration_checksum(Path(SCHEMA_PATH).read_text(encoding="utf-8"))
    commit = _evidence_run(repository, mode)["head_sha"]
    return _declaration_checksum(_gh("api", "-H", "Accept: application/vnd.github.raw", f"repos/{repository}/contents/{SCHEMA_PATH}?ref={commit}"))


def experiment_output(repository: str, mode: str, variable: str, key: str):
    """実験の出力の、キーの値。小数は書かれた桁のままの有理数で読む。"""
    return json.loads(_read(repository, mode, OUTPUT_PATH), parse_float=Fraction)[key]


def artifact_json(repository: str, mode: str, variable: str, path: str, keys: list = ()):
    """artifact にある JSON の、キーをたどった先の値。"""
    return _at(json.loads(_read(repository, mode, path)), keys)


def prepared_dataset(repository: str, mode: str, variable: str, name: str) -> dict:
    """ダウンロードの記録のうち、その名前のデータセットのもの。"""
    matches = [entry for entry in json.loads(_read(repository, mode, PREPARED_PATH)) if entry["name"] == name]
    if len(matches) != 1:
        raise ValueError(f"ダウンロードの記録に、{name} が {len(matches)} 個ある")
    return matches[0]


def file_array_checksums(repository: str, mode: str, variable: str, path: str, keys: list[str]) -> list[str]:
    """artifact の中の npz のファイルの、配列ごとの値の SHA-256（keys の順）。実験のプロセスの中の記録（formal/observe/sitecustomize.py）と同じ取り方。"""
    arrays = npz.read_arrays(_read(repository, mode, path))
    return [hashlib.sha256(arrays[key][2]).hexdigest() for key in keys]


def observed_call(repository: str, mode: str, variable: str, function: str, call: int | None = None) -> dict:
    """関数の呼び出しの、関数の名前と、渡された引数（設定値）。"""
    record = _call(repository, mode, function, call)
    return {"functionName": record["function"], "arguments": record["settings"]}


def observed_model(repository: str, mode: str, variable: str, function: str, keys: list) -> dict:
    """1 回だけ呼ばれた関数の記録の中の、モデルの名前と層の並び。"""
    model = _at(_call(repository, mode, function), keys)
    return {"name": model["name"], "layers": model["layers"]}


def observed_value(repository: str, mode: str, variable: str, function: str, keys: list, call: int | None = None):
    """関数の呼び出しの、記録の中の値。"""
    return _at(_call(repository, mode, function, call), keys)


def observed_values(repository: str, mode: str, variable: str, sources: list[dict]) -> list:
    """関数の呼び出しの、記録の中の値を並べたもの。sources は、関数（function）、呼び出しの順番（call）、値の場所（keys）の並び。"""
    return [_at(_call(repository, mode, source["function"], source.get("call")), source["keys"]) for source in sources]


def observed_array_key(repository: str, mode: str, variable: str, path: str, function: str, keys: list, call: int | None = None) -> str:
    """関数に渡された配列が、artifact の中の npz のファイルの、どの名前の配列か。値の SHA-256 で対応させる。"""
    checksum = _at(_call(repository, mode, function, call), keys)
    names = [key for key, (shape, descr, data) in npz.read_arrays(_read(repository, mode, path)).items()
             if hashlib.sha256(data).hexdigest() == checksum]
    if len(names) != 1:
        raise ValueError(f"値が一致する配列が、ファイルに {len(names)} 個ある")
    return names[0]


def observed_fields(repository: str, mode: str, variable: str, function: str, names: list[str]) -> list[dict]:
    """1 回だけ呼ばれた関数が返した配列の、型、件数（最初の次元）、1 件の形（残りの次元）。名前は、返した順に names を付ける。"""
    returned = _call(repository, mode, function)["returned"]
    if len(returned) != len(names):
        raise ValueError(f"{function} が返した配列が {len(returned)} 個ある")
    return [{"name": name, "type": array["dtype"], "count": array["shape"][0], "shape": array["shape"][1:]}
            for name, array in zip(names, returned)]


def observed_names(repository: str, mode: str, variable: str, function: str, keys: list) -> list[str]:
    """1 回だけ呼ばれた関数の記録の中の、(名前, 回数) の並びの、名前。"""
    return [name for name, count in _at(_call(repository, mode, function), keys)]


def observed_epochs_using_all_rows(repository: str, mode: str, variable: str, function: str, model: str, array: str) -> int:
    """関数の呼び出しの間に、モデルに渡された行を、渡された順に、データの件数ごとに区切ったとき、データの行と一致した区切りの数。

    行は、値の SHA-256 で比べる。区切りの中の順番は問わない。"""
    call = _call(repository, mode, function)
    data = sorted(call["arrays"][array]["rowSha256s"])
    used = call["forward"][model]["inputRowSha256s"]
    return sum(sorted(used[start:start + len(data)]) == data for start in range(0, len(used), len(data)))


def observed_common_row_count(repository: str, mode: str, variable: str, first: dict, second: dict) -> int:
    """2 つの配列に共通する行の数。行は、値の SHA-256 で比べる。first と second は、関数（function）、呼び出しの順番（call）、行ごとの SHA-256 の場所（keys）。"""
    rows = [set(_at(_call(repository, mode, source["function"], source.get("call")), source["keys"])) for source in (first, second)]
    return len(rows[0] & rows[1])


def observed_writers(repository: str, mode: str, variable: str, path: str) -> list[str]:
    """そのファイルに、書く操作（開く、書く、切り詰める、名前を変える、消す）をした関数。重なりを除いて、名前の順。

    OS の観測の記録から読む。書いた関数が読めなかった操作は、"(不明)" とする。"""
    events = json.loads(_read(repository, mode, OBSERVED_WRITES_PATH))["events"]
    return sorted({event["writer"] or "(不明)" for event in events if event["path"] == path})


def agent_log_check(repository: str, mode: str, variable: str, locations: list[str], dataset: str) -> dict:
    """agent のログの照合の結果。ログは、hook が、リポジトリのブランチ（agent-log）に、少しずつ足したもの。

    locations は、場所のブラックリスト。中身のブラックリストは、その名前のデータセットの、テストデータの行ごとのハッシュ値（データを用意したときの記録）。
    unanchoredToolCallCount は、ログにある道具の呼び出しのうち、hook の値が付いていないものの数。rewriteCount は、ブランチの書き換えと削除の数。pushCountAfterRunStart は、実験の run の起動より後に、ブランチに足された数。どちらも、GitHub の操作の記録から取る。"""
    branch = agent_log_hook.LOG_BRANCH
    subprocess.run(["git", "fetch", "--quiet", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"], check=True)
    logs, pushed = agent_log.read_branch(Path("."), f"origin/{branch}")
    activities = [activity for page in json.loads(_gh("api", "--paginate", "--slurp", f"repos/{repository}/activity?ref={branch}&per_page=100"))
                  for activity in page]
    blacklisted = set(prepared_dataset(repository, mode, variable, dataset)["testRowSha256s"])
    return agent_log.check(logs, pushed, locations, blacklisted) | {
        "rewriteCount": agent_log.rewrite_count(activities),
        "pushCountAfterRunStart": agent_log.push_count_after(activities, _evidence_run(repository, mode)["created_at"])}


QUERIES = {"GitHub": {f.__name__: f for f in (
    artifact_digest, downloaded_artifact_digest, declaration_checksum, experiment_output, artifact_json, prepared_dataset, file_array_checksums, observed_call, observed_model,
    observed_value, observed_values, observed_array_key, observed_fields, observed_names, observed_epochs_using_all_rows,
    observed_common_row_count, observed_writers, agent_log_check)}}
