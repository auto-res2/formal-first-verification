"""観測。実行の入口と、プロセスの外で測る部分。

  run      宣言（formal/claims.json）が指定する commit を取り出し、その中身だけで実験を実行する
  execute  データを用意し、実験を実行し、観測したものを run-output/ に集める（取り出した commit の中で呼ばれる）
"""
import hashlib
import json
import math
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from .. import npz
from ..schema import claims
from ..verifiers import agent_log, mapping
from . import sanity_sbml

# 実験リポジトリの formal/。命令は、リポジトリの一番上で動かす
FORMAL = Path("formal")
RUN_OUTPUT = Path("run-output")
SCHEMA = FORMAL / "claims.json"
EXECUTION = Path("execution")
THREAD_COUNT_VARIABLES = ["OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"]
# npy の型の表記と、記録の処理が書く型の名前（numpy の dtype の名前）
NUMPY_TYPE_NAMES = {"|u1": "uint8", "|i1": "int8", "<i4": "int32", "<i8": "int64", "<f4": "float32", "<f8": "float64"}


def run(mode: str) -> None:
    # 対象の commit は、共通の補題の宣言（L01.value）
    commit = re.search(r'def L01\.value : String := "([0-9a-f]{40})"',
                       "\n".join(declaration["lean"] for declaration in json.loads(SCHEMA.read_text(encoding="utf-8"))["declarations"])).group(1)
    subprocess.run(["git", "worktree", "add", "--detach", str(EXECUTION), commit], check=True)
    subprocess.run([sys.executable, "-m", "formal_first_verification", "execute", mode], cwd=EXECUTION, check=True)
    shutil.rmtree(RUN_OUTPUT, ignore_errors=True)
    shutil.copytree(EXECUTION / RUN_OUTPUT, RUN_OUTPUT)
    # 取り出した commit の番号と、取り出した後に書き換えたファイルの有無は、実験コードとは別に記録する
    head = subprocess.run(["git", "-C", str(EXECUTION), "describe", "--always", "--abbrev=40", "--dirty", "--exclude", "*"],
                          check=True, capture_output=True, text=True).stdout.strip()
    _write("repository_commit.json", {"commit": head})
    # 仕様 S が名前で指すライブラリの部品が、実験の環境にあるかは、実験の Python で調べる
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    python = json.loads((EXECUTION / FORMAL / "execution.json").read_text(encoding="utf-8"))["command"][0]
    found = subprocess.run([python, str(Path(__file__).parent / "library_names.py"), json.dumps(claims.library_names(record))],
                           cwd=EXECUTION, check=True, capture_output=True, text=True).stdout
    _write("library_names.json", json.loads(found))


