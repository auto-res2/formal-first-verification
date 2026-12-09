"""論文 5（SciGym）の、formal/claims.json と formal/execution.json を書き出す（手で JSON に Lean を書かないための道具）。

  python3 build_claims_scigym.py <リポジトリ> <実行する commit の番号> <宣言する計算環境の JSON> <宣言するコードの JSON>

計算環境とコードの JSON は、試運転の run-output/environment.json と run-output/code.json（試運転の前は、手元で動かしたもの）。
木は、artifact の論文 5（SciGym）のタブの案。関数の記録は、OS の観測（どの関数が、どのファイルを読み書きしたか）。
LLM との通信は、実験のプロセスの外の中継の記録。文献は、arXiv の原稿（e-print）の照合。
"""
import ast
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from scigym_specifications import PROMPT_TEMPLATE, SPECIFICATION_LEAN, SPECIFICATION_PREAMBLE  # noqa: E402

REPOSITORY, COMMIT = Path(sys.argv[1]), sys.argv[2]
ENVIRONMENT = json.loads(Path(sys.argv[3]).read_text())
CODE = json.loads(Path(sys.argv[4]).read_text())

MODULE, CODE_PATH = "scigym_once", "src/scigym_once.py"
READ_FUNCTION, PROMPT_FUNCTION, ASK_FUNCTION = f"{MODULE}.read_partial_model", f"{MODULE}.create_prompt", f"{MODULE}.ask_model"
EXTRACT_FUNCTION, EVALUATE_FUNCTION, MEAN_FUNCTION = f"{MODULE}.extract_model", f"{MODULE}.evaluate_model", f"{MODULE}.mean_error"
COUNT = 137
ANSWER_FILE_COUNT = COUNT * 3  # truth.xml、partial.xml、truth.sedml
# 文献: arXiv の識別子と版、原稿のチェックサム、引用する表の見出しと行（TeX のまま）
PAPER = {"identifier": "2507.02083", "version": "v2", "checksum": "2af23d15aca263b029399b031c84ca1417f088e1cb73adb6a1dabebb105f91d7",
         "file": "section/3-method.tex", "column": "STE",
         "header": r"\multirow{3}{*}{\textbf{Model}} & \multirow{3}{*}{\textbf{STE $\downarrow$}} & \multicolumn{6}{c}{\textbf{RMS $\uparrow$}} \\",
         "row": r"GPT-4.1-mini & 0.6007 & 0.1516 & 0.1253 & 0.1320 & 0.2530 & 0.2313 & 0.2322 \\", "value": (6007, 10000)}
SOURCE = f"arXiv:{PAPER['identifier']}{PAPER['version']}"
# データ: HuggingFace の h4duan/scigym-sbml の small。チェックサムは、HuggingFace の記録（LFS の oid）
REVISION = "dbb10c12a33427e8e05ebbac66de690c65b6acae"
URL = f"https://huggingface.co/datasets/h4duan/scigym-sbml/resolve/{REVISION}/data/small-00000-of-00001.parquet"
CHECKSUM = "7e7e33afd953a6eedb8a43548c4a41ab1b9077b5c7f729484aae6a9aa41e5b76"
FIELDS = [("folder_name", "string", COUNT, []), ("truth_sedml", "string", COUNT, []), ("partial", "string", COUNT, []), ("truth_xml", "string", COUNT, [])]
DATASET_NAME = "scigym-small"
# LLM: リクエストの欄（messages を除く）。値は JSON の表記
MODEL = "glm-5.3"
REQUEST_SETTINGS = [("max_tokens", "16384"), ("model", json.dumps(MODEL))]
RESPONSE_MODEL = sys.argv[5] if len(sys.argv) > 5 else MODEL
UPSTREAM, PROXY_PORT = "https://api.rikyu.r-ccs.riken.jp/v1", 18080
ENDPOINT = UPSTREAM + "/chat/completions"
CONNECTIONS = [("127.0.0.1", PROXY_PORT)]
SCIGYM = ["scigym", "https://github.com/h4duan/SciGym", "88a7b93609e35b6ecb4eb343d816d6ff09256c6a"]
SETUP_COMMAND = ["uv", "sync", "--frozen", "--python", "3.11.12"]
COMMAND = [".venv/bin/python", "src/run_experiment.py"]
# 試運転で見た、実行中の最大に合わせる。評価器のライブラリが子プロセスとスレッドを作り、LLM の呼び出しに 2 本のスレッドを使う
THREAD_COUNT, PROCESS_COUNT = 3, 2
ENVIRONMENT_VARIABLES = sorted([("CUDA_VISIBLE_DEVICES", ""), ("LLM_BASE_URL", f"http://127.0.0.1:{PROXY_PORT}/v1"),
                                ("MKL_NUM_THREADS", str(THREAD_COUNT)), ("OMP_NUM_THREADS", str(THREAD_COUNT)), ("OPENBLAS_NUM_THREADS", str(THREAD_COUNT))])
MEMORY_USAGE_LIMIT_MEBIBYTES = 4096
THRESHOLD = PAPER["value"]

AIRAS, UNVERIFIABLE = "airas", "unverifiable"
VERIFIER = {AIRAS: "公理（AIRAS の仕組み）"}
JUDGE_MODEL = "rikyu/glm-5.3"
OUTPUT_FILE = "results/metrics.json"
NETWORK, LITERATURE_VERIFIER, AGENT, TYPES = "通信の検証", "文献の照合", "Agent のログ", "型の検証"

# 実験コードのプロンプトのひな形と、仕様 S のひな形は、同じ文でなければならない
code_prompt = next(node.value.value for node in ast.parse((REPOSITORY / CODE_PATH).read_text(encoding="utf-8")).body
                   if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "PROMPT")
assert code_prompt == PROMPT_TEMPLATE, "実験コードの PROMPT と、仕様 S のひな形が違う"

# 仕様 S（対象ごと）: 宣言の番号、Lean での名前、実験コードの関数、仕様の入力に当たる引数、振る舞いの説明
SPECIFICATIONS = {
    "read": ("C06", "readPartialSpec", "read_partial_model", ["instance"], "data/inputs/<問題の名前>/partial.xml を、pathlib.Path.read_text で読む"),
    "prompt": ("C07", "createPromptSpec", "create_prompt", ["instance"], "プロンプトのひな形の {partial_model} を、読んだ partial のモデルに置き換える"),
    "ask": ("C07", "askSpec", "ask_model", ["instance"],
            "results/prompts/<問題の名前>.txt を読み、モデル glm-5.3、出力の上限 16384、待つ時間 1800 秒で、urllib.request.urlopen で 1 回だけ送る。失敗か時間切れなら空"),
    "extract": ("C08", "extractSpec", "extract_model", ["instance"],
                "レスポンスの最後の xml のコードブロックから <listOfReactions> の中身を re で取り出し、partial のモデルに入れる。取り出せなければ空"),
    "evaluate": ("C09", "evaluateSpec", "evaluate_model", ["instance"],
                 "data/answers/<問題の名前> から SciGym の問題（task_difficulty は fully_observable）を読み、提出したモデルの STE を、公式の評価器で測る。提出が空か無効なら、partial のモデルで採点する"),
    "mean": ("C10", "meanSpec", "mean_error", ["instances"], "問題ごとの STE（results/scores/<問題の名前>.json）を、statistics.fmean で単純平均する"),
}
SPECIFICATION_NAME = {step: name for step, (_, name, _, _, _) in SPECIFICATIONS.items()}
SPECIFICATION = {step: f"{name}（{sentence}）" for step, (_, name, _, _, sentence) in SPECIFICATIONS.items()}
FILES = [{"column": "partial", "name": "partial.xml", "places": ["data/inputs", "data/answers"]},
         {"column": "truth_xml", "name": "truth.xml", "places": ["data/answers"], "test": True},
         {"column": "truth_sedml", "name": "truth.sedml", "places": ["data/answers"], "test": True}]
