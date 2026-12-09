"""論文 5（SciGym）の仕様 S。build_claims_scigym.py が読む。"""

SPECIFICATION_PREAMBLE = """-- ライブラリの部品。`Library.` の後ろが、ライブラリでの名前。型だけを書き、中身は書かない。
/-- ライブラリの部品。パスのファイルを、文として読む。 -/
axiom Library.pathlib.Path.read_text : String → String

/-- LLM の API へのリクエスト。モデルの名前、出力の上限（トークン数）、利用者の発言 1 つ（プロンプト）。 -/
structure ChatRequest where
  model : String
  maxTokens : ℕ
  prompt : String

/-- ライブラリの部品。リクエストを API（URL）に送り、待つ時間（秒）の中で、レスポンスの最初の選択肢の文を受け取る。失敗か時間切れなら none。 -/
axiom Library.urllib.request.urlopen : String → ChatRequest → ℕ → Option String

/-- ライブラリの部品。正規表現に一致した部分（グループがあれば、グループ）を、すべて返す。 -/
axiom Library.re.findall : String → String → List String

/-- ライブラリの部品。正規表現に、最初に一致した部分の、最初のグループ。無ければ none。 -/
axiom Library.re.search : String → String → Option String

/-- SciGym の問題（正解のモデル、partial のモデル、シミュレーションの設定）。 -/
axiom Library.scigym.data.question.Question : Type

/-- ライブラリの部品。フォルダ（truth.xml、partial.xml、truth.sedml）と、課題の難しさ（task_difficulty）から、問題を読む。 -/
axiom Library.scigym.data.question.Question.__init__ : String → String → Library.scigym.data.question.Question

/-- ライブラリの部品。問題の partial のモデル（SBML の文）。 -/
axiom Library.scigym.data.question.Question.get_partial_sbml : Library.scigym.data.question.Question → String

/-- ライブラリの部品。SciGym 公式の評価器で、モデル（SBML の文）の STE（observe_smape）を測る。モデルが無効なら none。 -/
axiom Library.scigym.eval.Evaluator.__call__ : Library.scigym.data.question.Question → String → Option Float

/-- ライブラリの部品。JSON の文の、キーの値（数）。 -/
axiom Library.json.loads : String → String → Float

/-- ライブラリの部品。数の並びの、単純平均。 -/
axiom Library.statistics.fmean : List Float → Float

/-- 文の、最初に現れる pattern を、replacement に置き換える。現れなければ、そのまま。 -/
def replaceFirst (text pattern replacement : String) : String :=
  match text.splitOn pattern with
  | first :: rest@(_ :: _) => first ++ replacement ++ pattern.intercalate rest
  | _ => text

/-- 構成: partial のモデルを読む。入力のフォルダ、ファイルの名前、読む部品。 -/
structure ReadConfiguration where
  inputFolder : String
  fileName : String
  readText : String → String

/-- 構成: プロンプトを作る。プロンプトのひな形と、その中の、partial のモデルを入れる印。 -/
structure PromptConfiguration where
  read : ReadConfiguration
  template : String
  placeholder : String

/-- 構成: LLM に 1 回だけ聞く。プロンプトのフォルダ、送り先、モデルの名前、出力の上限、待つ時間（秒）、送る部品。 -/
structure AskConfiguration where
  promptFolder : String
  readText : String → String
  endpoint : String
  model : String
  maxTokens : ℕ
  timeoutSeconds : ℕ
  send : String → ChatRequest → ℕ → Option String

/-- 構成: レスポンスから、反応を取り出し、partial のモデルに入れる。 -/
structure ExtractConfiguration where
  read : ReadConfiguration
  responseFolder : String
  blockPattern : String
  elementPattern : String
  reactionsPattern : String
  findAll : String → String → List String
  search : String → String → Option String

/-- 構成: 公式の評価器で STE を測る。 -/
structure EvaluateConfiguration where
  answersFolder : String
  submissionsFolder : String
  readText : String → String
  taskDifficulty : String
  readQuestion : String → String → Library.scigym.data.question.Question
  partialModel : Library.scigym.data.question.Question → String
  trajectoryError : Library.scigym.data.question.Question → String → Option Float

/-- 構成: 問題ごとの STE を、単純平均で集計する。 -/
structure MeanConfiguration where
  scoresFolder : String
  readText : String → String
  valueOf : String → String → Float
  key : String
  mean : List Float → Float

/-- partial のモデルを読む。 -/
def readPartial (c : ReadConfiguration) (problem : String) : String :=
  c.readText (c.inputFolder ++ "/" ++ problem ++ "/" ++ c.fileName)"""

