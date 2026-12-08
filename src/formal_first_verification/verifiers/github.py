"""検証器。確かめてから値を返す。claims の形は知らない。

問い合わせは (repository, mode, 変数名, **args) を受ける。mode は "full"（本番）か "sanity"（試運転）。
値の元になる run は、その mode の成功した最新の run。番号は claims に書かない。
"""
import functools
import hashlib
import io
import json
import re
import subprocess
import zipfile
from fractions import Fraction
from pathlib import Path

import jinja2.sandbox

from .. import npz
from ..observation import agent_log_hook
from . import agent_log

BRANCH = "main"
EXPERIMENT_WORKFLOW = "run_experiment.yml"
ARTIFACT = "run-output"
OUTPUT_PATH = "outputs/results/metrics.json"
PREPARED_PATH = "prepared.json"
OBSERVED_OPERATIONS_PATH = "observed_operations.json"
LLM_EXCHANGES_PATH = "llm_exchanges.jsonl"
# OS の観測の記録のうち、書く操作
WRITE_OPERATIONS = {"open", "write", "truncate", "rename", "unlink"}
SCHEMA_PATH = "formal/claims.json"


def _gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


@functools.cache
def _runs(repository: str, mode: str, workflow: str = EXPERIMENT_WORKFLOW) -> list[dict]:
    """そのワークフロー（既定は、実験）の、その mode の run（失敗したものも含む）。新しい順。mode は起動時の入力で、run の名前の末尾に入っている。"""
    # ponytail: run が 100 件を超えたら、ページをめくる必要がある
    runs = json.loads(_gh("api", f"repos/{repository}/actions/workflows/{workflow}/runs?branch={BRANCH}&per_page=100"))
    return [run for run in runs["workflow_runs"] if run["display_title"].split()[-1] == mode]


def _evidence_run(repository: str, mode: str) -> dict:
    succeeded = [run for run in _runs(repository, mode) if run["conclusion"] == "success"]
    if not succeeded:
        raise ValueError(f"成功した {mode} の run が無い")
    return succeeded[0]


@functools.cache
def _artifact_record(repository: str, run: int, name: str = ARTIFACT) -> dict:
    """その run の、その名前の artifact（既定は、実験の出力）について、GitHub が記録しているもの（番号、digest）。"""
    artifacts = json.loads(_gh("api", f"repos/{repository}/actions/runs/{run}/artifacts"))["artifacts"]
    matches = [a for a in artifacts if a["name"] == name and not a["expired"]]
    if len(matches) != 1:
        raise ValueError(f"run {run} に artifact {name!r} が {len(matches)} 個ある")
    return matches[0]


@functools.cache
def _archive(repository: str, run: int, name: str = ARTIFACT) -> bytes:
    """その run の artifact を、GitHub から取得したもの（zip）。"""
    return subprocess.run(["gh", "api", f"repos/{repository}/actions/artifacts/{_artifact_record(repository, run, name)['id']}/zip"],
                          check=True, capture_output=True).stdout


def _digest(archive: bytes) -> str:
    return "sha256:" + hashlib.sha256(archive).hexdigest()


@functools.cache
def _artifact(repository: str, run: int, name: str = ARTIFACT) -> zipfile.ZipFile:
    """artifact がその run のもので、中身が GitHub の記録した digest と一致することを確かめて開く。"""
    archive = _archive(repository, run, name)
    if _digest(archive) != _artifact_record(repository, run, name)["digest"]:
        raise ValueError(f"artifact {name!r} の中身が、GitHub の記録した digest と一致しない")
    return zipfile.ZipFile(io.BytesIO(archive))


def _read(repository: str, mode: str, path: str) -> bytes:
    return _artifact(repository, _evidence_run(repository, mode)["id"]).read(path)


def _at(value, keys: list):
    for key in keys:
        value = value[key]
    return value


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


def artifact_line_count(repository: str, mode: str, variable: str, path: str, pattern: str) -> int:
    """artifact にある文字のファイルの、正規表現に合う行の数。"""
    return sum(bool(re.search(pattern, line)) for line in _read(repository, mode, path).decode(errors="replace").splitlines())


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


