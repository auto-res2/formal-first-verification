"""-8 の formal/claims.json を書き出す（手で JSON に Lean を書かないための道具）。

  python3 build_claims_v8.py <リポジトリ> [実行する commit の番号]

-7 との違い: 「ML研究の信頼性条件」の表の、コードの条件、乱数の条件、記録の条件の形にする。
- 「関数は、信頼できる」を、仕様 S についての 2 行に替える（仕様 S は、工程ごとの宣言の値に入れる）
- 乱数生成器は、記録した名前を、宣言と比べる
- プロセスの中の記録の行は、公理（AIRAS の仕組み）に置く
- 共通の補題に、宣言の時点（HARKing の条件）と、記録への干渉の行を足す
"""
import json
import re
import sys
from pathlib import Path

REPOSITORY = Path(sys.argv[1])
COMMIT = sys.argv[2] if len(sys.argv) > 2 else "0" * 40
ENVIRONMENT = json.loads((Path(__file__).parent / "declared_environment_v6.json").read_text())

LOAD, SPLIT = "numpy.loadtxt", "sklearn.model_selection.train_test_split"
FIT, PREDICT = "sklearn.linear_model.LinearRegression.fit", "sklearn.linear_model.LinearRegression.predict"
METRIC = "sklearn.metrics.mean_squared_error"
URL = "https://www4.stat.ncsu.edu/~boos/var.select/diabetes.tab.txt"
CHECKSUM = "4733febee697862c22139cdac87478a300ce0d101593deb07ed6c0f3328a99cd"
COLUMNS = ["AGE", "SEX", "BMI", "BP", "S1", "S2", "S3", "S4", "S5", "S6", "Y"]
FIT_PARAMETERS = [("copy_X", "True"), ("fit_intercept", "True"), ("n_jobs", "None"), ("positive", "False"), ("tol", "1e-06")]
DEPENDENCIES = [("cloudpickle", "3.1.3"), ("joblib", "1.6.0"), ("numpy", "2.3.4"), ("scikit-learn", "1.7.2"), ("scipy", "1.18.1"),
                ("threadpoolctl", "3.8.0")]
SETUP_COMMAND = ["uv", "sync", "--frozen", "--python", "3.13.3"]
COMMAND = [".venv/bin/python", "src/run_experiment.py"]
ENVIRONMENT_VARIABLES = [("CUDA_VISIBLE_DEVICES", ""), ("MKL_NUM_THREADS", "1"), ("OMP_NUM_THREADS", "1"), ("OPENBLAS_NUM_THREADS", "1")]
MEMORY_USAGE_LIMIT_MEBIBYTES = 1024
# 引用するリポジトリ（-6）。指定する commit は、結果が書かれたスキーマがあるもの。題名は、研究の指示の文にだけ使う
PAPER_TITLE = "検証される MSE と 3400 の比較：工程ごとの主張と、その判定"
PAPER_REPOSITORY = "auto-res2/formal-first-diabetes-regression-6"
PAPER_CLAIM, PAPER_VARIABLE = "C04", "X"  # 引用する claim（読み込みの工程）と、その定義の変数
PAPER_COMMIT = "513972bac4bbac10eeb3b72fa2e07eca50670415"

AIRAS, READ, UNVERIFIABLE = "airas", "read", "unverifiable"
VERIFIER = {AIRAS: "公理（AIRAS の仕組み）", READ: "公理（artifact からの読み取り）"}
NO_FIDELITY_VERIFIER = "形式化の忠実性検証の検証器が無い"
NO_AGENT_LOG_VERIFIER = "Agent のログを検証する検証器が無い"
NO_VERIFIER = "検証器が無い"
RANDOM_GENERATOR = "numpy.random.mtrand.RandomState"  # 記録の処理が書く、生成器の型の名前
# 仕様 S の文（関数ごと）
SPECIFICATION = {
    "load": "返した表の値は、ファイルの 2 行目以降の値と同じ",
    "split": "重なりなく、全件を、宣言した割合に分ける",
    "fit": "係数と切片は、訓練データの二乗誤差を最小にする",
    "predict": "予測値は、説明変数と係数の積に、切片を足したもの",
    "metric": "返した値は、予測値と正解の差の、二乗の平均",
}


def string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def strings(values) -> str:
    return "[" + ", ".join(string(value) for value in values) + "]"


def pairs(values) -> str:
    return "[" + ", ".join(f"({string(a)}, {string(b)})" for a, b in values) + "]"


claims, variables, declarations, owner = [], {}, [], {}
by_id = {}
counter = iter(range(1, 1000))


def declaration(identifier, group, explanation, lean):
    declarations.append({"id": identifier, "group": group, "explanation": explanation, "lean": lean})


def claim(identifier, parent, group, explanation, proposition, definitions="", kind="", axiom_kind=None, declared=None, unverifiable=None,
          premises=None, comparison=False, main=False, verifier="Lean", received=None, tactic=None):
    entry = {"id": identifier, "parent": parent, "group": group, "explanation": explanation, "definitions": definitions,
             "proposition": proposition, "main": main, "kind": kind, "verifier": verifier}
    if axiom_kind:
        entry["axiom_kind"] = axiom_kind
    if declared:
        entry["declared"] = declared
    if received:
        entry["received"] = received
    if unverifiable:
        entry["unverifiable"] = unverifiable
    if premises:
        entry["premises"] = premises
    if comparison:
        entry["comparison"] = True
    if tactic:
        entry["tactic"] = tactic
    claims.append(entry)
    by_id[identifier] = entry
    return identifier


def variable(owner_claim, name, lean_type, meaning, query, /, **args):
    variables[name] = {"type": lean_type, "meaning": meaning, "verifier": "GitHub", "query": query, "args": args}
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


def rule(parent, group, explanation, signature, body, **options):
    """Lean が値の比較で決める R。"""
    identifier = f"R{next(counter):02d}"
    return claim(identifier, parent, group, explanation, f"abbrev {identifier} {signature} : Prop :=\n  {body}", **options)


def actual(parent, group, explanation, symbol):
    """artifact に記録された値が、実際の実験のものである、という R。中身の無い記号で書き、公理（AIRAS の仕組み）に置く。"""
    identifier = f"R{next(counter):02d}"
    return claim(identifier, parent, group, explanation, f"abbrev {identifier} (artifact : Artifact) : Prop := {symbol} artifact",
                 definitions=f"/-- {explanation.splitlines()[0]}（中身の無い記号） -/\nopaque {symbol} (artifact : Artifact) : Prop",
                 kind="axiom", axiom_kind=AIRAS, verifier=VERIFIER[AIRAS])


def read(parent, group):
    """（※1）その小分類が使う値を、artifact から読み取った、という R。今回は公理に置く。"""
    identifier = f"R{next(counter):02d}"
    names = [name for name, claim_id in owner.items() if claim_id == parent]
    signature = wrapped(f"abbrev {identifier} (artifact : Artifact) ", [f"({name} : {variables[name]['type']})" for name in names], "    ")
    body = wrapped("", " ∧ ".join(f"ReadFrom artifact {name}" for name in names).split(" "), "  ")
    return claim(identifier, parent, group, "検証される値は、artifact から読み取った値である。", f"{signature} : Prop :=\n  {body}",
                 kind="axiom", axiom_kind=READ, verifier=VERIFIER[READ])


