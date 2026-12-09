"""論文 5（SciGym）ver2 の仕様 S。build_claims_scigym_v2.py が読む。

振る舞いは、実験コードの場所（ファイル、関数）。設定値は、工程の関数の引数で受ける（構成の欄の名前を、snake_case にしたもの）。
"""
PROMPT_TEMPLATE = 'The following SBML model is incomplete: reactions were removed from a biological system.\nPropose the missing reactions, with kinetic laws, using only the species, compartments, and parameters already defined in the model\n(you may define local parameters inside a kinetic law).\n\nAnswer with one SBML <listOfReactions> element, in the same SBML level and version as the model, inside a single ```xml code block.\n\n```xml\n{partial_model}\n```'

CODE_PATH = "src/scigym_once.py"
MODEL_NAME = "Qwen3-0.6B-Q8_0"
MAX_TOKENS, SEED = 4096, 0
# サンプリングの設定値（仮。モデルの配布元が勧める、思考ありの値）。リクエストの欄の名前、値
SAMPLING = [("temperature", 0.6), ("top_k", 20), ("top_p", 0.95), ("min_p", 0.0), ("repeat_penalty", 1.0)]
# 無効な提出（空、評価器が読めない、シミュレーションできない）の STE。STE の上限
INVALID_SUBMISSION_ERROR = 1

SPECIFICATION_PREAMBLE = """-- ライブラリの部品。`Library.` の後ろが、ライブラリでの名前。型だけを書き、中身は書かない。
/-- ライブラリの部品。パスのファイルを、文として読む。 -/
axiom Library.pathlib.Path.read_text : String → String

/-- ライブラリの部品。HTTP のリクエスト。 -/
axiom Library.urllib.request.Request : Type

/-- ライブラリの部品。送り先の URL と、本文（JSON の文）から、リクエストを作る。 -/
axiom Library.urllib.request.Request.__init__ : String → String → Library.urllib.request.Request

/-- ライブラリの部品。リクエストを送り、待つ時間（秒）の中で、レスポンスの本文を受け取る。失敗か時間切れなら、例外。 -/
axiom Library.urllib.request.urlopen : Library.urllib.request.Request → ℕ → Except String String

/-- ライブラリの部品。JSON の文を、値にする。 -/
axiom Library.json.loads : String → Lean.Json

/-- ライブラリの部品。正規表現に一致した部分（グループがあれば、グループ）を、すべて返す。 -/
axiom Library.re.findall : String → String → List String

/-- ライブラリの部品。正規表現に、最初に一致した部分の、最初のグループ。無ければ none。 -/
axiom Library.re.search : String → String → Option String

/-- SciGym の問題（正解のモデル、partial のモデル、シミュレーションの設定）。 -/
axiom Library.scigym.data.question.Question : Type

/-- ライブラリの部品。フォルダ（truth.xml、partial.xml、truth.sedml）と、課題の難しさ（task_difficulty）から、問題を読む。 -/
axiom Library.scigym.data.question.Question.__init__ : String → String → Library.scigym.data.question.Question

/-- SBML のモデル。 -/
axiom Library.scigym.data.SBML : Type

/-- ライブラリの部品。SBML の文から、モデルを読む。読めなければ（空の文も）、例外。 -/
axiom Library.scigym.data.SBML.__init__ : String → Except String Library.scigym.data.SBML

/-- SciGym 公式の評価器。 -/
axiom Library.scigym.eval.Evaluator : Type

/-- ライブラリの部品。問題（正解のモデル、partial のモデル）から、評価器を作る。 -/
axiom Library.scigym.eval.Evaluator.__init__ : Library.scigym.data.question.Question → Library.scigym.eval.Evaluator

/-- ライブラリの部品。評価器で、モデルの STE（observe_smape）を測る。シミュレーションできなければ、例外。 -/
axiom Library.scigym.eval.Evaluator.__call__ : Library.scigym.eval.Evaluator → Library.scigym.data.SBML → Except String Float

/-- ライブラリの部品。数の並びの、単純平均。 -/
axiom Library.statistics.fmean : List Float → Float

/-- 構成: partial のモデルを読む。入力のフォルダ、ファイルの名前、読む部品。 -/
structure ReadConfiguration where
  inputFolder : String
  fileName : String
  readText : String → String

/-- 構成: プロンプトを作る。プロンプトのひな形、その中の partial のモデルを入れる印、プロンプトを書くフォルダ。 -/
structure PromptConfiguration where
  read : ReadConfiguration
  template : String
  placeholder : String
  promptFolder : String

/-- 構成: LLM に 1 回だけ聞く。プロンプトのフォルダ、レスポンスを書くフォルダ、送り先のパス（実行が渡す環境変数 LLM_BASE_URL の値の後ろ）、
モデルの名前、出力トークン数の上限、サンプリングの設定値、シード、待つ時間（秒）、送る部品。 -/
structure AskConfiguration where
  promptFolder : String
  responseFolder : String
  readText : String → String
  endpointPath : String
  model : String
  maxTokens : ℕ
  temperature : Float
  topK : ℕ
  topP : Float
  minP : Float
  repeatPenalty : Float
  seed : ℕ
  timeoutSeconds : ℕ
  makeRequest : String → String → Library.urllib.request.Request
  send : Library.urllib.request.Request → ℕ → Except String String
  parse : String → Lean.Json

/-- 構成: レスポンスから、反応を取り出し、partial のモデルに入れる。 -/
structure ExtractConfiguration where
  read : ReadConfiguration
  responseFolder : String
  submissionFolder : String
  blockPattern : String
  elementPattern : String
  reactionsPattern : String
  findAll : String → String → List String
  search : String → String → Option String

/-- 構成: 公式の評価器で STE を測る。invalidSubmissionError は、無効な提出の STE。 -/
structure EvaluateConfiguration where
  answerFolder : String
  submissionFolder : String
  scoreFolder : String
  readText : String → String
  taskDifficulty : String
  readQuestion : String → String → Library.scigym.data.question.Question
  makeEvaluator : Library.scigym.data.question.Question → Library.scigym.eval.Evaluator
  readSubmission : String → Except String Library.scigym.data.SBML
  trajectoryError : Library.scigym.eval.Evaluator → Library.scigym.data.SBML → Except String Float
  invalidSubmissionError : Float

/-- 構成: 問題ごとの STE を、単純平均で集計する。 -/
structure MeanConfiguration where
  scoreFolder : String
  outputFile : String
  readText : String → String
  parse : String → Lean.Json
  key : String
  mean : List Float → Float"""