def _events(repository: str, mode: str) -> list[dict]:
    return json.loads(_read(repository, mode, OBSERVED_OPERATIONS_PATH))["events"]


def _under(path: str | None, folder: str) -> bool:
    return path is not None and (path == folder or path.startswith(folder.rstrip("/") + "/"))


def observed_writers(repository: str, mode: str, variable: str, path: str) -> list[str]:
    """そのファイル（フォルダなら、その下のファイル）に、書く操作（開く、書く、切り詰める、名前を変える、消す）をした関数。重なりを除いて、名前の順。

    OS の観測の記録から読む。書いた関数が読めなかった操作は、"(不明)" とする。"""
    return sorted({event["writer"] or "(不明)" for event in _events(repository, mode)
                   if event["operation"] in WRITE_OPERATIONS and _under(event["path"], path)})


def observed_operations(repository: str, mode: str, variable: str, operation: str, folder: str) -> list[tuple[str, int]]:
    """そのフォルダの下のファイルに、操作（write = 書く操作、read = 読み込み）をした関数と、その関数が操作したファイルの数。関数の名前の順。

    read は、中身をすべて読んだ（開いてから閉じるまでに読んだバイト数が、ファイルの大きさ以上の）ファイルを数える。
    すべては読まなかったファイルは、関数の名前に「（一部だけ読んだ）」を付けて、別に数える。
    OS の観測の記録から読む。関数が読めなかった操作は、"(不明)" とする。"""
    files: dict[str, set[str]] = {}
    partly: dict[str, set[str]] = {}
    for event in _events(repository, mode):
        if not _under(event["path"], folder):
            continue
        function = event["writer"] or "(不明)"
        if operation == "write" and event["operation"] in WRITE_OPERATIONS:
            files.setdefault(function, set()).add(event["path"])
        elif operation == "read" and event["operation"] == "read":
            (files if event["bytesRead"] >= event["size"] else partly).setdefault(function, set()).add(event["path"])
    # 一度でもすべて読んだファイルは、一部だけ読んだほうには数えない
    for function, paths in partly.items():
        if paths - files.get(function, set()):
            files[f"{function}（一部だけ読んだ）"] = paths - files.get(function, set())
    return [(function, len(paths)) for function, paths in sorted(files.items())]


def observed_connections(repository: str, mode: str, variable: str) -> list[tuple[str, int]]:
    """実験のプロセスが接続した相手（住所と番号）。重なりを除いて、順に並べる。OS の観測の記録から読む。"""
    return sorted({(event["address"], event["port"]) for event in _events(repository, mode) if event["operation"] == "connect"})


def _output_files(repository: str, mode: str, folder: str) -> dict[str, bytes]:
    """artifact の、実験の出力のフォルダの下のファイル。名前（拡張子を除く）→ 中身。"""
    archive = _artifact(repository, _evidence_run(repository, mode)["id"])
    prefix = f"outputs/{folder.rstrip('/')}/"
    return {Path(name).stem: archive.read(name) for name in archive.namelist() if name.startswith(prefix) and not name.endswith("/")}


def output_json_values(repository: str, mode: str, variable: str, folder: str, key: str) -> list:
    """実験の出力のフォルダの下の JSON のファイルの、キーの値。ファイルの名前の順。小数は書かれた桁のままの有理数で読む。"""
    return [json.loads(text, parse_float=Fraction)[key] for _, text in sorted(_output_files(repository, mode, folder).items())]


def _exchanges(repository: str, mode: str) -> list[dict]:
    """中継が記録した、LLM の API とのやりとり。記録の順。"""
    return [json.loads(line) for line in _read(repository, mode, LLM_EXCHANGES_PATH).decode().splitlines() if line]