CITED_SCHEMA = (
    "/-- 引用するリポジトリのスキーマ（claims.json）の中身。workflow ファイルが取り出したファイルを、そのまま文字列として取り込む。 -/\n"
    'def citedSchema : String := include_str "cited/formal/claims.json"\n'
    "/-- スキーマは、workflow ファイルが、そのリポジトリの、その commit で取り出したものである（中身の無い記号）。 -/\n"
    "opaque CitedSchemaIsFromCommit (cited : CitedClaim) (schema : String) : Prop")
CITED_VALUE = (
    "/-- 引用するリポジトリのスキーマで、その番号の claim の、その変数に入った検証される値（本番の検証で書かれたもの）。\n"
    "その claim が無いとき、真と判定されていないときは、値が無い。 -/\n"
    "def citedValueOfClaim (claimId variableName : String) : Option Dataset :=\n"
    "  match Lean.Json.parse citedSchema with\n"
    "  | .error _ => none\n"
    "  | .ok schema => do\n"
    '    let claims ← (schema.getObjValAs? (Array Lean.Json) "claims").toOption\n'
    '    let claim ← claims.toList.find? fun claim => (claim.getObjValAs? String "id").toOption = some claimId\n'
    '    guard ((claim.getObjVal? "result" >>= (·.getObjValAs? String "verdict")).toOption = some "真")\n'
    '    let valueName ← (claim.getObjVal? "word" >>= (·.getObjVal? "variables") >>= (·.getObjValAs? String variableName)).toOption\n'
    '    let verified ← (schema.getObjVal? "variables" >>= (·.getObjVal? valueName) >>= (·.getObjVal? "verified")).toOption\n'
    '    guard ((verified.getObjValAs? String "mode").toOption = some "full")\n'
    '    (verified.getObjVal? "value" >>= Lean.fromJson?).toOption')


def specified(parent, group, what, method, argument, lean_type, value):
    """仕様 S についての 2 行。判定する検証器（形式化の忠実性検証）が無いので、検証不能に置く。"""
    options = dict(kind="axiom", axiom_kind=UNVERIFIABLE, declared={argument: value}, unverifiable=NO_FIDELITY_VERIFIER,
                   verifier="形式化の忠実性検証（検証器が無い）")
    first, second = f"R{next(counter):02d}", f"R{next(counter):02d}"
    return [claim(first, parent, group, f"仕様 S は、研究の指示（{method}）を表す。",
                  f"abbrev {first} ({argument} : {lean_type}) : Prop := SpecificationRepresentsInstruction {argument}.specification", **options),
            claim(second, parent, group, f"宣言した{what}の関数のコードは、仕様 S のとおりに書かれている。",
                  f"abbrev {second} ({argument} : {lean_type}) : Prop :=\n  FunctionCodeFollowsSpecification {argument}.functionName {argument}.specification",
                  **options)]


def same_call(parent, group, argument, lean_type, value, variable_name, settings=False):
    return rule(parent, group, f"検証される関数の名前と引数{'（設定値）' if settings else ''}は、宣言と一致する。", f"({argument} : {lean_type}) ({variable_name} : Call)",
                f"{variable_name} = {{ functionName := {argument}.functionName, arguments := {argument}.arguments }}", declared={argument: value})


def both(left, right, item="value"):
    """2 つの並びが、同じものから成る。"""
    return f"(∀ {item} ∈ {left}, {item} ∈ {right}) ∧ (∀ {item} ∈ {right}, {item} ∈ {left})"


def call_record(owner_claim, variable_name, function, what):
    variable(owner_claim, variable_name, "Call", f"実験のプロセスの中で記録された、{what}の関数の呼び出しの、関数の名前と引数（設定値）", "observed_call", function=function)


def derive(identifier, parent, group, word, sentence, explanation, premises, letters, generic=True, main=False, comparison=None,
           extra_arguments=()):
    """前提の「かつ」として、claim を作る。generic なら、変数つきの定義（定義する言葉）と、それに値を入れた C に分ける。

    letters は、定義の変数に入れるもの。宣言の値（C03.value など）か、前の工程で検証される値の名前。"""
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
    # C は、検証される値をすべて引数に取る。定義の変数に入れた、前の工程の値も含む
    instance = list(dict.fromkeys(observed + received))
    signature = wrapped(f"abbrev {identifier} ", [f"({name} : {lean_type})" for name, lean_type in instance], "    ")
    use = wrapped(f"{word} ", [letter_types[letter][1] for letter in ordered] + [name for name, _ in observed], "    ")
    claim(identifier, parent, group, explanation, f"{signature} : Prop :=\n  {use}", definitions=definition, **options)
    by_id[identifier]["word"] = {"name": word, "sentence": sentence,
                                 "variables": {letter: letter_types[letter][1] for letter in ordered}}
    return identifier


PREAMBLE = """/-- 1 回の実行の artifact。GitHub が記録した digest で指す。中身は Lean の外にある。 -/
structure Artifact where
  digest : String
  deriving DecidableEq

/-- 検証される値は、artifact から読み取った値である（中身の無い記号）。 -/
opaque ReadFrom {α : Type} (artifact : Artifact) (value : α) : Prop

/-- 実験のプロセスの中で記録された、関数の呼び出し。arguments は、渡された引数（設定値）の名前と値の表記。 -/
structure Call where
  functionName : String
  arguments : List (String × String)
  deriving DecidableEq

/-- 仕様は、研究の指示（その工程の方法）を表す（中身の無い記号）。 -/
opaque SpecificationRepresentsInstruction {σ : Type} (specification : σ) : Prop

/-- その名前の関数のコードは、仕様のとおりに書かれている（中身の無い記号）。 -/
opaque FunctionCodeFollowsSpecification {σ : Type} (functionName : String) (specification : σ) : Prop

/-- 実験コードは、記録の処理に干渉していない（中身の無い記号）。 -/
opaque ExperimentCodeDoesNotInterfereWithRecording : Prop

/-- agent は、テストデータの中身を閲覧していない（中身の無い記号）。 -/
opaque AgentDidNotViewTestData : Prop"""

# ---- 宣言（値の定義） ----
declaration("L01", "共通の補題", f"対象の commit は {COMMIT}。",
            f'/-- 対象の commit。実験は、この commit の中身で実行する。 -/\ndef L01.value : String := "{COMMIT}"')
dataset = (f'{{ dataset :=\n      {{ name := "diabetes", location := {string(URL)},\n        checksum := {string(CHECKSUM)},\n'
           f"        sampleCount := 442, columns := {strings(COLUMNS)} }},\n"
           f"    source := {{ repository := {string(PAPER_REPOSITORY)},\n                commit := {string(PAPER_COMMIT)},\n"
           f"                claim := {string(PAPER_CLAIM)}, variableName := {string(PAPER_VARIABLE)} }} }}")
declaration("C03", "データセットのダウンロード", f"データセットの名前は diabetes。\n- URL は {URL}\n- チェックサム（SHA-256）は {CHECKSUM}\n- 件数は 442。列は " + "、".join(COLUMNS)
            + f"\n- このデータセットを使用したリポジトリは {PAPER_REPOSITORY}\n- 指定する commit は {PAPER_COMMIT}（結果が書かれたスキーマがある commit）"
            + f"\n- 指定する claim は {PAPER_CLAIM}。その定義の変数は {PAPER_VARIABLE}",
            "/-- データセットの、名前、URL またはパス（location）、チェックサム、件数、列。 -/\n"
            "structure Dataset where\n  name : String\n  location : String\n  checksum : String\n  sampleCount : ℕ\n  columns : List String\n  deriving DecidableEq, Lean.FromJson\n"
            "/-- 引用する claim。リポジトリ、指定する commit、claim の番号、その claim の定義の変数。 -/\n"
            "structure CitedClaim where\n  repository : String\n  commit : String\n  claim : String\n  variableName : String\n  deriving DecidableEq\n"
            "/-- データセットについて宣言する値。source は、そのデータセットを使用した claim。 -/\n"
            "structure DeclaredDataset where\n  dataset : Dataset\n  source : CitedClaim\n  deriving DecidableEq\n"
            f"def C03.value : DeclaredDataset :=\n  {dataset}")