PROMPT_TEMPLATE = """The following SBML model is incomplete: reactions were removed from a biological system.
Propose the missing reactions, with kinetic laws, using only the species, compartments, and parameters already defined in the model
(you may define local parameters inside a kinetic law).

Answer with one SBML <listOfReactions> element, in the same SBML level and version as the model, inside a single ```xml code block.

```xml
{partial_model}
```"""

READ = '{ inputFolder := "data/inputs", fileName := "partial.xml", readText := Library.pathlib.Path.read_text }'

SPECIFICATION_LEAN = {
    "readPartialSpec": f"""def readPartialSpec : Specification :=
  {{ Configuration := ReadConfiguration
    configuration := {READ}
    Input := String                                  -- 問題の名前
    Output := String                                 -- partial のモデル（SBML の文）
    inputRange := fun _ problem => problem ≠ ""
    outputRange := fun _ _ => True                   -- 範囲は、言わない（明示）
    behavior := some readPartial }}""",
    "createPromptSpec": """def createPromptSpec : Specification :=
  { Configuration := PromptConfiguration
    configuration := { read := """ + READ + """,
                       template := PROMPT_TEMPLATE, placeholder := "{partial_model}" }
    Input := String                                  -- 問題の名前
    -- 返す値（プロンプト）を、results/prompts/<問題の名前>.txt にも書く。ファイルへの書き込みは、OS の観測で検証する
    Output := String                                 -- プロンプト
    inputRange := fun _ problem => problem ≠ ""
    outputRange := fun _ _ => True                   -- 範囲は、言わない（明示）
    behavior := some (fun c problem => c.template.replace c.placeholder (readPartial c.read problem)) }""",
    "askSpec": """def askSpec : Specification :=
  { Configuration := AskConfiguration
    configuration := { promptFolder := "results/prompts", readText := Library.pathlib.Path.read_text,
                       endpoint := "LLM_BASE_URL/chat/completions", model := "glm-5.3", maxTokens := 16384,
                       timeoutSeconds := 1800, send := Library.urllib.request.urlopen }
    Input := String                                  -- 問題の名前
    -- 返す値（レスポンスの文。失敗なら空）を、results/responses/<問題の名前>.txt にも書く。ファイルへの書き込みは、OS の観測で検証する
    Output := String                                 -- レスポンスの文。失敗したら、空
    inputRange := fun _ problem => problem ≠ ""
    outputRange := fun _ _ => True                   -- 範囲は、言わない（明示）
    behavior := some (fun c problem =>
      let prompt := c.readText (c.promptFolder ++ "/" ++ problem ++ ".txt")
      (c.send c.endpoint { model := c.model, maxTokens := c.maxTokens, prompt := prompt } c.timeoutSeconds).getD "") }""",
    "extractSpec": """def extractSpec : Specification :=
  { Configuration := ExtractConfiguration
    configuration := { read := """ + READ + """,
                       responseFolder := "results/responses", blockPattern := "(?s)```xml\\\\s*\\\\n(.*?)```",
                       elementPattern := "(?s)(<listOfReactions\\\\b[^>]*>.*</listOfReactions>)",
                       reactionsPattern := "(?s)<listOfReactions\\\\b[^>]*>(.*)</listOfReactions>",
                       findAll := Library.re.findall, search := Library.re.search }
    Input := String                                  -- 問題の名前
    -- 返す値（提出するモデル。取り出せなければ空）を、results/submissions/<問題の名前>.xml にも書く。ファイルへの書き込みは、OS の観測で検証する
    Output := String                                 -- 提出するモデル。取り出せなければ、空
    inputRange := fun _ problem => problem ≠ ""
    outputRange := fun _ _ => True                   -- 範囲は、言わない（明示）
    behavior := some (fun c problem =>
      let response := c.read.readText (c.responseFolder ++ "/" ++ problem ++ ".txt")
      let partialModel := readPartial c.read problem
      -- 最後の xml のコードブロックの、<listOfReactions> の要素（属性ごと）
      match (c.findAll c.blockPattern response).getLast?.bind (c.search c.elementPattern) with
      | none => ""
      | some element =>
        -- 反応が残っているモデルには、要素の中身を、残っている反応の後ろに足す。無ければ、要素を、モデルの終わりの前に入れる
        if (partialModel.splitOn "</listOfReactions>").length > 1 then
          replaceFirst partialModel "</listOfReactions>" ((c.search c.reactionsPattern element).getD "" ++ "</listOfReactions>")
        else
          replaceFirst partialModel "</model>" (element ++ "\\n</model>")) }""",
    "evaluateSpec": """def evaluateSpec : Specification :=
  { Configuration := EvaluateConfiguration
    configuration := { answersFolder := "data/answers", submissionsFolder := "results/submissions",
                       readText := Library.pathlib.Path.read_text, taskDifficulty := "fully_observable",
                       readQuestion := Library.scigym.data.question.Question.__init__,
                       partialModel := Library.scigym.data.question.Question.get_partial_sbml,
                       trajectoryError := Library.scigym.eval.Evaluator.__call__ }
    Input := String                                  -- 問題の名前
    -- 返す値（STE）を、問題の名前と、提出を採点できたか（submissionEvaluated）と一緒に、results/scores/<問題の名前>.json に書く。ファイルへの書き込みは、OS の観測で検証する
    Output := Float                                  -- STE
    -- partial のモデルは、公式の評価器で採点できる（SciGym の問題の前提）。採点できない問題では、実験コードは止まる
    inputRange := fun c problem =>
      let question := c.readQuestion (c.answersFolder ++ "/" ++ problem) c.taskDifficulty
      ∃ error, c.trajectoryError question (c.partialModel question) = some error
    outputRange := fun _ _ => True                   -- 範囲は、言わない（明示）
    behavior := some (fun c problem =>
      let question := c.readQuestion (c.answersFolder ++ "/" ++ problem) c.taskDifficulty
      let submitted := c.readText (c.submissionsFolder ++ "/" ++ problem ++ ".xml")
      -- 提出が空か無効なら、公式の Controller と同じく、partial のモデルで採点する
      match (if submitted.trim.isEmpty then none else c.trajectoryError question submitted),
            c.trajectoryError question (c.partialModel question) with
      | some error, _ => error
      | none, some error => error
      -- 入力の範囲の外（partial のモデルも採点できない問題）でだけ使う値。実験コードは、ここで止まる
      | none, none => 0) }""",
    "meanSpec": """def meanSpec : Specification :=
  { Configuration := MeanConfiguration
    configuration := { scoresFolder := "results/scores", readText := Library.pathlib.Path.read_text,
                       valueOf := Library.json.loads, key := "simulationTrajectoryError", mean := Library.statistics.fmean }
    Input := List String                             -- 問題の名前の並び
    -- 返す値（STE の単純平均）を、results/metrics.json の meanSimulationTrajectoryError に書く。ファイルへの書き込みは、OS の観測で検証する
    Output := Float                                  -- STE の単純平均
    inputRange := fun _ problems => problems ≠ []
    outputRange := fun _ _ => True                   -- 範囲は、言わない（明示）
    behavior := some (fun c problems =>
      c.mean (problems.map fun problem => c.valueOf (c.readText (c.scoresFolder ++ "/" ++ problem ++ ".json")) c.key)) }""",
}