def llm_response_values(repository: str, mode: str, variable: str, keys: list, fields: list) -> list:
    """中継が記録した、成功したレスポンスごとの、キーをたどった先の値。記録の順。

    fields が空でなければ、その値（欄の集まり）から、fields の欄だけを、その順に、JSON の文字で並べたものにする。
    キーや欄が無いレスポンスがあれば、値は取れない。"""
    values = [_at(exchange["response"], keys) for exchange in _exchanges(repository, mode) if exchange["status"] == 200]
    return [[json.dumps(value[field], ensure_ascii=False) for field in fields] for value in values] if fields else values


def chat_template_check(repository: str, mode: str, variable: str, template: str, arguments: dict, prompt_keys: list) -> dict:
    """成功したやりとりごとに、リクエストの messages に、宣言した chat template を当てたものを、
    レスポンスにある、モデルの入力のプロンプト（prompt_keys をたどった先）と比べた結果。

    template に渡すのは、messages、add_generation_prompt（真）、arguments（宣言した、template の引数）だけ。日付などは渡さない。
    当てられなかったもの（template が、渡していないものを呼んだ）は、一致しない数に入る。"""
    compiled = jinja2.sandbox.ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True).from_string(template)
    succeeded = [exchange for exchange in _exchanges(repository, mode) if exchange["status"] == 200]
    mismatched = 0
    for exchange in succeeded:
        try:
            rendered = compiled.render(messages=exchange["request"]["messages"], add_generation_prompt=True, **arguments)
        except jinja2.TemplateError:
            rendered = None
        mismatched += rendered != _at(exchange["response"], prompt_keys)
    return {"responseCount": len(succeeded), "mismatchedPromptCount": mismatched}


def prompt_template_check(repository: str, mode: str, variable: str, prompts: str, inputs: str, input_name: str, template: str,
                          placeholder: str) -> dict:
    """実験が書いたプロンプトのファイルを、用意した入力に、ひな形を当てたもの（ひな形の placeholder を、その行の入力に置き換えたもの）と比べた結果。

    prompts は、実験が書いたプロンプトのフォルダ（ファイルの名前は、行の名前）。inputs は、用意した入力のフォルダ（<行の名前>/<input_name>）。
    template と placeholder は、当てたものを、そのまま返す（宣言と同じかは、Lean が比べる）。入力が無い行のプロンプトは、一致しない数に入る。"""
    written = {name: text.decode() for name, text in _output_files(repository, mode, prompts).items()}
    given = {name: text.decode() for name, text in _artifact_files(repository, mode, f"outputs/{inputs.rstrip('/')}/", input_name).items()}
    return {"template": template, "placeholder": placeholder, "promptCount": len(written),
            "mismatchedPromptCount": sum(name not in given or text != template.replace(placeholder, given[name]) for name, text in written.items())}