load = (f'{{ functionName := {string(LOAD)}, arguments := {pairs([("skiprows", "1")])},\n    featureColumns := {strings(COLUMNS[:-1])}, targetColumn := "Y",\n'
        "    specification := C04.specification }")
declaration("C04", "データセットの読み込み", "読み込みの関数は numpy.loadtxt。引数は skiprows=1。\n- 説明変数の列は " + "、".join(COLUMNS[:-1]) + "\n- 目的変数の列は Y"
            + f"\n- 仕様 S: {SPECIFICATION['load']}",
            "/-- 読み込みの方法の仕様。fileLines はファイルの行、parseLine は 1 行を数の並びとして読む関数、returned は返した表。 -/\n"
            "def C04.specification (fileLines : List String) (parseLine : String → List ℚ) (returned : List (List ℚ)) : Prop :=\n"
            "  returned = (fileLines.drop 1).map parseLine\n"
            "/-- 読み込みについて宣言する値。specification は、仕様 S。 -/\n"
            "structure Load where\n  functionName : String\n  arguments : List (String × String)\n  featureColumns : List String\n  targetColumn : String\n"
            "  specification : List String → (String → List ℚ) → List (List ℚ) → Prop\n"
            f"def C04.value : Load :=\n  {load}")
split = (f'{{ functionName := {string(SPLIT)},\n    arguments := {pairs([("test_size", "0.2"), ("random_state", "0")])},\n'
         f'    testFraction := 1 / 5, randomGenerator := {string(RANDOM_GENERATOR)}, seed := "0",\n'
         "    specification := C05.specification }")
declaration("C05", "データセットの分割", "分割の関数は sklearn.model_selection.train_test_split。引数は test_size=0.2、random_state=0。\n- テストデータの割合は 1/5"
            f"\n- 乱数生成器は {RANDOM_GENERATOR}。シードは 0\n- 仕様 S: {SPECIFICATION['split']}",
            "/-- 分割の方法の仕様。rows は渡された行、train と test は返した訓練データとテストデータの行、testFraction はテストデータの割合。 -/\n"
            "def C05.specification (rows train test : List (List ℚ)) (testFraction : ℚ) : Prop :=\n"
            "  (train ++ test).Perm rows ∧ test.length = ⌈testFraction * rows.length⌉₊\n"
            "/-- 分割について宣言する値。testFraction は、テストデータの割合。randomGenerator は、ライブラリの生成器の名前。specification は、仕様 S。 -/\n"
            "structure Split where\n  functionName : String\n  arguments : List (String × String)\n  testFraction : ℚ\n  randomGenerator : String\n  seed : String\n"
            "  specification : List (List ℚ) → List (List ℚ) → List (List ℚ) → ℚ → Prop\n"
            f"def C05.value : Split :=\n  {split}")
model = f'{{ name := "sklearn.linear_model.LinearRegression",\n    settings := {pairs(FIT_PARAMETERS)} }}'
fit = f"{{ functionName := {string(FIT)}, arguments := [], specification := C06.specification }}"
declaration("C06", "学習・フィッティング", "モデルの名前は sklearn.linear_model.LinearRegression。\n- モデルの設定値は " + "、".join(f"{name}={value}" for name, value in FIT_PARAMETERS)
            + f"\n- 学習の関数は sklearn.linear_model.LinearRegression.fit。引数は無い\n- 仕様 S: {SPECIFICATION['fit']}",
            "/-- モデルについて宣言する値。settings は、モデルの設定値。 -/\n"
            "structure Model where\n  name : String\n  settings : List (String × String)\n  deriving DecidableEq\n"
            f"def C06.model : Model :=\n  {model}\n"
            "/-- 説明変数の 1 行と、係数、切片から計算する、線形の予測値。 -/\n"
            "def linearPrediction (coefficients : List ℚ) (intercept : ℚ) (row : List ℚ) : ℚ :=\n"
            "  (List.zipWith (· * ·) row coefficients).sum + intercept\n"
            "/-- 係数と切片で予測したときの、データに対する二乗誤差の和。 -/\n"
            "def squaredError (coefficients : List ℚ) (intercept : ℚ) (features : List (List ℚ)) (targets : List ℚ) : ℚ :=\n"
            "  (List.zipWith (fun row target => (linearPrediction coefficients intercept row - target) ^ 2) features targets).sum\n"
            "/-- 学習の方法の仕様。features と targets は渡された訓練データ、coefficients と intercept は学習したモデルの係数と切片。 -/\n"
            "def C06.specification (features : List (List ℚ)) (targets : List ℚ) (coefficients : List ℚ) (intercept : ℚ) : Prop :=\n"
            "  ∀ (otherCoefficients : List ℚ) (otherIntercept : ℚ),\n"
            "    squaredError coefficients intercept features targets ≤ squaredError otherCoefficients otherIntercept features targets\n"
            "/-- 学習について宣言する値。arguments は、学習の関数に渡す引数（設定値）。specification は、仕様 S。 -/\n"
            "structure Fit where\n  functionName : String\n  arguments : List (String × String)\n"
            "  specification : List (List ℚ) → List ℚ → List ℚ → ℚ → Prop\n"
            f"def C06.value : Fit := {fit}")
predict = f"{{ functionName := {string(PREDICT)}, arguments := [], specification := C07.specification }}"
declaration("C07", "推論・予測", f"推論の関数は sklearn.linear_model.LinearRegression.predict。引数は無い。\n- 仕様 S: {SPECIFICATION['predict']}",
            "/-- 推論の方法の仕様。coefficients と intercept は渡されたモデルの係数と切片、features は渡された説明変数、predicted は返した予測値。 -/\n"
            "def C07.specification (coefficients : List ℚ) (intercept : ℚ) (features : List (List ℚ)) (predicted : List ℚ) : Prop :=\n"
            "  predicted = features.map (linearPrediction coefficients intercept)\n"
            "/-- 推論について宣言する値。specification は、仕様 S。 -/\nstructure Predict where\n  functionName : String\n  arguments : List (String × String)\n"
            "  specification : List ℚ → ℚ → List (List ℚ) → List ℚ → Prop\n"
            f"def C07.value : Predict := {predict}")
metric = f"{{ functionName := {string(METRIC)}, arguments := [], specification := C08.specification }}"
declaration("C08", "評価指標の計算", f"評価指標の関数は sklearn.metrics.mean_squared_error。引数は無い。\n- 仕様 S: {SPECIFICATION['metric']}",
            "/-- 評価指標の計算の方法の仕様。predicted は渡された予測値、actual は渡された正解、returned は返した値。 -/\n"
            "def C08.specification (predicted actual : List ℚ) (returned : ℚ) : Prop :=\n"
            "  predicted.length = actual.length ∧ predicted ≠ [] ∧\n"
            "  returned = (List.zipWith (fun p a => (p - a) ^ 2) predicted actual).sum / predicted.length\n"
            "/-- 評価指標の計算について宣言する値。specification は、仕様 S。 -/\nstructure Metric where\n  functionName : String\n  arguments : List (String × String)\n"
            "  specification : List ℚ → List ℚ → ℚ → Prop\n"
            f"def C08.value : Metric := {metric}")
