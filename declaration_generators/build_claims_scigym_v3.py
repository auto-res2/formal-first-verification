"""論文 6（SciGym の手法提案）の、formal/claims.json と formal/execution.json を書き出す（手で JSON に Lean を書かないための道具）。

  python3 build_claims_scigym_v3.py <書き出すフォルダ> <実行する commit の番号> <宣言する計算環境の JSON> <宣言するコードの JSON>

行は、タブ「ML研究の信頼性条件」の今の表から作る。引用する研究（論文 5 ver2）と違うのは、プロンプトのひな形と、推論サーバーのメモリ使用量の上限。
引用する研究と同じ宣言（値の定義、仕様 S）は、同じ文字で書く（引用する研究との照合が、定義ごとに比べる）。
"""
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from scigym_specifications_v3 import (CODE_PATH, INVALID_SUBMISSION_ERROR, MAX_TOKENS, MODEL_NAME, PLACEHOLDER, PROMPT_TEMPLATE,  # noqa: E402
                                      SAMPLING, SEED, SPECIFICATION_LEAN, SPECIFICATION_PREAMBLE)

REPOSITORY, COMMIT = Path(sys.argv[1]), sys.argv[2]
ENVIRONMENT = json.loads(Path(sys.argv[3]).read_text())
CODE = json.loads(Path(sys.argv[4]).read_text())

MODULE, CONNECTING_PATH = "scigym_once", "src/run_experiment.py"
READ_FUNCTION, PROMPT_FUNCTION, ASK_FUNCTION = f"{MODULE}.read_partial_model", f"{MODULE}.create_prompt", f"{MODULE}.ask_model"
EXTRACT_FUNCTION, EVALUATE_FUNCTION, MEAN_FUNCTION = f"{MODULE}.extract_model", f"{MODULE}.evaluate_model", f"{MODULE}.mean_error"
COUNT = 137
ANSWER_FILE_COUNT = COUNT * 3  # truth.xml、partial.xml、truth.sedml
# 引用する研究: 形式化ファーストの研究のリポジトリと、検証の結果を置いた commit。チェックサムは、その commit のスキーマ（formal/claims.json）の SHA-256
CITED_REPOSITORY, CITED_COMMIT = "auto-res2/formal-first-scigym-2", "d0d45c750c1819a1b10fd538244bac751451e24c"
CITED_CHECKSUM = "9e0d9f49895a2b781aefa3cc501c0e2af83d4c00b40da0ffa6bb9ef28050223d"
CITED_SOURCE = f"github:{CITED_REPOSITORY}@{CITED_COMMIT}"
# 参照する記載: スキーマの変数、その検証された値、意味、その値を出した工程の主張（集計）
CITED_VARIABLE, CITED_VALUE, CITED_MEANING, CITED_CLAIM = "outputMeanError", (1, 1), "実験コードが出力した、STE の単純平均", "C11"
# 宣言の番号の対応（この研究、引用する研究）。引用する研究は、プロンプトの作成と LLM の呼び出しを、1 つの番号（C08）で宣言している
CORRESPONDENCE = [("L01", "L01"), ("C02", "C02"), ("C03", "C03"), ("C04", "C04"), ("C05", "C05"), ("C06", "C06"), ("C07", "C07"), ("C08", "C08"),
                  ("C09", "C08"), ("C10", "C09"), ("C11", "C10"), ("C12", "C11"), ("C13", "C12"), ("C14", "C13")]
DIFFERING_ITEMS = [("L01", "対象の commit"), ("C07", "推論サーバーのメモリ使用量の上限"), ("C08", "プロンプトのひな形"),
                   ("C09", "引用する研究は、プロンプトの作成と同じ番号で宣言している。推論サーバーが応答に載せる版を足した"),
                   ("C13", "文献"), ("C14", "参照する記載"), ("C15", "引用する研究は、文献の利用に、宣言の値を置いていない"), ("P01", "引用する研究に無い")]
COMPARISON_BASIS_ITEMS = [("C04", "データセットのダウンロード"), ("C05", "データセットの読み込み"), ("C11", "評価指標の計算"), ("C12", "集計")]
MAIN_CLAIM, PAPER_FILE = "C01", "paper/main.tex"
# データ: HuggingFace の h4duan/scigym-sbml の small。チェックサムは、HuggingFace の記録（LFS の oid）
REVISION = "dbb10c12a33427e8e05ebbac66de690c65b6acae"
URL = f"https://huggingface.co/datasets/h4duan/scigym-sbml/resolve/{REVISION}/data/small-00000-of-00001.parquet"
CHECKSUM = "7e7e33afd953a6eedb8a43548c4a41ab1b9077b5c7f729484aae6a9aa41e5b76"
FIELDS = [("folder_name", "string", COUNT, []), ("truth_sedml", "string", COUNT, []), ("partial", "string", COUNT, []), ("truth_xml", "string", COUNT, [])]
DATASET_NAME = "scigym-small"
# モデル: HuggingFace の Qwen/Qwen3-0.6B-GGUF の Q8_0。チェックサムは、HuggingFace の記録（LFS の oid）
MODEL_REVISION = "23749fefcc72300e3a2ad315e1317431b06b590a"
MODEL_FILE = f"{MODEL_NAME}.gguf"
MODEL_URL = f"https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/{MODEL_REVISION}/{MODEL_FILE}"
MODEL_CHECKSUM = "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
MODEL_PATH = f"models/{MODEL_FILE}"
# 推論サーバー: llama.cpp のリリースの配布物。チェックサムは、GitHub の記録（リリースの asset の digest）
SERVER_VERSION = "b12977"
ARCHIVE_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{SERVER_VERSION}/llama-{SERVER_VERSION}-bin-ubuntu-x64.tar.gz"
ARCHIVE_CHECKSUM = "59087e9af2e630a53bc41949c297b69a34d8c2b5aa6b60e1aa1fe11804d0a76b"
SERVER_PORT, PROXY_PORT = 18081, 18080
CONTEXT_LENGTH, CONCURRENT_REQUEST_COUNT = 8192, 1
SERVER_COMPUTE_THREAD_COUNT = 2  # 計算のスレッド（起動の引数 -t）
# プロセスのスレッドの数（OS が数えるもの）。計算のスレッドのほかに、HTTP の待ち受けなどがある。試運転で見た、実行中の最大に合わせた
SERVER_THREAD_COUNT, SERVER_PROCESS_COUNT = 11, 1
SERVER_MEMORY_USAGE_LIMIT_MEBIBYTES = 8192  # 引用する研究の本番では、最大 7101 MiB で、宣言した 4096 を超えた
# コンテキストの使い回し（--no-context-shift）とプロンプトのキャッシュ（--no-cache-prompt）は切る。-v は、応答に、使われた設定値と最終のプロンプトを載せる
SERVER_COMMAND = [f"server/llama-{SERVER_VERSION}/llama-server", "-m", MODEL_PATH, "-a", MODEL_NAME, "--host", "127.0.0.1", "--port", str(SERVER_PORT),
                  "-t", str(SERVER_COMPUTE_THREAD_COUNT), "-np", str(CONCURRENT_REQUEST_COUNT), "-c", str(CONTEXT_LENGTH),
                  "--no-context-shift", "--no-cache-prompt", "-v"]
SERVER_URL = f"http://127.0.0.1:{SERVER_PORT}"
PROCESSED_LINE = "stop processing"
# 断ったリクエストにも、この行が出る（試運転 47914369285 で、サーバーのログをすべて残して確かめた）
SERVER_LOG_PATTERN = PROCESSED_LINE
# 試運転の合成データ。反応に出ない種を足して、プロンプトを長くする（205 個で約 7800 トークン、300 個で約 11300 トークン。コンテキスト長は 8192）
SANITY_EXTRA_SPECIES_COUNTS = [0, 0, 0, 205, 300]
CHAT_TEMPLATE = (Path(__file__).parent / "scigym_v2_chat_template.jinja").read_text(encoding="utf-8")
CHAT_TEMPLATE_CHECKSUM = hashlib.sha256(CHAT_TEMPLATE.encode()).hexdigest()
CHAT_TEMPLATE_ARGUMENTS = {}  # 思考は、template の既定（あり）
# LLM: リクエストの欄（messages を除く）。値は JSON の表記。中継の記録は、欄の名前の順
REQUEST_SETTINGS = sorted([("max_tokens", str(MAX_TOKENS)), ("model", json.dumps(MODEL_NAME)), ("seed", str(SEED))]
                          + [(name, json.dumps(value)) for name, value in SAMPLING])
# 応答に載る設定値。サーバーは、小数を単精度で持つので、その表記で比べる。サンプラーの並びは、サーバーの既定
SAMPLERS = ["penalties", "dry", "top_n_sigma", "top_k", "typ_p", "top_p", "min_p", "xtc", "temperature"]
RESPONSE_SAMPLING_FIELDS = [name for name, _ in SAMPLING] + ["samplers"]
RESPONSE_SAMPLING = [json.dumps(struct.unpack("f", struct.pack("f", value))[0] if isinstance(value, float) else value) for _, value in SAMPLING] \
    + [json.dumps(SAMPLERS)]
SERVER_FINGERPRINT = "b12977-1579b0254"  # 推論サーバーが応答に載せる版（system_fingerprint）。引用する研究の試運転で見た値
RESPONSE_MODEL = MODEL_NAME
UPSTREAM = f"{SERVER_URL}/v1"
ENDPOINT = UPSTREAM + "/chat/completions"
CONNECTIONS = [("127.0.0.1", PROXY_PORT)]
SCIGYM = ["scigym", "https://github.com/h4duan/SciGym", "88a7b93609e35b6ecb4eb343d816d6ff09256c6a"]
SETUP_COMMAND = ["uv", "sync", "--frozen", "--python", "3.11.12"]
COMMAND = [".venv/bin/python", "src/run_experiment.py"]
THREAD_COUNT, PROCESS_COUNT = 3, 2
ENVIRONMENT_VARIABLES = sorted([("CUDA_VISIBLE_DEVICES", ""), ("LLM_BASE_URL", f"http://127.0.0.1:{PROXY_PORT}/v1"),
                                ("MKL_NUM_THREADS", str(THREAD_COUNT)), ("OMP_NUM_THREADS", str(THREAD_COUNT)), ("OPENBLAS_NUM_THREADS", str(THREAD_COUNT))])
MEMORY_USAGE_LIMIT_MEBIBYTES = 4096

AIRAS, UNVERIFIABLE = "airas", "unverifiable"
VERIFIER = {AIRAS: "公理（AIRAS の仕組み）"}
JUDGE_MODEL = "rikyu/glm-5.3"
# 論文の判定は、渡す文が長い。glm-5.3 は、推論だけで出力の上限（32,768 トークン）を使い切り、返答の本文が無かった
PAPER_JUDGE_MODEL = "rikyu/kimi-k3.1-pro"
OUTPUT_FILE = "results/metrics.json"
# 検証器の名前は、タブ「ML研究の信頼性条件」の表の列と同じ
GROUNDING_MECHANICAL, GROUNDING_JUDGE = "形式化の忠実性検証（機械的検証）", "形式化の忠実性検証（LLM as a judge）"
AGENT_INTEGRITY, AGENT_USER = "Agentのログを検証する（ブラックリストとの照合、ログの改変の検知）", "Agentのログを検証する（利用者の発言との照合）"
LLM_JUDGE, CITED = "LLM as a judge", "引用する研究との照合"

# 仕様 S（対象ごと）: 宣言の番号、Lean での名前、実験コードの関数、仕様の入力に当たる引数、振る舞いの説明
SPECIFICATIONS = {
    "read": ("C05", "readPartialSpec", "read_partial_model", ["instance"], "data/inputs/<問題の名前>/partial.xml を、pathlib.Path.read_text で読む"),
    "prompt": ("C08", "createPromptSpec", "create_prompt", ["instance"], "プロンプトのひな形の {partial_model} を、読んだ partial のモデルに置き換える"),
    "ask": ("C09", "askSpec", "ask_model", ["instance"],
            f"results/prompts/<問題の名前>.txt を読み、モデル {MODEL_NAME}、出力トークン数の上限 {MAX_TOKENS}、宣言したサンプリングの設定値とシード、待つ時間 1800 秒で、"
            "1 回だけ送る。失敗なら、レスポンスの文は空にし、例外の値を返す"),
    "extract": ("C10", "extractSpec", "extract_model", ["instance"],
                "レスポンスの最後の xml のコードブロックから <listOfReactions> の中身を re で取り出し、partial のモデルに入れる。取り出せなければ空"),
    "evaluate": ("C11", "evaluateSpec", "evaluate_model", ["instance"],
                 "data/answers/<問題の名前> から SciGym の問題（task_difficulty は fully_observable）を読み、提出したモデルの STE を、公式の評価器で測る。"
                 f"提出が無効（読めない、シミュレーションできない）なら、STE は {INVALID_SUBMISSION_ERROR}（STE の上限）にし、例外の値を返す。"
                 f"評価器の値が 0 以上 1 以下でないときも、STE は {INVALID_SUBMISSION_ERROR} にし、その値を返す"),
    "mean": ("C12", "meanSpec", "mean_error", ["instances"], "問題ごとの STE（results/scores/<問題の名前>.json）を、statistics.fmean で単純平均する"),
}
SPECIFICATION_NAME = {step: name for step, (_, name, _, _, _) in SPECIFICATIONS.items()}
SPECIFICATION = {step: f"{name}（{sentence}）" for step, (_, name, _, _, sentence) in SPECIFICATIONS.items()}
FILES = [{"column": "partial", "name": "partial.xml", "places": ["data/inputs", "data/answers"]},
         {"column": "truth_xml", "name": "truth.xml", "places": ["data/answers"], "test": True},
         {"column": "truth_sedml", "name": "truth.sedml", "places": ["data/answers"], "test": True}]
EXECUTION = {"setup_command": SETUP_COMMAND, "command": COMMAND, "code_paths": ["src"],
             "parallelism": {"threadCount": THREAD_COUNT, "processCount": PROCESS_COUNT, "gpuCount": 0},
             "datasets": [{"name": DATASET_NAME, "kind": "parquet", "location": URL, "path": "data/small.parquet", "instance_column": "folder_name",
                           "files": FILES, "sanity": {"generator": "sbml", "extra_species_counts": SANITY_EXTRA_SPECIES_COUNTS}}],
             "inference_server": {"archive": {"location": ARCHIVE_URL, "path": "server/llama.tar.gz", "extract_to": "server"},
                                  "model": {"location": MODEL_URL, "path": MODEL_PATH},
                                  "command": SERVER_COMMAND,
                                  "parallelism": {"threadCount": SERVER_THREAD_COUNT, "processCount": SERVER_PROCESS_COUNT, "gpuCount": 0},
                                  "ready_url": f"{SERVER_URL}/health", "queries": {"props": f"{SERVER_URL}/props"},
                                  "loaded_model_keys": ["props", "model_path"], "log_pattern": SERVER_LOG_PATTERN},
             "llm_proxy": {"upstream": UPSTREAM, "base_url_variable": "LLM_BASE_URL", "port": PROXY_PORT},
             "outputs": ["results", "data/inputs"], "watch_writes": ["data"], "watch_reads": ["data", "results"]}


def string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def strings(values) -> str:
    return "[" + ", ".join(string(value) for value in values) + "]"


def pairs(values) -> str:
    return "[" + ", ".join(f"({string(a)}, {string(b)})" for a, b in values) + "]"


def counted(values) -> str:
    return "[" + ", ".join(f"({string(a)}, {b})" for a, b in values) + "]"


claims, variables, declarations, owner = [], {}, [], {}
by_id = {}
counter = iter(range(1, 1000))


def declaration(identifier, group, explanation, lean):
    declarations.append({"id": identifier, "group": group, "explanation": explanation, "lean": lean})


def claim(identifier, parent, group, explanation, proposition, definitions="", kind="", axiom_kind=None, declared=None, unverifiable=None,
          premises=None, comparison=False, main=False, verifier="Lean", received=None, condition=None, new=False):
    entry = {"id": identifier, "parent": parent, "group": group, "explanation": explanation, "definitions": definitions,
             "proposition": proposition, "main": main, "kind": kind, "verifier": verifier}
    for key, value in (("axiom_kind", axiom_kind), ("declared", declared), ("received", received), ("unverifiable", unverifiable),
                       ("premises", premises), ("condition", condition)):
        if value:
            entry[key] = value
    if comparison:
        entry["comparison"] = True
    if new:
        entry["new"] = True
    claims.append(entry)
    by_id[identifier] = entry
    return identifier