EXECUTION = {"setup_command": SETUP_COMMAND, "command": COMMAND, "code_paths": ["src"],
             "parallelism": {"threadCount": THREAD_COUNT, "processCount": PROCESS_COUNT, "gpuCount": 0},
             "datasets": [{"name": DATASET_NAME, "kind": "parquet", "location": URL, "path": "data/small.parquet", "instance_column": "folder_name",
                           "files": FILES, "sanity": {"generator": "sbml", "count": 3}}],
             "llm_proxy": {"upstream": UPSTREAM, "key_variable": "RIKYU_API_KEY", "base_url_variable": "LLM_BASE_URL", "port": PROXY_PORT},
             "outputs": ["results", "data/inputs"], "watch_writes": ["data"], "watch_reads": ["data", "results"], "mapping_checks": []}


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
    identifier = f"R{next(counter):02d}"
    return claim(identifier, parent, group, explanation, f"abbrev {identifier} {signature} : Prop :=\n  {body}", condition=condition, **options)


def actual(parent, group, condition, explanation, symbol, new=False):
    """artifact に記録された値が、実際の実験のものである、という R。中身の無い記号で書き、公理（AIRAS の仕組み）に置く。"""
    identifier = f"R{next(counter):02d}"
    return claim(identifier, parent, group, explanation, f"abbrev {identifier} (artifact : Artifact) : Prop := {symbol} artifact",
                 definitions=f"/-- {explanation.splitlines()[0]}（中身の無い記号） -/\nopaque {symbol} (artifact : Artifact) : Prop",
                 kind="axiom", axiom_kind=AIRAS, verifier=VERIFIER[AIRAS], condition=condition, new=new)


# 条件名は、タブ「ML研究の信頼性条件」の名前（reliability_tab.py、paper3_tab.py と同じ文字）
RECORDING, READING, CODE_CONDITION, STEP_MATCH = "artifact への記録条件", "artifact からの読み取り条件", "コードの条件", "工程間の一致の条件"
DECLARED_MATCH, LEAK, CHERRY, HARKING, LITERATURE = "宣言一致の条件", "リーク防止の条件", "チェリーピックの条件", "HARKing の条件", "文献の条件"


def read(parent, group):
    """その小分類が使う値を、artifact から読んで、Lean に渡したことについての 2 行。どちらも、AIRAS の仕組みを信用する公理に置く。"""
    names = [name for name, claim_id in owner.items() if claim_id == parent]
    binders_text = [f"({name} : {variables[name]['type']})" for name in names]
    rows = []
    for explanation, signature, conjuncts in [
            ("検証される値は、AIRAS のパーサーが artifact の決められた場所から読んだ値である。", ["(artifact : Artifact)"] + binders_text,
             [f"ParsedFromArtifact artifact {name}" for name in names]),
            ("Lean に渡す値は、読んだ値を機械的に直したものである。", binders_text, [f"ConvertedMechanically {name}" for name in names])]:
        identifier = f"R{next(counter):02d}"
        body = wrapped("", " ∧ ".join(conjuncts).split(" "), "  ")
        rows.append(claim(identifier, parent, group, explanation, f"{wrapped(f'abbrev {identifier} ', signature, '    ')} : Prop :=\n  {body}",
                          kind="axiom", axiom_kind=AIRAS, verifier=VERIFIER[AIRAS], condition=READING))
    return rows


def checked(name, lean_type, meaning, verifier, query, /, **args):
    """artifact から読む値ではなく、検証器が出す値。"""
    variables[name] = {"type": lean_type, "meaning": meaning, "verifier": verifier, "query": query, "args": args}


def specified(parent, group, what, step):
    """仕様 S についての行。仕様 S の検査、型の検証、LLM as a judge。"""
    name = SPECIFICATION_NAME[step]
    stem = name.removesuffix("Spec")
    check, types, judgement = f"{stem}SpecificationCheck", f"{stem}TypeCheck", f"{stem}MappingJudgement"
    checked(check, "SpecificationCheck", f"{name} の、仕様 S の検査の結果", "仕様 S の検査", "specification_check", name=name)
    checked(types, "TypeCheck", f"{name} と、その実験コードの型注釈の、型の検証の結果", TYPES, "type_check", specification_name=name)
    checked(judgement, "MappingJudgement", f"{name} と、その実験コードについての、LLM（{JUDGE_MODEL}）の判定", "写像の検証", "mapping_llm_judgement",
            specification=name, model=JUDGE_MODEL)
    return [rule(parent, group, CODE_CONDITION, f"{what}の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している。", f"({check} : SpecificationCheck)",
                 f"{check}.built = true ∧ {check}.declarationsOutsideLibrary = [] ∧\n    {check}.namesMissingFromLibrary = []"),
            rule(parent, group, CODE_CONDITION, f"{what}の実験コードの、入力と出力の型注釈は、仕様 S の型と対応する（型の対応表）。", f"({types} : TypeCheck)",
                 f'{types}.verdict = "pass"', verifier=TYPES, new=True),
            rule(parent, group, CODE_CONDITION, f"LLM（{JUDGE_MODEL}）は、{what}の実験コードが、仕様 S のとおりに書かれていると判定した。",
                 f"({judgement} : MappingJudgement)", f'{judgement}.verdict = "same"', kind="llm", verifier="LLM as a judge")]


def recorded(parent, group, what, symbol):
    """関数の読み書きの記録。Python のフック（プロセスの中）ではなく、OS レベルで観測する。"""
    return actual(parent, group, RECORDING, f"artifact に記録された{what}の値（読み書きした関数、読み書きしたファイル）は、実際の実験のプロセスのものである（OS レベルで観測する）。",
                  symbol, new=True)


def operations(parent, group, condition, explanation, argument, lean_type, declared_value, field, variable_name, **options):
    """フォルダを読み書きした関数と、ファイルの数が、宣言と一致する、という R。"""
    return rule(parent, group, condition, explanation, f"({argument} : {lean_type}) ({variable_name} : List (String × ℕ))",
                f"{variable_name} = {argument}.{field}", declared={argument: declared_value}, **options)


def unverifiable(parent, group, condition, explanation, signature, body, reason, verifier, definitions="", declared=None, new=False):
    identifier = f"R{next(counter):02d}"
    return claim(identifier, parent, group, explanation, f"abbrev {identifier}{' ' + signature if signature else ''} : Prop := {body}",
                 definitions=definitions, kind="axiom", axiom_kind=UNVERIFIABLE, declared=declared, unverifiable=reason, verifier=verifier,
                 condition=condition, new=new)


def derive(identifier, parent, group, word, sentence, explanation, premises, letters, generic=True, main=False, comparison=None,
           extra_arguments=()):
    """前提の「かつ」として、claim を作る。generic なら、変数つきの定義（定義する言葉）と、それに値を入れた C に分ける。"""
    observed, received, calls, letter_types = [], [], [], {}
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
                observed.append((name, lean_type))
                arguments.append(name)
        calls.append(" ".join([premise] + arguments))
    observed = list(dict.fromkeys(observed + list(extra_arguments)))
    conjuncts = calls + ([comparison] if comparison else [])
    body = " ∧\n  ".join(wrapped("", conjunct.split(" "), "    ") for conjunct in conjuncts)
    ordered = [letter for letter in dict.fromkeys(letters.values()) if letter in letter_types]
    letter_binders = [f"({letter} : {letter_types[letter][0]})" for letter in ordered]
    observed_binders = [f"({name} : {lean_type})" for name, lean_type in observed]
    options = {"kind": "derived", "premises": premises, "comparison": bool(comparison), "main": main}
    if not generic:
        signature = wrapped(f"abbrev {identifier} ", letter_binders + observed_binders, "    ")
        return claim(identifier, parent, group, explanation, f"{signature} : Prop :=\n  {body}",
                     declared={letter: letter_types[letter][1] for letter in ordered}, **options)
    definition = (f"/-- {sentence}。 -/\n" + wrapped(f"abbrev {word} ", letter_binders + observed_binders, "    ") + f" : Prop :=\n  {body}")
    instance = list(dict.fromkeys(observed + received))
    signature = wrapped(f"abbrev {identifier} ", [f"({name} : {lean_type})" for name, lean_type in instance], "    ")
    use = wrapped(f"{word} ", [letter_types[letter][1] for letter in ordered] + [name for name, _ in observed], "    ")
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