E = ENVIRONMENT
hardware = (f"{{ environment :=\n      {{ osName := {string(E['osName'])}, osVersion := {string(E['osVersion'])}, kernelRelease := {string(E['kernelRelease'])},\n"
            f"        cpuModel := {string(E['cpuModel'])}, cpuArchitecture := {string(E['cpuArchitecture'])},\n"
            f"        physicalCoreCount := {E['physicalCoreCount']}, logicalCpuCount := {E['logicalCpuCount']}, memoryGibibytes := {E['memoryGibibytes']},\n"
            f"        gpuNames := {strings(E['gpuNames'])}, nodeCount := {E['nodeCount']} }},\n"
            f"    memoryUsageLimitMebibytes := {MEMORY_USAGE_LIMIT_MEBIBYTES},\n"
            "    parallelism := { threadCount := 1, processCount := 1, gpuCount := 0 } }")
declaration("C09", "ハードウェア・OS", f"計算機は {E['nodeCount']} 台。OS は {E['osName']} {E['osVersion']}。カーネルの版は {E['kernelRelease']}。\n"
            f"- CPU は {E['cpuModel']}、{E['cpuArchitecture']}、物理コア {E['physicalCoreCount']}、論理 CPU {E['logicalCpuCount']}\n"
            f"- メモリは {E['memoryGibibytes']} GiB。" + ("GPU は " + "、".join(E['gpuNames']) if E['gpuNames'] else "GPU は無い") + "\n"
            f"- 並列数は、スレッド 1、プロセス 1、GPU 0。メモリ使用量の上限は {MEMORY_USAGE_LIMIT_MEBIBYTES} MiB",
            "/-- 計算機の OS、CPU、メモリ、GPU、台数。 -/\n"
            "structure Environment where\n  osName : String\n  osVersion : String\n  kernelRelease : String\n  cpuModel : String\n  cpuArchitecture : String\n"
            "  physicalCoreCount : ℕ\n  logicalCpuCount : ℕ\n  memoryGibibytes : ℕ\n  gpuNames : List String\n  nodeCount : ℕ\n  deriving DecidableEq\n"
            "/-- 並列数。 -/\nstructure Parallelism where\n  threadCount : ℕ\n  processCount : ℕ\n  gpuCount : ℕ\n  deriving DecidableEq\n"
            "/-- 実験のプロセスの実行中に測った、最大の値。 -/\n"
            "structure SampledUsage where\n  peakMemoryMebibytes : ℕ\n  peakThreadCount : ℕ\n  peakProcessCount : ℕ\n  peakGpuProcessCount : ℕ\n  deriving DecidableEq\n"
            "/-- ハードウェア・OS について宣言する値。 -/\n"
            "structure HardwareAndOs where\n  environment : Environment\n  memoryUsageLimitMebibytes : ℕ\n  parallelism : Parallelism\n  deriving DecidableEq\n"
            f"def C09.value : HardwareAndOs :=\n  {hardware}")
code = (f'{{ language := "CPython 3.13.3",\n    dependencies := {pairs(DEPENDENCIES)},\n'
        f"    setupCommand := {strings(SETUP_COMMAND)}, command := {strings(COMMAND)},\n    environmentVariables := {pairs(ENVIRONMENT_VARIABLES)} }}")
declaration("C10", "コード・依存ライブラリ", "言語は CPython 3.13.3。\n"
            "- 依存ライブラリは " + "、".join(f"{name} {version}" for name, version in DEPENDENCIES) + "\n"
            "- 環境を作るコマンドは " + " ".join(SETUP_COMMAND) + "。実行コマンドは " + " ".join(COMMAND) + "\n"
            "- 環境変数は " + "、".join(f"{name}={value}" for name, value in ENVIRONMENT_VARIABLES),
            "/-- コード・依存ライブラリについて宣言する値。 -/\n"
            "structure Code where\n  language : String\n  dependencies : List (String × String)\n  setupCommand : List String\n  command : List String\n"
            "  environmentVariables : List (String × String)\n  deriving DecidableEq\n"
            f"def C10.value : Code :=\n  {code}")

# ---- 検証される値（検証器が artifact から読んで、Lean に渡す）。どれも、1 つのデータセット、1 回の呼び出しについての値 ----
variable(None, "artifact", "Artifact", "値を読む artifact。GitHub が記録した digest で指す", "artifact_digest")
variable("L01", "verifiedCommit", "String", "artifact に記録された commit", "artifact_json", path="repository_commit.json", keys=["commit"])
# 宣言のチェックサムは、artifact からではなく、GitHub の記録（run が起動された commit）と、検証するスキーマから取る
variable(None, "declarationChecksumAtExperimentRunCommit", "String",
         "実験の run が起動された commit（GitHub が run に記録したもの。run が始まる前からある）にある、スキーマの宣言の部分（検証の結果を除いたもの）のチェックサム",
         "declaration_checksum", at_experiment_run_commit=True)
variable(None, "declarationChecksumAtVerification", "String", "検証するスキーマの、宣言の部分（検証の結果を除いたもの）のチェックサム",
         "declaration_checksum", at_experiment_run_commit=False)

variable("C03", "downloaded", "Dataset", "ダウンロードの記録のうち、宣言したデータセットと名前が同じもの（名前、URL またはパス、チェックサム、件数、列）", "prepared_dataset", name="diabetes")
variable("C03", "downloadedFileColumnChecksums", "List String", "ダウンロードしたファイルの、列ごとの値のチェックサム", "file_column_checksums", path="outputs/data/diabetes.tab.txt")

call_record("C04", "loadCall", LOAD, "読み込み")
variable("C04", "loadedFileChecksum", "String", "読み込みの関数が呼ばれた時点での、渡されたファイルのチェックサム", "observed_value", function=LOAD, keys=["files", "fname", "sha256"])
variable("C04", "loadedShape", "List ℕ", "読み込みの関数が返した表の、件数と列数", "observed_value", function=LOAD, keys=["returned", 0, "shape"])
variable("C04", "loadedColumnChecksums", "List String", "読み込みの関数が返した表の、列ごとの値のチェックサム", "observed_value", function=LOAD, keys=["returned", 0, "columnSha256s"])
variable("C04", "observedFeatureColumns", "List String", "読み込んだ表の列のうち、分割の関数に説明変数として渡された列の名前", "observed_column_names",
         dataset="diabetes", loader=LOAD, consumer=SPLIT, arrays=["arrays[0]"])
variable("C04", "observedTargetColumn", "String", "読み込んだ表の列のうち、分割の関数に目的変数として渡された列の名前", "observed_column_names",
         dataset="diabetes", loader=LOAD, consumer=SPLIT, arrays=["arrays[1]"], single=True)

SPLIT_INPUT = {"source_function": SPLIT, "source_arrays": ["arrays[0]", "arrays[1]"]}
call_record("C05", "splitCall", SPLIT, "分割")
variable("C05", "splitInputColumnChecksums", "List String", "分割の関数に渡された説明変数と目的変数の、列ごとの値のチェックサム", "observed_list",
         function=SPLIT, paths=[["arrays", "arrays[0]", "columnSha256s"], ["arrays", "arrays[1]", "columnSha256s"]])
