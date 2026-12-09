"""論文 4（NN）の ver2 の、formal/claims.json と formal/execution.json を書き出す（手で JSON に Lean を書かないための道具）。

  python3 build_claims_v11.py <リポジトリ> <実行する commit の番号> <宣言する計算環境の JSON（試運転の run-output/environment.json）>

行は、2026-12-01 時点の「ML研究の信頼性条件」の表に合わせる。ver1（build_claims_v10.py）から変えた所:
  仕様 S は、テンプレート（構成、インターフェース、振る舞い）の形で、specifications に書く
  「仕様 S は、すべて定義している」は、仕様 S の検査の結果で判定する
  「実験コードは、仕様 S のとおりに書かれている」は、LLM as a judge で判定する（入出力の検証と、計算グラフの比較は、今は入れない）
  「実験コードは、記録の処理に干渉していない」は、書き込みの検証（OS の観測）で判定する
  「agent は、テストデータの中身を閲覧していない」は、Agent のログの照合で判定する
  artifact からの読み取りは、digest の照合（Lean が比べる）と、読むこと・Lean の値に直すこと（公理。AIRAS の仕組み）に分ける
  書き込みの検証の行は、属する小分類に置く（プロセスの中の記録を使う C04〜C10。実験の出力は C10）。共通の補題は、commit だけ
"""
import json
import re
import sys
from pathlib import Path

REPOSITORY, COMMIT = Path(sys.argv[1]), sys.argv[2]
ENVIRONMENT = json.loads(Path(sys.argv[3]).read_text())

LOAD, PREPROCESS, INITIALIZE = "mnist_mlp.load_dataset", "mnist_mlp.preprocess_images", "mnist_mlp.initialize_model"
FIT, PREDICT, METRIC = "mnist_mlp.train_model", "mnist_mlp.predict_labels", "mnist_mlp.compute_accuracy"
URL = "https://storage.googleapis.com/tensorflow/tf-keras-datasets/mnist.npz"
CHECKSUM = "731c5ac602752760c8e48fbffcf8c3b850d9dc2a2aedcf2cc48468fc17b673d1"
DATA_PATH = "outputs/data/mnist.npz"
# 項目（ファイルの中の配列）: 名前、型、件数、1 件の形
FIELDS = [("x_test", "uint8", 10000, [28, 28]), ("x_train", "uint8", 60000, [28, 28]), ("y_test", "uint8", 10000, []), ("y_train", "uint8", 60000, [])]
KEYS = ["x_train", "y_train", "x_test", "y_test"]  # 読み込みの関数が返す順
MODEL_NAME = "torch.nn.modules.container.Sequential"
LAYERS = [("0", "Linear(in_features=784, out_features=128, bias=True)"), ("1", "ReLU()"),
          ("2", "Linear(in_features=128, out_features=10, bias=True)")]
FIT_ARGUMENTS = [("epochs", "3"), ("batch_size", "64"), ("learning_rate", "0.1"), ("seed", "0")]
SEED_CALLS = [("torch.manual_seed", "0")]
OPTIMIZER_NAME = "torch.optim.sgd.SGD"
OPTIMIZER_SETTINGS = [("dampening", "0"), ("differentiable", "False"), ("foreach", "None"), ("fused", "None"), ("lr", "0.1"), ("maximize", "False"),
                      ("momentum", "0"), ("nesterov", "False"), ("weight_decay", "0")]
LOSS_FUNCTION = "torch.nn.modules.loss.CrossEntropyLoss"
RANDOM_GENERATOR = "torch.default_generator"
THRESHOLD = (97, 100)
DEPENDENCIES = [("filelock", "4.3.1"), ("fsspec", "2026.9.0"), ("jinja2", "3.1.6"), ("markupsafe", "3.0.4"), ("mpmath", "1.3.0"),
                ("networkx", "3.7"), ("numpy", "2.5.5"), ("setuptools", "84.2.1"), ("sympy", "1.14.0"), ("torch", "2.15.0+cpu"),
                ("typing_extensions", "4.16.0")]
SETUP_COMMAND = ["uv", "sync", "--frozen", "--python", "3.13.3"]
COMMAND = [".venv/bin/python", "src/run_experiment.py"]
ENVIRONMENT_VARIABLES = [("CUDA_VISIBLE_DEVICES", ""), ("MKL_NUM_THREADS", "1"), ("OMP_NUM_THREADS", "1"), ("OPENBLAS_NUM_THREADS", "1")]
MEMORY_USAGE_LIMIT_MEBIBYTES = 4096

AIRAS, UNVERIFIABLE = "airas", "unverifiable"
VERIFIER = {AIRAS: "公理（AIRAS の仕組み）"}
NO_SOURCE_VERIFIER = "文献が示すファイルを特定する検証器が無い"
# LLM as a judge に使う LLM
JUDGE_MODEL = "rikyu/glm-5.3"
# artifact に入れるファイルと、そのファイルに書いてよい関数（書き込みの検証）
OUTPUT_FILE, OUTPUT_WRITERS = "results/metrics.json", ["run_experiment.main"]
RECORD_FILE, RECORD_WRITERS = "run-output/observed_calls.json", ["sitecustomize.<lambda>"]
# 仕様 S（対象ごと）: Lean での名前、実験コードの関数、振る舞いの説明
CODE_PATH = "src/mnist_mlp.py"
SPECIFICATIONS = {
    "load": ("C04", "loadSpec", "load_dataset", "ファイルを numpy.load で開き、名前が x_train、y_train、x_test、y_test の配列を、この順に返す"),
    "preprocess": ("C05", "preprocessSpec", "preprocess_images", "画像ごとに 1 行に並べ、画素の値を 255 で割り、numpy.ndarray.astype で 32 ビットの小数に直す"),
    "initialize": ("C07", "initializeSpec", "initialize_model",
                   "torch.manual_seed でシード 0 を設定した乱数生成器で、層（torch.nn.Linear(784, 128)、torch.nn.ReLU、torch.nn.Linear(128, 10)）を、並びの順に作る"),
    "fit": ("C08", "fitSpec", "train_model",
            "エポックごとに、torch.randperm で行を並べ替えて、64 件ずつのミニバッチに分ける。ミニバッチごとに、モデルを学習モードで適用して "
            "torch.nn.CrossEntropyLoss で損失を計算し、torch.Tensor.backward で勾配を求め、torch.optim.SGD（学習率 1/10）で 1 回更新する。"
            "エポック数は 3、シードは 0（torch.manual_seed で設定する）"),
    "predict": ("C09", "predictSpec", "predict_labels", "モデルを評価モードで適用し、行ごとに、torch.argmax でクラスを選ぶ"),
    "metric": ("C10", "metricSpec", "compute_accuracy", "予測と正解が一致した件数を、件数で割る"),
}
SPECIFICATION_NAME = {step: name for step, (_, name, _, _) in SPECIFICATIONS.items()}
SPECIFICATION = {step: f"{name}（{sentence}）" for step, (_, name, _, sentence) in SPECIFICATIONS.items()}
SPECIFICATION_PREAMBLE = """-- ライブラリの部品。`Library.` の後ろが、ライブラリでの名前。型だけを書き、中身は書かない。
axiom Library.torch.Generator : Type                                   -- 乱数生成器
axiom Library.torch.manual_seed : ℕ → Library.torch.Generator          -- シードを設定した、乱数生成器

/-- 配列。形と、値を行の順に並べたもの。 -/
structure NdArray (Value : Type) where
  shape : List ℕ
  values : List Value

/-- ライブラリの部品。npz のファイルを開き、名前ごとの配列を返す。 -/
axiom Library.numpy.load : ByteArray → String → NdArray UInt8

/-- 構成: 何を使うか。ファイルを開く部品と、配列の名前。 -/
structure LoadConfiguration where
  loadFile : ByteArray → String → NdArray UInt8
  trainImages : String
  trainLabels : String
  testImages : String
  testLabels : String

structure LoadedData where
  trainImages : NdArray UInt8
  trainLabels : NdArray UInt8
  testImages : NdArray UInt8
  testLabels : NdArray UInt8

/-- データセットの範囲。訓練は 60,000 件、テストは 10,000 件。画像は、28 × 28。ラベルは、0 から 9。 -/
def DatasetRange (trainImages trainLabels testImages testLabels : NdArray UInt8) : Prop :=
  trainImages.shape = [60000, 28, 28] ∧ trainLabels.shape = [60000] ∧
  testImages.shape = [10000, 28, 28] ∧ testLabels.shape = [10000] ∧
  ∀ label ∈ trainLabels.values ++ testLabels.values, label ≤ 9

/-- ライブラリの部品。数を、32 ビットの小数に直す。 -/
axiom Library.numpy.ndarray.astype : ℚ → Float32

/-- 構成: 何を使うか。割る数と、型を直す部品。 -/
structure PreprocessConfiguration where
  divisor : ℕ
  convertType : ℚ → Float32

/-- 層。作る働き（パラメータの初期値を決める）と、適用する働きを持つ。 -/
structure Layer where
  create : Library.torch.Generator → List Float32 × Library.torch.Generator   -- 初期値と、乱数を引いた後の生成器
  forward : Bool → List Float32 → List Float32 → List Float32                 -- 学習モードか、パラメータ、入力から、出力

/-- ライブラリの部品。全結合層（入力の数、出力の数）と、ReLU。 -/
axiom Library.torch.nn.Linear (inputCount outputCount : ℕ) : Layer
axiom Library.torch.nn.ReLU : Layer

/-- モデル。層の並びと、層ごとのパラメータ。 -/
structure Model where
  layers : List Layer
  parameters : List (List Float32)

/-- 構成: 何を使うか。層の並び、シードを設定する部品、シード。 -/
structure InitializeConfiguration where
  layers : List Layer
  seedGenerator : ℕ → Library.torch.Generator
  seed : ℕ

/-- 層を、並びの順に作る。前の層が乱数を引いた後の生成器を、次の層に渡す。 -/
def createLayers : List Layer → Library.torch.Generator → List (List Float32)
  | [], _ => []
  | layer :: rest, generator =>
      let (parameters, nextGenerator) := layer.create generator
      parameters :: createLayers rest nextGenerator

/-- 損失関数。ミニバッチの出力と、ラベルから、損失。 -/
abbrev LossFunction := List (List Float32) → List ℕ → Float32

/-- 勾配の計算。損失（パラメータの関数）と、今のパラメータから、勾配。 -/
abbrev Gradient := (List (List Float32) → Float32) → List (List Float32) → List (List Float32)

/-- 最適化手法。今のパラメータと、勾配から、1 回更新した後のパラメータ。 -/
abbrev Optimizer := List (List Float32) → List (List Float32) → List (List Float32)

/-- ライブラリの部品。 -/
axiom Library.torch.nn.CrossEntropyLoss : LossFunction
axiom Library.torch.Tensor.backward : Gradient
axiom Library.torch.optim.SGD (learningRate : ℚ) : Optimizer
axiom Library.torch.randperm : ℕ → Library.torch.Generator → List ℕ × Library.torch.Generator

/-- 構成: 何を使うか。 -/
structure FitConfiguration where
  optimizer : Optimizer
  gradient : Gradient
  lossFunction : LossFunction
  permutation : ℕ → Library.torch.Generator → List ℕ × Library.torch.Generator
  seedGenerator : ℕ → Library.torch.Generator
  epochCount : ℕ
  batchSize : ℕ
  seed : ℕ

/-- 配列の行。2 次元の配列を、行ごとに分ける。 -/
def NdArray.rows {Value : Type} (array : NdArray Value) : List (List Value) :=
  array.values.toChunks (array.shape.getD 1 1)

/-- モデルの層を、並びの順に適用する。 -/
def applyLayers (training : Bool) : List Layer → List (List Float32) → List Float32 → List Float32
  | layer :: rest, parameters :: restParameters, x =>
      applyLayers training rest restParameters (layer.forward training parameters x)
  | _, _, x => x

/-- エポックごとの、行の順番。前のエポックが乱数を引いた後の生成器を、次のエポックに渡す。 -/
def epochOrders (permutation : ℕ → Library.torch.Generator → List ℕ × Library.torch.Generator) (rowCount : ℕ) :
    ℕ → Library.torch.Generator → List (List ℕ)
  | 0, _ => []
  | epochCount + 1, generator =>
      let (order, nextGenerator) := permutation rowCount generator
      order :: epochOrders permutation rowCount epochCount nextGenerator

/-- ライブラリの部品。最も大きい値の位置。 -/
axiom Library.torch.argmax : List Float32 → ℕ

/-- 構成: 何を使うか。推論のモードと、クラスを選ぶ部品。 -/
structure PredictConfiguration where
  trainingMode : Bool
  selectClass : List Float32 → ℕ"""