READ = '{ inputFolder := "data/inputs", fileName := "partial.xml", readText := Library.pathlib.Path.read_text }'
LOCATION = '{{ file := "' + CODE_PATH + '", function := "{function}" }}'
sampling = dict(SAMPLING)


def location(function: str) -> str:
    return LOCATION.format(function=function)


SPECIFICATION_LEAN = {
    "readPartialSpec": f"""def readPartialSpec : Specification :=
  {{ Configuration := ReadConfiguration
    configuration := {READ}
    Input := String                                  -- 問題の名前
    Output := String                                 -- partial のモデル（SBML の文）
    inputRange := fun _ problem => problem ≠ ""
    outputRange := fun _ _ => True                   -- 範囲は、言わない（明示）
    -- data/inputs/<問題の名前>/partial.xml を読んで返す
    behavior := {location("read_partial_model")} }}""",
    "createPromptSpec": f"""def createPromptSpec : Specification :=
  {{ Configuration := PromptConfiguration
    configuration := {{ read := {READ},
                       template := PROMPT_TEMPLATE, placeholder := "{{partial_model}}", promptFolder := "results/prompts" }}
    Input := String                                  -- 問題の名前
    Output := String                                 -- プロンプト
    inputRange := fun _ problem => problem ≠ ""
    outputRange := fun _ _ => True                   -- 範囲は、言わない（明示）
    -- ひな形の印を、読んだ partial のモデルに置き換える。返す値を、results/prompts/<問題の名前>.txt にも書く
    behavior := {location("create_prompt")} }}""",
    "askSpec": f"""def askSpec : Specification :=
  {{ Configuration := AskConfiguration
    configuration := {{ promptFolder := "results/prompts", responseFolder := "results/responses",
                       readText := Library.pathlib.Path.read_text,
                       endpointPath := "/chat/completions",
                       model := "{MODEL_NAME}", maxTokens := {MAX_TOKENS},
                       temperature := {sampling["temperature"]}, topK := {sampling["top_k"]}, topP := {sampling["top_p"]},
                       minP := {sampling["min_p"]}, repeatPenalty := {sampling["repeat_penalty"]}, seed := {SEED},
                       timeoutSeconds := 1800,
                       makeRequest := Library.urllib.request.Request.__init__, send := Library.urllib.request.urlopen,
                       parse := Library.json.loads }}
    Input := String                                  -- 問題の名前
    Output := String × Option String                 -- レスポンスの文、失敗したときの例外の値（種類とメッセージ）
    inputRange := fun _ problem => problem ≠ ""
    outputRange := fun _ _ => True                   -- 範囲は、言わない（明示）
    -- results/prompts/<問題の名前>.txt を読み、利用者の発言 1 つとして、1 回だけ送る。
    -- 失敗（サーバーが断る、時間切れ）なら、レスポンスの文は空にし、例外の値を返す。レスポンスの文を、results/responses/<問題の名前>.txt にも書く
    behavior := {location("ask_model")} }}""",
    "extractSpec": f"""def extractSpec : Specification :=
  {{ Configuration := ExtractConfiguration
    configuration := {{ read := {READ},
                       responseFolder := "results/responses", submissionFolder := "results/submissions",
                       blockPattern := "(?s)```xml\\\\s*\\\\n(.*?)```",
                       elementPattern := "(?s)(<listOfReactions\\\\b[^>]*>.*</listOfReactions>)",
                       reactionsPattern := "(?s)<listOfReactions\\\\b[^>]*>(.*)</listOfReactions>",
                       findAll := Library.re.findall, search := Library.re.search }}
    Input := String                                  -- 問題の名前
    Output := String                                 -- 提出するモデル。取り出せなければ、空
    inputRange := fun _ problem => problem ≠ ""
    outputRange := fun _ _ => True                   -- 範囲は、言わない（明示）
    -- レスポンスの最後の xml のコードブロックの <listOfReactions> の要素を、partial のモデルに入れる。
    -- 反応が残っているモデルには、要素の中身を、残っている反応の後ろに足す。返す値を、results/submissions/<問題の名前>.xml にも書く
    behavior := {location("extract_model")} }}""",
    "evaluateSpec": f"""def evaluateSpec : Specification :=
  {{ Configuration := EvaluateConfiguration
    configuration := {{ answerFolder := "data/answers", submissionFolder := "results/submissions", scoreFolder := "results/scores",
                       readText := Library.pathlib.Path.read_text, taskDifficulty := "fully_observable",
                       readQuestion := Library.scigym.data.question.Question.__init__,
                       makeEvaluator := Library.scigym.eval.Evaluator.__init__,
                       readSubmission := Library.scigym.data.SBML.__init__,
                       trajectoryError := Library.scigym.eval.Evaluator.__call__,
                       invalidSubmissionError := {INVALID_SUBMISSION_ERROR} }}
    Input := String                                  -- 問題の名前
    Output := Float × Option String                  -- STE、提出が無効なときの例外の値（種類とメッセージ）
    inputRange := fun _ problem => problem ≠ ""
    outputRange := fun _ result => 0 ≤ result.1 ∧ result.1 ≤ 1
    -- 提出したモデルの STE を、公式の評価器で測る。提出が無効（読めない、シミュレーションできない）なら、STE は invalidSubmissionError にし、例外の値を返す。
    -- 評価器の値が 0 以上 1 以下でないときも、STE は invalidSubmissionError にし、その値を返す。
    -- 返す値を、results/scores/<問題の名前>.json にも書く
    behavior := {location("evaluate_model")} }}""",
    "meanSpec": f"""def meanSpec : Specification :=
  {{ Configuration := MeanConfiguration
    configuration := {{ scoreFolder := "results/scores", outputFile := "results/metrics.json",
                       readText := Library.pathlib.Path.read_text, parse := Library.json.loads,
                       key := "simulationTrajectoryError", mean := Library.statistics.fmean }}
    Input := List String                             -- 問題の名前の並び
    Output := Float                                  -- STE の単純平均
    inputRange := fun _ problems => problems ≠ []
    outputRange := fun _ result => 0 ≤ result ∧ result ≤ 1
    -- 問題ごとの STE（results/scores/<問題の名前>.json）の単純平均。返す値を、results/metrics.json にも書く
    behavior := {location("mean_error")} }}""",
}