variable("C05", "splitInputSampleCount", "ℕ", "分割の関数に渡されたデータの件数", "observed_value", function=SPLIT, keys=["arrays", "arrays[0]", "shape", 0])
variable("C05", "observedTrainIndex", "List ℕ", "分割の関数が返した訓練データの行が、分割に渡された行の何番目か（渡された行に無ければ、渡された件数）", "observed_row_indexes",
         **SPLIT_INPUT, target_function=SPLIT, target_returned=[0, 2])
variable("C05", "observedTestIndex", "List ℕ", "分割の関数が返したテストデータの行が、分割に渡された行の何番目か（渡された行に無ければ、渡された件数）", "observed_row_indexes",
         **SPLIT_INPUT, target_function=SPLIT, target_returned=[1, 3])
variable("C05", "splitSeed", "String", "分割の関数に渡されたシード（random_state）", "observed_setting", function=SPLIT, setting="random_state")
variable("C05", "splitRandomGenerators", "List String", "分割の関数の呼び出しの間に使われた、乱数生成器の名前（ライブラリの生成器の型の名前）", "observed_value",
         function=SPLIT, keys=["randomGenerators"])
variable("C05", "splitTrainChecksums", "List String", "分割の関数が返した訓練データの、説明変数と目的変数のチェックサム", "observed_values",
         function=SPLIT, paths=[["returned", 0, "sha256"], ["returned", 2, "sha256"]])
variable("C05", "splitTestFeatureChecksum", "String", "分割の関数が返したテストデータの、説明変数のチェックサム", "observed_value", function=SPLIT, keys=["returned", 1, "sha256"])
variable("C05", "splitTestTargetChecksum", "String", "分割の関数が返したテストデータの、目的変数のチェックサム", "observed_value", function=SPLIT, keys=["returned", 3, "sha256"])

call_record("C06", "fitCall", FIT, "学習")
variable("C06", "fitModel", "Model", "学習の関数に渡されたモデルの、名前と設定値。名前は、記録したメソッドの名前から、メソッドの部分を除いたもの", "observed_model", function=FIT)
variable("C06", "fitInputChecksums", "List String", "学習の関数に渡された、説明変数と目的変数のチェックサム", "observed_values",
         function=FIT, paths=[["arrays", "X", "sha256"], ["arrays", "y", "sha256"]])
variable("C06", "fitInputIndex", "List ℕ", "学習の関数に渡された行が、分割に渡された行の何番目か（渡された行に無ければ、渡された件数）", "observed_row_indexes",
         **SPLIT_INPUT, target_function=FIT, target_arrays=["X", "y"])
variable("C06", "fittedModelChecksum", "String", "学習の関数が終わった時点での、モデルの属性のチェックサム", "observed_value", function=FIT, keys=["modelStateAfter"])

call_record("C07", "predictCall", PREDICT, "推論")
variable("C07", "predictModelChecksum", "String", "推論の関数が呼ばれた時点での、モデルの属性のチェックサム", "observed_value", function=PREDICT, keys=["modelStateBefore"])
variable("C07", "predictInputChecksum", "String", "推論の関数に渡された、説明変数のチェックサム", "observed_value", function=PREDICT, keys=["arrays", "X", "sha256"])
variable("C07", "predictInputColumnChecksums", "List String", "推論の関数に渡された説明変数の、列ごとの値のチェックサム", "observed_value",
         function=PREDICT, keys=["arrays", "X", "columnSha256s"])
variable("C07", "predictOutputChecksum", "String", "推論の関数が返した予測値のチェックサム", "observed_value", function=PREDICT, keys=["returned", 0, "sha256"])

call_record("C08", "metricCall", METRIC, "評価指標")
variable("C08", "metricPredictionChecksum", "String", "評価指標の関数に渡された、予測値のチェックサム", "observed_value", function=METRIC, keys=["arrays", "y_pred", "sha256"])
variable("C08", "metricTargetChecksum", "String", "評価指標の関数に渡された、目的変数のチェックサム", "observed_value", function=METRIC, keys=["arrays", "y_true", "sha256"])
variable("C08", "metricTargetSampleCount", "ℕ", "評価指標の関数に渡された、目的変数の件数", "observed_value", function=METRIC, keys=["arrays", "y_true", "shape", 0])
variable("C08", "metricPredictionSampleCount", "ℕ", "評価指標の関数に渡された、予測値の件数", "observed_value", function=METRIC, keys=["arrays", "y_pred", "shape", 0])
variable("C08", "verifiedTestMse", "ℚ", "評価指標の関数が返した値（MSE）", "observed_value", function=METRIC, keys=["returned", "value"])
variable("C08", "outputTestMse", "ℚ", "実験コードが出力した MSE", "experiment_output", key="testMse")

variable("C09", "observedEnvironment", "Environment", "実験を実行した計算機の OS、CPU、メモリ、GPU、台数（実験のプロセスの外で測ったもの）", "artifact_json", path="environment.json")
variable("C09", "configuredParallelism", "Parallelism", "実験のプロセスの起動時に渡した並列数", "artifact_json", path="usage.json", keys=["configured"])
variable("C09", "sampledUsage", "SampledUsage", "実験のプロセスの実行中に測った、メモリ使用量、スレッド数、プロセス数、GPU を使うプロセスの数の最大", "artifact_json", path="usage.json", keys=["sampled"])
variable("C09", "finalMaxMemoryMebibytes", "ℕ", "実験のプロセスの終了時に OS が報告した、最大のメモリ使用量（MiB、切り上げ）", "artifact_json", path="usage.json", keys=["final", "maxMemoryMebibytes"])

variable("C10", "observedLanguage", "String", "実験を実行した言語の処理系と版", "artifact_json", path="code.json", keys=["language"])
variable("C10", "observedDependencies", "List (String × String)", "実験を実行した環境に入っていたライブラリの名前と版", "artifact_json", path="code.json", keys=["dependencies"])
variable("C10", "observedSetupCommand", "List String", "実験の前に実行した、環境を作るコマンド", "artifact_json", path="code.json", keys=["setupCommand"])
variable("C10", "observedCommand", "List String", "実行した実験のコマンド", "artifact_json", path="code.json", keys=["command"])
variable("C10", "observedEnvironmentVariables", "List (String × String)", "実験のプロセスに渡した環境変数", "artifact_json", path="code.json", keys=["environmentVariables"])

LETTERS = {"C03.value": "X", "C10.value": "K"}
tree = {}

# ---- 共通の補題 ----
G = "共通の補題"
tree["L01"] = [
    actual("L01", G, "artifact に記録された commit は、workflow ファイルが checkout した commit である。", "CommitRecordIsActual"),
    read("L01", G),
    rule("L01", G, "対象の commit と、検証される commit が一致する。", "(targetCommit verifiedCommit : String)",
         "verifiedCommit = targetCommit", declared={"targetCommit": "L01.value"}),
    rule("L01", G, "宣言は、実験の run が始まる前の commit に含まれている。",
         "(declarationChecksumAtExperimentRunCommit declarationChecksumAtVerification : String)",
         "declarationChecksumAtVerification = declarationChecksumAtExperimentRunCommit"),
]
by_id[tree["L01"][1]]["explanation"] = "検証される commit は、artifact から読み取った値である。"
identifier = f"R{next(counter):02d}"
tree["L01"].append(claim(identifier, "L01", G, "実験コードは、記録の処理に干渉していない。",
                         f"abbrev {identifier} : Prop := ExperimentCodeDoesNotInterfereWithRecording",
                         kind="axiom", axiom_kind=UNVERIFIABLE, unverifiable=NO_VERIFIER, verifier="検証器なし"))