SPECIFICATION_LEAN = {
    "loadSpec": """def loadSpec : Specification :=
  { Configuration := LoadConfiguration
    configuration := { loadFile := Library.numpy.load, trainImages := "x_train", trainLabels := "y_train",
                       testImages := "x_test", testLabels := "y_test" }
    Input := ByteArray                               -- ファイルの中身
    Output := LoadedData                             -- 値は、8 ビットの整数
    inputRange := fun c file =>                      -- ファイルの中の、構成の名前の配列が、データセットの範囲にある
      let arrays := c.loadFile file
      DatasetRange (arrays c.trainImages) (arrays c.trainLabels) (arrays c.testImages) (arrays c.testLabels)
    outputRange := fun _ data => DatasetRange data.trainImages data.trainLabels data.testImages data.testLabels
    behavior := some (fun c file =>
      let arrays := c.loadFile file
      { trainImages := arrays c.trainImages, trainLabels := arrays c.trainLabels,
        testImages := arrays c.testImages, testLabels := arrays c.testLabels }) }""",
    "preprocessSpec": """/-- 訓練データにも、テストデータにも、この仕様を使う。 -/
def preprocessSpec : Specification :=
  { Configuration := PreprocessConfiguration
    configuration := { divisor := 255, convertType := Library.numpy.ndarray.astype }
    Input := NdArray UInt8                           -- 画像の配列。値は、8 ビットの整数（0 から 255）
    Output := NdArray Float32                        -- 値は、32 ビットの小数
    inputRange := fun _ images => ∃ count, images.shape = [count, 28, 28]
    outputRange := fun _ features =>
      (∃ count, features.shape = [count, 784]) ∧ ∀ value ∈ features.values, 0 ≤ value ∧ value ≤ 1
    behavior := some (fun c images =>
      { shape := [images.shape.headD 0, images.shape.tail.prod]     -- 画像ごとに、1 行に並べる
        values := images.values.map fun pixel => c.convertType ((pixel.toNat : ℚ) / c.divisor) }) }""",
    "initializeSpec": """def initializeSpec : Specification :=
  { Configuration := InitializeConfiguration
    configuration := { layers := [Library.torch.nn.Linear 784 128, Library.torch.nn.ReLU, Library.torch.nn.Linear 128 10],
                       seedGenerator := Library.torch.manual_seed, seed := 0 }
    Input := Unit                                    -- 入力は、無い
    Output := Model
    inputRange := fun _ _ => True                    -- 範囲は、言わない（明示）
    outputRange := fun _ model => model.parameters.length = model.layers.length
    behavior := some (fun c _ => { layers := c.layers, parameters := createLayers c.layers (c.seedGenerator c.seed) }) }""",
    "fitSpec": """def fitSpec : Specification :=
  { Configuration := FitConfiguration
    configuration := { optimizer := Library.torch.optim.SGD (1 / 10), gradient := Library.torch.Tensor.backward,
                       lossFunction := Library.torch.nn.CrossEntropyLoss, permutation := Library.torch.randperm,
                       seedGenerator := Library.torch.manual_seed, epochCount := 3, batchSize := 64, seed := 0 }
    Input := Model × NdArray Float32 × NdArray UInt8   -- 学習の前のモデル、訓練の説明変数、訓練のラベル
    Output := Model                                    -- 学習の後のモデル
    inputRange := fun _ (_, features, labels) => ∃ count, features.shape = [count, 784] ∧ labels.shape = [count]
    outputRange := fun _ _ => True
    behavior := some (fun c (initial, features, labels) =>
      let rows := features.rows.zip (labels.values.map (·.toNat))
      -- エポックごとに、行を並べ替えて、バッチの大きさで区切る
      let batches := (epochOrders c.permutation rows.length c.epochCount (c.seedGenerator c.seed)).flatMap
        fun order => (order.filterMap fun n => rows[n]?).toChunks c.batchSize
      -- ミニバッチごとに、モデルを学習モードで適用して損失を計算し、勾配を求め、1 回更新する
      { layers := initial.layers
        parameters := batches.foldl
          (fun parameters batch =>
            c.optimizer parameters (c.gradient
              (fun candidate =>
                c.lossFunction (batch.map fun row => applyLayers true initial.layers candidate row.1) (batch.map (·.2)))
              parameters))
          initial.parameters }) }""",
    "predictSpec": """def predictSpec : Specification :=
  { Configuration := PredictConfiguration
    configuration := { trainingMode := false, selectClass := Library.torch.argmax }
    Input := Model × NdArray Float32                 -- モデルと、説明変数
    Output := List ℕ                                 -- 予測（クラスの番号の並び）
    inputRange := fun _ (_, features) => ∃ count, features.shape = [count, 784]
    outputRange := fun _ predicted => ∀ label ∈ predicted, label ≤ 9
    behavior := some (fun c (model, features) =>
      features.rows.map fun row => c.selectClass (applyLayers c.trainingMode model.layers model.parameters row)) }""",
    "metricSpec": """def metricSpec : Specification :=
  { Configuration := Unit                            -- 構成は、空。何も使わない
    configuration := ()
    Input := List ℕ × List ℕ                         -- 予測と、正解
    Output := ℚ                                      -- 正解率
    inputRange := fun _ (predicted, actual) => predicted.length = actual.length ∧ predicted ≠ []
    outputRange := fun _ accuracy => accuracy ∈ Set.Icc 0 1
    behavior := some (fun _ (predicted, actual) =>
      (List.zipWith (fun p a => if p = a then (1 : ℚ) else 0) predicted actual).sum / predicted.length) }""",
}
# 実行の設定（formal/execution.json）。データの場所は、上の値を入れる
EXECUTION = {
    "setup_command": [
        "uv",
        "sync",
        "--frozen",
        "--python",
        "3.13.3"
    ],
    "command": [
        ".venv/bin/python",
        "src/run_experiment.py"
    ],
    "module_paths": [
        "src"
    ],
    "parallelism": {
        "threadCount": 1,
        "processCount": 1,
        "gpuCount": 0
    },
    "datasets": [
        {
            "name": "mnist",
            "path": "data/mnist.npz",
            "sanity": [
                {
                    "key": "x_test",
                    "shape": [
                        1000,
                        28,
                        28
                    ]
                },
                {
                    "key": "x_train",
                    "shape": [
                        6000,
                        28,
                        28
                    ]
                },
                {
                    "key": "y_train",
                    "shape": [
                        6000
                    ]
                },
                {
                    "key": "y_test",
                    "shape": [
                        1000
                    ]
                }
            ],
            "test_arrays": [
                "x_test",
                "y_test"
            ]
        }
    ],
    "observed_functions": [
        "mnist_mlp.load_dataset",
        "mnist_mlp.preprocess_images",
        "mnist_mlp.initialize_model",
        "mnist_mlp.train_model",
        "mnist_mlp.predict_labels",
        "mnist_mlp.compute_accuracy"
    ],
    "outputs": [
        "results/metrics.json",
        "data/mnist.npz"
    ],
    "mapping_checks": []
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
                          kind="axiom", axiom_kind=AIRAS, verifier=VERIFIER[AIRAS]))
    return rows