def _write(name: str, value) -> None:
    (RUN_OUTPUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _prepare_dataset(dataset: dict, mode: str) -> dict:
    return (_prepare_parquet if dataset.get("kind") == "parquet" else _prepare_npz)(dataset, mode)


# 正解の行として照合に使う、行の長さの下限（短い行は、たまたま一致する）
MINIMUM_TEST_LINE_LENGTH = 20


def _prepare_parquet(dataset: dict, mode: str) -> dict:
    """表のファイル（parquet）を取得し、行ごとに、列の中身をファイルに書き分ける。正解の列は、実験の入力とは別の場所に書く。

    files は、列、ファイルの名前、書く場所（places。その下の <行の名前>/<ファイルの名前> に書く）、正解か（test）。
    試運転では、合成の行（sanity の generator）で同じ形の表を作る（本番のデータで先に実験しないため）。"""
    import pyarrow as arrow
    import pyarrow.parquet as parquet

    path = Path(dataset["path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode == "sanity":
        rows = {"sbml": sanity_sbml.rows}[dataset["sanity"]["generator"]](dataset["sanity"]["count"])
        parquet.write_table(arrow.Table.from_pylist(rows), path)
        location = f"sanity:{dataset['name']}"
    else:
        location = dataset["location"]
        path.write_bytes(urllib.request.urlopen(location).read())
    table = parquet.read_table(path)
    instances = table.column(dataset["instance_column"]).to_pylist()
    test_lines = set()
    for row, instance in enumerate(instances):
        contents = {}
        for file in dataset["files"]:
            contents[file["name"]] = table.column(file["column"])[row].as_py()
            for place in file["places"]:
                target = Path(place) / instance / file["name"]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(contents[file["name"]], encoding="utf-8")
        # 正解のファイルの行のうち、正解でないファイルに無い行。agent のログと、LLM への入力の照合に使う
        given = {line.strip() for file in dataset["files"] if not file.get("test") for line in contents[file["name"]].splitlines()}
        test_lines |= {line.strip() for file in dataset["files"] if file.get("test") for line in contents[file["name"]].splitlines()
                       if len(line.strip()) >= MINIMUM_TEST_LINE_LENGTH and line.strip() not in given}
    return {"name": dataset["name"], "location": location, "checksum": hashlib.sha256(path.read_bytes()).hexdigest(),
            "fields": [{"name": field.name, "type": str(field.type), "count": table.num_rows, "shape": []} for field in table.schema],
            "testLineSha256s": sorted(hashlib.sha256(line.encode()).hexdigest() for line in test_lines)}


def _prepare_npz(dataset: dict, mode: str) -> dict:
    """データのファイル（npz）を、実験が読む場所に用意する。試運転では、乱数の配列を書く（本番のデータで先に実験しないため）。"""
    path = Path(dataset["path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode == "sanity":
        generator = random.Random(0)
        arrays = {}
        for array in dataset["sanity"]:
            count = math.prod(array["shape"])
            # ラベル（1 次元）は 0〜9、画像は 0〜255
            data = bytes(generator.randrange(10) for _ in range(count)) if len(array["shape"]) == 1 else generator.randbytes(count)
            arrays[array["key"]] = (array["shape"], "|u1", data)
        npz.write_arrays(path, arrays)
        location = f"sanity:{dataset['name']}"
    else:
        location = dataset["location"]
        path.write_bytes(urllib.request.urlopen(location).read() if "://" in location else Path(location).read_bytes())
    arrays = npz.read_arrays(path)
    # テストデータの、行ごとのハッシュ値。agent のログの照合に使う。1 件が 1 つの値だけの配列（ラベル）は、行として短すぎるので、取らない
    test_rows = sorted({row for key in dataset["test_arrays"] if len(arrays[key][0]) >= 2 for row in agent_log.row_sha256s(*arrays[key])})
    # 項目は、ファイルの中の配列。名前、型、件数（最初の次元）、1 件の形（残りの次元）
    return {"name": dataset["name"], "location": location, "checksum": hashlib.sha256(path.read_bytes()).hexdigest(),
            "fields": [{"name": key, "type": NUMPY_TYPE_NAMES.get(arrays[key][1], arrays[key][1]), "count": arrays[key][0][0],
                        "shape": arrays[key][0][1:]} for key in sorted(arrays)], "testRowSha256s": test_rows}


def _gpu_names() -> list[str]:
    if not shutil.which("nvidia-smi"):
        return []
    listed = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True).stdout
    return [line.strip() for line in listed.splitlines() if line.strip()]


def _environment() -> dict:
    """計算機の OS、CPU、メモリ、GPU。実験コードではなく、ここで測る。"""
    release = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
    processors = Path("/proc/cpuinfo").read_text().strip().split("\n\n")
    fields = [dict((key.strip(), value.strip()) for key, value in (line.split(":", 1) for line in processor.splitlines() if ":" in line))
              for processor in processors]
    return {"osName": release["NAME"].strip('"'), "osVersion": release["VERSION_ID"].strip('"'), "kernelRelease": platform.release(),
            "cpuModel": fields[0].get("model name", ""), "cpuArchitecture": platform.machine(),
            "physicalCoreCount": len({(field.get("physical id"), field.get("core id")) for field in fields}),
            "logicalCpuCount": os.cpu_count(),
            # メモリは実測が公称をわずかに下回るので、GiB の端数を切り上げる
            "memoryGibibytes": math.ceil(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30),
            "gpuNames": _gpu_names(), "nodeCount": 1}


def _process_tree(root: int) -> list[int]:
    parents = {}
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            try:
                parents[int(entry.name)] = int((entry / "stat").read_text().rsplit(")", 1)[1].split()[1])
            except (OSError, IndexError):
                pass
    tree, frontier = [root], [root]
    while frontier:
        frontier = [pid for pid, parent in parents.items() if parent in frontier]
        tree += frontier
    return tree


def _status(pid: int) -> dict:
    try:
        return dict(line.split(":", 1) for line in Path(f"/proc/{pid}/status").read_text().splitlines())
    except OSError:
        return {}


def _gpu_process_ids() -> set[int]:
    if not shutil.which("nvidia-smi"):
        return set()
    listed = subprocess.run(["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"], capture_output=True, text=True).stdout
    return {int(line) for line in listed.split() if line.isdigit()}


def _run_and_monitor(command: list[str], environment: dict, watched: list[Path], watched_reads: list[Path], code_paths: list[str]) -> dict:
    """実験のプロセスを、見張り役（OS の観測）の下で起動し、終わるまで、プロセスの数、スレッドの数、メモリ使用量、GPU を使うプロセスの数を測る。

    watched のファイル（フォルダ）への書き込みと、watched_reads のファイル（フォルダ）を読むために開くこと、外への接続は、
    見張り役が、observed_operations.json に記録する。"""
    writes, process_id_file, environment_file = (RUN_OUTPUT / name for name in ("observed_operations.json", "process_id", "environment.tmp.json"))
    environment_file.write_text(json.dumps(environment))
    observer = subprocess.Popen([sys.executable, "-m", "formal_first_verification.observation.os_trace", "--output", str(writes),
                                 "--process-id-file", str(process_id_file), "--environment-file", str(environment_file),
                                 *[argument for path in watched for argument in ("--watch", str(path))],
                                 *[argument for path in watched_reads for argument in ("--watch-read", str(path))],
                                 *[argument for path in code_paths for argument in ("--code", path)], "--", *command])
    while not (process_id_file.exists() and process_id_file.read_text()):
        if observer.poll() is not None:
            sys.exit("見張り役（OS の観測）が、起動できなかった")
        time.sleep(0.001)
    experiment = int(process_id_file.read_text())
    peak = {"peakMemoryMebibytes": 0, "peakThreadCount": 0, "peakProcessCount": 0, "peakGpuProcessCount": 0}
    while observer.poll() is None:
        statuses = [status for status in map(_status, _process_tree(experiment)) if "Threads" in status]
        memory = max((int(status.get("VmRSS", "0 kB").split()[0]) for status in statuses), default=0)
        peak["peakMemoryMebibytes"] = max(peak["peakMemoryMebibytes"], math.ceil(memory / 1024))
        peak["peakThreadCount"] = max(peak["peakThreadCount"], sum(int(status["Threads"]) for status in statuses))
        peak["peakProcessCount"] = max(peak["peakProcessCount"], len(statuses))
        peak["peakGpuProcessCount"] = max(peak["peakGpuProcessCount"], len(_gpu_process_ids() & set(_process_tree(experiment))))
        time.sleep(0.01)
    process_id_file.unlink()
    environment_file.unlink()
    if observer.returncode != 0:
        sys.exit(f"実験のコマンドが失敗した: {command}")
    # 終了時に OS が報告する、実験のプロセスの最大のメモリ使用量（KiB）。見張り役が、受け取って記録している
    return {"final": {"maxMemoryMebibytes": math.ceil(json.loads(writes.read_text())["maxMemoryKibibytes"] / 1024)}, "sampled": peak}


def _start_llm_proxy(proxy: dict) -> subprocess.Popen:
    """LLM の API との通信の中継を、実験のプロセスの外で起動する。鍵は、中継のプロセスだけが持つ。"""
    started = subprocess.Popen([sys.executable, "-m", "formal_first_verification.observation.llm_proxy", "--upstream", proxy["upstream"],
                                "--key-variable", proxy["key_variable"], "--port", str(proxy["port"]),
                                "--output", str(RUN_OUTPUT / "llm_exchanges.jsonl")])
    for _ in range(500):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{proxy['port']}/", timeout=1)
        except urllib.error.HTTPError:
            return started  # 中継が応答した（GET は受け付けないので、501 が返る）
        except OSError:
            time.sleep(0.02)
    sys.exit("LLM の中継が、起動できなかった")


def execute(mode: str) -> None:
    config = json.loads((FORMAL / "execution.json").read_text(encoding="utf-8"))
    shutil.rmtree(RUN_OUTPUT, ignore_errors=True)
    RUN_OUTPUT.mkdir()
    _write("prepared.json", [_prepare_dataset(dataset, mode) for dataset in config["datasets"]])
    subprocess.run(config["setup_command"], check=True)

    # 並列数は、スレッドの数を決める環境変数と、使える GPU の指定で渡す
    parallelism = config["parallelism"]
    variables = {name: str(parallelism["threadCount"]) for name in THREAD_COUNT_VARIABLES}
    variables["CUDA_VISIBLE_DEVICES"] = ",".join(str(n) for n in range(parallelism["gpuCount"]))
    environment = os.environ | variables
    proxy = config.get("llm_proxy")
    if proxy:
        started = _start_llm_proxy(proxy)
        # 実験のプロセスには、鍵を渡さない。中継の場所だけを渡す
        environment.pop(proxy["key_variable"], None)
        variables[proxy["base_url_variable"]] = f"http://127.0.0.1:{proxy['port']}/v1"
        environment |= variables
    code_paths = [str(Path(path).resolve()) for path in config["code_paths"]]
    # 実験の出力とデータへの書き込み、読むために開くファイル、外への接続は、OS の観測で見る
    watched = [Path(path).resolve() for path in config["outputs"] + config.get("watch_writes", [])]
    try:
        usage = _run_and_monitor(config["command"], environment, watched, [Path(path).resolve() for path in config.get("watch_reads", [])],
                                 code_paths)
    finally:
        if proxy:
            started.terminate()
    _write("usage.json", usage | {"configured": parallelism})
    _write("environment.json", _environment())

    python = config["command"][0]
    language = subprocess.run([python, "-c", "import platform; print(platform.python_implementation(), platform.python_version())"],
                              check=True, capture_output=True, text=True).stdout.strip()
    installed = subprocess.run([python, "-c", "import importlib.metadata, json; print(json.dumps(sorted([d.metadata['Name'].lower(), d.version] "
                                              "for d in importlib.metadata.distributions())))"],
                               check=True, capture_output=True, text=True).stdout
    # git から入れたライブラリの、取得元と commit（pip と uv が、入れたときに direct_url.json に書く）
    from_git = subprocess.run([python, "-c", "import importlib.metadata, json; print(json.dumps(sorted([d.metadata['Name'].lower(), u['url'], "
                                             "u['vcs_info']['commit_id']] for d in importlib.metadata.distributions() "
                                             "for u in [json.loads(d.read_text('direct_url.json') or '{}')] if 'vcs_info' in u)))"],
                              check=True, capture_output=True, text=True).stdout
    _write("code.json", {"language": language, "dependencies": json.loads(installed), "gitDependencies": json.loads(from_git),
                         "setupCommand": config["setup_command"], "command": config["command"],
                         "environmentVariables": sorted(map(list, variables.items()))})
    # 入出力の検証: 宣言から決まる入力で、実験コードの関数を呼び、入力と出力を記録する。仕様 S の出力との比べは、検証のときに行う
    recorded = []
    for check in config["mapping_checks"]:
        cases = mapping.generate_cases(check)
        outputs = subprocess.run([python, str(Path(__file__).parent / "mapping_driver.py"), json.dumps(check | {"cases": cases})], check=True, capture_output=True,
                                 text=True, env=os.environ | {"PYTHONPATH": os.pathsep.join(code_paths)}).stdout
        recorded.append(check | {"cases": cases, "outputs": json.loads(outputs)})
    _write("mapping_outputs.json", recorded)
    for path in config["outputs"]:
        target = RUN_OUTPUT / "outputs" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if Path(path).is_dir() else shutil.copyfile)(path, target)