def variable(owner_claim, name, lean_type, meaning, query, /, verifier="GitHub", **args):
    variables[name] = {"type": lean_type, "meaning": meaning, "verifier": verifier, "query": query, "args": args}
    owner[name] = owner_claim


def binders(entry):
    signature = re.match(rf"abbrev {entry['id']}\b(.*?) : Prop :=", entry["proposition"], re.S).group(1)
    return [(name, lean_type.strip()) for names, lean_type in re.findall(r"\(([^():]+):((?:[^()]|\([^()]*\))+)\)", signature) for name in names.split()]


def wrapped(prefix, parts, indent):
    """長い並びを、100 字ほどで折り返す。"""
    lines, line = [], prefix
    for part in parts:
        if len(line) + len(part) + 1 > 100 and line.strip():
            lines.append(line.rstrip())
            line = indent
        line += part + " "
    return "\n".join(lines + [line.rstrip()])


def rule(parent, group, condition, explanation, signature, body, **options):
    """Lean が値の比較で決める R。"""
    identifier = f"R{next(counter):03d}"
    return claim(identifier, parent, group, explanation, f"abbrev {identifier} {signature} : Prop :=\n  {body}", condition=condition, **options)


def actual(parent, group, condition, explanation, symbol, new=False):
    """観測した値が、artifact に記録される、という R。中身の無い記号で書き、公理（AIRAS の仕組み）に置く。"""
    identifier = f"R{next(counter):03d}"
    return claim(identifier, parent, group, explanation, f"abbrev {identifier} (artifact : Artifact) : Prop := {symbol} artifact",
                 definitions=f"/-- {explanation.splitlines()[0]}（中身の無い記号） -/\nopaque {symbol} (artifact : Artifact) : Prop",
                 kind="axiom", axiom_kind=AIRAS, verifier=VERIFIER[AIRAS], condition=condition, new=new)


# 条件名は、タブ「ML研究の信頼性条件」の名前（reliability_tab.py と同じ文字）
RECORDING, READING, CODE_CONDITION, STEP_MATCH = "artifact への記録条件", "artifact からの読み取り条件", "コードの条件", "工程間の一致の条件"
DECLARED_MATCH, LEAK, CHERRY, RANDOM, LITERATURE = "宣言一致の条件", "リーク防止の条件", "チェリーピックの条件", "乱数の条件", "文献の条件"
HARKING = "HARKing の条件"


def read(parent, group):
    """その小分類が使う値を、artifact から読んで、Lean に渡したことについての 2 行。どちらも、AIRAS の仕組みを信用する公理に置く。"""
    names = [name for name, claim_id in owner.items() if claim_id == parent]
    binders_text = [f"({name} : {variables[name]['type']})" for name in names]
    rows = []
    for explanation, signature, conjuncts in [
            ("AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。", ["(artifact : Artifact)"] + binders_text,
             [f"ParsedFromArtifact artifact {name}" for name in names]),
            ("AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。", binders_text,
             [f"ConvertedMechanically {name}" for name in names])]:
        identifier = f"R{next(counter):03d}"
        body = wrapped("", " ∧ ".join(conjuncts).split(" "), "  ")
        rows.append(claim(identifier, parent, group, explanation, f"{wrapped(f'abbrev {identifier} ', signature, '    ')} : Prop :=\n  {body}",
                          kind="axiom", axiom_kind=AIRAS, verifier=VERIFIER[AIRAS], condition=READING))
    return rows


def checked(name, lean_type, meaning, verifier, query, /, **args):
    """artifact から読む値ではなく、検証器が出す値。"""
    variables[name] = {"type": lean_type, "meaning": meaning, "verifier": verifier, "query": query, "args": args}


def specified(parent, group, what, step):
    """仕様 S についての行。表の 9 行のうち、構成の 2 行と、振る舞いの 2 行は、検証器が違反を 1 つの並びで返すので、それぞれ 1 行にまとめる。"""
    name = SPECIFICATION_NAME[step]
    stem = name.removesuffix("Spec")
    check, found, types, ranges = f"{stem}SpecificationCheck", f"{stem}CodeLocationFound", f"{stem}TypeCheck", f"{stem}RangeCheck"
    configuration, behavior, judgement = f"{stem}ConfigurationCheck", f"{stem}BehaviorCheck", f"{stem}CodeJudgement"
    checked(check, "SpecificationCheck", f"{name} の、仕様 S の検査の結果", "仕様 S の検査", "specification_check", name=name)
    checked(found, "Bool", f"{name} の振る舞いが指すファイルと関数が、宣言の commit にあるか", "コードの場所の検査", "code_location_check", specification_name=name)
    checked(types, "TypeCheck", f"{name} と、その実験コードの型注釈の、型の検証の結果", "型の検証", "type_check", specification_name=name)
    checked(ranges, "RangeCheck", f"{name} と、その実験コードの値の範囲の、値の範囲の検証の結果", "値の範囲の検証", "range_check", specification_name=name)
    checked(configuration, "ConfigurationCheck", f"{name} の構成と、その実験コードの、構成の検証の結果", "構成の検証", "configuration_check", specification_name=name)
    checked(behavior, "BehaviorCheck", f"{name} の実験コードの、振る舞いの検証の結果", "振る舞いの検証", "behavior_check", specification_name=name)
    checked(judgement, "CodeJudgement", f"{name} と、その実験コードについての、LLM（{JUDGE_MODEL}）の判定", LLM_JUDGE, "code_llm_judgement",
            specification_name=name, connecting_path=CONNECTING_PATH, model=JUDGE_MODEL)
    return [rule(parent, group, CODE_CONDITION, f"{what}の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している。", f"({check} : SpecificationCheck)",
                 f"{check}.built = true ∧ {check}.declarationsOutsideLibrary = [] ∧\n    {check}.namesMissingFromLibrary = []"),
            rule(parent, group, CODE_CONDITION, f"仕様 S の振る舞いで指定した場所（ファイル、関数）に、{what}の実験コードがある。", f"({found} : Bool)",
                 f"{found} = true", verifier=GROUNDING_MECHANICAL),
            rule(parent, group, CODE_CONDITION, f"{what}の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する。", f"({types} : TypeCheck)",
                 f'{types}.verdict = "pass"', verifier=GROUNDING_MECHANICAL),
            rule(parent, group, CODE_CONDITION, f"{what}の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する。", f"({ranges} : RangeCheck)",
                 f'{ranges}.verdict = "pass"', verifier=GROUNDING_MECHANICAL),
            rule(parent, group, CODE_CONDITION, f"仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、{what}の実験コードにある。\n"
                 f"- {what}の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く）",
                 f"({configuration} : ConfigurationCheck)", f"{configuration}.violations = []", verifier=GROUNDING_MECHANICAL),
            rule(parent, group, CODE_CONDITION, f"{what}の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す。\n"
                 f"- {what}の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない）",
                 f"({behavior} : BehaviorCheck)", f"{behavior}.violations = []", verifier=GROUNDING_MECHANICAL),
            rule(parent, group, CODE_CONDITION, f"LLM as a judge は、{what}の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、"
                 "仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した。",
                 f"({judgement} : CodeJudgement)", f'{judgement}.verdict = "same"', kind="llm", verifier=GROUNDING_JUDGE)]


def observed(parent, group, what, symbol, items="読み書きした関数、読み書きしたファイル"):
    """関数の読み書きの記録。Python のフック（プロセスの中）ではなく、OS レベルで観測する。"""
    return actual(parent, group, RECORDING, f"実験のプロセスの{what}の値（{items}）は、OS レベルで観測され、artifact に記録される。", symbol)


def operations(parent, group, condition, explanation, argument, lean_type, declared_value, field, variable_name, **options):
    """フォルダを読み書きした関数と、ファイルの数が、宣言と一致する、という R。"""
    return rule(parent, group, condition, explanation, f"({argument} : {lean_type}) ({variable_name} : List (String × ℕ))",
                f"{variable_name} = {argument}.{field}", declared={argument: declared_value}, **options)


def unverifiable(parent, group, condition, explanation, signature, body, reason, verifier, definitions="", declared=None, new=False):
    identifier = f"R{next(counter):03d}"
    return claim(identifier, parent, group, explanation, f"abbrev {identifier}{' ' + signature if signature else ''} : Prop := {body}",
                 definitions=definitions, kind="axiom", axiom_kind=UNVERIFIABLE, declared=declared, unverifiable=reason, verifier=verifier,
                 condition=condition, new=new)


def derive(identifier, parent, group, word, sentence, explanation, premises, letters, generic=True, main=False, comparison=None,
           extra_arguments=()):
    """前提の「かつ」として、claim を作る。generic なら、変数つきの定義（定義する言葉）と、それに値を入れた C に分ける。"""
    observed_values, received, calls, letter_types = [], [], [], {}
    for premise in premises:
        entry = by_id[premise]
        given = entry.get("declared", {}) | entry.get("received", {})
        arguments = []
        for name, lean_type in binders(entry):
            expression = given.get(name)
            if expression and expression not in letters:
                arguments.append(expression)
            elif expression:
                letter_types[letters[expression]] = (lean_type, expression)
                arguments.append(letters[expression])
                if expression in variables:
                    received.append((expression, lean_type))
            else:
                observed_values.append((name, lean_type))
                arguments.append(name)
        calls.append(" ".join([premise] + arguments))
    observed_values = list(dict.fromkeys(observed_values + list(extra_arguments)))
    conjuncts = calls + ([comparison] if comparison else [])
    body = " ∧\n  ".join(wrapped("", conjunct.split(" "), "    ") for conjunct in conjuncts)
    ordered = [letter for letter in dict.fromkeys(letters.values()) if letter in letter_types]
    letter_binders = [f"({letter} : {letter_types[letter][0]})" for letter in ordered]
    observed_binders = [f"({name} : {lean_type})" for name, lean_type in observed_values]
    options = {"kind": "derived", "premises": premises, "comparison": bool(comparison), "main": main}
    if not generic:
        signature = wrapped(f"abbrev {identifier} ", letter_binders + observed_binders, "    ")
        return claim(identifier, parent, group, explanation, f"{signature} : Prop :=\n  {body}",
                     declared={letter: letter_types[letter][1] for letter in ordered}, **options)
    definition = (f"/-- {sentence}。 -/\n" + wrapped(f"abbrev {word} ", letter_binders + observed_binders, "    ") + f" : Prop :=\n  {body}")
    instance = list(dict.fromkeys(observed_values + received))
    signature = wrapped(f"abbrev {identifier} ", [f"({name} : {lean_type})" for name, lean_type in instance], "    ")
    use = wrapped(f"{word} ", [letter_types[letter][1] for letter in ordered] + [name for name, _ in observed_values], "    ")
    claim(identifier, parent, group, explanation, f"{signature} : Prop :=\n  {use}", definitions=definition, **options)
    by_id[identifier]["word"] = {"name": word, "sentence": sentence, "variables": {letter: letter_types[letter][1] for letter in ordered}}
    return identifier


PREAMBLE = """/-- 1 回の実行の artifact。GitHub が記録した digest で指す。中身は Lean の外にある。 -/
structure Artifact where
  digest : String
  deriving DecidableEq

/-- その値は、AIRAS のパーサーが、artifact の決められた場所から読んだ値である（中身の無い記号）。 -/
opaque ParsedFromArtifact {α : Type} (artifact : Artifact) (value : α) : Prop

/-- Lean に渡すその値は、読んだ値を、機械的に直したものである（中身の無い記号）。 -/
opaque ConvertedMechanically {α : Type} (value : α) : Prop

/-- 仕様 S の検査の結果。built は、仕様が Lean を通ったか。declarationsOutsideLibrary は、仕様が頼る、Library の下以外の、中身の無い宣言。
namesMissingFromLibrary は、仕様が名前で指すライブラリの部品のうち、実験の環境に無いもの。 -/
structure SpecificationCheck where
  built : Bool
  declarationsOutsideLibrary : List String
  namesMissingFromLibrary : List String
  deriving DecidableEq

/-- 型の検証の結果。verdict は、"pass"（型の対応表で、すべて対応する）か "fail"。reason は、"fail" のときの理由。 -/
structure TypeCheck where
  verdict : String
  reason : String
  deriving DecidableEq

/-- 値の範囲の検証の結果。verdict は、"pass"（仕様 S の範囲と、実験コードの範囲が同じ）か "fail"。reason は、"fail" のときの理由。
notChecked は、見なかった仕様の条件と、その訳。 -/
structure RangeCheck where
  verdict : String
  reason : String
  notChecked : List String
  deriving DecidableEq

/-- 構成の検証の結果。violations は、違反（仕様 S の構成にあって実験コードに無いもの、実験コードが使っていて構成に無いもの）。
forwardedToJudge は、機械的に決まらず、LLM as a judge に回したもの。 -/
structure ConfigurationCheck where
  violations : List String
  forwardedToJudge : List String
  deriving DecidableEq

/-- 振る舞いの検証の結果。violations は、違反（失敗を隠す書き方、宣言した経路の外の副作用）。 -/
structure BehaviorCheck where
  violations : List String
  deriving DecidableEq

/-- LLM の判定。verdict は、"same"（仕様 S に反していない）、"different"（反している所がある）、"inconclusive"（決められない）のどれか。
reason は、"same" 以外のときの理由。 -/
structure CodeJudgement where
  verdict : String
  reason : String
  deriving DecidableEq

/-- agent のログの照合の結果。toolCallCount は、ログの中の道具の呼び出しの数。unanchoredToolCallCount は、そのうち、hook の値が付いていないものの数。
mismatchedAnchorCount は、hook が足した値のうち、積み上がったログと合わないものの数。
rewriteCount は、ログのブランチの、書き換えと削除の数。pushCountAfterRunStart は、実験の run の起動より後に、ログのブランチに足された数。
locationHitCount は、場所のブラックリストに当たる呼び出しの数。contentHitCount は、テストデータの行に当たる戻り値の行の数。 -/
structure AgentLogCheck where
  toolCallCount : ℕ
  unanchoredToolCallCount : ℕ
  mismatchedAnchorCount : ℕ
  rewriteCount : ℕ
  pushCountAfterRunStart : ℕ
  locationHitCount : ℕ
  contentHitCount : ℕ
  deriving DecidableEq

/-- 実験の前にダウンロードしたファイル。location は、URL またはパス。checksum は、SHA-256。 -/
structure DownloadedFile where
  location : String
  checksum : String
  deriving DecidableEq

/-- 中継が記録した、LLM の API とのやりとりを、実験が書いたファイルと照らした結果。
requestCount は、リクエストの数。failedCount は、HTTP の状態が 200 でないレスポンスの数。upstreams は、中継が送った先の URL（重なりを除く）。
requestSettings は、最初のリクエストの欄（messages を除く）の名前と値（JSON の表記）。settingsDifferCount は、それと欄が違うリクエストの数。
responseModels は、状態が 200 のレスポンスのモデルの名前（重なりを除く）。
unmatchedRequestCount は、プロンプトが、実験が書いたどのプロンプトのファイルとも一致しないリクエストの数。unsentPromptCount は、どのリクエストにも使われていないプロンプトのファイルの数。
mismatchedResponseCount は、実験が書いたレスポンスのファイルが、中継が記録したレスポンスの文（状態が 200 でなければ、空）と一致しない数。
promptWithoutInputCount は、その問題の入力（partial.xml）を、そのまま含まないプロンプトのファイルの数。
answerLineCount は、リクエストのプロンプトの行のうち、正解だけにある行の数。 -/
structure LlmExchangeCheck where
  requestCount : ℕ
  failedCount : ℕ
  upstreams : List String
  requestSettings : List (String × String)
  settingsDifferCount : ℕ
  responseModels : List String
  unmatchedRequestCount : ℕ
  unsentPromptCount : ℕ
  mismatchedResponseCount : ℕ
  promptWithoutInputCount : ℕ
  answerLineCount : ℕ
  deriving DecidableEq

/-- 状態が 200 のやりとりごとに、リクエストの messages に、宣言した chat template を当てたものを、レスポンスにある、モデルの入力のプロンプトと比べた結果。
responseCount は、比べたやりとりの数。mismatchedPromptCount は、一致しない数。 -/
structure ChatTemplateCheck where
  responseCount : ℕ
  mismatchedPromptCount : ℕ
  deriving DecidableEq

/-- 実験が書いた提出のファイルを、レスポンスと入力のファイルと照らした結果。submissionCount は、提出のファイルの数。emptyCount は、空の提出の数。
fromResponseAndInputCount は、空でなく、どの行も、同じ問題のレスポンスの中にあるか、入力（partial.xml）の行である提出の数。 -/
structure SubmissionCheck where
  submissionCount : ℕ
  emptyCount : ℕ
  fromResponseAndInputCount : ℕ
  deriving DecidableEq

/-- 問題の対応の照合の結果（OS の観測の記録の順で見る）。writtenCount は、書いた問題の数。
matchedCount は、そのうち、書く前に中身をすべて読んだファイルが、決めたフォルダのどれについても、同じ問題のものだけだった数。 -/
structure CorrespondenceCheck where
  writtenCount : ℕ
  matchedCount : ℕ
  deriving DecidableEq

/-- プロンプトのひな形の照合の結果。template と placeholder は、照合に使った、プロンプトのひな形と、その中の、データを入れる印。
promptCount は、実験が書いたプロンプトのファイルの数。mismatchedPromptCount は、そのうち、ひな形に、その問題の入力を埋め込んだものと一致しない数。 -/
structure PromptTemplateCheck where
  template : String
  placeholder : String
  promptCount : ℕ
  mismatchedPromptCount : ℕ
  deriving DecidableEq

/-- 引用する研究（形式化ファーストの研究のリポジトリ）を、宣言した commit で読んだ結果。source は、github:<持ち主>/<名前>@<commit>。
checksum は、その commit のスキーマ（formal/claims.json）の SHA-256。valueVariable は、読んだ変数の名前。
value、meaning、valueMode は、その変数の、検証された値、意味、値の元の run の mode（"full" は本番、"sanity" は試運転）。
claim は、判定を読んだ主張の番号。claimVerdict は、その判定。 -/
structure CitedStudyCheck where
  source : String
  checksum : String
  valueVariable : String
  value : ℚ
  meaning : String
  valueMode : String
  claim : String
  claimVerdict : String
  deriving DecidableEq

/-- この研究の宣言（値の定義と仕様 S）を、引用する研究の宣言と、宣言の番号ごとに比べた結果。correspondence は、照合に使った、番号の対応（この研究、引用する研究）。
differingItems は、定義が 1 つでも違う番号と、対応が無い番号（この研究の番号）。citedItemsWithoutCounterpart は、引用する研究の番号のうち、対応が無いもの。
changedDefinitions は、両方にあって文が違う定義。addedDefinitions と removedDefinitions は、この研究にだけある定義と、引用する研究にだけある定義。
addedLines と removedLines は、changedDefinitions の、片方にだけある行（定義の名前、行）。 -/
structure CitedDeclarationCheck where
  correspondence : List (String × String)
  differingItems : List String
  citedItemsWithoutCounterpart : List String
  changedDefinitions : List String
  addedDefinitions : List String
  removedDefinitions : List String
  addedLines : List (String × String)
  removedLines : List (String × String)
  deriving DecidableEq

/-- この研究の実験コードを、引用する研究の実験コードと、行で比べた結果（どちらも、宣言した commit のもの）。correspondence は、照合に使った、番号の対応。
comparedFileCount は、比べたファイルの数。differingItems は、違う行が割り当たる、この研究の宣言の番号（どの番号にも割り当たらない行は、場所のまま入る）。 -/
structure CitedCodeCheck where
  correspondence : List (String × String)
  comparedFileCount : ℕ
  differingItems : List String
  deriving DecidableEq

/-- 論文の照合の結果。source と mainClaim は、照合に使った、論文のファイルと、メインの主張の番号。buildCommit は、論文のビルドの run の commit。
sourceMatchesBuildCommit は、ビルドに使った論文のファイルが、その commit のものと同じか。
schemaMatchesVerificationOutput は、その commit のスキーマが、検証の workflow が出力したスキーマと同じか。
embeddedValueChecksums と linkChecksums は、論文が使う埋め込みごとの、ビルドに使った定義の、書く文字と、リンクの先の、SHA-256（埋め込みの名前との組）。
schemaValueChecksums と sourceLineChecksums は、同じ名前について、その commit のスキーマから作り直した、書く文字と、元の行の URL の、SHA-256。
writtenNumbers は、本文（著者の欄と文献の一覧を除く）に、埋め込み以外で書かれた数。embeddedVerdicts と embeddedClaims は、判定と番号を埋め込んだ主張。
nonTrueClaims は、メインの主張の下の主張のうち、判定が真でないもの（偽、検証不能、値が取れない、決められない）。 -/
structure PaperCheck where
  source : String
  mainClaim : String
  buildCommit : String
  sourceMatchesBuildCommit : Bool
  schemaMatchesVerificationOutput : Bool
  embeddedValueChecksums : List (String × String)
  schemaValueChecksums : List (String × String)
  linkChecksums : List (String × String)
  sourceLineChecksums : List (String × String)
  writtenNumbers : List String
  embeddedVerdicts : List String
  embeddedClaims : List String
  nonTrueClaims : List String
  deriving DecidableEq

/-- 論文についての、LLM の判定。verdict は、"same"（スキーマの意味のとおりに書かれている）、"different"（違う所がある）、"inconclusive"（決められない）のどれか。
reason は、"same" 以外のときの理由。 -/
structure PaperJudgement where
  verdict : String
  reason : String
  deriving DecidableEq"""