def checked(name, lean_type, meaning, verifier, query, /, **args):
    """artifact から読む値ではなく、検証器が出す値。"""
    variables[name] = {"type": lean_type, "meaning": meaning, "verifier": verifier, "query": query, "args": args}


def specified(parent, group, what, step):
    """仕様 S についての行。仕様 S の検査と、LLM as a judge。"""
    name = SPECIFICATION_NAME[step]
    stem = name.removesuffix("Spec")
    check, judgement = f"{stem}SpecificationCheck", f"{stem}MappingJudgement"
    checked(check, "SpecificationCheck", f"{name} の、仕様 S の検査の結果", "仕様 S の検査", "specification_check", name=name)
    checked(judgement, "MappingJudgement", f"{name} と、その実験コードについての、LLM（{JUDGE_MODEL}）の判定", "写像の検証", "mapping_llm_judgement",
            specification=name, model=JUDGE_MODEL)
    return [rule(parent, group, f"{what}の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している。", f"({check} : SpecificationCheck)",
                 f"{check}.built = true ∧ {check}.declarationsOutsideLibrary = [] ∧\n    {check}.namesMissingFromLibrary = []"),
            rule(parent, group, f"LLM（{JUDGE_MODEL}）は、{what}の実験コードが、仕様 S のとおりに書かれていると判定した。",
                 f"({judgement} : MappingJudgement)", f"{judgement}.verdict = \"same\"", kind="llm", verifier="LLM as a judge")]


def writing(parent, group, argument, lean_type, value, output=False):
    """プロセスの中の記録（と、実験の出力）への書き込みについての行。OS の観測の記録を信用する公理と、書き込んだ関数の比較。"""
    identifier = f"R{next(counter):02d}"
    rows = [claim(identifier, parent, group, "artifact に記録された書き込みの値（ファイル、書き込んだ関数）は、実際の実験のプロセスのものである（OS レベルで観測する）。",
                  f"abbrev {identifier} (artifact : Artifact) : Prop := WriteRecordIsActual artifact", kind="axiom", axiom_kind=AIRAS, verifier=VERIFIER[AIRAS]),
            rule(parent, group, "プロセスの中の記録に書き込んだ関数は、宣言と一致する。", f"({argument} : {lean_type}) (observedRecordWriters : List String)",
                 f"observedRecordWriters = {argument}.recordWriters", declared={argument: value})]
    if output:
        rows.append(rule(parent, group, "実験の出力に書き込んだ関数は、宣言と一致する。", f"({argument} : {lean_type}) (observedOutputWriters : List String)",
                         f"observedOutputWriters = {argument}.outputWriters", declared={argument: value}))
    return rows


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

/-- その値は、AIRAS のパーサーが、artifact の決められた場所から読んだ値である（中身の無い記号）。 -/
opaque ParsedFromArtifact {α : Type} (artifact : Artifact) (value : α) : Prop

/-- Lean に渡すその値は、読んだ値を、機械的に直したものである（中身の無い記号）。 -/
opaque ConvertedMechanically {α : Type} (value : α) : Prop

/-- 実験のプロセスの中で記録された、関数の呼び出し。arguments は、渡された引数（設定値）の名前と値の表記。 -/
structure Call where
  functionName : String
  arguments : List (String × String)
  deriving DecidableEq

/-- 仕様 S の検査の結果。built は、仕様が Lean を通ったか。declarationsOutsideLibrary は、仕様が頼る、Library の下以外の、中身の無い宣言。
namesMissingFromLibrary は、仕様が名前で指すライブラリの部品のうち、実験の環境に無いもの。 -/
structure SpecificationCheck where
  built : Bool
  declarationsOutsideLibrary : List String
  namesMissingFromLibrary : List String
  deriving DecidableEq