derive("L01", None, G, None, None, "共通の補題。" + "、".join(tree["L01"]) + " が、すべて成り立つ。", tree["L01"], LETTERS, generic=False)

# ---- C03 データセットのダウンロード ----
G = "データセットのダウンロード"
D = "(declaredDataset : DeclaredDataset) (downloaded : Dataset)"
X = {"declaredDataset": "C03.value"}
tree["C03"] = [
    claim(f"R{next(counter):02d}", "C03", G, "Lean が取り込んだスキーマは、workflow ファイルが、引用するリポジトリの、指定した commit で取り出したものである。",
          None, definitions=CITED_SCHEMA, kind="axiom", axiom_kind=AIRAS, declared=X, verifier=VERIFIER[AIRAS]),
    rule("C03", G, "宣言したデータセット（名前、URL、チェックサム、件数、列）は、引用するリポジトリの、指定した commit が使用したデータセットと一致する。",
         "(declaredDataset : DeclaredDataset)",
         "citedValueOfClaim declaredDataset.source.claim declaredDataset.source.variableName = some declaredDataset.dataset",
         declared=X, definitions=CITED_VALUE, tactic="native_decide"),
    actual("C03", G, "artifact に記録されたダウンロードの値（URL またはパス、ファイルのチェックサム、件数、列）は、実験の前に実際にダウンロードしたファイルのものである（プロセスの外で測る）。", "DownloadRecordIsActual"),
    read("C03", G),
    rule("C03", G, "検証される URL またはパスは、宣言と一致する。", D, "downloaded.location = declaredDataset.dataset.location", declared=X),
    rule("C03", G, "検証されるチェックサムは、宣言と一致する。", D, "downloaded.checksum = declaredDataset.dataset.checksum", declared=X),
    rule("C03", G, "検証される件数と列は、宣言と一致する。", D,
         "downloaded.sampleCount = declaredDataset.dataset.sampleCount ∧ downloaded.columns = declaredDataset.dataset.columns", declared=X),
]
fetched = by_id[tree["C03"][0]]
fetched["proposition"] = f"abbrev {fetched['id']} (declaredDataset : DeclaredDataset) : Prop :=\n  CitedSchemaIsFromCommit declaredDataset.source citedSchema"

# ---- C04 データセットの読み込み ----
G = "データセットの読み込み"
tree["C04"] = [
    actual("C04", G, "artifact に記録された読み込みの値（関数の名前、引数、読み込んだファイルのチェックサム、読み込んだ表の件数、列数、値）は、実際の実験で使われたものである（プロセスの中で記録する）。",
           "LoadRecordIsActual"),
    read("C04", G),
    *specified("C04", G, "読み込み", "読み込みの方法", "declaredLoad", "Load", "C04.value"),
    same_call("C04", G, "declaredLoad", "Load", "C04.value", "loadCall"),
    rule("C04", G, "検証される、読み込んだファイルのチェックサムは、受け取るデータセットのチェックサムと一致する。",
         "(receivedDataset : Dataset) (loadedFileChecksum : String)", "loadedFileChecksum = receivedDataset.checksum",
         received={"receivedDataset": "downloaded"}),
    rule("C04", G, "検証される、読み込んだ表の件数と列数は、受け取るデータセットの件数と列数と一致する。",
         "(receivedDataset : Dataset) (loadedShape : List ℕ)", "loadedShape = [receivedDataset.sampleCount, receivedDataset.columns.length]",
         received={"receivedDataset": "downloaded"}),
    rule("C04", G, "検証される、読み込んだ表の、列ごとの値のチェックサムは、検証される、ダウンロードしたファイルの、列ごとの値のチェックサムと一致する。",
         "(downloadedFileColumnChecksums loadedColumnChecksums : List String)", "loadedColumnChecksums = downloadedFileColumnChecksums"),
    rule("C04", G, "検証される説明変数の列は、宣言と一致する。検証される目的変数の列は、宣言と一致する。",
         "(declaredLoad : Load) (observedFeatureColumns : List String) (observedTargetColumn : String)",
         "observedFeatureColumns = declaredLoad.featureColumns ∧ observedTargetColumn = declaredLoad.targetColumn", declared={"declaredLoad": "C04.value"}),
]

# ---- C05 データセットの分割 ----
G = "データセットの分割"
tree["C05"] = [
    actual("C05", G, "artifact に記録された分割の値（関数の名前、引数、渡されたデータ、返したデータ、渡されたシード、使われた乱数生成器の名前）は、実際の実験で使われたものである（プロセスの中で記録する）。",
           "SplitRecordIsActual"),
    read("C05", G),
    *specified("C05", G, "分割", "分割の方法", "declaredSplit", "Split", "C05.value"),
    same_call("C05", G, "declaredSplit", "Split", "C05.value", "splitCall"),
    rule("C05", G, "検証される、分割に渡されたデータの、列ごとの値のチェックサムは、受け取るデータの、列ごとの値のチェックサムと、同じものから成る。",
         "(receivedColumns splitInputColumnChecksums : List String)", both("splitInputColumnChecksums", "receivedColumns", "column"),
         received={"receivedColumns": "loadedColumnChecksums"}),
    rule("C05", G, "検証される、訓練データとテストデータの行の番号は、どれも、検証される、分割に渡された件数より小さい。",
         "(splitInputSampleCount : ℕ) (observedTrainIndex observedTestIndex : List ℕ)",
         "∀ index ∈ observedTrainIndex ++ observedTestIndex, index < splitInputSampleCount"),
    rule("C05", G, "検証される、訓練データの行の番号と、テストデータの行の番号は、重ならない。", "(observedTrainIndex observedTestIndex : List ℕ)",
         "Disjoint observedTrainIndex.toFinset observedTestIndex.toFinset"),
    rule("C05", G, "検証される、訓練データの行の番号と、テストデータの行の番号を合わせると、0 から、分割に渡された件数の手前までの番号の全部になる。",
         "(splitInputSampleCount : ℕ) (observedTrainIndex observedTestIndex : List ℕ)",
         "observedTrainIndex.toFinset ∪ observedTestIndex.toFinset = Finset.range splitInputSampleCount"),
    rule("C05", G, "検証される、テストデータの件数は、検証される、分割に渡された件数に、宣言した割合を掛けて、端数を切り上げた数である。",
         "(declaredSplit : Split) (splitInputSampleCount : ℕ) (observedTestIndex : List ℕ)",
         "(observedTestIndex.length : ℚ) - 1 < declaredSplit.testFraction * splitInputSampleCount ∧\n"
         "  declaredSplit.testFraction * splitInputSampleCount ≤ observedTestIndex.length", declared={"declaredSplit": "C05.value"}),
    claim(f"R{next(counter):02d}", "C05", G, "agent は、テストデータの中身を閲覧していない。", None, kind="axiom", axiom_kind=UNVERIFIABLE,
          unverifiable=NO_AGENT_LOG_VERIFIER, verifier="Agentのログを検証する（検証器が無い）"),
    rule("C05", G, "検証されるシードは、宣言と一致する。", "(declaredSplit : Split) (splitSeed : String)", "splitSeed = declaredSplit.seed",
         declared={"declaredSplit": "C05.value"}),
    rule("C05", G, "検証される乱数生成器（ライブラリの生成器の名前）は、宣言と一致する。", "(declaredSplit : Split) (splitRandomGenerators : List String)",
         "splitRandomGenerators = [declaredSplit.randomGenerator]", declared={"declaredSplit": "C05.value"}),
]
agent = by_id[tree["C05"][10]]
assert agent["explanation"].startswith("agent は"), agent
agent["proposition"] = f"abbrev {agent['id']} : Prop := AgentDidNotViewTestData"