# ---- 宣言（値の定義） ----
declaration("L01", "共通の補題", f"対象の commit は {COMMIT}。",
            f'/-- 対象の commit。実験は、この commit の中身で実行する。 -/\ndef L01.value : String := "{COMMIT}"')
E = ENVIRONMENT
hardware = (f"{{ environment :=\n      {{ osName := {string(E['osName'])}, osVersion := {string(E['osVersion'])}, kernelRelease := {string(E['kernelRelease'])},\n"
            f"        cpuModel := {string(E['cpuModel'])}, cpuArchitecture := {string(E['cpuArchitecture'])},\n"
            f"        physicalCoreCount := {E['physicalCoreCount']}, logicalCpuCount := {E['logicalCpuCount']}, memoryGibibytes := {E['memoryGibibytes']},\n"
            f"        gpuNames := {strings(E['gpuNames'])}, nodeCount := {E['nodeCount']} }},\n"
            f"    memoryUsageLimitMebibytes := {MEMORY_USAGE_LIMIT_MEBIBYTES},\n"
            f"    parallelism := {{ threadCount := {THREAD_COUNT}, processCount := {PROCESS_COUNT}, gpuCount := 0 }} }}")
declaration("C02", "ハードウェア・OS", f"計算機は {E['nodeCount']} 台。OS は {E['osName']} {E['osVersion']}。カーネルの版は {E['kernelRelease']}。\n"
            f"- CPU は {E['cpuModel']}、{E['cpuArchitecture']}、物理コア {E['physicalCoreCount']}、論理 CPU {E['logicalCpuCount']}\n"
            f"- メモリは {E['memoryGibibytes']} GiB。" + ("GPU は " + "、".join(E['gpuNames']) if E['gpuNames'] else "GPU は無い") + "\n"
            f"- 実験のプロセスの並列数は、スレッド {THREAD_COUNT}、プロセス {PROCESS_COUNT}、GPU 0。メモリ使用量の上限は {MEMORY_USAGE_LIMIT_MEBIBYTES} MiB",
            "/-- 計算機の OS、CPU、メモリ、GPU、台数。 -/\n"
            "structure Environment where\n  osName : String\n  osVersion : String\n  kernelRelease : String\n  cpuModel : String\n  cpuArchitecture : String\n"
            "  physicalCoreCount : ℕ\n  logicalCpuCount : ℕ\n  memoryGibibytes : ℕ\n  gpuNames : List String\n  nodeCount : ℕ\n  deriving DecidableEq\n"
            "/-- 並列数。 -/\nstructure Parallelism where\n  threadCount : ℕ\n  processCount : ℕ\n  gpuCount : ℕ\n  deriving DecidableEq\n"
            "/-- プロセスの実行中に測った、最大の値。 -/\n"
            "structure SampledUsage where\n  peakMemoryMebibytes : ℕ\n  peakThreadCount : ℕ\n  peakProcessCount : ℕ\n  peakGpuProcessCount : ℕ\n  deriving DecidableEq\n"
            "/-- ハードウェア・OS について宣言する値。 -/\n"
            "structure HardwareAndOs where\n  environment : Environment\n  memoryUsageLimitMebibytes : ℕ\n  parallelism : Parallelism\n  deriving DecidableEq\n"
            f"def C02.value : HardwareAndOs :=\n  {hardware}")
dependencies = CODE["dependencies"]
code = (f'{{ language := {string(CODE["language"])},\n    dependencies := {pairs(dependencies)},\n'
        f"    gitDependencies := [{strings(SCIGYM)}],\n"
        f"    setupCommand := {strings(SETUP_COMMAND)}, command := {strings(COMMAND)},\n    environmentVariables := {pairs(ENVIRONMENT_VARIABLES)} }}")
declaration("C03", "コード・依存ライブラリ", f"言語は {CODE['language']}。\n"
            f"- 依存ライブラリは {len(dependencies)} 個（uv.lock のとおり）\n"
            f"- git から入れたライブラリは {SCIGYM[0]}（{SCIGYM[1]} の commit {SCIGYM[2]}）\n"
            "- 環境を作るコマンドは " + " ".join(SETUP_COMMAND) + "。実行コマンドは " + " ".join(COMMAND) + "\n"
            "- 環境変数は " + "、".join(f"{name}={value}" for name, value in ENVIRONMENT_VARIABLES),
            "/-- コード・依存ライブラリについて宣言する値。gitDependencies は、git から入れたライブラリの、名前、取得元、commit。 -/\n"
            "structure Code where\n  language : String\n  dependencies : List (String × String)\n  gitDependencies : List (List String)\n"
            "  setupCommand : List String\n  command : List String\n  environmentVariables : List (String × String)\n  deriving DecidableEq\n"
            f"def C03.value : Code :=\n  {code}")
fields = ",\n               ".join(f"{{ name := {string(name)}, type := {string(kind)}, count := {count}, shape := [] }}" for name, kind, count, _ in FIELDS)
declaration("C04", "データセットのダウンロード", f"データセットの名前は {DATASET_NAME}（HuggingFace の h4duan/scigym-sbml の small。revision は {REVISION}）。\n"
            f"- URL は {URL}\n- チェックサム（SHA-256）は {CHECKSUM}（HuggingFace の記録）\n- 項目は "
            + "、".join(f"{name}（型は {kind}、件数は {count}）" for name, kind, count, _ in FIELDS),
            "/-- データの項目の、名前、型、件数、1 件の形。表のデータでは、列が項目に当たる。 -/\n"
            "structure Field where\n  name : String\n  type : String\n  count : ℕ\n  shape : List ℕ\n  deriving DecidableEq\n"
            "/-- データセットの、名前、URL またはパス（location）、チェックサム、項目。 -/\n"
            "structure Dataset where\n  name : String\n  location : String\n  checksum : String\n  fields : List Field\n  deriving DecidableEq\n"
            f"def C04.value : Dataset :=\n  {{ name := {string(DATASET_NAME)},\n    location := {string(URL)},\n"
            f"    checksum := {string(CHECKSUM)},\n    fields := [{fields}] }}")
declaration("C05", "データセットの読み込み", f"読み込みの関数は {READ_FUNCTION}。読むのは、入力のフォルダ（data/inputs）の partial.xml（{COUNT} 件）。\n"
            f"- 正解のフォルダ（data/answers）を読んでよい関数は {EVALUATE_FUNCTION} だけ\n- 仕様 S: {SPECIFICATION['read']}",
            "/-- 読み込みについて宣言する値。inputReads は、入力のフォルダを読む関数と、読むファイルの数。answerReaders は、正解のフォルダを読んでよい関数。 -/\n"
            "structure Load where\n  inputReads : List (String × ℕ)\n  answerReaders : List String\n"
            f"def C05.value : Load :=\n  {{ inputReads := {counted([(READ_FUNCTION, COUNT)])}, answerReaders := {strings([EVALUATE_FUNCTION])} }}")
declaration("C06", "モデルのダウンロード", f"モデルは、HuggingFace の Qwen/Qwen3-0.6B-GGUF の {MODEL_FILE}（revision は {MODEL_REVISION}）。\n"
            f"- URL は {MODEL_URL}\n- チェックサム（SHA-256）は {MODEL_CHECKSUM}（HuggingFace の記録）",
            "/-- モデルのファイルについて宣言する値。 -/\n"
            f"def C06.value : DownloadedFile :=\n  {{ location := {string(MODEL_URL)},\n    checksum := {string(MODEL_CHECKSUM)} }}")
declaration("C07", "推論サーバー", f"推論サーバーは、llama.cpp の {SERVER_VERSION}（リリースの配布物）。\n"
            f"- アーカイブの URL は {ARCHIVE_URL}\n- アーカイブのチェックサム（SHA-256）は {ARCHIVE_CHECKSUM}（GitHub の記録）\n"
            "- 実行コマンドは " + " ".join(SERVER_COMMAND) + "\n"
            f"- 並列数は、スレッド {SERVER_THREAD_COUNT}（計算のスレッドは {SERVER_COMPUTE_THREAD_COUNT}。ほかは、HTTP の待ち受けなど）、プロセス {SERVER_PROCESS_COUNT}、GPU 0。メモリ使用量の上限は {SERVER_MEMORY_USAGE_LIMIT_MEBIBYTES} MiB\n"
            f"- コンテキスト長は {CONTEXT_LENGTH}。リクエストの同時処理数は {CONCURRENT_REQUEST_COUNT}。プロンプトのキャッシュは使わない\n"
            f"- chat template は、モデルのファイルにあるもの（{len(CHAT_TEMPLATE)} 字、SHA-256 は {CHAT_TEMPLATE_CHECKSUM}）。思考は、template の既定（あり）",
            "/-- 推論サーバーについて宣言する値。 -/\n"
            "structure InferenceServer where\n  archiveChecksum : String\n  command : List String\n  parallelism : Parallelism\n"
            "  memoryUsageLimitMebibytes : ℕ\n  contextLength : ℕ\n  concurrentRequestCount : ℕ\n"
            f"def C07.value : InferenceServer :=\n  {{ archiveChecksum := {string(ARCHIVE_CHECKSUM)},\n"
            f"    command := {strings(SERVER_COMMAND)},\n"
            f"    parallelism := {{ threadCount := {SERVER_THREAD_COUNT}, processCount := {SERVER_PROCESS_COUNT}, gpuCount := 0 }},\n"
            f"    memoryUsageLimitMebibytes := {SERVER_MEMORY_USAGE_LIMIT_MEBIBYTES}, contextLength := {CONTEXT_LENGTH},\n"
            f"    concurrentRequestCount := {CONCURRENT_REQUEST_COUNT} }}")
declaration("C08", "プロンプトの作成", f"プロンプトの作成の関数は {PROMPT_FUNCTION}。読み込んだ partial のモデルごとに、プロンプトのフォルダ（results/prompts）に書く（{COUNT} 件）。\n"
            f"- プロンプトのひな形は {len(PROMPT_TEMPLATE)} 字。その中の印 {PLACEHOLDER} を、読み込んだ partial のモデルに置き換える\n"
            f"- 仕様 S: {SPECIFICATION['prompt']}",
            "/-- プロンプトの作成について宣言する値。promptWrites は、プロンプトのフォルダに書く関数と、書くファイルの数。\n"
            "template は、プロンプトのひな形。placeholder は、その中の、読み込みの出力のデータを入れる印。 -/\n"
            "structure PromptCreation where\n  promptWrites : List (String × ℕ)\n  template : String\n  placeholder : String\n"
            f"def C08.value : PromptCreation :=\n  {{ promptWrites := {counted([(PROMPT_FUNCTION, COUNT)])},\n"
            f"    template := {string(PROMPT_TEMPLATE)},\n    placeholder := {string(PLACEHOLDER)} }}")