/-- artifact に記録された書き込みの値（ファイル、書き込んだ関数）は、実際の実験のプロセスのものである（中身の無い記号）。 -/
opaque WriteRecordIsActual (artifact : Artifact) : Prop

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
  deriving DecidableEq"""


def unverifiable(parent, group, explanation, signature, body, reason, verifier, definitions="", declared=None):
    identifier = f"R{next(counter):02d}"
    return claim(identifier, parent, group, explanation, f"abbrev {identifier}{' ' + signature if signature else ''} : Prop := {body}",
                 definitions=definitions, kind="axiom", axiom_kind=UNVERIFIABLE, declared=declared, unverifiable=reason, verifier=verifier)


def observed(owner_claim, name, lean_type, meaning, function, keys, call=None):
    variable(owner_claim, name, lean_type, meaning, "observed_value", function=function, keys=keys, **({"call": call} if call is not None else {}))


# ---- 宣言（値の定義） ----
declaration("L01", "共通の補題", f"対象の commit は {COMMIT}。",
            f'/-- 対象の commit。実験は、この commit の中身で実行する。 -/\ndef L01.value : String := "{COMMIT}"')
fields = ",\n               ".join(f"{{ name := {string(name)}, type := {string(kind)}, count := {count}, shape := [{', '.join(map(str, shape))}] }}"
                                  for name, kind, count, shape in FIELDS)
declaration("C03", "データセットのダウンロード", f"データセットの名前は mnist。\n- URL は {URL}\n- チェックサム（SHA-256）は {CHECKSUM}\n- 項目は "
            + "、".join(f"{name}（型は {kind}、件数は {count}、1 件の形は {' × '.join(map(str, shape)) if shape else '値 1 つ'}）" for name, kind, count, shape in FIELDS),
            "/-- データの項目の、名前、型、件数、1 件の形。表のデータでは列、画像のデータでは画像やラベルが、項目に当たる。 -/\n"
            "structure Field where\n  name : String\n  type : String\n  count : ℕ\n  shape : List ℕ\n  deriving DecidableEq\n"
            "/-- データセットの、名前、URL またはパス（location）、チェックサム、項目。 -/\n"
            "structure Dataset where\n  name : String\n  location : String\n  checksum : String\n  fields : List Field\n  deriving DecidableEq\n"
            f"def C03.value : Dataset :=\n  {{ name := \"mnist\", location := {string(URL)},\n    checksum := {string(CHECKSUM)},\n    fields := [{fields}] }}")
declaration("C04", "データセットの読み込み", "読み込みの関数は mnist_mlp.load_dataset。引数は無い。\n- 訓練の説明変数の項目は x_train、訓練の目的変数の項目は y_train\n- テストの説明変数の項目は x_test、テストの目的変数の項目は y_test"
            + f"\n- 仕様 S: {SPECIFICATION['load']}\n- プロセスの中の記録（{RECORD_FILE}）に書いてよい関数は " + "、".join(RECORD_WRITERS),
            "/-- 読み込みについて宣言する値。trainImages などは、説明変数と目的変数に使う項目の名前。 -/\n"
            "structure Load where\n  functionName : String\n  arguments : List (String × String)\n  trainImages : String\n  trainLabels : String\n"
            "  testImages : String\n  testLabels : String\n  recordWriters : List String\n"
            f'def C04.value : Load :=\n  {{ functionName := {string(LOAD)}, arguments := [],\n    trainImages := "x_train", trainLabels := "y_train", testImages := "x_test", testLabels := "y_test",\n    recordWriters := {strings(RECORD_WRITERS)} }}')
declaration("C05", "データセットの前処理", f"訓練データの前処理の関数は mnist_mlp.preprocess_images。引数は無い。\n- 仕様 S: {SPECIFICATION['preprocess']}\n- プロセスの中の記録（{RECORD_FILE}）に書いてよい関数は " + "、".join(RECORD_WRITERS),
            "/-- 前処理について宣言する値。 -/\n"
            "structure Preprocess where\n  functionName : String\n  arguments : List (String × String)\n  recordWriters : List String\n"
            f"def C05.value : Preprocess :=\n  {{ functionName := {string(PREPROCESS)}, arguments := [], recordWriters := {strings(RECORD_WRITERS)} }}")
declaration("C06", "データセットの前処理", f"テストデータの前処理の関数は mnist_mlp.preprocess_images。引数は無い。\n- 仕様 S: {SPECIFICATION['preprocess']}\n- プロセスの中の記録（{RECORD_FILE}）に書いてよい関数は " + "、".join(RECORD_WRITERS),
            "/-- テストデータの前処理について宣言する値。 -/\n"
            f"def C06.value : Preprocess :=\n  {{ functionName := {string(PREPROCESS)}, arguments := [], recordWriters := {strings(RECORD_WRITERS)} }}")
declaration("C07", "モデルの初期化", "モデルの名前は " + MODEL_NAME + "。\n- 層は " + "、".join(layer for _, layer in LAYERS)
            + "\n- 初期化の関数は mnist_mlp.initialize_model。引数は seed=0\n"
            + f"- 乱数生成器は {RANDOM_GENERATOR}。シードは 0（torch.manual_seed で設定する）\n- 仕様 S: {SPECIFICATION['initialize']}\n- プロセスの中の記録（{RECORD_FILE}）に書いてよい関数は " + "、".join(RECORD_WRITERS),
            "/-- モデルについて宣言する値。layers は、層の名前と、その表記。 -/\n"
            "structure Model where\n  name : String\n  layers : List (String × String)\n  deriving DecidableEq\n"
            f"def C07.model : Model :=\n  {{ name := {string(MODEL_NAME)},\n    layers := {pairs(LAYERS)} }}\n"
            "/-- 初期化について宣言する値。seedCalls は、シードを設定する関数の名前と、シード。 -/\n"
            "structure Initialize where\n  functionName : String\n  arguments : List (String × String)\n  randomGenerator : String\n"
            "  seedCalls : List (String × String)\n  recordWriters : List String\n"
            f"def C07.value : Initialize :=\n  {{ functionName := {string(INITIALIZE)}, arguments := {pairs([('seed', '0')])},\n"
            f"    randomGenerator := {string(RANDOM_GENERATOR)}, seedCalls := {pairs(SEED_CALLS)},\n    recordWriters := {strings(RECORD_WRITERS)} }}")
declaration("C08", "学習・フィッティング", "学習の関数は mnist_mlp.train_model。引数は " + "、".join(f"{name}={value}" for name, value in FIT_ARGUMENTS)
            + f"。\n- エポック数は 3\n- 最適化手法は {OPTIMIZER_NAME}（設定値は " + "、".join(f"{name}={value}" for name, value in OPTIMIZER_SETTINGS)
            + f"）\n- 損失関数は {LOSS_FUNCTION}\n- 乱数生成器は {RANDOM_GENERATOR}。シードは 0（torch.manual_seed で設定する）\n- 仕様 S: {SPECIFICATION['fit']}\n- プロセスの中の記録（{RECORD_FILE}）に書いてよい関数は " + "、".join(RECORD_WRITERS),
            "/-- 最適化手法の、名前と設定値。 -/\n"
            "structure Optimizer where\n  name : String\n  settings : List (String × String)\n  deriving DecidableEq\n"
            "/-- 学習について宣言する値。arguments は、学習の関数に渡す引数（設定値）。seedCalls は、シードを設定する関数の名前と、シード。 -/\n"
            "structure Fit where\n  functionName : String\n  arguments : List (String × String)\n  epochCount : ℕ\n"
            "  optimizer : Optimizer\n  lossFunction : String\n  randomGenerator : String\n"
            "  seedCalls : List (String × String)\n  recordWriters : List String\n"
            f"def C08.value : Fit :=\n  {{ functionName := {string(FIT)},\n    arguments := {pairs(FIT_ARGUMENTS)},\n"
            f"    epochCount := 3,\n    optimizer := {{ name := {string(OPTIMIZER_NAME)},\n                   settings := {pairs(OPTIMIZER_SETTINGS)} }},\n"
            f"    lossFunction := {string(LOSS_FUNCTION)},\n"
            f"    randomGenerator := {string(RANDOM_GENERATOR)}, seedCalls := {pairs(SEED_CALLS)},\n    recordWriters := {strings(RECORD_WRITERS)} }}")
declaration("C09", "推論・予測", f"推論の関数は mnist_mlp.predict_labels。引数は無い。\n- 推論のモードは、評価モード\n- 仕様 S: {SPECIFICATION['predict']}\n- プロセスの中の記録（{RECORD_FILE}）に書いてよい関数は " + "、".join(RECORD_WRITERS),
            "/-- 推論について宣言する値。trainingMode は、推論のモード（true は学習モード、false は評価モード）。 -/\n"
            "structure Predict where\n  functionName : String\n  arguments : List (String × String)\n  trainingMode : Bool\n  recordWriters : List String\n"
            f"def C09.value : Predict :=\n  {{ functionName := {string(PREDICT)}, arguments := [], trainingMode := false,\n    recordWriters := {strings(RECORD_WRITERS)} }}")
declaration("C10", "評価指標の計算", f"評価指標の関数は mnist_mlp.compute_accuracy。引数は無い。\n- 仕様 S: {SPECIFICATION['metric']}\n- プロセスの中の記録（{RECORD_FILE}）に書いてよい関数は " + "、".join(RECORD_WRITERS)
            + f"\n- 実験の出力（{OUTPUT_FILE}）に書いてよい関数は " + "、".join(OUTPUT_WRITERS),
            "/-- 評価指標の計算について宣言する値。 -/\n"
            "structure Metric where\n  functionName : String\n  arguments : List (String × String)\n  recordWriters : List String\n  outputWriters : List String\n"
            f"def C10.value : Metric :=\n  {{ functionName := {string(METRIC)}, arguments := [],\n    recordWriters := {strings(RECORD_WRITERS)}, outputWriters := {strings(OUTPUT_WRITERS)} }}")
E = ENVIRONMENT
hardware = (f"{{ environment :=\n      {{ osName := {string(E['osName'])}, osVersion := {string(E['osVersion'])}, kernelRelease := {string(E['kernelRelease'])},\n"
            f"        cpuModel := {string(E['cpuModel'])}, cpuArchitecture := {string(E['cpuArchitecture'])},\n"
            f"        physicalCoreCount := {E['physicalCoreCount']}, logicalCpuCount := {E['logicalCpuCount']}, memoryGibibytes := {E['memoryGibibytes']},\n"
            f"        gpuNames := {strings(E['gpuNames'])}, nodeCount := {E['nodeCount']} }},\n"
            f"    memoryUsageLimitMebibytes := {MEMORY_USAGE_LIMIT_MEBIBYTES},\n"
            "    parallelism := { threadCount := 1, processCount := 1, gpuCount := 0 } }")
declaration("C11", "ハードウェア・OS", f"計算機は {E['nodeCount']} 台。OS は {E['osName']} {E['osVersion']}。カーネルの版は {E['kernelRelease']}。\n"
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
            f"def C11.value : HardwareAndOs :=\n  {hardware}")
code = (f'{{ language := "CPython 3.13.3",\n    dependencies := {pairs(DEPENDENCIES)},\n'
        f"    setupCommand := {strings(SETUP_COMMAND)}, command := {strings(COMMAND)},\n    environmentVariables := {pairs(ENVIRONMENT_VARIABLES)} }}")
declaration("C12", "コード・依存ライブラリ", "言語は CPython 3.13.3。\n"
            "- 依存ライブラリは " + "、".join(f"{name} {version}" for name, version in DEPENDENCIES) + "\n"
            "- 環境を作るコマンドは " + " ".join(SETUP_COMMAND) + "。実行コマンドは " + " ".join(COMMAND) + "\n"
            "- 環境変数は " + "、".join(f"{name}={value}" for name, value in ENVIRONMENT_VARIABLES),
            "/-- コード・依存ライブラリについて宣言する値。 -/\n"
            "structure Code where\n  language : String\n  dependencies : List (String × String)\n  setupCommand : List String\n  command : List String\n"
            "  environmentVariables : List (String × String)\n  deriving DecidableEq\n"
            f"def C12.value : Code :=\n  {code}")


# ---- 検証される値（検証器が artifact から読んで、Lean に渡す）----
variable(None, "artifact", "Artifact", "値を読む artifact。GitHub が記録した digest で指す", "artifact_digest")
variable(None, "downloadedArtifactDigest", "String", "検証のときに取得した artifact（zip）から計算した digest", "downloaded_artifact_digest")
variable("L01", "verifiedCommit", "String", "artifact に記録された commit", "artifact_json", path="repository_commit.json", keys=["commit"])
variable("C10", "observedOutputWriters", "List String", f"実験のプロセスの実行中に、実験の出力（{OUTPUT_FILE}）に書き込んだ関数（OS の観測の記録）",
         "observed_writers", path=OUTPUT_FILE)
variable("C04", "observedRecordWriters", "List String", f"実験のプロセスの実行中に、プロセスの中の記録（{RECORD_FILE}）に書き込んだ関数（OS の観測の記録）",
         "observed_writers", path=RECORD_FILE)
variable(None, "agentLogCheck", "AgentLogCheck",
         "agent のログ（hook が、リポジトリのブランチ agent-log に足したもの）を、hook が足した値、GitHub の操作の記録、場所のブラックリスト（宣言したデータセットの URL）、"
         "テストデータの行ごとのハッシュ値と照合した結果",
         "agent_log_check", locations=[URL], dataset="mnist")
# 宣言のチェックサムは、artifact からではなく、GitHub の記録（run が起動された commit）と、検証するスキーマから取る
variable(None, "declarationChecksumAtExperimentRunCommit", "String",
         "実験の run が起動された commit（GitHub が run に記録したもの。run が始まる前からある）にある、スキーマの宣言の部分（検証の結果を除いたもの）のチェックサム",
         "declaration_checksum", at_experiment_run_commit=True)
variable(None, "declarationChecksumAtVerification", "String", "検証するスキーマの、宣言の部分（検証の結果を除いたもの）のチェックサム",
         "declaration_checksum", at_experiment_run_commit=False)

variable("C03", "downloaded", "Dataset", "ダウンロードの記録のうち、宣言したデータセットと名前が同じもの（名前、URL またはパス、チェックサム、項目）", "prepared_dataset", name="mnist")
variable("C03", "downloadedFileArrayChecksums", "List String", "ダウンロードしたファイルの中の配列（x_train、y_train、x_test、y_test の順）の、値のチェックサム",
         "file_array_checksums", path=DATA_PATH, keys=KEYS)

variable("C04", "loadCall", "Call", "実験のプロセスの中で記録された、読み込みの関数の呼び出しの、関数の名前と引数（設定値）", "observed_call", function=LOAD)
observed("C04", "loadedFileChecksum", "String", "読み込みの関数が呼ばれた時点での、渡されたファイルのチェックサム", LOAD, ["files", "path", "sha256"])
variable("C04", "loadedFields", "List Field", "読み込みの関数が返した 4 つの配列の、型、件数、1 件の形（名前は、返した順に、x_train、y_train、x_test、y_test）",
         "observed_fields", function=LOAD, names=KEYS)
for n, (name, what) in enumerate([("loadedTrainImagesChecksum", "訓練の画像"), ("loadedTrainLabelsChecksum", "訓練のラベル"),
                                  ("loadedTestImagesChecksum", "テストの画像"), ("loadedTestLabelsChecksum", "テストのラベル")]):
    observed("C04", name, "String", f"読み込みの関数が返した配列のうち、{n + 1} 番目（{what}）の、値のチェックサム", LOAD, ["returned", n, "sha256"])
for name, what, function, keys, call in [
        ("observedTrainImagesKey", "訓練の画像の前処理に渡された配列", PREPROCESS, ["arrays", "images", "sha256"], 0),
        ("observedTrainLabelsKey", "学習の関数にラベルとして渡された配列", FIT, ["arrays", "labels", "sha256"], None),
        ("observedTestImagesKey", "テストの画像の前処理に渡された配列", PREPROCESS, ["arrays", "images", "sha256"], 1),
        ("observedTestLabelsKey", "評価指標の関数に正解として渡された配列", METRIC, ["arrays", "true_labels", "sha256"], None)]:
    variable("C04", name, "String", f"{what}が、ファイルの中の、どの名前の配列か（値のチェックサムで対応させる）", "observed_array_key",
             path=DATA_PATH, function=function, keys=keys, **({"call": call} if call is not None else {}))

variable("C05", "preprocessTrainCall", "Call", "実験のプロセスの中で記録された、前処理の関数の 1 回目の呼び出しの、関数の名前と引数（設定値）", "observed_call", function=PREPROCESS, call=0)
observed("C05", "preprocessTrainInputChecksum", "String", "前処理の関数の 1 回目の呼び出しに渡された配列の、値のチェックサム", PREPROCESS, ["arrays", "images", "sha256"], 0)
observed("C05", "preprocessedTrainChecksum", "String", "前処理の関数の 1 回目の呼び出しが返した表の、値のチェックサム", PREPROCESS, ["returned", 0, "sha256"], 0)
variable("C05", "trainDataChecksums", "List String", "前処理の関数の 1 回目の呼び出しが返した表（訓練の説明変数）と、読み込みの関数が返した訓練のラベルの、値のチェックサム", "observed_values",
         sources=[{"function": PREPROCESS, "call": 0, "keys": ["returned", 0, "sha256"]}, {"function": LOAD, "keys": ["returned", 1, "sha256"]}])

variable("C06", "preprocessTestCall", "Call", "実験のプロセスの中で記録された、前処理の関数の 2 回目の呼び出しの、関数の名前と引数（設定値）", "observed_call", function=PREPROCESS, call=1)
observed("C06", "preprocessTestInputChecksum", "String", "前処理の関数の 2 回目の呼び出しに渡された配列の、値のチェックサム", PREPROCESS, ["arrays", "images", "sha256"], 1)
observed("C06", "preprocessedTestChecksum", "String", "前処理の関数の 2 回目の呼び出しが返した表（テストの説明変数）の、値のチェックサム", PREPROCESS, ["returned", 0, "sha256"], 1)

variable("C07", "initializeCall", "Call", "実験のプロセスの中で記録された、初期化の関数の呼び出しの、関数の名前と引数（設定値）", "observed_call", function=INITIALIZE)
variable("C07", "initializedModel", "Model", "初期化の関数が返したモデルの、名前と層", "observed_model", function=INITIALIZE, keys=["returned", "model"])
observed("C07", "initializedModelChecksum", "String", "初期化の関数が返したモデルの、パラメータのチェックサム", INITIALIZE, ["returned", "model", "stateSha256"])
observed("C07", "initializeSeedCalls", "List (String × String)", "初期化の関数の呼び出しの間に呼ばれた、シードを設定する関数の名前と、渡されたシード", INITIALIZE, ["seedCalls"])
observed("C07", "initializeRandomGenerators", "List String", "初期化の関数の呼び出しの間に使われた、乱数生成器の名前", INITIALIZE, ["randomGenerators"])

variable("C08", "fitCall", "Call", "実験のプロセスの中で記録された、学習の関数の呼び出しの、関数の名前と引数（設定値）", "observed_call", function=FIT)
observed("C08", "fitModelChecksum", "String", "学習の関数が呼ばれた時点での、渡されたモデルのパラメータのチェックサム", FIT, ["models", "model", "stateSha256"])
variable("C08", "fitInputChecksums", "List String", "学習の関数に渡された、説明変数とラベルの、値のチェックサム", "observed_values",
         sources=[{"function": FIT, "keys": ["arrays", "features", "sha256"]}, {"function": FIT, "keys": ["arrays", "labels", "sha256"]}])
observed("C08", "fitInputSampleCount", "ℕ", "学習の関数に渡された説明変数の、件数", FIT, ["arrays", "features", "shape", 0])
observed("C08", "fitForwardRowCount", "ℕ", "学習の関数の呼び出しの間に、モデルに渡された行の数の合計", FIT, ["forward", "model", "rowCount"])
variable("C08", "fitEpochsUsingAllRows", "ℕ", "学習の関数の呼び出しの間に、モデルに渡された行を、渡された順に、訓練データの件数ごとに区切ったとき、訓練データの行と一致した区切りの数",
         "observed_epochs_using_all_rows", function=FIT, model="model", array="features")
observed("C08", "fitOptimizers", "List Optimizer", "学習の関数の呼び出しの間に、パラメータの更新に使われた最適化手法の、名前と設定値", FIT, ["optimizers"])
variable("C08", "fitLossFunctions", "List String", "学習の関数の呼び出しの間に、モデルの外で呼ばれた部品（損失関数）の名前", "observed_names", function=FIT, keys=["otherModules"])
variable("C08", "fitRowsAlsoInTestCount", "ℕ", "学習の関数に渡された説明変数の行のうち、前処理の関数の 2 回目の呼び出しが返した表（テストの説明変数）の行と値が同じものの数",
         "observed_common_row_count", first={"function": FIT, "keys": ["arrays", "features", "rowSha256s"]},
         second={"function": PREPROCESS, "call": 1, "keys": ["returned", 0, "rowSha256s"]})
observed("C08", "fitSeedCalls", "List (String × String)", "学習の関数の呼び出しの間に呼ばれた、シードを設定する関数の名前と、渡されたシード", FIT, ["seedCalls"])
observed("C08", "fitRandomGenerators", "List String", "学習の関数の呼び出しの間に使われた、乱数生成器の名前", FIT, ["randomGenerators"])
observed("C08", "fittedModelChecksum", "String", "学習の関数が終わった時点での、モデルのパラメータのチェックサム", FIT, ["modelsAfter", "model", "stateSha256"])

variable("C09", "predictCall", "Call", "実験のプロセスの中で記録された、推論の関数の呼び出しの、関数の名前と引数（設定値）", "observed_call", function=PREDICT)
observed("C09", "predictModelChecksum", "String", "推論の関数が呼ばれた時点での、渡されたモデルのパラメータのチェックサム", PREDICT, ["models", "model", "stateSha256"])
observed("C09", "predictInputChecksum", "String", "推論の関数に渡された説明変数の、値のチェックサム", PREDICT, ["arrays", "features", "sha256"])
variable("C09", "predictInputChecksums", "List String", "推論の関数に渡された配列の、値のチェックサム", "observed_values",
         sources=[{"function": PREDICT, "keys": ["arrays", "features", "sha256"]}])
observed("C09", "predictOutputChecksum", "String", "推論の関数が返した予測の、値のチェックサム", PREDICT, ["returned", 0, "sha256"])
observed("C09", "predictModelChecksumAfter", "String", "推論の関数が終わった時点での、モデルのパラメータのチェックサム", PREDICT, ["modelsAfter", "model", "stateSha256"])
observed("C09", "predictTrainingModes", "List Bool", "推論の関数の呼び出しの間に、モデルが呼ばれたときのモード（true は学習モード、false は評価モード）", PREDICT,
         ["forward", "model", "trainingModes"])

variable("C10", "metricCall", "Call", "実験のプロセスの中で記録された、評価指標の関数の呼び出しの、関数の名前と引数（設定値）", "observed_call", function=METRIC)
observed("C10", "metricPredictionChecksum", "String", "評価指標の関数に渡された予測の、値のチェックサム", METRIC, ["arrays", "predicted_labels", "sha256"])
observed("C10", "metricTargetChecksum", "String", "評価指標の関数に渡された正解の、値のチェックサム", METRIC, ["arrays", "true_labels", "sha256"])
observed("C10", "metricTargetSampleCount", "ℕ", "評価指標の関数に渡された正解の、件数", METRIC, ["arrays", "true_labels", "shape", 0])
observed("C10", "metricPredictionSampleCount", "ℕ", "評価指標の関数に渡された予測の、件数", METRIC, ["arrays", "predicted_labels", "shape", 0])
observed("C10", "verifiedTestAccuracy", "ℚ", "評価指標の関数が返した値（正解率）", METRIC, ["returned", "value"])
variable("C10", "outputTestAccuracy", "ℚ", "実験コードが出力した正解率", "experiment_output", key="testAccuracy")

variable("C11", "observedEnvironment", "Environment", "実験を実行した計算機の OS、CPU、メモリ、GPU、台数（実験のプロセスの外で測ったもの）", "artifact_json", path="environment.json")
variable("C11", "configuredParallelism", "Parallelism", "実験のプロセスの起動時に渡した並列数", "artifact_json", path="usage.json", keys=["configured"])
variable("C11", "sampledUsage", "SampledUsage", "実験のプロセスの実行中に測った、メモリ使用量、スレッド数、プロセス数、GPU を使うプロセスの数の最大", "artifact_json", path="usage.json", keys=["sampled"])
variable("C11", "finalMaxMemoryMebibytes", "ℕ", "実験のプロセスの終了時に OS が報告した、最大のメモリ使用量（MiB、切り上げ）", "artifact_json", path="usage.json", keys=["final", "maxMemoryMebibytes"])

variable("C12", "observedLanguage", "String", "実験を実行した言語の処理系と版", "artifact_json", path="code.json", keys=["language"])
variable("C12", "observedDependencies", "List (String × String)", "実験を実行した環境に入っていたライブラリの名前と版", "artifact_json", path="code.json", keys=["dependencies"])
variable("C12", "observedSetupCommand", "List String", "実験の前に実行した、環境を作るコマンド", "artifact_json", path="code.json", keys=["setupCommand"])
variable("C12", "observedCommand", "List String", "実行した実験のコマンド", "artifact_json", path="code.json", keys=["command"])
variable("C12", "observedEnvironmentVariables", "List (String × String)", "実験のプロセスに渡した環境変数", "artifact_json", path="code.json", keys=["environmentVariables"])


tree = {}

# ---- 共通の補題 ----
G = "共通の補題"
tree["L01"] = [
    actual("L01", G, "artifact に記録された commit は、workflow ファイルが checkout した commit である。", "CommitRecordIsActual"),
    rule("L01", G, "取得した artifact の digest は、GitHub が記録した digest と一致する。", "(artifact : Artifact) (downloadedArtifactDigest : String)",
         "downloadedArtifactDigest = artifact.digest"),
    *read("L01", G),
    rule("L01", G, "対象の commit と、検証される commit が一致する。", "(targetCommit verifiedCommit : String)",
         "verifiedCommit = targetCommit", declared={"targetCommit": "L01.value"}),
    rule("L01", G, "宣言は、実験の run が始まる前の commit に含まれている。",
         "(declarationChecksumAtExperimentRunCommit declarationChecksumAtVerification : String)",
         "declarationChecksumAtVerification = declarationChecksumAtExperimentRunCommit"),
]
derive("L01", None, G, None, None, "共通の補題。" + "、".join(tree["L01"]) + " が、すべて成り立つ。", tree["L01"], {}, generic=False)



# ---- C03 データセットのダウンロード ----
G = "データセットのダウンロード"
D = "(declaredDataset : Dataset) (downloaded : Dataset)"
X = {"declaredDataset": "C03.value"}
tree["C03"] = [
    unverifiable("C03", G, "宣言したデータセットは、LeCun らの MNIST データセットである。", "(declaredDataset : Dataset)", "IsLeCunMnistDataset declaredDataset",
                 NO_SOURCE_VERIFIER, "なし（文献が示すファイルを特定する検証器が無い）", declared=X,
                 definitions="/-- LeCun らの MNIST データセットである（中身の無い記号）。 -/\nopaque IsLeCunMnistDataset (dataset : Dataset) : Prop"),
    actual("C03", G, "artifact に記録されたダウンロードの値（URL またはパス、ファイルのチェックサム、件数、項目）は、実験の前に実際にダウンロードしたファイルのものである（プロセスの外で測る）。", "DownloadRecordIsActual"),
    *read("C03", G),
    rule("C03", G, "検証される URL またはパスは、宣言と一致する。", D, "downloaded.location = declaredDataset.location", declared=X),
    rule("C03", G, "検証されるチェックサムは、宣言と一致する。", D, "downloaded.checksum = declaredDataset.checksum", declared=X),
    rule("C03", G, "検証されるデータの件数と項目（名前、型、形）は、宣言と一致する。", D, "downloaded.fields = declaredDataset.fields", declared=X),
]

# ---- C04 データセットの読み込み ----
G = "データセットの読み込み"
F = {"declaredLoad": "C04.value"}
tree["C04"] = [
    actual("C04", G, "artifact に記録された読み込みの値（関数の名前、引数、読み込んだファイルのチェックサム、読み込んだデータの件数、項目、値）は、実際の実験で使われたものである（プロセスの中で記録する）。",
           "LoadRecordIsActual"),
    *writing("C04", G, "declaredLoad", "Load", "C04.value"),
    *read("C04", G),
    *specified("C04", G, "読み込み", "load"),
    same_call("C04", G, "declaredLoad", "Load", "C04.value", "loadCall"),
    rule("C04", G, "検証される、読み込んだファイルのチェックサムは、受け取るデータセットのチェックサムと一致する。",
         "(receivedDataset : Dataset) (loadedFileChecksum : String)", "loadedFileChecksum = receivedDataset.checksum",
         received={"receivedDataset": "downloaded"}),
    rule("C04", G, "検証される読み込みのデータの件数と項目は、受け取るデータセットの件数と項目と一致する。",
         "(receivedDataset : Dataset) (loadedFields : List Field)",
         "loadedFields.length = receivedDataset.fields.length ∧ ∀ field ∈ loadedFields, field ∈ receivedDataset.fields",
         received={"receivedDataset": "downloaded"}),
    rule("C04", G, "検証される、読み込んだ配列の値のチェックサムは、検証される、ダウンロードしたファイルの配列の値のチェックサムと一致する。",
         "(downloadedFileArrayChecksums : List String)\n"
         "    (loadedTrainImagesChecksum loadedTrainLabelsChecksum loadedTestImagesChecksum loadedTestLabelsChecksum : String)",
         "[loadedTrainImagesChecksum, loadedTrainLabelsChecksum, loadedTestImagesChecksum, loadedTestLabelsChecksum] =\n    downloadedFileArrayChecksums"),
    rule("C04", G, "宣言した説明変数と目的変数の項目は、検証される次の工程の入力と一致する。",
         "(declaredLoad : Load) (observedTrainImagesKey observedTrainLabelsKey observedTestImagesKey observedTestLabelsKey : String)",
         "observedTrainImagesKey = declaredLoad.trainImages ∧ observedTrainLabelsKey = declaredLoad.trainLabels ∧\n"
         "  observedTestImagesKey = declaredLoad.testImages ∧ observedTestLabelsKey = declaredLoad.testLabels", declared=F),
    rule("C04", G, "agent のログは改変されていない。\n- ログにある道具の呼び出しには、すべて、hook の値が付いている\n"
         "- 積み上がったログから計算し直したハッシュチェーンの値は、hook が足した値と、すべて合う\n"
         "- ログのブランチに、書き換え（force push）と削除は無い",
         "(agentLogCheck : AgentLogCheck)",
         "agentLogCheck.unanchoredToolCallCount = 0 ∧ agentLogCheck.mismatchedAnchorCount = 0 ∧\n    agentLogCheck.rewriteCount = 0"),
    rule("C04", G, "agent のログは、実験の run の起動より後まで続いている。\n- 実験の run の起動より後に、ログのブランチに足された commit がある",
         "(agentLogCheck : AgentLogCheck)", "0 < agentLogCheck.pushCountAfterRunStart"),
    rule("C04", G, "agent のログには、テストデータの場所と行が含まれていない。\n- 道具の呼び出しの引数に、場所のブラックリスト（宣言したデータセットの URL）は無い\n"
         "- 道具の戻り値に、テストデータの行と同じ値の並びは無い",
         "(agentLogCheck : AgentLogCheck)", "agentLogCheck.locationHitCount = 0 ∧ agentLogCheck.contentHitCount = 0"),
]

# ---- C05、C06 データセットの前処理（訓練の画像、テストの画像）----
G = "データセットの前処理"


def preprocess_tree(node, part, symbol, call_variable, input_variable, received_variable):
    return [
        actual(node, G, "artifact に記録された前処理の値（関数の名前、引数、渡されたデータ、返したデータ、渡されたシード、使われた乱数生成器の名前）は、実際の実験で使われたものである（プロセスの中で記録する）。", symbol),
        *writing(node, G, "declaredPreprocess", "Preprocess", f"{node}.value"),
        *read(node, G),
        *specified(node, G, "前処理", "preprocess"),
        rule(node, G, f"検証される{part}の前処理の関数と引数は、その宣言と一致する。", f"(declaredPreprocess : Preprocess) ({call_variable} : Call)",
             f"{call_variable} = {{ functionName := declaredPreprocess.functionName, arguments := declaredPreprocess.arguments }}",
             declared={"declaredPreprocess": f"{node}.value"}),
        rule(node, G, "検証される、前処理に渡されたデータのチェックサムは、受け取るデータのチェックサムと一致する。", f"(receivedData {input_variable} : String)",
             f"{input_variable} = receivedData", received={"receivedData": received_variable}),
    ]


tree["C05"] = preprocess_tree("C05", "訓練データ", "PreprocessTrainRecordIsActual", "preprocessTrainCall", "preprocessTrainInputChecksum", "loadedTrainImagesChecksum")
tree["C06"] = preprocess_tree("C06", "テストデータ", "PreprocessTestRecordIsActual", "preprocessTestCall", "preprocessTestInputChecksum", "loadedTestImagesChecksum")

# ---- C07 モデルの初期化 ----
G = "モデルの初期化"
F = {"declaredInitialize": "C07.value"}
tree["C07"] = [
    actual("C07", G, "artifact に記録された初期化の値（関数の名前、引数、返したモデルの構造、渡されたシード、使われた乱数生成器の名前）は、実際の実験で使われたものである（プロセスの中で記録する）。",
           "InitializeRecordIsActual"),
    *writing("C07", G, "declaredInitialize", "Initialize", "C07.value"),
    *read("C07", G),
    *specified("C07", G, "初期化", "initialize"),
    same_call("C07", G, "declaredInitialize", "Initialize", "C07.value", "initializeCall"),
    rule("C07", G, "検証されるモデルの構造（層の種類と大きさ）は、宣言と一致する。", "(declaredModel initializedModel : Model)", "initializedModel = declaredModel",
         declared={"declaredModel": "C07.model"}),
    rule("C07", G, "検証されるシードは、宣言と一致する。", "(declaredInitialize : Initialize) (initializeSeedCalls : List (String × String))",
         "initializeSeedCalls = declaredInitialize.seedCalls", declared=F),
    rule("C07", G, "検証される乱数生成器（ライブラリの生成器の名前）は、宣言と一致する。", "(declaredInitialize : Initialize) (initializeRandomGenerators : List String)",
         "initializeRandomGenerators = [declaredInitialize.randomGenerator]", declared=F),
]

# ---- C08 学習・フィッティング ----
G = "学習・フィッティング"
F = {"declaredFit": "C08.value"}
tree["C08"] = [
    actual("C08", G, "artifact に記録された学習の値（関数の名前、引数（設定値）、渡されたモデル、渡されたデータ、使われた最適化手法と損失関数、エポックごとの入力の行、繰り返した回数、渡されたシード、使われた乱数生成器の名前）は、実際の実験で使われたものである（プロセスの中で記録する）。",
           "FitRecordIsActual"),
    *writing("C08", G, "declaredFit", "Fit", "C08.value"),
    *read("C08", G),
    *specified("C08", G, "学習", "fit"),
    same_call("C08", G, "declaredFit", "Fit", "C08.value", "fitCall", settings=True),
    rule("C08", G, "検証される最適化手法（名前、設定値）と損失関数は、宣言と一致する。",
         "(declaredFit : Fit) (fitOptimizers : List Optimizer) (fitLossFunctions : List String)",
         "fitOptimizers = [declaredFit.optimizer] ∧ fitLossFunctions = [declaredFit.lossFunction]", declared=F),
    rule("C08", G, "検証される、学習に渡されたモデルのチェックサムは、受け取るモデルのチェックサムと一致する。", "(receivedModel fitModelChecksum : String)",
         "fitModelChecksum = receivedModel", received={"receivedModel": "initializedModelChecksum"}),
    rule("C08", G, "検証される、学習に渡されたデータのチェックサムは、受け取るデータのチェックサムと一致する。", "(receivedData fitInputChecksums : List String)",
         "fitInputChecksums = receivedData", received={"receivedData": "trainDataChecksums"}),
    rule("C08", G, "検証される、学習に渡されたデータに、テストデータの行は含まれていない。", "(fitRowsAlsoInTestCount : ℕ)", "fitRowsAlsoInTestCount = 0"),
    rule("C08", G, "検証される、学習が繰り返された回数は、宣言したエポック数と一致する。", "(declaredFit : Fit) (fitInputSampleCount fitForwardRowCount : ℕ)",
         "fitForwardRowCount = declaredFit.epochCount * fitInputSampleCount", declared=F),
    rule("C08", G, "どのエポックでも、検証される学習の入力の行は、検証される訓練データの行と一致する。", "(declaredFit : Fit) (fitEpochsUsingAllRows : ℕ)",
         "fitEpochsUsingAllRows = declaredFit.epochCount", declared=F),
    rule("C08", G, "検証されるシードは、宣言と一致する。", "(declaredFit : Fit) (fitSeedCalls : List (String × String))",
         "fitSeedCalls = declaredFit.seedCalls", declared=F),
    rule("C08", G, "検証される乱数生成器（ライブラリの生成器の名前）は、宣言と一致する。", "(declaredFit : Fit) (fitRandomGenerators : List String)",
         "fitRandomGenerators = [declaredFit.randomGenerator]", declared=F),
]

# ---- C09 推論・予測 ----
G = "推論・予測"
tree["C09"] = [
    actual("C09", G, "artifact に記録された推論の値（関数の名前、引数（設定値）、渡されたモデル、推論の後のモデル、推論のモード、渡されたデータ、返した予測値、渡されたシード、使われた乱数生成器の名前）は、実際の実験で使われたものである（プロセスの中で記録する）。",
           "PredictRecordIsActual"),
    *writing("C09", G, "declaredPredict", "Predict", "C09.value"),
    *read("C09", G),
    *specified("C09", G, "推論", "predict"),
    same_call("C09", G, "declaredPredict", "Predict", "C09.value", "predictCall", settings=True),
    rule("C09", G, "検証される、推論に渡されたモデルのチェックサムは、受け取るモデルのチェックサムと一致する。", "(receivedModel predictModelChecksum : String)",
         "predictModelChecksum = receivedModel", received={"receivedModel": "fittedModelChecksum"}),
    rule("C09", G, "検証される、推論に渡されたデータのチェックサムは、受け取るデータのチェックサムと一致する。", "(receivedData predictInputChecksum : String)",
         "predictInputChecksum = receivedData", received={"receivedData": "preprocessedTestChecksum"}),
    rule("C09", G, "検証される、推論に渡されたデータに、テストデータの目的変数は含まれていない。",
         "(loadedTestLabelsChecksum : String) (predictInputChecksums : List String)", "loadedTestLabelsChecksum ∉ predictInputChecksums"),
    rule("C09", G, "検証される推論の後のモデルは、検証される推論の前のモデルと一致する。", "(predictModelChecksum predictModelChecksumAfter : String)",
         "predictModelChecksumAfter = predictModelChecksum"),
    rule("C09", G, "検証される推論のモード（学習モードか、評価モードか）は、宣言と一致する。", "(declaredPredict : Predict) (predictTrainingModes : List Bool)",
         "predictTrainingModes = [declaredPredict.trainingMode]", declared={"declaredPredict": "C09.value"}),
]

# ---- C10 評価指標の計算 ----
G = "評価指標の計算"
tree["C10"] = [
    actual("C10", G, "artifact に記録された評価指標の値（関数の名前、引数（設定値）、渡された予測値、渡された目的変数、返した値）は、実際の実験で使われたものである（プロセスの中で記録する）。",
           "MetricRecordIsActual"),
    *writing("C10", G, "declaredMetric", "Metric", "C10.value", output=True),
    *read("C10", G),
    *specified("C10", G, "評価指標", "metric"),
    same_call("C10", G, "declaredMetric", "Metric", "C10.value", "metricCall", settings=True),
    rule("C10", G, "検証される、評価指標の計算に渡された予測値のチェックサムは、受け取る予測値のチェックサムと一致する。", "(receivedPrediction metricPredictionChecksum : String)",
         "metricPredictionChecksum = receivedPrediction", received={"receivedPrediction": "predictOutputChecksum"}),
    rule("C10", G, "検証される、評価指標の計算に渡された目的変数のチェックサムは、受け取る正解のチェックサムと一致する。", "(receivedTarget metricTargetChecksum : String)",
         "metricTargetChecksum = receivedTarget", received={"receivedTarget": "loadedTestLabelsChecksum"}),
    rule("C10", G, "検証される、評価指標の計算に渡された目的変数の件数は、検証される、渡された予測値の件数と一致する。",
         "(metricTargetSampleCount metricPredictionSampleCount : ℕ)", "metricTargetSampleCount = metricPredictionSampleCount"),
    rule("C10", G, "検証される正解率は、実験コードが出力した正解率と一致する。", "(verifiedTestAccuracy outputTestAccuracy : ℚ)", "verifiedTestAccuracy = outputTestAccuracy"),
]

# ---- C11 ハードウェア・OS ----
G = "ハードウェア・OS"
tree["C11"] = [
    actual("C11", G, "artifact に記録された計算機の値（OS の名前と版、カーネルの版、CPU と GPU のデバイス名、コア数、スレッド数、メモリの容量、台数）は、実際の実験に使われた計算機のものである（プロセスの外で測る）。",
           "MachineRecordIsActual"),
    actual("C11", G, "artifact に記録された並列数（スレッド数、プロセス数、使う GPU の数）は、実際の実験のプロセスに渡されたものである（起動時に渡す）。", "ParallelismRecordIsActual"),
    actual("C11", G, "artifact に記録された実行中の値（スレッド数、プロセス数、GPU を使うプロセスの数、メモリ使用量）は、実際の実験のプロセスのものである（実行中に測る）。", "SampledUsageRecordIsActual"),
    actual("C11", G, "artifact に記録された最大メモリ使用量は、実際の実験のプロセスのものである（終了時に測る）。", "FinalMemoryRecordIsActual"),
    *read("C11", G),
    rule("C11", G, "検証される計算機の値は、宣言と一致する。", "(declaredHardwareAndOs : HardwareAndOs) (observedEnvironment : Environment)",
         "observedEnvironment = declaredHardwareAndOs.environment", declared={"declaredHardwareAndOs": "C11.value"}),
    rule("C11", G, "検証される並列数は、宣言と一致する。", "(declaredHardwareAndOs : HardwareAndOs) (configuredParallelism : Parallelism)",
         "configuredParallelism = declaredHardwareAndOs.parallelism", declared={"declaredHardwareAndOs": "C11.value"}),
    rule("C11", G, "検証される実行中のスレッド数は、検証される並列数の、スレッド数とプロセス数の積以下である。\n- 実行中のプロセス数は、並列数のプロセス数以下である\n- 実行中の GPU を使うプロセスの数は、並列数の GPU の数以下である",
         "(sampledUsage : SampledUsage) (configuredParallelism : Parallelism)",
         "sampledUsage.peakThreadCount ≤ configuredParallelism.threadCount * configuredParallelism.processCount ∧\n"
         "  sampledUsage.peakProcessCount ≤ configuredParallelism.processCount ∧\n"
         "  sampledUsage.peakGpuProcessCount ≤ configuredParallelism.gpuCount"),
    rule("C11", G, "検証される実行中のメモリ使用量は、検証される最大メモリ使用量を超えない。", "(sampledUsage : SampledUsage) (finalMaxMemoryMebibytes : ℕ)",
         "sampledUsage.peakMemoryMebibytes ≤ finalMaxMemoryMebibytes"),
    rule("C11", G, "検証される最大メモリ使用量は、宣言した上限以下である。", "(declaredHardwareAndOs : HardwareAndOs) (finalMaxMemoryMebibytes : ℕ)",
         "finalMaxMemoryMebibytes ≤ declaredHardwareAndOs.memoryUsageLimitMebibytes", declared={"declaredHardwareAndOs": "C11.value"}),
]

# ---- C12 コード・依存ライブラリ ----
G = "コード・依存ライブラリ"
tree["C12"] = [
    actual("C12", G, "artifact に記録された言語と依存ライブラリの値（言語、ランタイムの版、依存ライブラリの名前と版）は、実際の実験に使われたものである（プロセスの外で測る）。",
           "LanguageAndDependenciesRecordIsActual"),
    actual("C12", G, "artifact に記録された実行の値（実行コマンド、引数、設定）は、実際の実験のプロセスの起動に使われたものである（起動時に渡す）。", "ExecutionRecordIsActual"),
    *read("C12", G),
    rule("C12", G, "検証される言語と依存ライブラリの値は、宣言と一致する。", "(declaredCode : Code) (observedLanguage : String) (observedDependencies : List (String × String))",
         "observedLanguage = declaredCode.language ∧ observedDependencies = declaredCode.dependencies", declared={"declaredCode": "C12.value"}),
    rule("C12", G, "検証される実行の値は、宣言と一致する。",
         "(declaredCode : Code) (observedSetupCommand observedCommand : List String)\n    (observedEnvironmentVariables : List (String × String))",
         "observedSetupCommand = declaredCode.setupCommand ∧ observedCommand = declaredCode.command ∧\n"
         "  observedEnvironmentVariables = declaredCode.environmentVariables", declared={"declaredCode": "C12.value"}),
]


# ---- C（定義する言葉に、値を入れたもの）----
call = lambda function, arguments, step: (f"{function}（" + ("引数は " + "、".join(f"{name}={value}" for name, value in arguments) if arguments else "引数は無い")
                                          + f"。仕様 S は {SPECIFICATION_NAME[step]}）")
PREPROCESS_SENTENCE = "データ D を、関数 F で前処理する"
# (定義の名前, 定義する言葉（変数のまま）, 定義の変数に入れるもの, 変数ごとの値の説明（宣言に書いてあるものと、前の工程で検証される値だけ）)
WORDS = {
    "C03": ("DownloadsDataset", "データセット X をダウンロードする", {"C03.value": "X"}, {"X": f"URL が {URL}、チェックサムが {CHECKSUM} のデータセット"}),
    "C04": ("LoadsDataset", "データセット X を、関数 F で読み込む", {"downloaded": "X", "C04.value": "F"},
            {"X": "検証される、ダウンロードしたデータセット", "F": call(LOAD, [], "load")}),
    "C05": ("PreprocessesData.train", PREPROCESS_SENTENCE, {"loadedTrainImagesChecksum": "D", "C05.value": "F"},
            {"D": "検証される、読み込んだ訓練の画像", "F": call(PREPROCESS, [], "preprocess")}),
    "C06": ("PreprocessesData.test", PREPROCESS_SENTENCE, {"loadedTestImagesChecksum": "D", "C06.value": "F"},
            {"D": "検証される、読み込んだテストの画像", "F": call(PREPROCESS, [], "preprocess")}),
    "C07": ("InitializesModel", "モデル M を、関数 F で初期化する", {"C07.model": "M", "C07.value": "F"},
            {"M": MODEL_NAME + "（層は " + "、".join(layer for _, layer in LAYERS) + "）", "F": call(INITIALIZE, [("seed", "0")], "initialize")}),
    "C08": ("FitsModel", "モデル M を、データ D で、関数 F で学習する", {"initializedModelChecksum": "M", "trainDataChecksums": "D", "C08.value": "F"},
            {"M": "検証される、初期化したモデル", "D": "検証される、前処理した訓練の画像と、読み込んだ訓練のラベル", "F": call(FIT, FIT_ARGUMENTS, "fit")}),
    "C09": ("PredictsWithModel", "モデル M で、データ D を、関数 F で推論する",
            {"fittedModelChecksum": "M", "preprocessedTestChecksum": "D", "C09.value": "F"},
            {"M": "検証される、学習が終わった時点のモデル", "D": "検証される、前処理したテストの画像", "F": call(PREDICT, [], "predict")}),
    "C10": ("ComputesMetric", "予測値 P と正解 Y から、評価指標を、関数 F で計算する",
            {"predictOutputChecksum": "P", "loadedTestLabelsChecksum": "Y", "C10.value": "F"},
            {"P": "検証される、推論が返した予測", "Y": "検証される、読み込んだテストのラベル", "F": call(METRIC, [], "metric")}),
    "C11": ("UsesEnvironment", "計算環境 E を使用する", {"C11.value": "E"},
            {"E": f"{E['osName']} {E['osVersion']}、カーネル {E['kernelRelease']}、{E['cpuModel']}、論理 CPU {E['logicalCpuCount']}、メモリ {E['memoryGibibytes']} GiB、{E['nodeCount']} 台"}),
    "C12": ("UsesCode", "コードと依存ライブラリ K を使用する", {"C12.value": "K"},
            {"K": f"CPython 3.13.3、依存ライブラリ {len(DEPENDENCIES)} 個"}),
}
for identifier, (word, sentence, letters, described) in WORDS.items():
    premises = ["L01"] + tree[identifier]
    group = by_id[tree[identifier][0]]["group"]
    concrete = sentence + "（" + "。".join(f"{letter} = {value}" for letter, value in described.items()) + "）"
    derive(identifier, "C01", group, word, sentence, concrete, premises, letters)
    assert set(by_id[identifier]["word"]["variables"]) == set(described), (identifier, by_id[identifier]["word"]["variables"])
    by_id[identifier]["explanation"] = f"{concrete}。\n- 共通の補題（L01）と、{tree[identifier][0]}〜{tree[identifier][-1]} が、すべて成り立つ"

nodes = list(WORDS)
derive("C01", None, "メインの claim", None, None, "、".join(nodes) + f" が、すべて成り立つ。検証される正解率は、{THRESHOLD[0] / THRESHOLD[1]} を上回る。",
       nodes, {}, generic=False, main=True, comparison=f"({THRESHOLD[0]} : ℚ) / {THRESHOLD[1]} < verifiedTestAccuracy",
       extra_arguments=[("verifiedTestAccuracy", "ℚ")])

order = tree["L01"] + ["L01"] + [name for node in nodes for name in tree[node] + [node]] + ["C01"]
assert sorted(order) == sorted(by_id), set(by_id) ^ set(order)
position = {name: n for n, name in enumerate(order)}
claims.sort(key=lambda entry: position[entry["id"]])
for entry in claims:  # ツリーでの親: R は自分の C（または L01）、C と L01 は C01
    if entry["id"] == "L01":
        entry["parent"] = "C01"
record = {
    "instruction": f"MNIST データセットでニューラルネットワークを学習し、テストデータに対する正解率が {THRESHOLD[0] / THRESHOLD[1]} を上回るかを調べる",
    "main_claim": "C01",
    "preamble": PREAMBLE,
    "declarations": declarations,
    "lean_order": order,
    "claims": claims, "variables": variables, "axioms": ["propext", "Classical.choice", "Quot.sound"],
    "specification_preamble": SPECIFICATION_PREAMBLE,
    "specifications": [{"id": identifier, "name": name, "explanation": sentence, "lean": SPECIFICATION_LEAN[name], "code": {"path": CODE_PATH, "name": function}}
                       for identifier, name, function, sentence in SPECIFICATIONS.values()],
}
(REPOSITORY / "formal" / "claims.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
EXECUTION["datasets"][0]["location"] = URL
(REPOSITORY / "formal" / "execution.json").write_text(json.dumps(EXECUTION, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
kinds = {}
for entry in claims:
    kinds[entry.get("axiom_kind") or entry["kind"] or "lean"] = kinds.get(entry.get("axiom_kind") or entry["kind"] or "lean", 0) + 1
print(len(claims), "claims", len(variables), "variables", kinds)