# ---- C06 学習・フィッティング ----
G = "学習・フィッティング"
tree["C06"] = [
    actual("C06", G, "artifact に記録された学習の値（関数の名前、引数（設定値）、渡されたモデル、渡されたデータ）は、実際の実験で使われたものである（プロセスの中で記録する）。",
           "FitRecordIsActual"),
    read("C06", G),
    *specified("C06", G, "学習", "学習の方法", "declaredFit", "Fit", "C06.value"),
    same_call("C06", G, "declaredFit", "Fit", "C06.value", "fitCall", settings=True),
    rule("C06", G, "検証される、学習に渡されたモデルは、宣言したモデルと一致する。", "(declaredModel fitModel : Model)", "fitModel = declaredModel",
         declared={"declaredModel": "C06.model"}),
    rule("C06", G, "検証される、学習に渡されたデータのチェックサムは、受け取るデータのチェックサムと一致する。", "(receivedData fitInputChecksums : List String)",
         "fitInputChecksums = receivedData", received={"receivedData": "splitTrainChecksums"}),
    rule("C06", G, "検証される、学習に渡された行の番号と、テストデータの行の番号は、重ならない。",
         "(fitInputIndex observedTestIndex : List ℕ)", "Disjoint fitInputIndex.toFinset observedTestIndex.toFinset"),
]

# ---- C07 推論・予測 ----
G = "推論・予測"
tree["C07"] = [
    actual("C07", G, "artifact に記録された推論の値（関数の名前、引数（設定値）、渡されたモデル、渡されたデータ、返した予測値）は、実際の実験で使われたものである（プロセスの中で記録する）。",
           "PredictRecordIsActual"),
    read("C07", G),
    *specified("C07", G, "推論", "推論の方法", "declaredPredict", "Predict", "C07.value"),
    same_call("C07", G, "declaredPredict", "Predict", "C07.value", "predictCall", settings=True),
    rule("C07", G, "検証される、推論に渡されたモデルのチェックサムは、受け取るモデルのチェックサムと一致する。", "(receivedModel predictModelChecksum : String)",
         "predictModelChecksum = receivedModel", received={"receivedModel": "fittedModelChecksum"}),
    rule("C07", G, "検証される、推論に渡されたデータのチェックサムは、受け取るデータのチェックサムと一致する。", "(receivedData predictInputChecksum : String)",
         "predictInputChecksum = receivedData", received={"receivedData": "splitTestFeatureChecksum"}),
    rule("C07", G, "検証される、分割が返したテストデータの目的変数のチェックサムは、検証される、推論に渡された説明変数の、列ごとの値のチェックサムの中に無い。",
         "(splitTestTargetChecksum : String) (predictInputColumnChecksums : List String)", "splitTestTargetChecksum ∉ predictInputColumnChecksums"),
]

# ---- C08 評価指標の計算 ----
G = "評価指標の計算"
tree["C08"] = [
    actual("C08", G, "artifact に記録された評価指標の値（関数の名前、引数（設定値）、渡された予測値、渡された目的変数、返した値）は、実際の実験で使われたものである（プロセスの中で記録する）。",
           "MetricRecordIsActual"),
    read("C08", G),
    *specified("C08", G, "評価指標", "評価指標の計算の方法", "declaredMetric", "Metric", "C08.value"),
    same_call("C08", G, "declaredMetric", "Metric", "C08.value", "metricCall", settings=True),
    rule("C08", G, "検証される、評価指標の計算に渡された予測値のチェックサムは、受け取る予測値のチェックサムと一致する。", "(receivedPrediction metricPredictionChecksum : String)",
         "metricPredictionChecksum = receivedPrediction", received={"receivedPrediction": "predictOutputChecksum"}),
    rule("C08", G, "検証される、評価指標の計算に渡された目的変数のチェックサムは、受け取る正解のチェックサムと一致する。", "(receivedTarget metricTargetChecksum : String)",
         "metricTargetChecksum = receivedTarget", received={"receivedTarget": "splitTestTargetChecksum"}),
    rule("C08", G, "検証される、評価指標の計算に渡された目的変数の件数は、検証される、渡された予測値の件数と一致する。",
         "(metricTargetSampleCount metricPredictionSampleCount : ℕ)", "metricTargetSampleCount = metricPredictionSampleCount"),
    rule("C08", G, "検証される MSE は、実験コードが出力した MSE と一致する。", "(verifiedTestMse outputTestMse : ℚ)", "verifiedTestMse = outputTestMse"),
]

# ---- C09 ハードウェア・OS ----
G = "ハードウェア・OS"
tree["C09"] = [
    actual("C09", G, "artifact に記録された計算機の値（OS の名前と版、カーネルの版、CPU と GPU のデバイス名、コア数、スレッド数、メモリの容量、台数）は、実際の実験に使われた計算機のものである（プロセスの外で測る）。",
           "MachineRecordIsActual"),
    actual("C09", G, "artifact に記録された並列数（スレッド数、プロセス数、使う GPU の数）は、実際の実験のプロセスに渡されたものである（起動時に渡す）。", "ParallelismRecordIsActual"),
    actual("C09", G, "artifact に記録された実行中の値（スレッド数、プロセス数、GPU を使うプロセスの数、メモリ使用量）は、実際の実験のプロセスのものである（実行中に測る）。", "SampledUsageRecordIsActual"),
    actual("C09", G, "artifact に記録された終了時のメモリ使用量は、実際の実験のプロセスのものである（終了時に測る）。", "FinalMemoryRecordIsActual"),
    read("C09", G),
    rule("C09", G, "検証される計算機の値は、宣言と一致する。", "(declaredHardwareAndOs : HardwareAndOs) (observedEnvironment : Environment)",
         "observedEnvironment = declaredHardwareAndOs.environment", declared={"declaredHardwareAndOs": "C09.value"}),
    rule("C09", G, "検証される並列数は、宣言と一致する。", "(declaredHardwareAndOs : HardwareAndOs) (configuredParallelism : Parallelism)",
         "configuredParallelism = declaredHardwareAndOs.parallelism", declared={"declaredHardwareAndOs": "C09.value"}),
    rule("C09", G, "検証される実行中のスレッド数は、検証される並列数の、スレッド数とプロセス数の積以下である。\n- 実行中のプロセス数は、並列数のプロセス数以下である\n- 実行中の GPU を使うプロセスの数は、並列数の GPU の数以下である",
         "(sampledUsage : SampledUsage) (configuredParallelism : Parallelism)",
         "sampledUsage.peakThreadCount ≤ configuredParallelism.threadCount * configuredParallelism.processCount ∧\n"
         "  sampledUsage.peakProcessCount ≤ configuredParallelism.processCount ∧\n"
         "  sampledUsage.peakGpuProcessCount ≤ configuredParallelism.gpuCount"),
    rule("C09", G, "検証される実行中のメモリ使用量は、検証される終了時のメモリ使用量を超えない。", "(sampledUsage : SampledUsage) (finalMaxMemoryMebibytes : ℕ)",
         "sampledUsage.peakMemoryMebibytes ≤ finalMaxMemoryMebibytes"),
    rule("C09", G, "検証される終了時のメモリ使用量は、宣言した上限以下である。", "(declaredHardwareAndOs : HardwareAndOs) (finalMaxMemoryMebibytes : ℕ)",
         "finalMaxMemoryMebibytes ≤ declaredHardwareAndOs.memoryUsageLimitMebibytes", declared={"declaredHardwareAndOs": "C09.value"}),
]