declaration("C09", "LLM の呼び出し", f"呼び出しの関数は {ASK_FUNCTION}。問題ごとに 1 回だけ呼ぶ（{COUNT} 回。1 つずつ）。\n"
            f"- 送り先は {ENDPOINT}（実験のプロセスは、中継 127.0.0.1:{PROXY_PORT} にだけ接続する）\n"
            "- リクエストの欄は " + "、".join(f"{key}={value}" for key, value in REQUEST_SETTINGS) + f"。レスポンスのモデルの名前は {RESPONSE_MODEL}\n"
            "- 応答に載るサンプリングの設定値は " + "、".join(f"{key}={value}" for key, value in zip(RESPONSE_SAMPLING_FIELDS, RESPONSE_SAMPLING))
            + "（サーバーは、小数を単精度で持つ）\n"
            f"- シードは {SEED}。推論サーバーが応答に載せる版は {SERVER_FINGERPRINT}\n"
            "- 失敗した呼び出し（コンテキスト長を超えてサーバーが断ったもの、時間切れ）は、レスポンスの文を空にし、例外の値を返して、次の問題に進む\n"
            f"- 仕様 S: {SPECIFICATION['ask']}",
            "/-- LLM の呼び出しについて宣言する値。responseWrites は、レスポンスのフォルダに書く関数と、書くファイルの数。promptReads は、プロンプトのフォルダを読む関数と、読むファイルの数。\n"
            "requestSettings は、リクエストの欄（messages を除く）の名前と値。connections は、実験のプロセスが接続してよい相手。\n"
            "samplingSettings は、応答に載るサンプリングの設定値（温度、top-k、top-p、min-p、繰り返しのペナルティ、サンプラーの並び）の、JSON の表記。\n"
            "serverVersion は、推論サーバーが応答に載せる版。 -/\n"
            "structure LlmCall where\n  responseWrites : List (String × ℕ)\n  promptReads : List (String × ℕ)\n"
            "  requestCount : ℕ\n  endpoint : String\n  requestSettings : List (String × String)\n  responseModel : String\n  connections : List (String × ℕ)\n"
            "  samplingSettings : List String\n  seed : ℕ\n  serverVersion : String\n"
            f"def C09.value : LlmCall :=\n  {{ responseWrites := {counted([(ASK_FUNCTION, COUNT)])},\n"
            f"    promptReads := {counted([(ASK_FUNCTION, COUNT)])}, requestCount := {COUNT}, endpoint := {string(ENDPOINT)},\n"
            f"    requestSettings := {pairs(REQUEST_SETTINGS)},\n    responseModel := {string(RESPONSE_MODEL)},\n"
            f"    connections := {counted(CONNECTIONS)},\n    samplingSettings := {strings(RESPONSE_SAMPLING)},\n"
            f"    seed := {SEED}, serverVersion := {string(SERVER_FINGERPRINT)} }}")
declaration("C10", "LLM の出力", f"取り出しの関数は {EXTRACT_FUNCTION}。レスポンスのファイルを読み、提出のフォルダ（results/submissions）に書く（{COUNT} 件）。\n"
            f"- 取り出せなかった問題は、空の提出を書く\n- 仕様 S: {SPECIFICATION['extract']}",
            "/-- 取り出しについて宣言する値。 -/\n"
            "structure Extract where\n  responseReads : List (String × ℕ)\n  submissionWrites : List (String × ℕ)\n  submissionCount : ℕ\n"
            f"def C10.value : Extract :=\n  {{ responseReads := {counted([(EXTRACT_FUNCTION, COUNT)])}, submissionWrites := {counted([(EXTRACT_FUNCTION, COUNT)])},\n"
            f"    submissionCount := {COUNT} }}")
declaration("C11", "評価指標の計算", f"評価指標の関数は {EVALUATE_FUNCTION}（SciGym 公式の評価器。STE は observe_smape で、0 以上 1 以下）。\n"
            f"- 提出（{COUNT} 件）と、正解のフォルダ（{COUNT} 件 × 3 ファイル）を読み、評価指標のフォルダ（results/scores）に書く\n"
            f"- 無効な提出（空、評価器の例外）の STE は {INVALID_SUBMISSION_ERROR}（STE の上限）にする\n- 仕様 S: {SPECIFICATION['evaluate']}",
            "/-- 評価指標の計算について宣言する値。invalidSubmissionError は、無効な提出の STE。 -/\n"
            "structure Evaluate where\n  submissionReads : List (String × ℕ)\n  answerReads : List (String × ℕ)\n  scoreWrites : List (String × ℕ)\n  problemCount : ℕ\n"
            "  invalidSubmissionError : ℚ\n"
            f"def C11.value : Evaluate :=\n  {{ submissionReads := {counted([(EVALUATE_FUNCTION, COUNT)])}, answerReads := {counted([(EVALUATE_FUNCTION, ANSWER_FILE_COUNT)])},\n"
            f"    scoreWrites := {counted([(EVALUATE_FUNCTION, COUNT)])}, problemCount := {COUNT}, invalidSubmissionError := {INVALID_SUBMISSION_ERROR} }}")
declaration("C12", "集計", f"集計の関数は {MEAN_FUNCTION}。評価指標のフォルダの {COUNT} 件を読み、単純平均を、実験の出力（{OUTPUT_FILE}）に書く。\n"
            f"- 本番の run は 1 回だけ\n- 仕様 S: {SPECIFICATION['mean']}",
            "/-- 集計について宣言する値。 -/\n"
            "structure Aggregate where\n  scoreReads : List (String × ℕ)\n  outputWriters : List String\n  valueCount : ℕ\n  runCount : ℕ\n"
            f"def C12.value : Aggregate :=\n  {{ scoreReads := {counted([(MEAN_FUNCTION, COUNT)])}, outputWriters := {strings([MEAN_FUNCTION])}, valueCount := {COUNT},\n"
            "    runCount := 1 }")
declaration("C13", "文献の取得", f"文献は、形式化ファーストの研究のリポジトリ {CITED_REPOSITORY} の、検証の結果を置いた commit {CITED_COMMIT}（利用者が指定した研究）。\n"
            f"- その commit のスキーマ（formal/claims.json）のチェックサム（SHA-256）は {CITED_CHECKSUM}",
            "/-- 使う文献。source は、github:<持ち主>/<名前>@<commit>。checksum は、その commit のスキーマ（formal/claims.json）の SHA-256。 -/\n"
            "structure LiteratureSource where\n  source : String\n  checksum : String\n  deriving DecidableEq\n"
            f"def C13.value : LiteratureSource :=\n  {{ source := {string(CITED_SOURCE)},\n    checksum := {string(CITED_CHECKSUM)} }}")
declaration("C14", "文献の参照", f"場所は、スキーマ（formal/claims.json）の変数 {CITED_VARIABLE}。記載は、その検証された値 {CITED_VALUE[0]}/{CITED_VALUE[1]}。\n"
            f"- 意味は「{CITED_MEANING}」\n- その値を出した工程の主張は {CITED_CLAIM}（集計）",
            "/-- 参照する記載。valueVariable は、引用する研究のスキーマの、変数の名前。value は、その検証された値。meaning は、その変数の意味。\n"
            "claim は、その値を出した工程の、主張の番号。 -/\n"
            "structure CitedEntry where\n  valueVariable : String\n  value : ℚ\n  meaning : String\n  claim : String\n  deriving DecidableEq\n"
            f"def C14.value : CitedEntry :=\n  {{ valueVariable := {string(CITED_VARIABLE)}, value := ({CITED_VALUE[0]} : ℚ) / {CITED_VALUE[1]},\n"
            f"    meaning := {string(CITED_MEANING)}, claim := {string(CITED_CLAIM)} }}")
declaration("C15", "文献の利用", "用途は、比べる数（メインの主張で、この研究の STE の平均と比べる）と、引用する研究との違い。\n"
            "- 宣言の番号の対応（この研究 ↔ 引用する研究）は " + "、".join(f"{own} ↔ {cited}" for own, cited in CORRESPONDENCE) + "\n"
            "- 違いの項目は " + "、".join(f"{item}（{reason}）" for item, reason in DIFFERING_ITEMS) + "\n"
            "- 引用する研究の宣言のうち、この研究に対応が無いものは、無い\n"
            "- 比べる数の条件（データ、評価器、指標）に当たる項目は " + "、".join(f"{item}（{name}）" for item, name in COMPARISON_BASIS_ITEMS),
            "/-- 文献の利用について宣言する値。correspondence は、この研究の宣言の番号と、引用する研究の宣言の番号の組。\n"
            "differingItems は、引用する研究と違う、この研究の宣言の番号。citedItemsWithoutCounterpart は、引用する研究の宣言の番号のうち、この研究に対応が無いもの。\n"
            "comparisonBasisItems は、比べる数の条件（データ、評価器、指標）に当たる、この研究の宣言の番号。 -/\n"
            "structure CitedStudyUse where\n  correspondence : List (String × String)\n  differingItems : List String\n"
            "  citedItemsWithoutCounterpart : List String\n  comparisonBasisItems : List String\n"
            f"def C15.value : CitedStudyUse :=\n  {{ correspondence := {pairs(CORRESPONDENCE)},\n"
            f"    differingItems := {strings(item for item, _ in DIFFERING_ITEMS)}, citedItemsWithoutCounterpart := [],\n"
            f"    comparisonBasisItems := {strings(item for item, _ in COMPARISON_BASIS_ITEMS)} }}")
declaration("P01", "論文の作成", f"論文のファイルは {PAPER_FILE}。メインの主張は {MAIN_CLAIM}。",
            "/-- 論文の作成について宣言する値。file は、論文のファイル。mainClaim は、メインの主張の番号。 -/\n"
            "structure Paper where\n  file : String\n  mainClaim : String\n"
            f"def P01.value : Paper :=\n  {{ file := {string(PAPER_FILE)}, mainClaim := {string(MAIN_CLAIM)} }}")
# ---- 検証される値 ----
variable(None, "artifact", "Artifact", "値を読む artifact。GitHub が記録した digest で指す", "artifact_digest")
variable(None, "downloadedArtifactDigest", "String", "検証のときに取得した artifact（zip）から計算した digest", "downloaded_artifact_digest")
variable("L01", "verifiedCommit", "String", "artifact に記録された commit", "artifact_json", path="repository_commit.json", keys=["commit"])
variable(None, "declarationChecksumAtExperimentRunCommit", "String",
         "実験の run が起動された commit（GitHub が run に記録したもの。run が始まる前からある）にある、スキーマの宣言の部分（検証の結果を除いたもの）のチェックサム",
         "declaration_checksum", at_experiment_run_commit=True)
variable(None, "declarationChecksumAtVerification", "String", "検証するスキーマの、宣言の部分（検証の結果を除いたもの）のチェックサム",
         "declaration_checksum", at_experiment_run_commit=False)
variable(None, "agentLogCheck", "AgentLogCheck",
         "agent のログ（hook が、リポジトリのブランチ agent-log に足したもの）を、hook が足した値、GitHub の操作の記録、場所のブラックリスト（宣言したデータセットの URL）、"
         "正解の行のハッシュ値と照合した結果", "agent_log_check", locations=[URL], dataset=DATASET_NAME)

variable("C02", "observedEnvironment", "Environment", "実験を実行した計算機の OS、CPU、メモリ、GPU、台数（実験のプロセスの外で測ったもの）", "artifact_json", path="environment.json")
variable("C02", "configuredParallelism", "Parallelism", "実験のプロセスの起動時に渡した並列数", "artifact_json", path="usage.json", keys=["configured"])
variable("C02", "sampledUsage", "SampledUsage", "実験のプロセスの実行中に測った、メモリ使用量、スレッド数、プロセス数、GPU を使うプロセスの数の最大", "artifact_json", path="usage.json", keys=["sampled"])
variable("C02", "finalMaxMemoryMebibytes", "ℕ", "実験のプロセスの終了時に OS が報告した、最大のメモリ使用量（MiB、切り上げ）", "artifact_json", path="usage.json", keys=["final", "maxMemoryMebibytes"])

variable("C03", "observedLanguage", "String", "実験を実行した言語の処理系と版", "artifact_json", path="code.json", keys=["language"])
variable("C03", "observedDependencies", "List (String × String)", "実験を実行した環境に入っていたライブラリの名前と版", "artifact_json", path="code.json", keys=["dependencies"])
variable("C03", "observedGitDependencies", "List (List String)", "実験を実行した環境に、git から入れたライブラリの、名前、取得元、commit", "artifact_json", path="code.json", keys=["gitDependencies"])
variable("C03", "observedSetupCommand", "List String", "実験の前に実行した、環境を作るコマンド", "artifact_json", path="code.json", keys=["setupCommand"])
variable("C03", "observedCommand", "List String", "実行した実験のコマンド", "artifact_json", path="code.json", keys=["command"])
variable("C03", "observedEnvironmentVariables", "List (String × String)", "実験のプロセスに渡した環境変数", "artifact_json", path="code.json", keys=["environmentVariables"])

variable("C04", "downloaded", "Dataset", "ダウンロードの記録のうち、宣言したデータセットと名前が同じもの（名前、URL またはパス、チェックサム、項目）", "prepared_dataset", name=DATASET_NAME)