def _content(response) -> str:
    """OpenAI 互換の API のレスポンスの、最初の選択肢の文。無ければ空。"""
    try:
        return response["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return ""


def llm_exchange_check(repository: str, mode: str, variable: str, prompts: str, responses: str, inputs: str, input_name: str,
                       dataset: str) -> dict:
    """中継が記録した、LLM の API とのやりとりを、実験の出力と照らした結果。

    prompts と responses は、実験が書いたプロンプトとレスポンスのフォルダ（ファイルの名前は、行の名前）。inputs は、用意した入力のフォルダ
    （<行の名前>/<input_name>）。リクエストの本文は、messages が、利用者の発言 1 つ（プロンプト）である形を見る。
    answerLineCount は、リクエストのプロンプトの行のうち、正解だけにある行（データを用意したときの記録）の数。"""
    exchanges = _exchanges(repository, mode)
    written_prompts = {name: text.decode() for name, text in _output_files(repository, mode, prompts).items()}
    written_responses = {name: text.decode() for name, text in _output_files(repository, mode, responses).items()}
    given = {name: text.decode() for name, text in _artifact_files(repository, mode, f"outputs/{inputs.rstrip('/')}/", input_name).items()}
    answer_lines = set(prepared_dataset(repository, mode, variable, dataset)["testLineSha256s"])
    by_prompt = {text: name for name, text in written_prompts.items()}
    settings = lambda exchange: sorted((key, json.dumps(value, ensure_ascii=False)) for key, value in exchange["request"].items() if key != "messages")
    sent, unmatched, mismatched, answer_line_count = set(), 0, 0, 0
    for exchange in exchanges:
        messages = exchange["request"].get("messages") if isinstance(exchange["request"], dict) else None
        prompt = messages[0].get("content") if isinstance(messages, list) and len(messages) == 1 and messages[0].get("role") == "user" else None
        if prompt not in by_prompt:
            unmatched += 1
            continue
        name = by_prompt[prompt]
        sent.add(name)
        answer_line_count += sum(hashlib.sha256(line.strip().encode()).hexdigest() in answer_lines for line in prompt.splitlines())
        received = _content(exchange["response"]) if exchange["status"] == 200 else ""
        mismatched += written_responses.get(name) != received
    first = settings(exchanges[0]) if exchanges else []
    return {"requestCount": len(exchanges), "failedCount": sum(exchange["status"] != 200 for exchange in exchanges),
            "upstreams": sorted({exchange.get("url", "") for exchange in exchanges}),
            "requestSettings": first, "settingsDifferCount": sum(settings(exchange) != first for exchange in exchanges),
            "responseModels": sorted({exchange["response"].get("model", "") for exchange in exchanges
                                      if exchange["status"] == 200 and isinstance(exchange["response"], dict)}),
            "unmatchedRequestCount": unmatched, "unsentPromptCount": len(set(written_prompts) - sent), "mismatchedResponseCount": mismatched,
            "promptWithoutInputCount": sum(given.get(name) is None or given[name] not in text for name, text in written_prompts.items()),
            "answerLineCount": answer_line_count}


def _artifact_files(repository: str, mode: str, prefix: str, name: str) -> dict[str, bytes]:
    """artifact の、prefix の下の <行の名前>/<name> のファイル。行の名前 → 中身。"""
    archive = _artifact(repository, _evidence_run(repository, mode)["id"])
    return {Path(path).parent.name: archive.read(path) for path in archive.namelist() if path.startswith(prefix) and Path(path).name == name}


def submission_check(repository: str, mode: str, variable: str, responses: str, submissions: str, inputs: str, input_name: str) -> dict:
    """実験が書いた提出のファイルを、レスポンスと入力のファイルと照らした結果。

    fromResponseAndInputCount は、空でなく、どの行（前後の空白を除いたもの）も、同じ名前のレスポンスか入力の中にある提出の数。"""
    written_responses = {name: text.decode() for name, text in _output_files(repository, mode, responses).items()}
    given = {name: text.decode() for name, text in _artifact_files(repository, mode, f"outputs/{inputs.rstrip('/')}/", input_name).items()}
    written = {name: text.decode() for name, text in _output_files(repository, mode, submissions).items()}
    composed = lambda name, text: all(line.strip() in written_responses.get(name, "") or line.strip() in given.get(name, "")
                                      for line in text.splitlines() if line.strip())
    return {"submissionCount": len(written), "emptyCount": sum(not text.strip() for text in written.values()),
            "fromResponseAndInputCount": sum(bool(text.strip()) and composed(name, text) for name, text in written.items())}


def _problem(path: str, folder: str) -> str:
    """フォルダの下のパスの、問題の名前（フォルダの直下の名前。ファイルなら拡張子を除く）。"""
    return Path(path[len(folder.rstrip("/")) + 1:].split("/")[0]).stem


def observed_problem_correspondence(repository: str, mode: str, variable: str, write_folder: str, read_folders: list[str]) -> dict:
    """write_folder に書いたファイルごとに、その前（一つ前の書き込みの後）に中身をすべて読んだ read_folders のファイルが、
    どのフォルダについても、書いたファイルと同じ問題の名前のものだけであったか。OS の観測の記録の順で見る。

    writtenCount は、書いた問題の数。matchedCount は、そのうち、読んだファイルが、すべてのフォルダで、同じ問題のものだけだった数。"""
    read_since: dict[str, set[str]] = {}
    written, matched, last = set(), 0, None
    for event in _events(repository, mode):
        folder = next((folder for folder in read_folders if _under(event["path"], folder)), None)
        if event["operation"] == "read" and folder is not None and event["bytesRead"] >= event["size"]:
            read_since.setdefault(folder, set()).add(_problem(event["path"], folder))
        elif event["operation"] in WRITE_OPERATIONS and _under(event["path"], write_folder):
            name = _problem(event["path"], write_folder)
            if name == last:
                continue  # 同じファイルへの、続きの書き込み
            last = name
            written.add(name)
            matched += set(read_since) == set(read_folders) and all(names == {name} for names in read_since.values())
            read_since = {}
    return {"writtenCount": len(written), "matchedCount": matched}


def experiment_run_count(repository: str, mode: str, variable: str) -> int:
    """実験の workflow の、その mode の run の数。失敗したものも、途中のものも含む（GitHub の記録）。"""
    return len(_runs(repository, mode))


def agent_log_check(repository: str, mode: str, variable: str, locations: list[str], dataset: str) -> dict:
    """agent のログの照合の結果。ログは、hook が、リポジトリのブランチ（agent-log）に、少しずつ足したもの。

    locations は、場所のブラックリスト。中身のブラックリストは、その名前のデータセットの、テストデータの行ごとのハッシュ値（データを用意したときの記録）。
    unanchoredToolCallCount は、ログにある道具の呼び出しのうち、hook の値が付いていないものの数。rewriteCount は、ブランチの書き換えと削除の数。pushCountAfterRunStart は、実験の run の起動より後に、ブランチに足された数。どちらも、GitHub の操作の記録から取る。"""
    branch = agent_log_hook.LOG_BRANCH
    subprocess.run(["git", "fetch", "--quiet", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"], check=True)
    logs, pushed = agent_log.read_branch(Path("."), f"origin/{branch}")
    activities = [activity for page in json.loads(_gh("api", "--paginate", "--slurp", f"repos/{repository}/activity?ref={branch}&per_page=100"))
                  for activity in page]
    prepared = prepared_dataset(repository, mode, variable, dataset)
    return agent_log.check(logs, pushed, locations, set(prepared.get("testRowSha256s", [])), set(prepared.get("testLineSha256s", []))) | {
        "rewriteCount": agent_log.rewrite_count(activities),
        "pushCountAfterRunStart": agent_log.push_count_after(activities, _evidence_run(repository, mode)["created_at"])}


def user_arxiv_ids(repository: str, mode: str, variable: str) -> list[str]:
    """agent のログの、利用者の発言にある arXiv の URL の、識別子と版（arXiv:<番号><版>）。重なりを除いて、順に並べる。"""
    branch = agent_log_hook.LOG_BRANCH
    subprocess.run(["git", "fetch", "--quiet", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"], check=True)
    logs, _ = agent_log.read_branch(Path("."), f"origin/{branch}")
    return agent_log.user_arxiv_ids([line for lines in logs.values() for line in lines])


def user_github_commits(repository: str, mode: str, variable: str) -> list[str]:
    """agent のログの、利用者の発言にある GitHub の commit の URL の、リポジトリと commit（github:<持ち主>/<名前>@<commit>）。重なりを除いて、順に並べる。"""
    branch = agent_log_hook.LOG_BRANCH
    subprocess.run(["git", "fetch", "--quiet", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"], check=True)
    logs, _ = agent_log.read_branch(Path("."), f"origin/{branch}")
    return agent_log.user_github_commits([line for lines in logs.values() for line in lines])


QUERIES = {"GitHub": {f.__name__: f for f in (
    artifact_digest, downloaded_artifact_digest, declaration_checksum, experiment_output, artifact_json, artifact_line_count, prepared_dataset,
    file_array_checksums, observed_writers, observed_operations, observed_connections, observed_problem_correspondence, output_json_values,
    llm_exchange_check, llm_response_values, chat_template_check, prompt_template_check, submission_check, experiment_run_count,
    agent_log_check, user_arxiv_ids, user_github_commits)}}