# ---- C10 コード・依存ライブラリ ----
G = "コード・依存ライブラリ"
tree["C10"] = [
    actual("C10", G, "artifact に記録された言語と依存ライブラリの値（言語、ランタイムの版、依存ライブラリの名前と版）は、実際の実験に使われたものである（プロセスの外で測る）。",
           "LanguageAndDependenciesRecordIsActual"),
    actual("C10", G, "artifact に記録された実行の値（実行コマンド、引数、設定）は、実際の実験のプロセスの起動に使われたものである（起動時に渡す）。", "ExecutionRecordIsActual"),
    read("C10", G),
    rule("C10", G, "検証される言語と依存ライブラリの値は、宣言と一致する。", "(declaredCode : Code) (observedLanguage : String) (observedDependencies : List (String × String))",
         "observedLanguage = declaredCode.language ∧ observedDependencies = declaredCode.dependencies", declared={"declaredCode": "C10.value"}),
    rule("C10", G, "検証される実行の値は、宣言と一致する。",
         "(declaredCode : Code) (observedSetupCommand observedCommand : List String)\n    (observedEnvironmentVariables : List (String × String))",
         "observedSetupCommand = declaredCode.setupCommand ∧ observedCommand = declaredCode.command ∧\n"
         "  observedEnvironmentVariables = declaredCode.environmentVariables", declared={"declaredCode": "C10.value"}),
]

# ---- C（定義する言葉に、値を入れたもの）----
call = lambda function, arguments, step: (f"{function}（" + ("引数は " + "、".join(f"{name}={value}" for name, value in arguments) if arguments else "引数は無い")
                                          + f"。仕様 S は「{SPECIFICATION[step]}」）")
# (定義の名前, 定義する言葉（変数のまま）, 定義の変数に入れるもの, 変数ごとの値の説明（宣言に書いてあるものと、前の工程で検証される値だけ）)
WORDS = {
    "C03": ("DownloadsDataset", "データセット X をダウンロードする", {},
            {"X": f"リポジトリ {PAPER_REPOSITORY}（commit {PAPER_COMMIT[:7]}、claim {PAPER_CLAIM}）が使用した、URL が {URL}、チェックサムが {CHECKSUM} のデータセット"}),
    "C04": ("LoadsDataset", "データセット X を、関数 F で読み込む", {"downloaded": "X", "C04.value": "F"},
            {"X": "検証される、ダウンロードしたデータセット", "F": call(LOAD, [("skiprows", "1")], "load")}),
    "C05": ("SplitsDataset", "データセット X を、関数 F で分割する", {"loadedColumnChecksums": "X", "C05.value": "F"},
            {"X": "検証される、読み込んだ表", "F": call(SPLIT, [("test_size", "0.2"), ("random_state", "0")], "split")}),
    "C06": ("FitsModel", "モデル M を、データ D で、関数 F で学習する", {"C06.model": "M", "splitTrainChecksums": "D", "C06.value": "F"},
            {"M": "sklearn.linear_model.LinearRegression（設定値は " + "、".join(f"{name}={value}" for name, value in FIT_PARAMETERS) + "）",
             "D": "検証される、分割が返した訓練データ", "F": call(FIT, [], "fit")}),
    "C07": ("PredictsWithModel", "モデル M で、データ D を、関数 F で推論する",
            {"fittedModelChecksum": "M", "splitTestFeatureChecksum": "D", "C07.value": "F"},
            {"M": "検証される、学習が終わった時点のモデル", "D": "検証される、分割が返したテストデータの説明変数", "F": call(PREDICT, [], "predict")}),
    "C08": ("ComputesMetric", "予測値 P と正解 Y から、評価指標を、関数 F で計算する",
            {"predictOutputChecksum": "P", "splitTestTargetChecksum": "Y", "C08.value": "F"},
            {"P": "検証される、推論が返した予測値", "Y": "検証される、分割が返したテストデータの目的変数", "F": call(METRIC, [], "metric")}),
    "C09": ("UsesEnvironment", "計算環境 E を使用する", {"C09.value": "E"},
            {"E": f"{E['osName']} {E['osVersion']}、カーネル {E['kernelRelease']}、{E['cpuModel']}、論理 CPU {E['logicalCpuCount']}、メモリ {E['memoryGibibytes']} GiB、{E['nodeCount']} 台"}),
    "C10": ("UsesCode", "コードと依存ライブラリ K を使用する", {},
            {"K": f"CPython 3.13.3、依存ライブラリ {len(DEPENDENCIES)} 個"}),
}
for identifier, (word, sentence, letters, described) in WORDS.items():
    premises = ["L01"] + tree[identifier]
    group = by_id[tree[identifier][0]]["group"]
    mapping = {"C03.value": "X"} | letters | {"C10.value": "K"}
    concrete = sentence + "（" + "。".join(f"{letter} = {value}" for letter, value in described.items()) + "）"
    derive(identifier, "C01", group, word, sentence, concrete, premises, mapping)
    assert set(by_id[identifier]["word"]["variables"]) == set(described), (identifier, by_id[identifier]["word"]["variables"])
    by_id[identifier]["explanation"] = f"{concrete}。\n- 共通の補題（L01）と、{tree[identifier][0]}〜{tree[identifier][-1]} が、すべて成り立つ"

nodes = list(WORDS)
derive("C01", None, "メインの claim", None, None, "、".join(nodes) + " が、すべて成り立つ。検証される MSE は、3400 を下回る。",
       nodes, LETTERS, generic=False, main=True, comparison="verifiedTestMse < 3400", extra_arguments=[("verifiedTestMse", "ℚ")])

order = tree["L01"] + ["L01"] + [name for node in nodes for name in tree[node] + [node]] + ["C01"]
assert sorted(order) == sorted(by_id), set(by_id) ^ set(order)
position = {name: n for n, name in enumerate(order)}
claims.sort(key=lambda entry: position[entry["id"]])
for entry in claims:  # ツリーでの親: R は自分の C（または L01）、C と L01 は C01
    if entry["id"] == "L01":
        entry["parent"] = "C01"
record = {
    "instruction": f"論文「{PAPER_TITLE}」が使用したデータセットに線形回帰モデルを当てはめ、テストデータに対する MSE が 3400 を下回るかを調べる",
    "main_claim": "C01",
    "preamble": PREAMBLE,
    "declarations": declarations,
    "lean_order": order,
    "claims": claims, "variables": variables, "axioms": ["propext", "Classical.choice", "Quot.sound"],
}
(REPOSITORY / "formal" / "claims.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
kinds = {}
for entry in claims:
    kinds[entry.get("axiom_kind") or entry["kind"] or "lean"] = kinds.get(entry.get("axiom_kind") or entry["kind"] or "lean", 0) + 1
print(len(claims), "claims", len(variables), "variables", kinds)