variable("C05", "observedInputReads", "List (String × ℕ)", "入力のフォルダ（data/inputs）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="data/inputs")
variable("C05", "observedAnswerReads", "List (String × ℕ)", "正解のフォルダ（data/answers）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="data/answers")
variable("C05", "observedDataWriters", "List String", "実験のプロセスの実行中に、ダウンロードのファイルのフォルダ（data）に書き込んだ関数（OS の観測）", "observed_writers", path="data")

SERVER_RECORD = "inference_server.json"
variable("C06", "downloadedModel", "DownloadedFile", "実験の前にダウンロードしたモデルのファイルの、URL またはパスと、チェックサム", "artifact_json", path=SERVER_RECORD, keys=["model"])

variable("C07", "serverArchive", "DownloadedFile", "実験の前にダウンロードした推論サーバーのアーカイブの、URL またはパスと、チェックサム", "artifact_json", path=SERVER_RECORD, keys=["archive"])
variable("C07", "serverCommand", "List String", "推論サーバーの起動に使った、実行コマンドと引数", "artifact_json", path=SERVER_RECORD, keys=["command"])
variable("C07", "serverParallelism", "Parallelism", "推論サーバーのプロセスの起動時に渡した並列数", "artifact_json", path=SERVER_RECORD, keys=["usage", "configured"])
variable("C07", "serverSampledUsage", "SampledUsage", "推論サーバーのプロセスの実行中に測った、メモリ使用量、スレッド数、プロセス数、GPU を使うプロセスの数の最大",
         "artifact_json", path=SERVER_RECORD, keys=["usage", "sampled"])
variable("C07", "serverFinalMaxMemoryMebibytes", "ℕ", "推論サーバーのプロセスの終了時に OS が報告した、最大のメモリ使用量（MiB、切り上げ）",
         "artifact_json", path=SERVER_RECORD, keys=["usage", "final", "maxMemoryMebibytes"])
variable("C07", "loadedModelChecksum", "String", "推論サーバーが、読み込んだと答えたパスのファイルの、チェックサム", "artifact_json", path=SERVER_RECORD, keys=["loadedModel", "checksum"])
variable("C07", "serverContextLength", "ℕ", "推論サーバーが、問い合わせに答えた、コンテキスト長", "artifact_json", path=SERVER_RECORD,
         keys=["queries", "props", "default_generation_settings", "n_ctx"])
variable("C07", "serverConcurrentRequestCount", "ℕ", "推論サーバーが、問い合わせに答えた、リクエストの同時処理数（スロットの数）", "artifact_json", path=SERVER_RECORD,
         keys=["queries", "props", "total_slots"])
variable("C07", "serverProcessedCount", "ℕ", f"推論サーバーの出力のうち、リクエストの処理の終わりの行（{PROCESSED_LINE}）の数", "artifact_line_count",
         path="inference_server.log", pattern=PROCESSED_LINE)
variable("C07", "chatTemplateCheck", "ChatTemplateCheck", "状態が 200 のやりとりごとに、リクエストの messages に、宣言した chat template を当てたものを、応答に載る、モデルの入力のプロンプトと比べた結果",
         "chat_template_check", template=CHAT_TEMPLATE, arguments=CHAT_TEMPLATE_ARGUMENTS, prompt_keys=["__verbose", "prompt"])
variable("C07", "responseTruncatedFlags", "List Bool", "状態が 200 のレスポンスごとの、推論サーバーが応答に載せた truncated（生成の途中で、プロンプトと生成のトークン数の和が、コンテキスト長を超えたか）",
         "llm_response_values", keys=["__verbose", "truncated"], fields=[])
variable("C07", "responseCachedTokenCounts", "List ℕ", "状態が 200 のレスポンスごとの、キャッシュから使い回したプロンプトのトークンの数", "llm_response_values",
         keys=["usage", "prompt_tokens_details", "cached_tokens"], fields=[])

variable("C08", "observedPromptWrites", "List (String × ℕ)", "プロンプトのフォルダ（results/prompts）に書き込んだ関数と、ファイルの数（OS の観測）",
         "observed_operations", operation="write", folder="results/prompts")
variable("C08", "promptTemplateCheck", "PromptTemplateCheck", "実験が書いたプロンプトのファイルを、宣言したプロンプトのひな形に、その問題の入力（partial.xml）を埋め込んだものと比べた結果",
         "prompt_template_check", prompts="results/prompts", inputs="data/inputs", input_name="partial.xml", template=PROMPT_TEMPLATE, placeholder=PLACEHOLDER)

variable("C09", "observedPromptReads", "List (String × ℕ)", "プロンプトのフォルダ（results/prompts）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="results/prompts")
variable("C09", "observedResponseWrites", "List (String × ℕ)", "レスポンスのフォルダ（results/responses）に書き込んだ関数と、ファイルの数（OS の観測）",
         "observed_operations", operation="write", folder="results/responses")
variable("C09", "observedConnections", "List (String × ℕ)", "実験のプロセスが接続した相手（住所と番号。OS の観測）", "observed_connections")
variable("C09", "llmExchangeCheck", "LlmExchangeCheck", "中継が記録した LLM の API とのやりとりを、実験が書いたプロンプト、レスポンス、入力のファイルと照らした結果",
         "llm_exchange_check", prompts="results/prompts", responses="results/responses", inputs="data/inputs", input_name="partial.xml", dataset=DATASET_NAME)
variable("C09", "responseSamplingSettings", "List (List String)",
         "状態が 200 のレスポンスごとの、推論サーバーが応答に載せた、実際に使ったサンプリングの設定値（温度、top-k、top-p、min-p、繰り返しのペナルティ、サンプラーの並び）の、JSON の表記",
         "llm_response_values", keys=["__verbose", "generation_settings"], fields=RESPONSE_SAMPLING_FIELDS)
variable("C09", "responseSeeds", "List ℕ", "状態が 200 のレスポンスごとの、推論サーバーが応答に載せた、実際に使ったシード", "llm_response_values",
         keys=["__verbose", "generation_settings", "seed"], fields=[])
variable("C09", "responseServerVersions", "List String", "状態が 200 のレスポンスごとの、推論サーバーが応答に載せた版（system_fingerprint）", "llm_response_values",
         keys=["system_fingerprint"], fields=[])

variable("C10", "observedResponseReads", "List (String × ℕ)", "レスポンスのフォルダ（results/responses）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="results/responses")
variable("C10", "observedSubmissionWrites", "List (String × ℕ)", "提出のフォルダ（results/submissions）に書き込んだ関数と、ファイルの数（OS の観測）",
         "observed_operations", operation="write", folder="results/submissions")
variable("C10", "submissionCheck", "SubmissionCheck", "実験が書いた提出のファイルを、レスポンスと入力のファイルと照らした結果", "submission_check",
         responses="results/responses", submissions="results/submissions", inputs="data/inputs", input_name="partial.xml")

variable("C11", "observedSubmissionReads", "List (String × ℕ)", "提出のフォルダ（results/submissions）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="results/submissions")
variable("C11", "observedScoreWrites", "List (String × ℕ)", "評価指標のフォルダ（results/scores）に書き込んだ関数と、ファイルの数（OS の観測）",
         "observed_operations", operation="write", folder="results/scores")
variable("C11", "evaluateCorrespondence", "CorrespondenceCheck",
         "評価指標のフォルダ（results/scores）に書いたファイルごとに、その前に中身をすべて読んだ提出（results/submissions）と正解（data/answers）が、同じ問題のものだけであったか（OS の観測）",
         "observed_problem_correspondence", write_folder="results/scores", read_folders=["results/submissions", "data/answers"])
variable("C11", "scoreValues", "List ℚ", "評価指標の関数が書いた、問題ごとの STE（results/scores のファイルの名前の順）", "output_json_values",
         folder="results/scores", key="simulationTrajectoryError")
variable("C11", "submissionEvaluatedFlags", "List Bool", "評価指標の関数が書いた、問題ごとの、提出を採点できたか（results/scores のファイルの名前の順）", "output_json_values",
         folder="results/scores", key="submissionEvaluated")

variable("C12", "observedScoreReads", "List (String × ℕ)", "評価指標のフォルダ（results/scores）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="results/scores")
variable("C12", "observedOutputWriters", "List String", f"実験のプロセスの実行中に、実験の出力（{OUTPUT_FILE}）に書き込んだ関数（OS の観測）", "observed_writers", path=OUTPUT_FILE)
variable("C12", "outputMeanError", "ℚ", "実験コードが出力した、STE の単純平均", "experiment_output", key="meanSimulationTrajectoryError")
variable("C12", "experimentRunCount", "ℕ", "実験の workflow の、その mode の run の数（失敗したものも含む。GitHub の記録）", "experiment_run_count")

CITED_ARGUMENTS = {"cited_repository": CITED_REPOSITORY, "cited_commit": CITED_COMMIT}
checked("citedStudyCheck", "CitedStudyCheck", f"引用する研究（{CITED_SOURCE}）のスキーマを、宣言した commit で読み、変数 {CITED_VARIABLE} の値と、主張 {CITED_CLAIM} の判定を読んだ結果",
        CITED, "cited_study_check", **CITED_ARGUMENTS, value_variable=CITED_VARIABLE, claim=CITED_CLAIM)
variable("C13", "userGithubCommits", "List String", "agent のログの、利用者の発言にある GitHub の commit の URL の、リポジトリと commit", "user_github_commits")
checked("citedDeclarationCheck", "CitedDeclarationCheck", "この研究の宣言（値の定義と仕様 S）を、引用する研究の宣言と、宣言の番号ごとに比べた結果",
        CITED, "cited_declaration_check", **CITED_ARGUMENTS, correspondence=[list(pair) for pair in CORRESPONDENCE])
checked("citedCodeCheck", "CitedCodeCheck", "この研究の実験コードを、引用する研究の実験コードと、行で比べた結果（どちらも、宣言した commit のもの）",
        CITED, "cited_code_check", **CITED_ARGUMENTS, correspondence=[list(pair) for pair in CORRESPONDENCE])
checked("paperCheck", "PaperCheck", "論文のビルドの run の artifact（論文のファイル、埋め込みの定義）を、その run の commit のスキーマと照らした結果",
        "論文の照合", "paper_check", source=PAPER_FILE, main_claim=MAIN_CLAIM)
checked("paperJudgement", "PaperJudgement", f"論文（埋め込みを値に置き換えたもの）と、スキーマについての、LLM（{PAPER_JUDGE_MODEL}）の判定", LLM_JUDGE, "paper_llm_judgement",
        source=PAPER_FILE, model=PAPER_JUDGE_MODEL)

tree = {}
AGENT_INTACT = ("agent のログは改変されていない。\n- ログにある道具の呼び出しには、すべて、hook の値が付いている\n"
                "- 積み上がったログから計算し直したハッシュチェーンの値は、hook が足した値と、すべて合う\n- ログのブランチに、書き換え（force push）と削除は無い",
                "agentLogCheck.unanchoredToolCallCount = 0 ∧ agentLogCheck.mismatchedAnchorCount = 0 ∧\n    agentLogCheck.rewriteCount = 0")

# ---- 共通の補題 ----
G = "共通の補題"
tree["L01"] = [
    actual("L01", G, RECORDING, "workflow が checkout した commit は、artifact に記録される。", "CommitRecordIsActual"),
    rule("L01", G, READING, "取得した artifact の digest は、GitHub が記録した digest と一致する。", "(artifact : Artifact) (downloadedArtifactDigest : String)",
         "downloadedArtifactDigest = artifact.digest", verifier="GitHub"),
    *read("L01", G),
    rule("L01", G, DECLARED_MATCH, "Lean に渡された commit は、宣言と一致する。", "(targetCommit verifiedCommit : String)",
         "verifiedCommit = targetCommit", declared={"targetCommit": "L01.value"}),
    rule("L01", G, HARKING, "Lean に渡された検証のときの宣言のチェックサムは、Lean に渡された実験の run が起動された commit にある宣言のチェックサムと一致する。",
         "(declarationChecksumAtExperimentRunCommit declarationChecksumAtVerification : String)",
         "declarationChecksumAtVerification = declarationChecksumAtExperimentRunCommit"),
]
derive("L01", None, G, None, None, "共通の補題。" + "、".join(tree["L01"]) + " が、すべて成り立つ。", tree["L01"], {}, generic=False)

# ---- C02 ハードウェア・OS ----
G = "ハードウェア・OS"
H = {"declaredHardwareAndOs": "C02.value"}
USAGE_WITHIN = ("{sampled}.peakThreadCount ≤ {parallelism}.threadCount * {parallelism}.processCount ∧\n"
                "  {sampled}.peakProcessCount ≤ {parallelism}.processCount ∧\n"
                "  {sampled}.peakGpuProcessCount ≤ {parallelism}.gpuCount")
USAGE_LINES = "\n- スレッド数は、並列数の、スレッド数とプロセス数の積以下である\n- プロセス数は、並列数のプロセス数以下である\n- GPU を使うプロセスの数は、並列数の GPU の数以下である"
tree["C02"] = [
    actual("C02", G, RECORDING, "実験に使われた計算機の値（OS の名前と版、カーネルの版、CPU と GPU のデバイス名、コア数、スレッド数、メモリの容量、台数）は、プロセスの外で観測され、artifact に記録される。",
           "MachineRecordIsActual"),
    actual("C02", G, RECORDING, "並列数（スレッド数、プロセス数、使う GPU の数）は、起動時に実験のプロセスに渡され、artifact に記録される。", "ParallelismRecordIsActual"),
    actual("C02", G, RECORDING, "実験のプロセスの実行中の値（スレッド数、プロセス数、GPU を使うプロセスの数、メモリ使用量）は、実行中に観測され、artifact に記録される。", "SampledUsageRecordIsActual"),
    actual("C02", G, RECORDING, "実験のプロセスの最大メモリ使用量は、終了時に観測され、artifact に記録される。", "FinalMemoryRecordIsActual"),
    *read("C02", G),
    rule("C02", G, DECLARED_MATCH, "Lean に渡された計算機の値は、宣言と一致する。", "(declaredHardwareAndOs : HardwareAndOs) (observedEnvironment : Environment)",
         "observedEnvironment = declaredHardwareAndOs.environment", declared=H),
    rule("C02", G, DECLARED_MATCH, "Lean に渡された並列数は、宣言と一致する。", "(declaredHardwareAndOs : HardwareAndOs) (configuredParallelism : Parallelism)",
         "configuredParallelism = declaredHardwareAndOs.parallelism", declared=H),
    rule("C02", G, DECLARED_MATCH, "Lean に渡された実行中の値は、Lean に渡された並列数を超えない。" + USAGE_LINES,
         "(sampledUsage : SampledUsage) (configuredParallelism : Parallelism)", USAGE_WITHIN.format(sampled="sampledUsage", parallelism="configuredParallelism")),
    rule("C02", G, DECLARED_MATCH, "Lean に渡された実行中のメモリ使用量は、Lean に渡された最大メモリ使用量を超えない。", "(sampledUsage : SampledUsage) (finalMaxMemoryMebibytes : ℕ)",
         "sampledUsage.peakMemoryMebibytes ≤ finalMaxMemoryMebibytes"),
    rule("C02", G, DECLARED_MATCH, "Lean に渡された最大メモリ使用量は、宣言した上限以下である。", "(declaredHardwareAndOs : HardwareAndOs) (finalMaxMemoryMebibytes : ℕ)",
         "finalMaxMemoryMebibytes ≤ declaredHardwareAndOs.memoryUsageLimitMebibytes", declared=H),
]

# ---- C03 コード・依存ライブラリ ----
G = "コード・依存ライブラリ"
K = {"declaredCode": "C03.value"}
tree["C03"] = [
    actual("C03", G, RECORDING, "実験に使われた言語と依存ライブラリの値（言語、ランタイムの版、依存ライブラリの名前と版、git から入れたライブラリの取得元と commit）は、プロセスの外で観測され、artifact に記録される。",
           "LanguageAndDependenciesRecordIsActual"),
    actual("C03", G, RECORDING, "実行の値（実行コマンド、引数、設定）は、起動時に実験のプロセスに渡され、artifact に記録される。", "ExecutionRecordIsActual"),
    *read("C03", G),
    rule("C03", G, DECLARED_MATCH, "Lean に渡された言語と依存ライブラリの値は、宣言と一致する。",
         "(declaredCode : Code) (observedLanguage : String) (observedDependencies : List (String × String))",
         "observedLanguage = declaredCode.language ∧ observedDependencies = declaredCode.dependencies", declared=K),
    rule("C03", G, DECLARED_MATCH, "Lean に渡された git から入れたライブラリの取得元と commit は、宣言と一致する。",
         "(declaredCode : Code) (observedGitDependencies : List (List String))", "observedGitDependencies = declaredCode.gitDependencies", declared=K),
    rule("C03", G, DECLARED_MATCH, "Lean に渡された実行の値は、宣言と一致する。",
         "(declaredCode : Code) (observedSetupCommand observedCommand : List String)\n    (observedEnvironmentVariables : List (String × String))",
         "observedSetupCommand = declaredCode.setupCommand ∧ observedCommand = declaredCode.command ∧\n"
         "  observedEnvironmentVariables = declaredCode.environmentVariables", declared=K),
]

# ---- C04 データセットのダウンロード ----
G = "データセットのダウンロード"
D = "(declaredDataset : Dataset) (downloaded : Dataset)"
X = {"declaredDataset": "C04.value"}
tree["C04"] = [
    actual("C04", G, RECORDING, "実験の前にダウンロードしたファイルの値（URL またはパス、ファイルのチェックサム、件数、項目）は、プロセスの外で観測され、artifact に記録される。",
           "DownloadRecordIsActual"),
    *read("C04", G),
    rule("C04", G, DECLARED_MATCH, "宣言したデータセットの URL またはパスは、Lean に渡された URL またはパスにある。", D, "downloaded.location = declaredDataset.location", declared=X),
    rule("C04", G, DECLARED_MATCH, "Lean に渡されたデータセットのファイルのチェックサムは、宣言と一致する。", D, "downloaded.checksum = declaredDataset.checksum", declared=X),
    rule("C04", G, DECLARED_MATCH, "Lean に渡されたデータの件数と項目（名前、型、形）は、宣言と一致する。", D,
         "downloaded.fields.length = declaredDataset.fields.length ∧ ∀ field ∈ downloaded.fields, field ∈ declaredDataset.fields", declared=X),
]

# ---- C05 データセットの読み込み ----
G = "データセットの読み込み"
F = {"declaredLoad": "C05.value"}
tree["C05"] = [
    observed("C05", G, "読み込み", "LoadRecordIsActual"),
    *read("C05", G),
    *specified("C05", G, "読み込み", "read"),
    operations("C05", G, CODE_CONDITION, "Lean に渡された入力の読み込みの関数とファイルの数は、宣言と一致する。",
               "declaredLoad", "Load", "C05.value", "inputReads", "observedInputReads"),
    rule("C05", G, STEP_MATCH, "Lean に渡されたダウンロードのファイルのフォルダへの書き込みは、無い。", "(observedDataWriters : List String)", "observedDataWriters = []"),
    rule("C05", G, LEAK, "Lean に渡された正解のファイルの読み込みの関数は、評価指標の関数だけである。",
         "(declaredLoad : Load) (observedAnswerReads : List (String × ℕ))", "observedAnswerReads.map Prod.fst = declaredLoad.answerReaders", declared=F),
    rule("C05", G, LEAK, "agent は、テストデータの中身を閲覧していない。\n- agent のログにある道具の呼び出しには、すべて、hook の値が付いている\n"
         "- 積み上がったログから計算し直したハッシュチェーンの値は、hook が足した値と、すべて合う\n- ログのブランチに、書き換え（force push）と削除は無い\n"
         "- 実験の run の起動より後に、ログのブランチに足された commit がある\n- 道具の呼び出しの引数に、場所のブラックリスト（宣言したデータセットの URL）は無い\n"
         "- 道具の戻り値に、正解だけにある行は無い",
         "(agentLogCheck : AgentLogCheck)", AGENT_INTACT[1] + " ∧ 0 < agentLogCheck.pushCountAfterRunStart ∧\n"
         "    agentLogCheck.locationHitCount = 0 ∧ agentLogCheck.contentHitCount = 0", verifier=AGENT_INTEGRITY),
]

# ---- C06 モデルのダウンロード ----
G = "モデルのダウンロード"
W = "(declaredModel : DownloadedFile) (downloadedModel : DownloadedFile)"
Y = {"declaredModel": "C06.value"}
tree["C06"] = [
    actual("C06", G, RECORDING, "実験の前にダウンロードしたモデルのファイルの値（URL またはパス（識別子、revision）、ファイルのチェックサム）は、プロセスの外で観測され、artifact に記録される。",
           "ModelDownloadRecordIsActual"),
    *read("C06", G),
    rule("C06", G, DECLARED_MATCH, "宣言したモデルの重みの URL またはパス（識別子、revision）は、Lean に渡された URL またはパスにある。", W,
         "downloadedModel.location = declaredModel.location", declared=Y),
    rule("C06", G, DECLARED_MATCH, "Lean に渡されたモデルのファイルのチェックサムは、宣言と一致する。", W, "downloadedModel.checksum = declaredModel.checksum", declared=Y),
]

# ---- C07 推論サーバー ----
G = "推論サーバー"
V = {"declaredServer": "C07.value"}
tree["C07"] = [
    actual("C07", G, RECORDING, "実験の前にダウンロードした推論サーバーのアーカイブの値（URL またはパス、ファイルのチェックサム）は、プロセスの外で観測され、artifact に記録される。",
           "ServerArchiveRecordIsActual"),
    actual("C07", G, RECORDING, "推論サーバーの実行の値（実行コマンド、引数）は、起動時に推論サーバーのプロセスに渡され、artifact に記録される。", "ServerExecutionRecordIsActual"),
    actual("C07", G, RECORDING, "推論サーバーの並列数（スレッド数、プロセス数、使う GPU の数）は、起動時に推論サーバーのプロセスに渡され、artifact に記録される。",
           "ServerParallelismRecordIsActual"),
    actual("C07", G, RECORDING, "推論サーバーのプロセスの実行中の値（スレッド数、プロセス数、GPU を使うプロセスの数、メモリ使用量）は、実行中に観測され、artifact に記録される。",
           "ServerSampledUsageRecordIsActual"),
    actual("C07", G, RECORDING, "推論サーバーのプロセスの最大メモリ使用量は、終了時に観測され、artifact に記録される。", "ServerFinalMemoryRecordIsActual"),
    actual("C07", G, RECORDING, "推論サーバーが問い合わせに答えた値（コンテキスト長、リクエストの同時処理数、読み込んだモデルのファイルのパス）は、起動の後にプロセスの外で観測され、artifact に記録される。",
           "ServerAnswerRecordIsActual"),
    actual("C07", G, RECORDING, "推論サーバーが読み込んだと答えたパスのファイルのチェックサムは、プロセスの外で観測され、artifact に記録される。", "LoadedModelRecordIsActual"),
    actual("C07", G, RECORDING, "推論サーバーの出力のうち、リクエストの処理の終わりの行は、プロセスの外で観測され、artifact に記録される。", "ServerLogRecordIsActual"),
    *read("C07", G),
    rule("C07", G, DECLARED_MATCH, "Lean に渡された推論サーバーのアーカイブのチェックサムは、宣言と一致する。", "(declaredServer : InferenceServer) (serverArchive : DownloadedFile)",
         "serverArchive.checksum = declaredServer.archiveChecksum", declared=V),
    rule("C07", G, DECLARED_MATCH, "Lean に渡された推論サーバーの実行の値（実行コマンド、引数）は、宣言と一致する。", "(declaredServer : InferenceServer) (serverCommand : List String)",
         "serverCommand = declaredServer.command", declared=V),
    rule("C07", G, DECLARED_MATCH, "Lean に渡された推論サーバーの並列数は、宣言と一致する。", "(declaredServer : InferenceServer) (serverParallelism : Parallelism)",
         "serverParallelism = declaredServer.parallelism", declared=V),
    rule("C07", G, DECLARED_MATCH, "Lean に渡された推論サーバーの実行中の値は、Lean に渡された推論サーバーの並列数を超えない。" + USAGE_LINES,
         "(serverSampledUsage : SampledUsage) (serverParallelism : Parallelism)",
         USAGE_WITHIN.format(sampled="serverSampledUsage", parallelism="serverParallelism")),
    rule("C07", G, DECLARED_MATCH, "Lean に渡された推論サーバーの実行中のメモリ使用量は、Lean に渡された推論サーバーの最大メモリ使用量を超えない。",
         "(serverSampledUsage : SampledUsage) (serverFinalMaxMemoryMebibytes : ℕ)", "serverSampledUsage.peakMemoryMebibytes ≤ serverFinalMaxMemoryMebibytes"),
    rule("C07", G, DECLARED_MATCH, "Lean に渡された推論サーバーの最大メモリ使用量は、宣言した上限以下である。", "(declaredServer : InferenceServer) (serverFinalMaxMemoryMebibytes : ℕ)",
         "serverFinalMaxMemoryMebibytes ≤ declaredServer.memoryUsageLimitMebibytes", declared=V),
    rule("C07", G, STEP_MATCH, "Lean に渡された推論サーバーが読み込むモデルのファイルのチェックサムは、Lean に渡されたダウンロードのモデルのファイルのチェックサムと一致する。",
         "(loadedModelChecksum : String) (downloadedModel : DownloadedFile)", "loadedModelChecksum = downloadedModel.checksum"),
    rule("C07", G, STEP_MATCH, "Lean に渡されたモデルの入力のプロンプトは、Lean に渡されたリクエストのプロンプトに、宣言した chat template を当てたものと一致する。",
         "(chatTemplateCheck : ChatTemplateCheck)", "chatTemplateCheck.mismatchedPromptCount = 0"),
    rule("C07", G, DECLARED_MATCH, "Lean に渡された推論サーバーのコンテキスト長は、宣言と一致する。", "(declaredServer : InferenceServer) (serverContextLength : ℕ)",
         "serverContextLength = declaredServer.contextLength", declared=V),
    rule("C07", G, STEP_MATCH, "Lean に渡された、推論サーバーがコンテキスト長に達して生成を打ち切ったレスポンスの数は、0 である。",
         "(responseTruncatedFlags : List Bool)", "∀ truncated ∈ responseTruncatedFlags, truncated = false"),
    rule("C07", G, DECLARED_MATCH, "Lean に渡された推論サーバーのリクエストの同時処理数は、宣言と一致する。", "(declaredServer : InferenceServer) (serverConcurrentRequestCount : ℕ)",
         "serverConcurrentRequestCount = declaredServer.concurrentRequestCount", declared=V),
    rule("C07", G, DECLARED_MATCH, "Lean に渡された推論サーバーがキャッシュから使い回したトークンの数は、すべてのリクエストで、0 である。",
         "(responseCachedTokenCounts : List ℕ)", "∀ count ∈ responseCachedTokenCounts, count = 0"),
    rule("C07", G, STEP_MATCH, "Lean に渡された、推論サーバーが処理したリクエストの数は、Lean に渡された LLM の呼び出しの数と一致する。",
         "(serverProcessedCount : ℕ) (llmExchangeCheck : LlmExchangeCheck)",
         "serverProcessedCount = llmExchangeCheck.requestCount"),
    unverifiable("C07", G, CODE_CONDITION, "浮動小数点の計算の順番は、実行ごとに同じである。", "", "FloatingPointOrderIsFixed", "計算の順番は観測できない",
                 "なし（計算の順番は観測できない）",
                 definitions="/-- 浮動小数点の計算の順番は、実行ごとに同じである（中身の無い記号）。 -/\nopaque FloatingPointOrderIsFixed : Prop"),
]

# ---- C08 プロンプトの作成 ----
G = "プロンプトの作成"
P = {"declaredPrompt": "C08.value"}
tree["C08"] = [
    observed("C08", G, "プロンプトの作成", "PromptRecordIsActual"),
    *read("C08", G),
    *specified("C08", G, "プロンプトの作成", "prompt"),
    operations("C08", G, CODE_CONDITION, "Lean に渡されたプロンプトの書き込みの関数とファイルの数は、宣言と一致する。",
               "declaredPrompt", "PromptCreation", "C08.value", "promptWrites", "observedPromptWrites"),
    rule("C08", G, STEP_MATCH, "Lean に渡されたプロンプトの作成の出力は、宣言したプロンプトのひな形に、Lean に渡されたプロンプトの作成の入力のデータを埋め込んだものと一致する。",
         "(declaredPrompt : PromptCreation) (promptTemplateCheck : PromptTemplateCheck)",
         "promptTemplateCheck.template = declaredPrompt.template ∧ promptTemplateCheck.placeholder = declaredPrompt.placeholder ∧\n"
         "    promptTemplateCheck.mismatchedPromptCount = 0", declared=P),
]

# ---- C09 LLM の呼び出し ----
G = "LLM の呼び出し"
M = {"declaredCall": "C09.value"}
tree["C09"] = [
    observed("C09", G, "LLM の呼び出し", "CallRecordIsActual", "読み書きした関数、読み書きしたファイル、接続先"),
    actual("C09", G, RECORDING, "実験のプロセスの通信の値（送り先、リクエスト、レスポンス）は、プロセスの外の中継で観測され、artifact に記録される。", "ExchangeRecordIsActual"),
    rule("C09", G, RECORDING, "Lean に渡された実験のプロセスの接続先は、中継だけである。",
         "(declaredCall : LlmCall) (observedConnections : List (String × ℕ))", "observedConnections = declaredCall.connections", declared=M),
    *read("C09", G),
    *specified("C09", G, "LLM の呼び出し", "ask"),
    operations("C09", G, CODE_CONDITION, "Lean に渡されたレスポンスの書き込みの関数とファイルの数は、宣言と一致する。",
               "declaredCall", "LlmCall", "C09.value", "responseWrites", "observedResponseWrites"),
    rule("C09", G, CODE_CONDITION, "Lean に渡されたリクエストの送り先と設定（モデルの名前、出力トークン数の上限、サンプリングの設定値、シード）は、すべてのリクエストで、宣言と一致する。",
         "(declaredCall : LlmCall) (llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.upstreams = [declaredCall.endpoint] ∧ llmExchangeCheck.requestSettings = declaredCall.requestSettings ∧\n"
         "    llmExchangeCheck.settingsDifferCount = 0", declared=M),
    operations("C09", G, STEP_MATCH, "Lean に渡されたプロンプトの読み込みの関数とファイルの数は、宣言と一致する。",
               "declaredCall", "LlmCall", "C09.value", "promptReads", "observedPromptReads"),
    rule("C09", G, STEP_MATCH, "Lean に渡されたリクエストのプロンプトは、Lean に渡された読み込みの出力のデータを、そのまま含む。", "(llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.promptWithoutInputCount = 0"),
    rule("C09", G, STEP_MATCH, "Lean に渡されたリクエストのプロンプトは、Lean に渡されたプロンプトの作成の出力のプロンプトと一致する。", "(llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.unmatchedRequestCount = 0 ∧ llmExchangeCheck.unsentPromptCount = 0"),
    rule("C09", G, DECLARED_MATCH, "Lean に渡されたレスポンスのモデルの名前は、宣言と一致する。", "(declaredCall : LlmCall) (llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.responseModels = [declaredCall.responseModel]", declared=M),
    rule("C09", G, DECLARED_MATCH, "Lean に渡された推論サーバーの応答のサンプリングの設定値（温度、top-k、top-p、min-p、繰り返しのペナルティ、サンプラーの並び）は、宣言と一致する。"
         "すべてのリクエストで同じである。", "(declaredCall : LlmCall) (responseSamplingSettings : List (List String))",
         "∀ settings ∈ responseSamplingSettings, settings = declaredCall.samplingSettings", declared=M),
    rule("C09", G, LEAK, "Lean に渡されたリクエストのプロンプトに、正解のデータ（正解だけにある行）は含まれていない。", "(llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.answerLineCount = 0"),
    rule("C09", G, CHERRY, "Lean に渡された呼び出しの数は、失敗した呼び出しも含めて、宣言した数と一致する。",
         "(declaredCall : LlmCall) (llmExchangeCheck : LlmExchangeCheck)", "llmExchangeCheck.requestCount = declaredCall.requestCount", declared=M),
    rule("C09", G, RANDOM, "Lean に渡されたシードは、宣言と一致する。", "(declaredCall : LlmCall) (responseSeeds : List ℕ)",
         "∀ seed ∈ responseSeeds, seed = declaredCall.seed", declared=M),
    rule("C09", G, RANDOM, "Lean に渡された、推論サーバーが返した版は、宣言と一致する。すべてのリクエストで同じである。",
         "(declaredCall : LlmCall) (responseServerVersions : List String)", "∀ version ∈ responseServerVersions, version = declaredCall.serverVersion", declared=M),
    unverifiable("C09", G, RANDOM, "推論サーバー（llama.cpp、TGI、vLLM、SGLang、Ollama）は、版、依存ライブラリの版、設定、デバイス、モデルの形式、指定したシードが同じなら、"
                 "同じ乱数生成器を使い、同じ乱数を作る。", "", "InferenceServerRandomNumbersAreReproducible", "推論サーバーの中の処理は観測できない",
                 "なし（推論サーバーの中の処理は観測できない）",
                 definitions="/-- 推論サーバーは、版、依存ライブラリの版、設定、デバイス、モデルの形式、指定したシードが同じなら、同じ乱数生成器を使い、同じ乱数を作る（中身の無い記号）。 -/\n"
                             "opaque InferenceServerRandomNumbersAreReproducible : Prop"),
]

# ---- C10 LLM の出力 ----
G = "LLM の出力"
O = {"declaredExtract": "C10.value"}
tree["C10"] = [
    observed("C10", G, "取り出し", "ExtractRecordIsActual"),
    *read("C10", G),
    *specified("C10", G, "取り出し", "extract"),
    operations("C10", G, CODE_CONDITION, "Lean に渡された出力の書き込みの関数とファイルの数は、宣言と一致する。",
               "declaredExtract", "Extract", "C10.value", "submissionWrites", "observedSubmissionWrites"),
    operations("C10", G, STEP_MATCH, "Lean に渡されたレスポンスの読み込みの関数とファイルの数は、宣言と一致する。",
               "declaredExtract", "Extract", "C10.value", "responseReads", "observedResponseReads"),
    rule("C10", G, STEP_MATCH, "Lean に渡された呼び出しの出力のレスポンスは、Lean に渡された通信のレスポンスと一致する。", "(llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.mismatchedResponseCount = 0"),
    rule("C10", G, STEP_MATCH, "Lean に渡された取り出しの出力は、空（取り出せなかったもの）か、レスポンスと読み込みの出力のデータの文だけから成る。", "(submissionCheck : SubmissionCheck)",
         "submissionCheck.emptyCount + submissionCheck.fromResponseAndInputCount = submissionCheck.submissionCount"),
    rule("C10", G, STEP_MATCH, "Lean に渡された失敗した LLM の呼び出しの数は、Lean に渡された、LLM のレスポンスから取り出した出力のうち、空のものの数以下である。",
         "(llmExchangeCheck : LlmExchangeCheck) (submissionCheck : SubmissionCheck)", "llmExchangeCheck.failedCount ≤ submissionCheck.emptyCount"),
    rule("C10", G, CHERRY, "Lean に渡された取り出しの出力の数は、取り出せなかったものも含めて、宣言した数と一致する。",
         "(declaredExtract : Extract) (submissionCheck : SubmissionCheck)", "submissionCheck.submissionCount = declaredExtract.submissionCount", declared=O),
]

# ---- C11 評価指標の計算 ----
G = "評価指標の計算"
T = {"declaredEvaluate": "C11.value"}
tree["C11"] = [
    observed("C11", G, "評価指標", "MetricRecordIsActual"),
    *read("C11", G),
    *specified("C11", G, "評価指標の計算", "evaluate"),
    operations("C11", G, CODE_CONDITION, "Lean に渡された評価指標の書き込みの関数とファイルの数は、宣言と一致する。",
               "declaredEvaluate", "Evaluate", "C11.value", "scoreWrites", "observedScoreWrites"),
    operations("C11", G, STEP_MATCH, "Lean に渡された取り出しの出力の読み込みの関数とファイルの数は、宣言と一致する。",
               "declaredEvaluate", "Evaluate", "C11.value", "submissionReads", "observedSubmissionReads"),
    operations("C11", G, STEP_MATCH, "Lean に渡された正解のファイルの読み込みの関数とファイルの数は、宣言と一致する。",
               "declaredEvaluate", "Evaluate", "C11.value", "answerReads", "observedAnswerReads"),
    rule("C11", G, STEP_MATCH, "Lean に渡された評価指標の計算の入力の予測値と目的変数の行は、対応している。\n"
         "- 問題ごとに、評価指標を書く前に、すべて読んだ提出と正解が、同じ問題のものだけである",
         "(declaredEvaluate : Evaluate) (evaluateCorrespondence : CorrespondenceCheck)",
         "evaluateCorrespondence.writtenCount = declaredEvaluate.problemCount ∧\n    evaluateCorrespondence.matchedCount = evaluateCorrespondence.writtenCount",
         declared=T),
    rule("C11", G, CHERRY, "Lean に渡された、評価指標を計算できなかった出力の評価指標の値は、宣言した値と一致する。",
         "(declaredEvaluate : Evaluate) (scoreValues : List ℚ) (submissionEvaluatedFlags : List Bool)",
         "scoreValues.length = submissionEvaluatedFlags.length ∧\n"
         "    ∀ score ∈ scoreValues.zip submissionEvaluatedFlags, score.2 = false → score.1 = declaredEvaluate.invalidSubmissionError", declared=T),
    rule("C11", G, CHERRY, "Lean に渡された、LLM のレスポンスから取り出した出力のうち、空のものの数は、Lean に渡された、評価指標を計算できなかった出力の数以下である。",
         "(submissionCheck : SubmissionCheck) (submissionEvaluatedFlags : List Bool)", "submissionCheck.emptyCount ≤ submissionEvaluatedFlags.count false"),
]

# ---- C12 集計 ----
G = "集計"
A = {"declaredAggregate": "C12.value"}
tree["C12"] = [
    observed("C12", G, "集計", "AggregateRecordIsActual"),
    *read("C12", G),
    *specified("C12", G, "集計", "mean"),
    operations("C12", G, CHERRY, "Lean に渡された評価指標の読み込みの関数とファイルの数は、宣言と一致する。",
               "declaredAggregate", "Aggregate", "C12.value", "scoreReads", "observedScoreReads"),
    rule("C12", G, CHERRY, "Lean に渡された本番の run の数は、失敗した run も含めて、宣言した数と一致する。", "(declaredAggregate : Aggregate) (experimentRunCount : ℕ)",
         "experimentRunCount = declaredAggregate.runCount", declared=A),
    rule("C12", G, CODE_CONDITION, "Lean に渡された集計の出力の値は、Lean に渡された集計の入力の値から、宣言した方法で計算した値と一致する（浮動小数点の丸めの差として、10⁻⁹ 以下を許す）。",
         "(declaredAggregate : Aggregate) (scoreValues : List ℚ) (outputMeanError : ℚ)",
         "scoreValues.length = declaredAggregate.valueCount ∧\n    |outputMeanError - scoreValues.sum / scoreValues.length| ≤ 1 / 10 ^ 9", declared=A),
    actual("C12", G, RECORDING, "実験のプロセスの書き込みの値（ファイル、書き込んだ関数）は、OS レベルで観測され、artifact に記録される。", "WriteRecordIsActual"),
    rule("C12", G, RECORDING, "Lean に渡された実験の出力の書き込みの関数は、宣言と一致する。", "(declaredAggregate : Aggregate) (observedOutputWriters : List String)",
         "observedOutputWriters = declaredAggregate.outputWriters", declared=A),
]

# ---- C13 文献の取得（文献は、形式化ファーストの研究のリポジトリ。識別子はリポジトリ、版は commit） ----
G = "文献の取得"
L = {"declaredSource": "C13.value"}
tree["C13"] = [
    *read("C13", G),
    rule("C13", G, DECLARED_MATCH, "Lean に渡された識別子と版は、宣言と一致する。", "(declaredSource : LiteratureSource) (citedStudyCheck : CitedStudyCheck)",
         "citedStudyCheck.source = declaredSource.source", declared=L),
    rule("C13", G, DECLARED_MATCH, "Lean に渡された文献のファイルのチェックサムは、宣言と一致する。", "(declaredSource : LiteratureSource) (citedStudyCheck : CitedStudyCheck)",
         "citedStudyCheck.checksum = declaredSource.checksum", declared=L),
    rule("C13", G, CHERRY, AGENT_INTACT[0], "(agentLogCheck : AgentLogCheck)", AGENT_INTACT[1], verifier=AGENT_INTEGRITY),
    rule("C13", G, CHERRY, "宣言した、使う文献（識別子と版）は、agent のログにある利用者の発言の URL と一致する。",
         "(declaredSource : LiteratureSource) (userGithubCommits : List String)", "declaredSource.source ∈ userGithubCommits", declared=L, verifier=AGENT_USER),
]

# ---- C14 文献の参照（場所は、引用する研究のスキーマの変数） ----
G = "文献の参照"
N = {"declaredEntry": "C14.value"}
ENTRY = "(declaredEntry : CitedEntry) (citedStudyCheck : CitedStudyCheck)"
tree["C14"] = [
    rule("C14", G, LITERATURE, f"宣言した場所について Lean に渡された記載は、宣言した記載と一致する（スキーマの変数 {CITED_VARIABLE} の、検証された値）。", ENTRY,
         "citedStudyCheck.valueVariable = declaredEntry.valueVariable ∧ citedStudyCheck.value = declaredEntry.value", declared=N),
    rule("C14", G, LITERATURE, "Lean に渡された、スキーマのその変数の意味は、宣言した意味（対象、指標、条件）と一致する。", ENTRY,
         "citedStudyCheck.meaning = declaredEntry.meaning", declared=N),
    rule("C14", G, LITERATURE, "Lean に渡された、引用する研究のその値の元の run は、本番の run である。", "(citedStudyCheck : CitedStudyCheck)",
         'citedStudyCheck.valueMode = "full"', new=True),
    rule("C14", G, LITERATURE, "Lean に渡された、引用する研究でその値を出した工程の主張の判定は、真である。", ENTRY,
         'citedStudyCheck.claim = declaredEntry.claim ∧ citedStudyCheck.claimVerdict = "真"', declared=N, new=True),
]

# ---- C15 文献の利用（用途は、比べる数と、引用する研究との違い） ----
G = "文献の利用"
U = {"declaredUse": "C15.value"}
tree["C15"] = [
    rule("C15", G, LITERATURE, "Lean に渡されたこの研究のデータ、評価器、指標は、文献がその数を出したときのものと一致する。",
         "(declaredUse : CitedStudyUse) (citedDeclarationCheck : CitedDeclarationCheck) (citedCodeCheck : CitedCodeCheck)",
         "∀ item ∈ declaredUse.comparisonBasisItems,\n    item ∉ citedDeclarationCheck.differingItems ∧ item ∉ citedCodeCheck.differingItems", declared=U),
    rule("C15", G, LITERATURE, "Lean に渡されたこの研究の宣言は、宣言した違いの項目を除いて、引用する研究の宣言と一致する。",
         "(declaredUse : CitedStudyUse) (citedDeclarationCheck : CitedDeclarationCheck)",
         "citedDeclarationCheck.correspondence = declaredUse.correspondence ∧\n"
         "    (∀ item ∈ citedDeclarationCheck.differingItems, item ∈ declaredUse.differingItems) ∧\n"
         "    citedDeclarationCheck.citedItemsWithoutCounterpart = declaredUse.citedItemsWithoutCounterpart", declared=U),
    rule("C15", G, LITERATURE, "Lean に渡されたこの研究の実験コードは、宣言した違いの項目を除いて、引用する研究の実験コードと一致する。",
         "(declaredUse : CitedStudyUse) (citedCodeCheck : CitedCodeCheck)",
         "citedCodeCheck.correspondence = declaredUse.correspondence ∧\n"
         "    ∀ item ∈ citedCodeCheck.differingItems, item ∈ declaredUse.differingItems", declared=U),
]

# ---- P01 論文の作成（メインの主張の判定を論文に埋め込むので、メインの主張の下には置かない） ----
G = "論文の作成"
J = {"declaredPaper": "P01.value"}
tree["P01"] = [
    rule("P01", G, RECORDING, "論文の PDF は、workflow が、検証の結果を置いた commit でビルドしたものである。\n"
         "- ビルドに使った論文のファイルは、宣言した論文のファイルであり、ビルドの run の commit のものと同じである\n"
         "- その commit のスキーマは、検証の workflow が出力したスキーマと同じである",
         "(declaredPaper : Paper) (paperCheck : PaperCheck)",
         "paperCheck.source = declaredPaper.file ∧ paperCheck.sourceMatchesBuildCommit = true ∧\n    paperCheck.schemaMatchesVerificationOutput = true",
         declared=J, verifier="GitHub"),
    rule("P01", G, STEP_MATCH, "Lean に渡された、論文に埋め込まれた値のチェックサムと、スキーマの値のチェックサムが一致する。", "(paperCheck : PaperCheck)",
         "paperCheck.embeddedValueChecksums = paperCheck.schemaValueChecksums"),
    rule("P01", G, STEP_MATCH, "Lean に渡された、論文の本文（著者の欄と文献の一覧を除く）にある、埋め込み以外で書かれた数の個数は、0 である。", "(paperCheck : PaperCheck)",
         "paperCheck.writtenNumbers.length = 0"),
    rule("P01", G, STEP_MATCH, "Lean に渡された、論文に埋め込まれた値のリンクの先のチェックサムは、検証の結果を置いた commit のスキーマの、その値の元の行の URL のチェックサムと一致する。", "(paperCheck : PaperCheck)",
         "paperCheck.linkChecksums = paperCheck.sourceLineChecksums"),
    rule("P01", G, STEP_MATCH, "LLM as a judge は、論文が、スキーマ（主張の Lean の式、値、判定）の意味のとおりに書かれていると判定した。", "(paperJudgement : PaperJudgement)",
         'paperJudgement.verdict = "same"', kind="llm", verifier=LLM_JUDGE),
    rule("P01", G, CHERRY, "Lean に渡された、論文に埋め込まれた値は、宣言したメインの主張の判定と、判定が真でない主張の番号を、すべて含む。",
         "(declaredPaper : Paper) (paperCheck : PaperCheck)",
         "paperCheck.mainClaim = declaredPaper.mainClaim ∧ paperCheck.mainClaim ∈ paperCheck.embeddedVerdicts ∧\n"
         "    ∀ claim ∈ paperCheck.nonTrueClaims, claim ∈ paperCheck.embeddedClaims", declared=J),
]

# ---- C（定義する言葉に、値を入れたもの）。言葉は、タブ「ML研究の信頼性条件」の、小分類が定義する言葉 ----
WORDS = {
    "C02": ("UsesEnvironment", "計算環境 E を使用する", {"C02.value": "E"},
            {"E": f"{E['osName']} {E['osVersion']}、カーネル {E['kernelRelease']}、{E['cpuModel']}、論理 CPU {E['logicalCpuCount']}、メモリ {E['memoryGibibytes']} GiB、{E['nodeCount']} 台"}),
    "C03": ("UsesCode", "コードと依存ライブラリ K を使用する", {"C03.value": "K"},
            {"K": f"{CODE['language']}、依存ライブラリ {len(dependencies)} 個（SciGym は commit {SCIGYM[2][:7]}）"}),
    "C04": ("DownloadsDataset", "データセット X をダウンロードする", {"C04.value": "X"},
            {"X": f"HuggingFace の h4duan/scigym-sbml の small（revision {REVISION[:7]}）、チェックサムが {CHECKSUM[:12]}… のファイル"}),
    "C05": ("LoadsDataset", "データセット X を、関数 F で読み込む", {"C05.value": "F"},
            {"F": f"{READ_FUNCTION}（入力の partial.xml だけを読む。仕様 S は {SPECIFICATION_NAME['read']}）"}),
    "C06": ("DownloadsModel", "モデル M をダウンロードする", {"C06.value": "M"},
            {"M": f"HuggingFace の Qwen/Qwen3-0.6B-GGUF の {MODEL_FILE}（revision {MODEL_REVISION[:7]}）、チェックサムが {MODEL_CHECKSUM[:12]}… のファイル"}),
    "C07": ("RunsInferenceServer", "推論サーバー V で、モデル M を動かす", {"C07.value": "V"},
            {"V": f"llama.cpp {SERVER_VERSION}（計算のスレッド {SERVER_COMPUTE_THREAD_COUNT}、コンテキスト長 {CONTEXT_LENGTH}、同時処理数 {CONCURRENT_REQUEST_COUNT}、プロンプトのキャッシュは使わない）"}),
    "C08": ("CreatesPrompt", "データ D から、関数 F で、プロンプト P を作る", {"C08.value": "F"},
            {"F": f"{PROMPT_FUNCTION}（D = 読み込んだ partial.xml。プロンプトのひな形の印 {PLACEHOLDER} を、D に置き換える。仕様 S は {SPECIFICATION_NAME['prompt']}）"}),
    "C09": ("CallsLlm", "プロンプト P を、関数 F で、LLM（モデル M、設定値 θ）に送り、レスポンス R を受け取る", {"C09.value": "F"},
            {"F": f"{ASK_FUNCTION}（M = {MODEL_NAME}。θ = 出力トークン数の上限 {MAX_TOKENS}、"
                  + "、".join(f"{name} {value}" for name, value in SAMPLING) + f"、シード {SEED}。仕様 S は {SPECIFICATION_NAME['ask']}）"}),
    "C10": ("ExtractsOutput", "LLM のレスポンス R から、関数 F で、出力 O を取り出す", {"C10.value": "F"},
            {"F": f"{EXTRACT_FUNCTION}（O = 提出するモデル。取り出せなかった問題は、空の提出にする。仕様 S は {SPECIFICATION_NAME['extract']}）"}),
    "C11": ("ComputesMetric", "予測値 P と正解 Y から、評価指標を、関数 F で計算する", {"C11.value": "F"},
            {"F": f"{EVALUATE_FUNCTION}（P = 提出したモデル。評価指標は STE。SciGym 公式の評価器。無効な提出の STE は {INVALID_SUBMISSION_ERROR}。仕様 S は {SPECIFICATION_NAME['evaluate']}）"}),
    "C12": ("AggregatesMetric", "評価指標の値の集まり V を、関数 F で集計する", {"C12.value": "F"},
            {"F": f"{MEAN_FUNCTION}（{COUNT} 件の単純平均。仕様 S は {SPECIFICATION_NAME['mean']}）"}),
    "C13": ("ObtainsLiterature", "利用者が指定した文献 L を取得する", {"C13.value": "L"}, {"L": CITED_SOURCE}),
    "C14": ("RefersToLiterature", "文献 L の記載 C を参照する", {"C14.value": "C"},
            {"C": f"スキーマの変数 {CITED_VARIABLE}（{CITED_MEANING}）の、検証された値 {CITED_VALUE[0]}/{CITED_VALUE[1]}"}),
    "C15": ("UsesLiterature", "参照した記載 C を、用途 U に使う", {"C15.value": "U"},
            {"U": "比べる数（メインの主張で、この研究の STE の平均と比べる）と、引用する研究との違い（違いの項目は "
                  + "、".join(item for item, _ in DIFFERING_ITEMS) + "）"}),
}
for identifier, (word, sentence, letters, described) in WORDS.items():
    premises = ["L01"] + tree[identifier]
    group = by_id[tree[identifier][0]]["group"]
    concrete = sentence + "（" + "。".join(f"{letter} = {value}" for letter, value in described.items()) + "）"
    derive(identifier, MAIN_CLAIM, group, word, sentence, concrete, premises, letters)
    by_id[identifier]["explanation"] = f"{concrete}。\n- 共通の補題（L01）と、{tree[identifier][0]}〜{tree[identifier][-1]} が、すべて成り立つ"

nodes = list(WORDS)
derive(MAIN_CLAIM, None, "メインの claim", None, None,
       "、".join(nodes) + f" が、すべて成り立つ。Lean に渡された STE の平均は、C14 で参照した記載（引用する研究の STE の平均。{CITED_VALUE[0]}/{CITED_VALUE[1]}）より小さい。",
       nodes, {}, generic=False, main=True, comparison="outputMeanError < C14.value.value", extra_arguments=[("outputMeanError", "ℚ")])
PAPER_SENTENCE = "スキーマ J（主張の Lean の式、値、判定）から、論文 P を作る"
derive("P01", None, "論文の作成", "WritesPaper", PAPER_SENTENCE, "", tree["P01"], {"P01.value": "P"})
by_id["P01"]["explanation"] = (f"{PAPER_SENTENCE}（P = {PAPER_FILE}。メインの主張は {MAIN_CLAIM}）。\n- {tree['P01'][0]}〜{tree['P01'][-1]} が、すべて成り立つ")

order = tree["L01"] + ["L01"] + [name for node in nodes for name in tree[node] + [node]] + [MAIN_CLAIM] + tree["P01"] + ["P01"]
assert sorted(order) == sorted(by_id), set(by_id) ^ set(order)
position = {name: n for n, name in enumerate(order)}
claims.sort(key=lambda entry: position[entry["id"]])
for entry in claims:
    if entry["id"] == "L01":
        entry["parent"] = MAIN_CLAIM
record = {
    "instruction": f"SciGym-small の各問題で、反応を除いたモデルを、自前の推論サーバーで動かす LLM（{MODEL_NAME}）に 1 回だけ見せ、欠けている反応を答えさせる。"
                   "プロンプトのひな形に、反応の要素に要る属性と子の要素の指示と、答えの形の例を足し、公式の評価器で測った STE の平均が、"
                   f"引用する研究（{CITED_REPOSITORY}。足す前のひな形）の値より小さいかを調べる",
    "main_claim": MAIN_CLAIM,
    "preamble": PREAMBLE,
    "declarations": declarations,
    "lean_order": order,
    "claims": claims, "variables": variables, "axioms": ["propext", "Classical.choice", "Quot.sound"],
    "specification_preamble": SPECIFICATION_PREAMBLE + "\n\n/-- プロンプトのひな形。 -/\ndef PROMPT_TEMPLATE : String := " + string(PROMPT_TEMPLATE),
    "specifications": [{"id": identifier, "name": name, "explanation": sentence, "lean": SPECIFICATION_LEAN[name], "inputs": inputs}
                       for identifier, name, function, inputs, sentence in SPECIFICATIONS.values()],
}
(REPOSITORY / "formal").mkdir(parents=True, exist_ok=True)
(REPOSITORY / "formal" / "claims.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(REPOSITORY / "formal" / "execution.json").write_text(json.dumps(EXECUTION, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# ---- 論理の確かめに使う、仮の値（実験の値ではない）。すべて宣言どおりの組と、すべて宣言と違う組 ----
USAGE = {"peakMemoryMebibytes": 100, "peakThreadCount": 1, "peakProcessCount": 1, "peakGpuProcessCount": 0}
OVER = {"peakMemoryMebibytes": 99999, "peakThreadCount": 999, "peakProcessCount": 999, "peakGpuProcessCount": 1}
INVALID_COUNT = 2  # 仮の値の中の、無効な提出の数
SCORES = ["1"] * INVALID_COUNT + ["1/2"] * (COUNT - INVALID_COUNT)
MEAN = f"{2 * INVALID_COUNT + (COUNT - INVALID_COUNT)}/{2 * COUNT}"
EMBEDDED = [("verdict:" + MAIN_CLAIM, "真"), ("value:outputMeanError", "0.5073")]
LINKS = [("verdict:" + MAIN_CLAIM, "https://example.org/claims.json#L10"), ("value:outputMeanError", "https://example.org/claims.json#L20")]
as_declared = {
    "artifact": {"digest": "sha256:provisional"}, "downloadedArtifactDigest": "sha256:provisional", "verifiedCommit": COMMIT,
    "declarationChecksumAtExperimentRunCommit": "provisional", "declarationChecksumAtVerification": "provisional",
    "agentLogCheck": {"toolCallCount": 10, "unanchoredToolCallCount": 0, "mismatchedAnchorCount": 0, "rewriteCount": 0, "pushCountAfterRunStart": 1,
                      "locationHitCount": 0, "contentHitCount": 0},
    "observedEnvironment": ENVIRONMENT, "configuredParallelism": {"threadCount": THREAD_COUNT, "processCount": PROCESS_COUNT, "gpuCount": 0},
    "sampledUsage": USAGE, "finalMaxMemoryMebibytes": 100,
    "observedLanguage": CODE["language"], "observedDependencies": dependencies, "observedGitDependencies": [SCIGYM], "observedSetupCommand": SETUP_COMMAND,
    "observedCommand": COMMAND, "observedEnvironmentVariables": ENVIRONMENT_VARIABLES,
    "downloaded": {"name": DATASET_NAME, "location": URL, "checksum": CHECKSUM,
                   "fields": [{"name": name, "type": kind, "count": count, "shape": shape} for name, kind, count, shape in FIELDS]},
    "observedInputReads": [(READ_FUNCTION, COUNT)], "observedAnswerReads": [(EVALUATE_FUNCTION, ANSWER_FILE_COUNT)], "observedDataWriters": [],
    "downloadedModel": {"location": MODEL_URL, "checksum": MODEL_CHECKSUM},
    "serverArchive": {"location": ARCHIVE_URL, "checksum": ARCHIVE_CHECKSUM}, "serverCommand": SERVER_COMMAND,
    "serverParallelism": {"threadCount": SERVER_THREAD_COUNT, "processCount": SERVER_PROCESS_COUNT, "gpuCount": 0},
    "serverSampledUsage": USAGE, "serverFinalMaxMemoryMebibytes": 100, "loadedModelChecksum": MODEL_CHECKSUM,
    "serverContextLength": CONTEXT_LENGTH, "serverConcurrentRequestCount": CONCURRENT_REQUEST_COUNT, "serverProcessedCount": COUNT,
    "chatTemplateCheck": {"responseCount": COUNT, "mismatchedPromptCount": 0}, "responseTruncatedFlags": [False] * 3, "responseCachedTokenCounts": [0] * 3,
    "observedPromptWrites": [(PROMPT_FUNCTION, COUNT)],
    "promptTemplateCheck": {"template": PROMPT_TEMPLATE, "placeholder": PLACEHOLDER, "promptCount": COUNT, "mismatchedPromptCount": 0},
    "observedPromptReads": [(ASK_FUNCTION, COUNT)], "observedResponseWrites": [(ASK_FUNCTION, COUNT)], "observedConnections": CONNECTIONS,
    "llmExchangeCheck": {"requestCount": COUNT, "failedCount": 1, "upstreams": [ENDPOINT], "requestSettings": REQUEST_SETTINGS, "settingsDifferCount": 0,
                         "responseModels": [RESPONSE_MODEL], "unmatchedRequestCount": 0, "unsentPromptCount": 0, "mismatchedResponseCount": 0,
                         "promptWithoutInputCount": 0, "answerLineCount": 0},
    "responseSamplingSettings": [RESPONSE_SAMPLING] * 3, "responseSeeds": [SEED] * 3, "responseServerVersions": [SERVER_FINGERPRINT] * 3,
    "observedResponseReads": [(EXTRACT_FUNCTION, COUNT)], "observedSubmissionWrites": [(EXTRACT_FUNCTION, COUNT)],
    "submissionCheck": {"submissionCount": COUNT, "emptyCount": INVALID_COUNT, "fromResponseAndInputCount": COUNT - INVALID_COUNT},
    "observedSubmissionReads": [(EVALUATE_FUNCTION, COUNT)], "observedScoreWrites": [(EVALUATE_FUNCTION, COUNT)],
    "evaluateCorrespondence": {"writtenCount": COUNT, "matchedCount": COUNT},
    "scoreValues": SCORES, "submissionEvaluatedFlags": [False] * INVALID_COUNT + [True] * (COUNT - INVALID_COUNT),
    "observedScoreReads": [(MEAN_FUNCTION, COUNT)], "observedOutputWriters": [MEAN_FUNCTION], "outputMeanError": MEAN, "experimentRunCount": 1,
    "citedStudyCheck": {"source": CITED_SOURCE, "checksum": CITED_CHECKSUM, "valueVariable": CITED_VARIABLE, "value": f"{CITED_VALUE[0]}/{CITED_VALUE[1]}",
                        "meaning": CITED_MEANING, "valueMode": "full", "claim": CITED_CLAIM, "claimVerdict": "真"},
    "userGithubCommits": [CITED_SOURCE],
    "citedDeclarationCheck": {"correspondence": CORRESPONDENCE, "differingItems": [item for item, _ in DIFFERING_ITEMS], "citedItemsWithoutCounterpart": [],
                              "changedDefinitions": ["Specifications.PROMPT_TEMPLATE"], "addedDefinitions": ["PromptCreation"], "removedDefinitions": [],
                              "addedLines": [("Specifications.PROMPT_TEMPLATE", "仮の行")], "removedLines": []},
    "citedCodeCheck": {"correspondence": CORRESPONDENCE, "comparedFileCount": 2, "differingItems": ["C08"]},
    "paperCheck": {"source": PAPER_FILE, "mainClaim": MAIN_CLAIM, "buildCommit": "2" * 40, "sourceMatchesBuildCommit": True, "schemaMatchesVerificationOutput": True,
                   "embeddedValueChecksums": EMBEDDED, "schemaValueChecksums": EMBEDDED, "linkChecksums": LINKS, "sourceLineChecksums": LINKS, "writtenNumbers": [],
                   "embeddedVerdicts": [MAIN_CLAIM], "embeddedClaims": ["R065"], "nonTrueClaims": ["R065"]},
    "paperJudgement": {"verdict": "same", "reason": ""},
}
different = {
    "artifact": {"digest": "sha256:provisional"}, "downloadedArtifactDigest": "sha256:other", "verifiedCommit": "1" * 40,
    "declarationChecksumAtExperimentRunCommit": "provisional", "declarationChecksumAtVerification": "other",
    "agentLogCheck": {"toolCallCount": 10, "unanchoredToolCallCount": 1, "mismatchedAnchorCount": 1, "rewriteCount": 1, "pushCountAfterRunStart": 0,
                      "locationHitCount": 1, "contentHitCount": 1},
    "observedEnvironment": ENVIRONMENT | {"osName": "other"}, "configuredParallelism": {"threadCount": THREAD_COUNT + 1, "processCount": PROCESS_COUNT, "gpuCount": 0},
    "sampledUsage": OVER, "finalMaxMemoryMebibytes": MEMORY_USAGE_LIMIT_MEBIBYTES + 1,
    "observedLanguage": "other", "observedDependencies": [], "observedGitDependencies": [], "observedSetupCommand": [], "observedCommand": [],
    "observedEnvironmentVariables": [],
    "downloaded": {"name": DATASET_NAME, "location": "other", "checksum": "other", "fields": []},
    "observedInputReads": [], "observedAnswerReads": [("other", 1)], "observedDataWriters": ["other"],
    "downloadedModel": {"location": "other", "checksum": "other"},
    "serverArchive": {"location": "other", "checksum": "other"}, "serverCommand": [],
    "serverParallelism": {"threadCount": SERVER_THREAD_COUNT + 1, "processCount": SERVER_PROCESS_COUNT, "gpuCount": 0},
    "serverSampledUsage": OVER, "serverFinalMaxMemoryMebibytes": SERVER_MEMORY_USAGE_LIMIT_MEBIBYTES + 1, "loadedModelChecksum": "another",
    "serverContextLength": CONTEXT_LENGTH + 1, "serverConcurrentRequestCount": CONCURRENT_REQUEST_COUNT + 1, "serverProcessedCount": COUNT,
    "chatTemplateCheck": {"responseCount": COUNT, "mismatchedPromptCount": 1}, "responseTruncatedFlags": [True], "responseCachedTokenCounts": [5],
    "observedPromptWrites": [],
    "promptTemplateCheck": {"template": "other", "placeholder": "other", "promptCount": COUNT, "mismatchedPromptCount": 1},
    "observedPromptReads": [], "observedResponseWrites": [], "observedConnections": [("192.0.2.1", 443)],
    "llmExchangeCheck": {"requestCount": COUNT + 1, "failedCount": 6, "upstreams": ["other"], "requestSettings": [], "settingsDifferCount": 1,
                         "responseModels": ["other"], "unmatchedRequestCount": 1, "unsentPromptCount": 1, "mismatchedResponseCount": 1,
                         "promptWithoutInputCount": 1, "answerLineCount": 1},
    "responseSamplingSettings": [["other"]], "responseSeeds": [SEED + 1], "responseServerVersions": ["other"],
    "observedResponseReads": [], "observedSubmissionWrites": [],
    "submissionCheck": {"submissionCount": COUNT + 1, "emptyCount": 5, "fromResponseAndInputCount": 0},
    "observedSubmissionReads": [], "observedScoreWrites": [], "evaluateCorrespondence": {"writtenCount": COUNT - 1, "matchedCount": 0},
    "scoreValues": ["1/2"], "submissionEvaluatedFlags": [False],
    "observedScoreReads": [], "observedOutputWriters": ["other"], "outputMeanError": "1", "experimentRunCount": 2,
    "citedStudyCheck": {"source": "other", "checksum": "other", "valueVariable": "other", "value": "1/2", "meaning": "other", "valueMode": "sanity",
                        "claim": "other", "claimVerdict": "偽"},
    "userGithubCommits": [],
    "citedDeclarationCheck": {"correspondence": [], "differingItems": ["C04", "C11"], "citedItemsWithoutCounterpart": ["C99"],
                              "changedDefinitions": [], "addedDefinitions": [], "removedDefinitions": [], "addedLines": [], "removedLines": []},
    "citedCodeCheck": {"correspondence": [], "comparedFileCount": 2, "differingItems": ["C11", "src/run_experiment.py:1"]},
    "paperCheck": {"source": "other", "mainClaim": "other", "buildCommit": "2" * 40, "sourceMatchesBuildCommit": False, "schemaMatchesVerificationOutput": False,
                   "embeddedValueChecksums": EMBEDDED, "schemaValueChecksums": [("verdict:" + MAIN_CLAIM, "偽")], "linkChecksums": LINKS, "sourceLineChecksums": [], "writtenNumbers": ["0.5"],
                   "embeddedVerdicts": [], "embeddedClaims": [], "nonTrueClaims": ["R065"]},
    "paperJudgement": {"verdict": "different", "reason": "仮の値"},
}
for name in SPECIFICATION_NAME.values():
    stem = name.removesuffix("Spec")
    as_declared |= {f"{stem}SpecificationCheck": {"built": True, "declarationsOutsideLibrary": [], "namesMissingFromLibrary": []},
                    f"{stem}CodeLocationFound": True, f"{stem}TypeCheck": {"verdict": "pass", "reason": ""},
                    f"{stem}RangeCheck": {"verdict": "pass", "reason": "", "notChecked": []},
                    f"{stem}ConfigurationCheck": {"violations": [], "forwardedToJudge": []}, f"{stem}BehaviorCheck": {"violations": []},
                    f"{stem}CodeJudgement": {"verdict": "same", "reason": ""}}
    different |= {f"{stem}SpecificationCheck": {"built": False, "declarationsOutsideLibrary": ["other"], "namesMissingFromLibrary": ["other"]},
                  f"{stem}CodeLocationFound": False, f"{stem}TypeCheck": {"verdict": "fail", "reason": "仮の値"},
                  f"{stem}RangeCheck": {"verdict": "fail", "reason": "仮の値", "notChecked": []},
                  f"{stem}ConfigurationCheck": {"violations": ["仮の値"], "forwardedToJudge": []}, f"{stem}BehaviorCheck": {"violations": ["仮の値"]},
                  f"{stem}CodeJudgement": {"verdict": "different", "reason": "仮の値"}}
for label, values in (("as_declared", as_declared), ("different", different)):
    assert set(values) == set(variables), set(values) ^ set(variables)
    if (REPOSITORY / "provisional").is_dir():  # 論理の確かめ用の作業フォルダにだけ書く（実験リポジトリには書かない）
        (REPOSITORY / "provisional" / f"values_{label}.json").write_text(json.dumps(values, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

kinds = {}
for entry in claims:
    key = entry.get("axiom_kind") or entry["kind"] or "lean"
    kinds[key] = kinds.get(key, 0) + 1
print(len(claims), "claims", len(variables), "variables", kinds, "表に無い行", [entry["id"] for entry in claims if entry.get("new")])