/-- LLM の判定。verdict は、"same"（仕様 S のとおり）、"different"（食い違いがある）、"inconclusive"（決められない）のどれか。
reason は、"same" 以外のときの理由。 -/
structure MappingJudgement where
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

/-- 文献の照合の結果。source は、取得した文献（arXiv:<識別子><版>）。checksum は、原稿（e-print）の SHA-256。
quotedLinesFound は、宣言した表の見出しの行と、表の行が、宣言したファイルの、同じ表の中に、この順にあるか。value は、見出しの列の、行の値。 -/
structure LiteratureCheck where
  source : String
  checksum : String
  quotedLinesFound : Bool
  value : ℚ
  deriving DecidableEq

/-- 中継が記録した、LLM の API とのやりとりを、実験が書いたファイルと照らした結果。
requestCount は、リクエストの数。failedCount は、HTTP の状態が 200 でないレスポンスの数。upstreams は、中継が送った先の URL（重なりを除く）。
requestSettings は、最初のリクエストの欄（messages を除く）の名前と値（JSON の表記）。settingsDifferCount は、それと欄が違うリクエストの数。
responseModels は、状態が 200 のレスポンスのモデルの名前（重なりを除く）。
unmatchedRequestCount は、プロンプトが、実験が書いたどのプロンプトのファイルとも一致しないリクエストの数。unsentPromptCount は、どのリクエストにも使われていないプロンプトのファイルの数。
mismatchedResponseCount は、実験が書いたレスポンスのファイルが、中継が記録したレスポンスの文と一致しない数。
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
  deriving DecidableEq"""

# ---- 宣言（値の定義） ----
declaration("L01", "共通の補題", f"対象の commit は {COMMIT}。",
            f'/-- 対象の commit。実験は、この commit の中身で実行する。 -/\ndef L01.value : String := "{COMMIT}"')
declaration("C02", "文献の参照", f"文献は {SOURCE}（原稿 e-print のチェックサム SHA-256 は {PAPER['checksum']}）。\n"
            f"- 記載は、{PAPER['file']} の Table 1 の、行 GPT-4.1-mini と、列 STE の値 0.6007\n- 見出しの行は {PAPER['header']}\n- 表の行は {PAPER['row']}",
            "/-- 参照する文献と記載。source は、arXiv:<識別子><版>。header と row は、原稿の TeX の、表の見出しの行と、表の行。value は、列 column の値。 -/\n"
            "structure Literature where\n  source : String\n  checksum : String\n  file : String\n  header : String\n  row : String\n  column : String\n"
            "  value : ℚ\n  deriving DecidableEq\n"
            f"def C02.value : Literature :=\n  {{ source := {string(SOURCE)}, checksum := {string(PAPER['checksum'])},\n"
            f"    file := {string(PAPER['file'])},\n    header := {string(PAPER['header'])},\n    row := {string(PAPER['row'])},\n"
            f"    column := {string(PAPER['column'])}, value := ({PAPER['value'][0]} : ℚ) / {PAPER['value'][1]} }}")
E = ENVIRONMENT
hardware = (f"{{ environment :=\n      {{ osName := {string(E['osName'])}, osVersion := {string(E['osVersion'])}, kernelRelease := {string(E['kernelRelease'])},\n"
            f"        cpuModel := {string(E['cpuModel'])}, cpuArchitecture := {string(E['cpuArchitecture'])},\n"
            f"        physicalCoreCount := {E['physicalCoreCount']}, logicalCpuCount := {E['logicalCpuCount']}, memoryGibibytes := {E['memoryGibibytes']},\n"
            f"        gpuNames := {strings(E['gpuNames'])}, nodeCount := {E['nodeCount']} }},\n"
            f"    memoryUsageLimitMebibytes := {MEMORY_USAGE_LIMIT_MEBIBYTES},\n"
            f"    parallelism := {{ threadCount := {THREAD_COUNT}, processCount := {PROCESS_COUNT}, gpuCount := 0 }} }}")
declaration("C03", "ハードウェア・OS", f"計算機は {E['nodeCount']} 台。OS は {E['osName']} {E['osVersion']}。カーネルの版は {E['kernelRelease']}。\n"
            f"- CPU は {E['cpuModel']}、{E['cpuArchitecture']}、物理コア {E['physicalCoreCount']}、論理 CPU {E['logicalCpuCount']}\n"
            f"- メモリは {E['memoryGibibytes']} GiB。" + ("GPU は " + "、".join(E['gpuNames']) if E['gpuNames'] else "GPU は無い") + "\n"
            f"- 並列数は、スレッド {THREAD_COUNT}、プロセス {PROCESS_COUNT}、GPU 0。メモリ使用量の上限は {MEMORY_USAGE_LIMIT_MEBIBYTES} MiB",
            "/-- 計算機の OS、CPU、メモリ、GPU、台数。 -/\n"
            "structure Environment where\n  osName : String\n  osVersion : String\n  kernelRelease : String\n  cpuModel : String\n  cpuArchitecture : String\n"
            "  physicalCoreCount : ℕ\n  logicalCpuCount : ℕ\n  memoryGibibytes : ℕ\n  gpuNames : List String\n  nodeCount : ℕ\n  deriving DecidableEq\n"
            "/-- 並列数。 -/\nstructure Parallelism where\n  threadCount : ℕ\n  processCount : ℕ\n  gpuCount : ℕ\n  deriving DecidableEq\n"
            "/-- 実験のプロセスの実行中に測った、最大の値。 -/\n"
            "structure SampledUsage where\n  peakMemoryMebibytes : ℕ\n  peakThreadCount : ℕ\n  peakProcessCount : ℕ\n  peakGpuProcessCount : ℕ\n  deriving DecidableEq\n"
            "/-- ハードウェア・OS について宣言する値。 -/\n"
            "structure HardwareAndOs where\n  environment : Environment\n  memoryUsageLimitMebibytes : ℕ\n  parallelism : Parallelism\n  deriving DecidableEq\n"
            f"def C03.value : HardwareAndOs :=\n  {hardware}")
dependencies = CODE["dependencies"]
code = (f'{{ language := {string(CODE["language"])},\n    dependencies := {pairs(dependencies)},\n'
        f"    gitDependencies := [{strings(SCIGYM)}],\n"
        f"    setupCommand := {strings(SETUP_COMMAND)}, command := {strings(COMMAND)},\n    environmentVariables := {pairs(ENVIRONMENT_VARIABLES)} }}")
declaration("C04", "コード・依存ライブラリ", f"言語は {CODE['language']}。\n"
            f"- 依存ライブラリは {len(dependencies)} 個（uv.lock のとおり）\n"
            f"- git から入れたライブラリは {SCIGYM[0]}（{SCIGYM[1]} の commit {SCIGYM[2]}）\n"
            "- 環境を作るコマンドは " + " ".join(SETUP_COMMAND) + "。実行コマンドは " + " ".join(COMMAND) + "\n"
            "- 環境変数は " + "、".join(f"{name}={value}" for name, value in ENVIRONMENT_VARIABLES),
            "/-- コード・依存ライブラリについて宣言する値。gitDependencies は、git から入れたライブラリの、名前、取得元、commit。 -/\n"
            "structure Code where\n  language : String\n  dependencies : List (String × String)\n  gitDependencies : List (List String)\n"
            "  setupCommand : List String\n  command : List String\n  environmentVariables : List (String × String)\n  deriving DecidableEq\n"
            f"def C04.value : Code :=\n  {code}")
fields = ",\n               ".join(f"{{ name := {string(name)}, type := {string(kind)}, count := {count}, shape := [] }}" for name, kind, count, _ in FIELDS)
declaration("C05", "データセットのダウンロード", f"データセットの名前は {DATASET_NAME}（HuggingFace の h4duan/scigym-sbml の small。revision は {REVISION}）。\n"
            f"- URL は {URL}\n- チェックサム（SHA-256）は {CHECKSUM}（HuggingFace の記録）\n- 項目は "
            + "、".join(f"{name}（型は {kind}、件数は {count}）" for name, kind, count, _ in FIELDS),
            "/-- データの項目の、名前、型、件数、1 件の形。表のデータでは、列が項目に当たる。 -/\n"
            "structure Field where\n  name : String\n  type : String\n  count : ℕ\n  shape : List ℕ\n  deriving DecidableEq\n"
            "/-- データセットの、名前、URL またはパス（location）、チェックサム、項目。 -/\n"
            "structure Dataset where\n  name : String\n  location : String\n  checksum : String\n  fields : List Field\n  deriving DecidableEq\n"
            f"def C05.value : Dataset :=\n  {{ name := {string(DATASET_NAME)},\n    location := {string(URL)},\n"
            f"    checksum := {string(CHECKSUM)},\n    fields := [{fields}] }}")
declaration("C06", "データセットの読み込み", f"読み込みの関数は {READ_FUNCTION}。読むのは、入力のフォルダ（data/inputs）の partial.xml（{COUNT} 件）。\n"
            f"- 正解のフォルダ（data/answers）を読んでよい関数は {EVALUATE_FUNCTION} だけ\n- 実験のプロセスは、データのフォルダ（data）に書き込まない\n- 仕様 S: {SPECIFICATION['read']}",
            "/-- 読み込みについて宣言する値。inputReads は、入力のフォルダを読む関数と、読むファイルの数。answerReaders は、正解のフォルダを読んでよい関数。 -/\n"
            "structure Load where\n  inputReads : List (String × ℕ)\n  answerReaders : List String\n  dataWriters : List String\n"
            f"def C06.value : Load :=\n  {{ inputReads := {counted([(READ_FUNCTION, COUNT)])}, answerReaders := {strings([EVALUATE_FUNCTION])}, dataWriters := [] }}")
declaration("C07", "LLM の呼び出し", f"プロンプトの作成の関数は {PROMPT_FUNCTION}、呼び出しの関数は {ASK_FUNCTION}。問題ごとに 1 回だけ呼ぶ（{COUNT} 回。同時に 2 つまで）。\n"
            f"- 送り先は {ENDPOINT}（実験のプロセスは、中継 127.0.0.1:{PROXY_PORT} にだけ接続する）\n"
            "- リクエストの欄は " + "、".join(f"{key}={value}" for key, value in REQUEST_SETTINGS) + f"。レスポンスのモデルの名前は {RESPONSE_MODEL}\n"
            f"- 仕様 S: {SPECIFICATION['prompt']}、{SPECIFICATION['ask']}",
            "/-- LLM の呼び出しについて宣言する値。promptWrites と responseWrites は、プロンプトとレスポンスのフォルダに書く関数と、書くファイルの数。\n"
            "requestSettings は、リクエストの欄（messages を除く）の名前と値。connections は、実験のプロセスが接続してよい相手。 -/\n"
            "structure LlmCall where\n  promptWrites : List (String × ℕ)\n  responseWrites : List (String × ℕ)\n  promptReads : List (String × ℕ)\n"
            "  requestCount : ℕ\n  endpoint : String\n  requestSettings : List (String × String)\n  responseModel : String\n  connections : List (String × ℕ)\n"
            f"def C07.value : LlmCall :=\n  {{ promptWrites := {counted([(PROMPT_FUNCTION, COUNT)])}, responseWrites := {counted([(ASK_FUNCTION, COUNT)])},\n"
            f"    promptReads := {counted([(ASK_FUNCTION, COUNT)])}, requestCount := {COUNT}, endpoint := {string(ENDPOINT)},\n"
            f"    requestSettings := {pairs(REQUEST_SETTINGS)}, responseModel := {string(RESPONSE_MODEL)},\n"
            f"    connections := {counted(CONNECTIONS)} }}")
declaration("C08", "LLM の出力", f"取り出しの関数は {EXTRACT_FUNCTION}。レスポンスのファイルを読み、提出のフォルダ（results/submissions）に書く（{COUNT} 件）。\n"
            f"- 取り出せなかった問題は、空の提出を書き、評価で partial.xml のまま採点する\n- 仕様 S: {SPECIFICATION['extract']}",
            "/-- 取り出しについて宣言する値。 -/\n"
            "structure Extract where\n  responseReads : List (String × ℕ)\n  submissionWrites : List (String × ℕ)\n  submissionCount : ℕ\n"
            f"def C08.value : Extract :=\n  {{ responseReads := {counted([(EXTRACT_FUNCTION, COUNT)])}, submissionWrites := {counted([(EXTRACT_FUNCTION, COUNT)])},\n"
            f"    submissionCount := {COUNT} }}")
declaration("C09", "評価指標の計算", f"評価指標の関数は {EVALUATE_FUNCTION}（SciGym 公式の評価器。STE は observe_smape）。\n"
            f"- 提出（{COUNT} 件）と、正解のフォルダ（{COUNT} 件 × 3 ファイル）を読み、評価指標のフォルダ（results/scores）に書く\n- 仕様 S: {SPECIFICATION['evaluate']}",
            "/-- 評価指標の計算について宣言する値。 -/\n"
            "structure Evaluate where\n  submissionReads : List (String × ℕ)\n  answerReads : List (String × ℕ)\n  scoreWrites : List (String × ℕ)\n  problemCount : ℕ\n"
            f"def C09.value : Evaluate :=\n  {{ submissionReads := {counted([(EVALUATE_FUNCTION, COUNT)])}, answerReads := {counted([(EVALUATE_FUNCTION, ANSWER_FILE_COUNT)])},\n"
            f"    scoreWrites := {counted([(EVALUATE_FUNCTION, COUNT)])}, problemCount := {COUNT} }}")
declaration("C10", "集計", f"集計の関数は {MEAN_FUNCTION}。評価指標のフォルダの {COUNT} 件を読み、単純平均を、実験の出力（{OUTPUT_FILE}）に書く。\n"
            f"- 本番の run は 1 回だけ\n- 仕様 S: {SPECIFICATION['mean']}",
            "/-- 集計について宣言する値。 -/\n"
            "structure Aggregate where\n  scoreReads : List (String × ℕ)\n  outputWriters : List String\n  valueCount : ℕ\n  runCount : ℕ\n"
            f"def C10.value : Aggregate :=\n  {{ scoreReads := {counted([(MEAN_FUNCTION, COUNT)])}, outputWriters := {strings([MEAN_FUNCTION])}, valueCount := {COUNT},\n"
            "    runCount := 1 }")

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

checked("literatureCheck", "LiteratureCheck", f"宣言した文献（{SOURCE}）の原稿を取得し、宣言した記載を照合した結果", LITERATURE_VERIFIER, "literature_check",
        identifier=PAPER["identifier"], version=PAPER["version"], file=PAPER["file"], header=PAPER["header"], row=PAPER["row"], column=PAPER["column"])
variable("C02", "userArxivIds", "List String", "agent のログの、利用者の発言にある arXiv の URL の、識別子と版", "user_arxiv_ids")

variable("C03", "observedEnvironment", "Environment", "実験を実行した計算機の OS、CPU、メモリ、GPU、台数（実験のプロセスの外で測ったもの）", "artifact_json", path="environment.json")
variable("C03", "configuredParallelism", "Parallelism", "実験のプロセスの起動時に渡した並列数", "artifact_json", path="usage.json", keys=["configured"])
variable("C03", "sampledUsage", "SampledUsage", "実験のプロセスの実行中に測った、メモリ使用量、スレッド数、プロセス数、GPU を使うプロセスの数の最大", "artifact_json", path="usage.json", keys=["sampled"])
variable("C03", "finalMaxMemoryMebibytes", "ℕ", "実験のプロセスの終了時に OS が報告した、最大のメモリ使用量（MiB、切り上げ）", "artifact_json", path="usage.json", keys=["final", "maxMemoryMebibytes"])

variable("C04", "observedLanguage", "String", "実験を実行した言語の処理系と版", "artifact_json", path="code.json", keys=["language"])
variable("C04", "observedDependencies", "List (String × String)", "実験を実行した環境に入っていたライブラリの名前と版", "artifact_json", path="code.json", keys=["dependencies"])
variable("C04", "observedGitDependencies", "List (List String)", "実験を実行した環境に、git から入れたライブラリの、名前、取得元、commit", "artifact_json", path="code.json", keys=["gitDependencies"])
variable("C04", "observedSetupCommand", "List String", "実験の前に実行した、環境を作るコマンド", "artifact_json", path="code.json", keys=["setupCommand"])
variable("C04", "observedCommand", "List String", "実行した実験のコマンド", "artifact_json", path="code.json", keys=["command"])
variable("C04", "observedEnvironmentVariables", "List (String × String)", "実験のプロセスに渡した環境変数", "artifact_json", path="code.json", keys=["environmentVariables"])

variable("C05", "downloaded", "Dataset", "ダウンロードの記録のうち、宣言したデータセットと名前が同じもの（名前、URL またはパス、チェックサム、項目）", "prepared_dataset", name=DATASET_NAME)

variable("C06", "observedInputReads", "List (String × ℕ)", "入力のフォルダ（data/inputs）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="data/inputs")
variable("C06", "observedAnswerReads", "List (String × ℕ)", "正解のフォルダ（data/answers）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="data/answers")
variable("C06", "observedDataWriters", "List String", "実験のプロセスの実行中に、データのフォルダ（data）に書き込んだ関数（OS の観測）", "observed_writers", path="data")

variable("C07", "observedPromptWrites", "List (String × ℕ)", "プロンプトのフォルダ（results/prompts）に書き込んだ関数と、ファイルの数（OS の観測）",
         "observed_operations", operation="write", folder="results/prompts")
variable("C07", "observedPromptReads", "List (String × ℕ)", "プロンプトのフォルダ（results/prompts）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="results/prompts")
variable("C07", "observedResponseWrites", "List (String × ℕ)", "レスポンスのフォルダ（results/responses）に書き込んだ関数と、ファイルの数（OS の観測）",
         "observed_operations", operation="write", folder="results/responses")
variable("C07", "observedConnections", "List (String × ℕ)", "実験のプロセスが接続した相手（住所と番号。OS の観測）", "observed_connections")
checked("llmExchangeCheck", "LlmExchangeCheck", "中継が記録した LLM の API とのやりとりを、実験が書いたプロンプト、レスポンス、入力のファイルと照らした結果", "GitHub",
        "llm_exchange_check", prompts="results/prompts", responses="results/responses", inputs="data/inputs", input_name="partial.xml", dataset=DATASET_NAME)
owner["llmExchangeCheck"] = "C07"

variable("C08", "observedResponseReads", "List (String × ℕ)", "レスポンスのフォルダ（results/responses）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="results/responses")
variable("C08", "observedSubmissionWrites", "List (String × ℕ)", "提出のフォルダ（results/submissions）に書き込んだ関数と、ファイルの数（OS の観測）",
         "observed_operations", operation="write", folder="results/submissions")
variable("C08", "submissionCheck", "SubmissionCheck", "実験が書いた提出のファイルを、レスポンスと入力のファイルと照らした結果", "submission_check",
         responses="results/responses", submissions="results/submissions", inputs="data/inputs", input_name="partial.xml")

variable("C09", "observedSubmissionReads", "List (String × ℕ)", "提出のフォルダ（results/submissions）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="results/submissions")
variable("C09", "observedScoreWrites", "List (String × ℕ)", "評価指標のフォルダ（results/scores）に書き込んだ関数と、ファイルの数（OS の観測）",
         "observed_operations", operation="write", folder="results/scores")

variable("C09", "evaluateCorrespondence", "CorrespondenceCheck",
         "評価指標のフォルダ（results/scores）に書いたファイルごとに、その前に中身をすべて読んだ提出（results/submissions）と正解（data/answers）が、同じ問題のものだけであったか（OS の観測）",
         "observed_problem_correspondence", write_folder="results/scores", read_folders=["results/submissions", "data/answers"])

variable("C10", "observedScoreReads", "List (String × ℕ)", "評価指標のフォルダ（results/scores）のファイルの中身を、すべて読んだ関数と、ファイルの数（OS の観測。一部だけ読んだファイルは、別に数える）",
         "observed_operations", operation="read", folder="results/scores")
variable("C10", "observedOutputWriters", "List String", f"実験のプロセスの実行中に、実験の出力（{OUTPUT_FILE}）に書き込んだ関数（OS の観測）", "observed_writers", path=OUTPUT_FILE)
variable("C10", "scoreValues", "List ℚ", "評価指標の関数が書いた、問題ごとの STE（results/scores のファイルの名前の順）", "output_json_values",
         folder="results/scores", key="simulationTrajectoryError")
variable("C10", "outputMeanError", "ℚ", "実験コードが出力した、STE の単純平均", "experiment_output", key="meanSimulationTrajectoryError")
variable("C10", "experimentRunCount", "ℕ", "実験の workflow の、その mode の run の数（失敗したものも含む。GitHub の記録）", "experiment_run_count")

tree = {}
AGENT_INTACT = ("agent のログは改変されていない。\n- ログにある道具の呼び出しには、すべて、hook の値が付いている\n"
                "- 積み上がったログから計算し直したハッシュチェーンの値は、hook が足した値と、すべて合う\n- ログのブランチに、書き換え（force push）と削除は無い",
                "(agentLogCheck : AgentLogCheck)",
                "agentLogCheck.unanchoredToolCallCount = 0 ∧ agentLogCheck.mismatchedAnchorCount = 0 ∧\n    agentLogCheck.rewriteCount = 0")

# ---- 共通の補題 ----
G = "共通の補題"
tree["L01"] = [
    actual("L01", G, RECORDING, "artifact に記録された commit は、workflow ファイルが checkout した commit である。", "CommitRecordIsActual"),
    rule("L01", G, READING, "取得した artifact の digest は、GitHub が記録した digest と一致する。", "(artifact : Artifact) (downloadedArtifactDigest : String)",
         "downloadedArtifactDigest = artifact.digest"),
    *read("L01", G),
    rule("L01", G, DECLARED_MATCH, "対象の commit と、検証される commit が一致する。", "(targetCommit verifiedCommit : String)",
         "verifiedCommit = targetCommit", declared={"targetCommit": "L01.value"}),
    rule("L01", G, HARKING, "宣言は、実験の run が始まる前の commit に含まれている。",
         "(declarationChecksumAtExperimentRunCommit declarationChecksumAtVerification : String)",
         "declarationChecksumAtVerification = declarationChecksumAtExperimentRunCommit"),
]
derive("L01", None, G, None, None, "共通の補題。" + "、".join(tree["L01"]) + " が、すべて成り立つ。", tree["L01"], {}, generic=False)

# ---- C02 文献の参照 ----
G = "文献の参照"
L = {"declaredLiterature": "C02.value"}
tree["C02"] = [
    rule("C02", G, LITERATURE, "宣言した文献（識別子と版）は、利用者が渡した文献（agent のログにある、利用者の発言の URL）と一致する。",
         "(declaredLiterature : Literature) (userArxivIds : List String)", "declaredLiterature.source ∈ userArxivIds", declared=L, verifier=AGENT, new=True),
    rule("C02", G, LITERATURE, AGENT_INTACT[0], AGENT_INTACT[1], AGENT_INTACT[2], verifier=AGENT),
    *read("C02", G),
    rule("C02", G, LITERATURE, "検証される文献の取得元（識別子と版）は、宣言と一致する。", "(declaredLiterature : Literature) (literatureCheck : LiteratureCheck)",
         "literatureCheck.source = declaredLiterature.source", declared=L, verifier=LITERATURE_VERIFIER, new=True),
    rule("C02", G, LITERATURE, "検証される文献のファイルのチェックサムは、宣言と一致する。", "(declaredLiterature : Literature) (literatureCheck : LiteratureCheck)",
         "literatureCheck.checksum = declaredLiterature.checksum", declared=L, verifier=LITERATURE_VERIFIER, new=True),
    rule("C02", G, LITERATURE, "検証される、宣言した場所にある記載（Table 1、行 GPT-4.1-mini、列 STE）は、宣言した記載（0.6007）と一致する。",
         "(declaredLiterature : Literature) (literatureCheck : LiteratureCheck)",
         "literatureCheck.quotedLinesFound = true ∧ literatureCheck.value = declaredLiterature.value", declared=L, verifier=LITERATURE_VERIFIER, new=True),
]

# ---- C03 ハードウェア・OS ----
G = "ハードウェア・OS"
H = {"declaredHardwareAndOs": "C03.value"}
tree["C03"] = [
    actual("C03", G, RECORDING, "artifact に記録された計算機の値（OS の名前と版、カーネルの版、CPU と GPU のデバイス名、コア数、スレッド数、メモリの容量、台数）は、実際の実験に使われた計算機のものである（プロセスの外で測る）。",
           "MachineRecordIsActual"),
    actual("C03", G, RECORDING, "artifact に記録された並列数（スレッド数、プロセス数、使う GPU の数）は、実際の実験のプロセスに渡されたものである（起動時に渡す）。", "ParallelismRecordIsActual"),
    actual("C03", G, RECORDING, "artifact に記録された実行中の値（スレッド数、プロセス数、GPU を使うプロセスの数、メモリ使用量）は、実際の実験のプロセスのものである（実行中に測る）。", "SampledUsageRecordIsActual"),
    actual("C03", G, RECORDING, "artifact に記録された最大メモリ使用量は、実際の実験のプロセスのものである（終了時に測る）。", "FinalMemoryRecordIsActual"),
    *read("C03", G),
    rule("C03", G, DECLARED_MATCH, "検証される計算機の値は、宣言と一致する。", "(declaredHardwareAndOs : HardwareAndOs) (observedEnvironment : Environment)",
         "observedEnvironment = declaredHardwareAndOs.environment", declared=H),
    rule("C03", G, DECLARED_MATCH, "検証される並列数は、宣言と一致する。", "(declaredHardwareAndOs : HardwareAndOs) (configuredParallelism : Parallelism)",
         "configuredParallelism = declaredHardwareAndOs.parallelism", declared=H),
    rule("C03", G, DECLARED_MATCH, "検証される実行中のスレッド数は、検証される並列数の、スレッド数とプロセス数の積以下である。\n- 実行中のプロセス数は、並列数のプロセス数以下である\n- 実行中の GPU を使うプロセスの数は、並列数の GPU の数以下である",
         "(sampledUsage : SampledUsage) (configuredParallelism : Parallelism)",
         "sampledUsage.peakThreadCount ≤ configuredParallelism.threadCount * configuredParallelism.processCount ∧\n"
         "  sampledUsage.peakProcessCount ≤ configuredParallelism.processCount ∧\n"
         "  sampledUsage.peakGpuProcessCount ≤ configuredParallelism.gpuCount"),
    rule("C03", G, DECLARED_MATCH, "検証される実行中のメモリ使用量は、検証される最大メモリ使用量を超えない。", "(sampledUsage : SampledUsage) (finalMaxMemoryMebibytes : ℕ)",
         "sampledUsage.peakMemoryMebibytes ≤ finalMaxMemoryMebibytes"),
    rule("C03", G, DECLARED_MATCH, "検証される最大メモリ使用量は、宣言した上限以下である。", "(declaredHardwareAndOs : HardwareAndOs) (finalMaxMemoryMebibytes : ℕ)",
         "finalMaxMemoryMebibytes ≤ declaredHardwareAndOs.memoryUsageLimitMebibytes", declared=H),
]

# ---- C04 コード・依存ライブラリ ----
G = "コード・依存ライブラリ"
K = {"declaredCode": "C04.value"}
tree["C04"] = [
    actual("C04", G, RECORDING, "artifact に記録された言語と依存ライブラリの値（言語、ランタイムの版、依存ライブラリの名前と版、git から入れたライブラリの取得元と commit）は、実際の実験に使われたものである（プロセスの外で測る）。",
           "LanguageAndDependenciesRecordIsActual"),
    actual("C04", G, RECORDING, "artifact に記録された実行の値（実行コマンド、引数、設定）は、実際の実験のプロセスの起動に使われたものである（起動時に渡す）。", "ExecutionRecordIsActual"),
    *read("C04", G),
    rule("C04", G, DECLARED_MATCH, "検証される言語と依存ライブラリの値は、宣言と一致する。",
         "(declaredCode : Code) (observedLanguage : String) (observedDependencies : List (String × String))",
         "observedLanguage = declaredCode.language ∧ observedDependencies = declaredCode.dependencies", declared=K),
    rule("C04", G, DECLARED_MATCH, "検証される、git から入れたライブラリ（SciGym）の取得元と commit は、宣言と一致する。",
         "(declaredCode : Code) (observedGitDependencies : List (List String))", "observedGitDependencies = declaredCode.gitDependencies", declared=K, new=True),
    rule("C04", G, DECLARED_MATCH, "検証される実行の値は、宣言と一致する。",
         "(declaredCode : Code) (observedSetupCommand observedCommand : List String)\n    (observedEnvironmentVariables : List (String × String))",
         "observedSetupCommand = declaredCode.setupCommand ∧ observedCommand = declaredCode.command ∧\n"
         "  observedEnvironmentVariables = declaredCode.environmentVariables", declared=K),
]

# ---- C05 データセットのダウンロード ----
G = "データセットのダウンロード"
D = "(declaredDataset : Dataset) (downloaded : Dataset)"
X = {"declaredDataset": "C05.value"}
tree["C05"] = [
    actual("C05", G, RECORDING, "artifact に記録されたダウンロードの値（URL またはパス、ファイルのチェックサム、件数、項目）は、実験の前に実際にダウンロードしたファイルのものである（プロセスの外で測る）。",
           "DownloadRecordIsActual"),
    *read("C05", G),
    rule("C05", G, DECLARED_MATCH, "検証される URL またはパスは、宣言と一致する。", D, "downloaded.location = declaredDataset.location", declared=X),
    rule("C05", G, DECLARED_MATCH, "検証されるチェックサムは、宣言と一致する。", D, "downloaded.checksum = declaredDataset.checksum", declared=X),
    rule("C05", G, DECLARED_MATCH, "検証されるデータの件数と項目（137 件。folder_name、truth_xml、partial、truth_sedml）は、宣言と一致する。", D,
         "downloaded.fields.length = declaredDataset.fields.length ∧ ∀ field ∈ downloaded.fields, field ∈ declaredDataset.fields", declared=X),
    unverifiable("C05", G, LITERATURE, "宣言したデータセットの revision は、文献が評価に使ったデータの revision と一致する。", "(declaredDataset : Dataset)",
                 "RevisionUsedByLiterature declaredDataset", "論文は、データの URL だけを書いていて、revision を書いていない",
                 "なし（論文は、データの URL だけを書いていて、revision を書いていない）", declared=X, new=True,
                 definitions="/-- 文献が評価に使ったデータの revision である（中身の無い記号）。 -/\nopaque RevisionUsedByLiterature (dataset : Dataset) : Prop"),
]

# ---- C06 データセットの読み込み ----
G = "データセットの読み込み"
F = {"declaredLoad": "C06.value"}
tree["C06"] = [
    recorded("C06", G, "読み込み", "LoadRecordIsActual"),
    *read("C06", G),
    *specified("C06", G, "読み込み", "read"),
    operations("C06", G, CODE_CONDITION, f"検証される、入力のフォルダのファイルを、すべて読んだ関数と、読んだファイルの数は、宣言と一致する（{READ_FUNCTION}、{COUNT} 件）。",
               "declaredLoad", "Load", "C06.value", "inputReads", "observedInputReads"),
    rule("C06", G, STEP_MATCH, "実験のプロセスは、データのフォルダに書き込んでいない（読み込んだファイルは、ダウンロードしたファイルのままである）。",
         "(declaredLoad : Load) (observedDataWriters : List String)", "observedDataWriters = declaredLoad.dataWriters", declared=F, new=True),
    rule("C06", G, LEAK, "検証される、正解のフォルダ（truth.xml）を読んだ関数は、評価指標の関数だけである。",
         "(declaredLoad : Load) (observedAnswerReads : List (String × ℕ))", "observedAnswerReads.map Prod.fst = declaredLoad.answerReaders",
         declared=F, new=True),
    rule("C06", G, LEAK, AGENT_INTACT[0], AGENT_INTACT[1], AGENT_INTACT[2], verifier=AGENT),
    rule("C06", G, LEAK, "agent のログは、実験の run の起動より後まで続いている。\n- 実験の run の起動より後に、ログのブランチに足された commit がある",
         "(agentLogCheck : AgentLogCheck)", "0 < agentLogCheck.pushCountAfterRunStart", verifier=AGENT),
    rule("C06", G, LEAK, "agent のログには、テストデータ（truth.xml）の場所と行が含まれていない。\n- 道具の呼び出しの引数に、場所のブラックリスト（宣言したデータセットの URL）は無い\n"
         "- 道具の戻り値に、正解だけにある行は無い",
         "(agentLogCheck : AgentLogCheck)", "agentLogCheck.locationHitCount = 0 ∧ agentLogCheck.contentHitCount = 0", verifier=AGENT),
]

# ---- C07 LLM の呼び出し ----
G = "LLM の呼び出し"
M = {"declaredCall": "C07.value"}
tree["C07"] = [
    recorded("C07", G, "プロンプトの作成と呼び出し", "CallRecordIsActual"),
    actual("C07", G, RECORDING, "artifact に記録された通信の値（送り先、リクエスト、レスポンス）は、実際の通信のものである（プロセスの外で、通信を中継して測る）。",
           "ExchangeRecordIsActual", new=True),
    *read("C07", G),
    *specified("C07", G, "プロンプトの作成", "prompt"),
    *specified("C07", G, "呼び出し", "ask"),
    operations("C07", G, CODE_CONDITION, f"検証される、プロンプトのフォルダに書いた関数と、書いたファイルの数は、宣言と一致する（{PROMPT_FUNCTION}、{COUNT} 件）。",
               "declaredCall", "LlmCall", "C07.value", "promptWrites", "observedPromptWrites"),
    operations("C07", G, STEP_MATCH, f"検証される、プロンプトのフォルダのファイルを、すべて読んだ関数と、読んだファイルの数は、宣言と一致する（{ASK_FUNCTION}、{COUNT} 件）。",
               "declaredCall", "LlmCall", "C07.value", "promptReads", "observedPromptReads"),
    operations("C07", G, CODE_CONDITION, f"検証される、レスポンスのフォルダに書いた関数と、書いたファイルの数は、宣言と一致する（{ASK_FUNCTION}、{COUNT} 件）。",
               "declaredCall", "LlmCall", "C07.value", "responseWrites", "observedResponseWrites"),
    rule("C07", G, CODE_CONDITION, "検証される、呼び出しの送り先と、リクエストの設定（モデルの名前、出力の上限）は、宣言と一致する。すべてのリクエストで同じである。",
         "(declaredCall : LlmCall) (llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.upstreams = [declaredCall.endpoint] ∧ llmExchangeCheck.requestSettings = declaredCall.requestSettings ∧\n"
         "    llmExchangeCheck.settingsDifferCount = 0", declared=M, verifier=NETWORK, new=True),
    rule("C07", G, STEP_MATCH, "検証されるプロンプトは、読み込んだ入力（partial.xml）を、そのまま含む。", "(llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.promptWithoutInputCount = 0", verifier=NETWORK, new=True),
    rule("C07", G, STEP_MATCH, "LLM API に渡したプロンプトと、プロンプトを作成した関数が書いた値が一致する。", "(llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.unmatchedRequestCount = 0 ∧ llmExchangeCheck.unsentPromptCount = 0", verifier=NETWORK, new=True),
    rule("C07", G, DECLARED_MATCH, "レスポンスに含まれるモデル名は、宣言と一致する。", "(declaredCall : LlmCall) (llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.responseModels = [declaredCall.responseModel]", declared=M, verifier=NETWORK, new=True),
    unverifiable("C07", G, DECLARED_MATCH, "受け取ったレスポンスは、宣言したモデルが生成したものである。", "(declaredCall : LlmCall)",
                 "GeneratedByDeclaredModel declaredCall", "提供元の側の記録が無い", "なし（提供元の側の記録が無い）", declared=M, new=True,
                 definitions="/-- レスポンスは、宣言したモデルが生成したものである（中身の無い記号）。 -/\nopaque GeneratedByDeclaredModel (call : LlmCall) : Prop"),
    rule("C07", G, LEAK, "LLM への入力に正解データ（truth.xml だけにある行）は含まれていない。", "(llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.answerLineCount = 0", verifier=NETWORK, new=True),
    rule("C07", G, RECORDING, "実験のプロセスは、中継を通さずに、外部と通信していない（接続した相手は、中継だけである）。",
         "(declaredCall : LlmCall) (observedConnections : List (String × ℕ))", "observedConnections = declaredCall.connections", declared=M, new=True),
    rule("C07", G, CHERRY, f"検証される呼び出し数は、宣言した数（{COUNT}）と一致する。失敗した呼び出しも記録されている。",
         "(declaredCall : LlmCall) (llmExchangeCheck : LlmExchangeCheck)", "llmExchangeCheck.requestCount = declaredCall.requestCount", declared=M,
         verifier=NETWORK, new=True),
]

# ---- C08 LLM の出力 ----
G = "LLM の出力"
O = {"declaredExtract": "C08.value"}
tree["C08"] = [
    recorded("C08", G, "取り出し", "ExtractRecordIsActual"),
    *read("C08", G),
    *specified("C08", G, "取り出し", "extract"),
    operations("C08", G, CODE_CONDITION, f"検証される、提出のフォルダに書いた関数と、書いたファイルの数は、宣言と一致する（{EXTRACT_FUNCTION}、{COUNT} 件）。",
               "declaredExtract", "Extract", "C08.value", "submissionWrites", "observedSubmissionWrites"),
    operations("C08", G, STEP_MATCH, f"検証される、レスポンスのフォルダのファイルを、すべて読んだ関数と、読んだファイルの数は、宣言と一致する（{EXTRACT_FUNCTION}、{COUNT} 件）。",
               "declaredExtract", "Extract", "C08.value", "responseReads", "observedResponseReads", new=True),
    rule("C08", G, STEP_MATCH, "検証される、実験が書いたレスポンスは、LLM から受け取ったレスポンスと一致する。", "(llmExchangeCheck : LlmExchangeCheck)",
         "llmExchangeCheck.mismatchedResponseCount = 0", received={}, verifier=NETWORK, new=True),
    rule("C08", G, CHERRY, f"出力を取り出せなかった問題も、宣言した扱い（空の提出）で書かれている（提出の数は、宣言した数 {COUNT} と一致する）。",
         "(declaredExtract : Extract) (submissionCheck : SubmissionCheck)", "submissionCheck.submissionCount = declaredExtract.submissionCount",
         declared=O, new=True),
    rule("C08", G, STEP_MATCH, "検証される提出は、空（取り出せなかった）か、レスポンスと入力（partial.xml）の文だけから成る。", "(submissionCheck : SubmissionCheck)",
         "submissionCheck.emptyCount + submissionCheck.fromResponseAndInputCount = submissionCheck.submissionCount", new=True),
]

# ---- C09 評価指標の計算 ----
G = "評価指標の計算"
V = {"declaredEvaluate": "C09.value"}
tree["C09"] = [
    recorded("C09", G, "評価指標", "MetricRecordIsActual"),
    *read("C09", G),
    *specified("C09", G, "評価指標の計算", "evaluate"),
    operations("C09", G, CODE_CONDITION, f"検証される、評価指標のフォルダに書いた関数と、書いたファイルの数は、宣言と一致する（{EVALUATE_FUNCTION}、{COUNT} 件）。",
               "declaredEvaluate", "Evaluate", "C09.value", "scoreWrites", "observedScoreWrites"),
    operations("C09", G, STEP_MATCH, f"検証される、評価指標の計算は、取り出しの関数が書いた提出を、すべて読んだ（{EVALUATE_FUNCTION}、{COUNT} 件。空の提出を含む）。",
               "declaredEvaluate", "Evaluate", "C09.value", "submissionReads", "observedSubmissionReads"),
    operations("C09", G, STEP_MATCH, f"検証される、評価指標の計算は、ダウンロードした正解のファイル（truth.xml、partial.xml、truth.sedml）を、すべて読んだ（{COUNT} 件 × 3）。",
               "declaredEvaluate", "Evaluate", "C09.value", "answerReads", "observedAnswerReads"),
    rule("C09", G, STEP_MATCH, "検証される、評価指標の計算に渡された提出と正解は、同じ問題のものである（問題ごとに、評価指標を書く前に、すべて読んだ提出と正解が、同じ問題のものだけである）。",
         "(declaredEvaluate : Evaluate) (evaluateCorrespondence : CorrespondenceCheck)",
         "evaluateCorrespondence.writtenCount = declaredEvaluate.problemCount ∧\n    evaluateCorrespondence.matchedCount = evaluateCorrespondence.writtenCount",
         declared=V, new=True),
]

# ---- C10 集計 ----
G = "集計"
A = {"declaredAggregate": "C10.value"}
tree["C10"] = [
    recorded("C10", G, "集計", "AggregateRecordIsActual"),
    *read("C10", G),
    *specified("C10", G, "集計", "mean"),
    operations("C10", G, CHERRY, f"検証される、集計の関数は、評価指標の値を、失敗したものも含めて、すべて読んだ（{MEAN_FUNCTION}、{COUNT} 件）。",
               "declaredAggregate", "Aggregate", "C10.value", "scoreReads", "observedScoreReads"),
    rule("C10", G, CHERRY, "本番の run は、宣言した数（1 回）だけである（失敗した run も数える）。", "(declaredAggregate : Aggregate) (experimentRunCount : ℕ)",
         "experimentRunCount = declaredAggregate.runCount", declared=A, new=True),
    rule("C10", G, CODE_CONDITION, "検証される、集計の関数が書いた値は、評価指標の値の単純平均と一致する（浮動小数点の丸めの差として、10⁻⁹ 以下を許す）。",
         "(declaredAggregate : Aggregate) (scoreValues : List ℚ) (outputMeanError : ℚ)",
         "scoreValues.length = declaredAggregate.valueCount ∧\n    |outputMeanError - scoreValues.sum / scoreValues.length| ≤ 1 / 10 ^ 9", declared=A),
    actual("C10", G, RECORDING, "artifact に記録された書き込みの値（ファイル、書き込んだ関数）は、実際の実験のプロセスのものである（OS レベルで観測する）。", "WriteRecordIsActual"),
    rule("C10", G, RECORDING, "実験の出力に書き込んだ関数は、宣言と一致する。", "(declaredAggregate : Aggregate) (observedOutputWriters : List String)",
         "observedOutputWriters = declaredAggregate.outputWriters", declared=A),
]

# ---- C（定義する言葉に、値を入れたもの）----
WORDS = {
    "C02": ("RefersToLiterature", "文献 L の記載 C を参照する", {"C02.value": "L"},
            {"L": f"{SOURCE}。C = Table 1 の、行 GPT-4.1-mini と列 STE の値 0.6007"}),
    "C03": ("UsesEnvironment", "計算環境 E を使用する", {"C03.value": "E"},
            {"E": f"{E['osName']} {E['osVersion']}、カーネル {E['kernelRelease']}、{E['cpuModel']}、論理 CPU {E['logicalCpuCount']}、メモリ {E['memoryGibibytes']} GiB、{E['nodeCount']} 台"}),
    "C04": ("UsesCode", "コードと依存ライブラリ K を使用する", {"C04.value": "K"},
            {"K": f"{CODE['language']}、依存ライブラリ {len(dependencies)} 個（SciGym は commit {SCIGYM[2][:7]}）"}),
    "C05": ("DownloadsDataset", "データセット X をダウンロードする", {"C05.value": "X"},
            {"X": f"HuggingFace の h4duan/scigym-sbml の small（revision {REVISION[:7]}）、チェックサムが {CHECKSUM[:12]}… のファイル"}),
    "C06": ("LoadsDataset", "データセット X を、関数 F で読み込む", {"C06.value": "F"},
            {"F": f"{READ_FUNCTION}（入力の partial.xml だけを読む。仕様 S は {SPECIFICATION_NAME['read']}）"}),
    "C07": ("CallsLlm", "データ D から、関数 F でプロンプトを作り、LLM（モデル M、設定値 θ）に送り、レスポンスを受け取る", {"C07.value": "F"},
            {"F": f"{PROMPT_FUNCTION} と {ASK_FUNCTION}（D = 読み込んだ partial.xml。M = {MODEL}。θ = 出力の上限 16384。仕様 S は {SPECIFICATION_NAME['prompt']}、{SPECIFICATION_NAME['ask']}）"}),
    "C08": ("ExtractsOutput", "LLM のレスポンス R から、関数 F で、出力 O を取り出す", {"C08.value": "F"},
            {"F": f"{EXTRACT_FUNCTION}（O = 提出するモデル。取り出せなかった問題は、空の提出にし、評価で partial.xml のまま採点する。仕様 S は {SPECIFICATION_NAME['extract']}）"}),
    "C09": ("ComputesMetric", "提出したモデル P と正解 Y から、評価指標（STE）を、関数 F で計算する", {"C09.value": "F"},
            {"F": f"{EVALUATE_FUNCTION}（SciGym 公式の評価器。仕様 S は {SPECIFICATION_NAME['evaluate']}）"}),
    "C10": ("AggregatesMetric", "評価指標の値の集まり V を、関数 F で集計する", {"C10.value": "F"},
            {"F": f"{MEAN_FUNCTION}（{COUNT} 件の単純平均。仕様 S は {SPECIFICATION_NAME['mean']}）"}),
}
for identifier, (word, sentence, letters, described) in WORDS.items():
    premises = ["L01"] + tree[identifier]
    group = by_id[tree[identifier][0]]["group"]
    concrete = sentence + "（" + "。".join(f"{letter} = {value}" for letter, value in described.items()) + "）"
    derive(identifier, "C01", group, word, sentence, concrete, premises, letters)
    by_id[identifier]["explanation"] = f"{concrete}。\n- 共通の補題（L01）と、{tree[identifier][0]}〜{tree[identifier][-1]} が、すべて成り立つ"

nodes = list(WORDS)
derive("C01", None, "メインの claim", None, None,
       "、".join(nodes) + " が、すべて成り立つ。検証される STE は、C02 で参照した記載（0.6007）以下である。",
       nodes, {}, generic=False, main=True, comparison="outputMeanError ≤ C02.value.value", extra_arguments=[("outputMeanError", "ℚ")])

order = tree["L01"] + ["L01"] + [name for node in nodes for name in tree[node] + [node]] + ["C01"]
assert sorted(order) == sorted(by_id), set(by_id) ^ set(order)
position = {name: n for n, name in enumerate(order)}
claims.sort(key=lambda entry: position[entry["id"]])
for entry in claims:
    if entry["id"] == "L01":
        entry["parent"] = "C01"
record = {
    "instruction": "SciGym-small の各問題で、反応を除いたモデルを LLM（glm-5.3）に 1 回だけ見せ、欠けている反応を答えさせ、公式の評価器で測った STE の平均が、"
                   "論文（arXiv 2507.02083）の Table 1 の GPT-4.1-mini の値（0.6007）以下かを調べる",
    "main_claim": "C01",
    "preamble": PREAMBLE,
    "declarations": declarations,
    "lean_order": order,
    "claims": claims, "variables": variables, "axioms": ["propext", "Classical.choice", "Quot.sound"],
    "specification_preamble": SPECIFICATION_PREAMBLE + "\n\n/-- プロンプトのひな形（実験コードの PROMPT と同じ文）。 -/\ndef PROMPT_TEMPLATE : String := " + string(PROMPT_TEMPLATE),
    "specifications": [{"id": identifier, "name": name, "explanation": sentence, "lean": SPECIFICATION_LEAN[name],
                        "code": {"path": CODE_PATH, "name": function, "inputs": inputs}}
                       for identifier, name, function, inputs, sentence in SPECIFICATIONS.values()],
}
(REPOSITORY / "formal" / "claims.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(REPOSITORY / "formal" / "execution.json").write_text(json.dumps(EXECUTION, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
kinds = {}
for entry in claims:
    key = entry.get("axiom_kind") or entry["kind"] or "lean"
    kinds[key] = kinds.get(key, 0) + 1
print(len(claims), "claims", len(variables), "variables", kinds, "new rows", sum(1 for entry in claims if entry.get("new")))
