import Mathlib
/-! ML研究の信頼性条件（docs/ml_reliability_conditions.md）を、Lean で定義したもの。研究によらない。

小分類ごとに、まず信頼性条件の定義（R）を、表の行と同じ順に並べ、その後に定義を置く。R の説明の文は、表の「条件名（検証器）：検証するもの」。
定義は、工程を表す文を、R の論理積としたもの。どの定義も、先頭に共通の補題（L01）を持つ。
R は、Lean に渡された記録（record）と、文の変数の一部を受け取る。検証器が公理、またはなしの行は、中身の無い記号（opaque）で置く。
表で「（〜の場合）」と書いた行も、R は定義から外さない。その場合でないときは、宣言を空（none、空の並び）にし、R は真になる。 -/

namespace MlReliabilityConditions

/-! ## 共通の型 -/

/-- 1 回の実行の artifact。GitHub が記録した digest で指す。中身は Lean の外にある。 -/
structure Artifact where
  digest : String
  deriving DecidableEq, Inhabited

/-- データの項目の、名前、型、件数、1 件の形。表のデータでは、列が項目に当たる。 -/
structure Field where
  name : String
  type : String
  count : ℕ
  shape : List ℕ
  deriving DecidableEq, Inhabited

/-- 宣言するデータセット。location は、URL またはパス。checksum は、ファイルの SHA-256。 -/
structure DeclaredDataset where
  name : String
  location : String
  checksum : String
  fields : List Field
  deriving DecidableEq, Inhabited

/-- 実験の前にダウンロードしたデータセットのファイル。path は、手元のパス。folder は、それを置いたフォルダ。
rows は、行ごとの、値を決まった形の JSON に直したものの SHA-256。 -/
structure ObservedDatasetFile where
  location : String
  checksum : String
  fields : List Field
  path : String
  folder : String
  rows : List String
  deriving DecidableEq, Inhabited

/-- 実験の前にダウンロードしたファイル（モデル、推論サーバーのアーカイブ）。location は、URL またはパス。checksum は、SHA-256。 -/
structure ObservedFile where
  location : String
  checksum : String
  deriving DecidableEq, Inhabited

/-- 宣言するモデル。location は、重みの URL またはパス（識別子、revision）。checksum は、ファイルの SHA-256。 -/
structure DeclaredModel where
  location : String
  checksum : String
  deriving DecidableEq, Inhabited

/-- 観測した、言語、依存ライブラリ、実行の値。項目は、DeclaredCode と同じ。 -/
structure ObservedCode where
  language : String
  dependencies : List (String × String)
  gitDependencies : List (List String)
  setupCommand : List String
  command : List String
  environmentVariables : List (String × String)
  deriving DecidableEq, Inhabited

/-- 記録した値。location は、ファイルなら手元のパス、メモリの値なら場所。checksum は、中身の SHA-256（ファイル、文字列、bytes、配列。読めなければ none）。
number は、数の値（数でなければ none）。fields は、表や辞書の値の、項目の名前（ほかは空）。 -/
structure ObservedValue where
  location : String
  checksum : Option String
  number : Option ℚ
  fields : List String
  deriving DecidableEq, Inhabited

/-- 長さ 0 のバイト列の SHA-256。中身が空の値は、checksum がこれである。 -/
def emptyChecksum : String := "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

/-- 中身が空の値か。 -/
def ObservedValue.isEmpty (d : ObservedValue) : Bool := d.checksum == some emptyChecksum

/-- 実験コードの関数の、1 回の呼び出し（OS レベルの観測）。function は、関数の名前（ファイルの名前.関数の名前）。
settings は、引数のうち、値が数、文字列、真偽、None のものの、名前と値（JSON の表記）。numericSettings は、そのうち値が数のものの、名前と値。
arguments は、渡された値のうち、settings に入らないもの（並びは要素に分ける）。returned は、戻り値（並びは要素に分ける。例外で抜けたら空）。
raised は、例外で抜けたか。reads と writes は、その呼び出しの中で、中身をすべて読んだファイルと、書いたファイル。
seed と generator は、その呼び出しの中で、乱数生成器に渡されたシード（渡していなければ none）と、使われた乱数生成器の名前（使っていなければ none）。 -/
structure Call where
  function : String
  settings : List (String × String)
  numericSettings : List (String × ℚ)
  arguments : List ObservedValue
  returned : List ObservedValue
  raised : Bool
  reads : List ObservedValue
  writes : List ObservedValue
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 呼び出しに渡されたもの（引数と、読んだファイル）。 -/
abbrev Call.inputs (c : Call) : List ObservedValue := c.arguments ++ c.reads

/-- フォルダの読み書き（OS レベルの観測）。operation は "read" か "write"。fileCount は、その関数が、そのフォルダで読み書きしたファイルの数（読み込みは、中身をすべて読んだもの）。 -/
structure FolderOperation where
  operation : String
  folder : String
  function : String
  fileCount : ℕ
  deriving DecidableEq, Inhabited

/-- 宣言する、フォルダの読み書き。functions は、読み書きしてよい関数と、ファイルの数。 -/
structure FolderUse where
  folder : String
  functions : List (String × ℕ)
  deriving DecidableEq, Inhabited

/-- 宣言する関数。name は、実験コードの関数の名前（ファイルの名前.関数の名前）。specification は、その仕様 S の名前。
settings は、引数（設定値）の名前と値（JSON の表記）。 -/
structure DeclaredFunction where
  name : String
  specification : String
  settings : List (String × String)
  deriving DecidableEq, Inhabited

/-! ## 検証器が出す値の型 -/

/-- 仕様 S の検査の結果。built は、仕様が Lean を通ったか。declarationsOutsideLibrary は、仕様が頼る、Library の下以外の、中身の無い宣言。
namesMissingFromLibrary は、仕様が名前で指すライブラリの部品のうち、実験の環境に無いもの。 -/
structure SpecificationCheck where
  built : Bool
  declarationsOutsideLibrary : List String
  namesMissingFromLibrary : List String
  deriving DecidableEq, Inhabited

/-- 型の検証の結果。verdict は、"pass"（型の対応表で、すべて対応する）か "fail"。reason は、"fail" のときの理由。 -/
structure TypeCheck where
  verdict : String
  reason : String
  deriving DecidableEq, Inhabited

/-- 値の範囲の検証の結果。verdict は、"pass"（仕様 S の範囲と、実験コードの範囲が同じ）か "fail"。notChecked は、見なかった仕様の条件と、その訳。 -/
structure RangeCheck where
  verdict : String
  reason : String
  notChecked : List String
  deriving DecidableEq, Inhabited

/-- 構成の検証の結果。missingFromCode は、仕様 S の構成で指定したもののうち、実験コードに無いもの。
outsideConfiguration は、実験コードが呼ぶものと、読む環境変数のうち、仕様 S の構成に無いもの（共通の一覧にあるものを除く）。
forwardedToJudge は、機械的に決まらず、LLM as a judge に回したもの。 -/
structure ConfigurationCheck where
  missingFromCode : List String
  outsideConfiguration : List String
  forwardedToJudge : List String
  deriving DecidableEq, Inhabited

/-- 振る舞いの検証の結果。hiddenFailures は、失敗を、例外として投げず、例外の値も出力に入れずに隠す書き方。
undeclaredSideEffects は、宣言した経路の外の副作用（グローバル変数と環境変数の書き換え）。 -/
structure BehaviorCheck where
  hiddenFailures : List String
  undeclaredSideEffects : List String
  deriving DecidableEq, Inhabited

/-- LLM の判定。verdict は、"same"（仕様 S に反していない）、"different"、"inconclusive" のどれか。 -/
structure CodeJudgement where
  verdict : String
  reason : String
  deriving DecidableEq, Inhabited

/-- 仕様 S 1 つと、その実験コードについての、検証器の結果。 -/
structure CodeCheck where
  specification : String
  specificationCheck : SpecificationCheck
  codeLocationFound : Bool
  typeCheck : TypeCheck
  rangeCheck : RangeCheck
  configurationCheck : ConfigurationCheck
  behaviorCheck : BehaviorCheck
  judgement : CodeJudgement
  deriving DecidableEq, Inhabited

/-- agent のログの照合の結果。unanchoredToolCallCount は、hook の値が付いていない道具の呼び出しの数。
mismatchedAnchorCount は、hook が足した値のうち、積み上がったログと合わないものの数。rewriteCount は、ログのブランチの、書き換えと削除の数。
pushCountAfterRunStart は、実験の run の起動より後に、ログのブランチに足された数。checkedLocations と checkedRowHashes は、照合したブラックリストの、場所と、行ごとのハッシュ値。
locationHits は、そのうち、道具の呼び出しの引数に現れた場所。contentHits は、そのうち、中身の行が道具の戻り値に現れた場所。
searchResults は、検索の MCP ツールが返した文献（識別子と版）。retrievalsOutsideSearch は、検索の MCP ツールを通さずに文献を取得した呼び出しの数。
userUrls は、利用者の発言にある URL（識別子と版に直したもの）。 -/
structure AgentLogCheck where
  toolCallCount : ℕ
  unanchoredToolCallCount : ℕ
  mismatchedAnchorCount : ℕ
  rewriteCount : ℕ
  pushCountAfterRunStart : ℕ
  checkedLocations : List String
  checkedRowHashes : List String
  locationHits : List String
  contentHits : List String
  searchResults : List String
  retrievalsOutsideSearch : ℕ
  userUrls : List String
  deriving DecidableEq, Inhabited

/-- プロンプトのひな形の照合。template と placeholder は、照合に使ったひな形と、その中の、データを入れる印。
pairs は、照合した（データ、プロンプト）の組。mismatched は、そのうち、ひな形にデータを埋め込んだものと、プロンプトが一致しない組。 -/
structure PromptTemplateCheck where
  template : String
  placeholder : String
  pairs : List (ObservedValue × ObservedValue)
  mismatched : List (ObservedValue × ObservedValue)
  deriving DecidableEq, Inhabited

/-- 取り出しの出力の照合。function は、取り出しの関数。outputs は、照合した出力。
fromInputs は、出力のうち、空でなく、どの文も、それを書いた呼び出しに渡されたもの（引数、読んだファイル）の文であるもの。 -/
structure ExtractionCheck where
  function : String
  outputs : List ObservedValue
  fromInputs : List ObservedValue
  deriving DecidableEq, Inhabited

/-- 状態が 200 のやりとりごとに、リクエストの messages に、chat template を当てたものを、モデルの入力のプロンプトと比べた結果。
templateChecksum は、当てた chat template の SHA-256。thinking は、当てたときの思考の有無。 -/
structure ChatTemplateCheck where
  templateChecksum : String
  thinking : Bool
  responseCount : ℕ
  mismatchedPromptCount : ℕ
  deriving DecidableEq, Inhabited

/-- モデルの層。kind は層の種類、size は大きさ。 -/
structure Layer where
  kind : String
  size : List ℕ
  deriving DecidableEq, Inhabited

/-- 学習の関数の呼び出しで使われたもの。optimizer と optimizerSettings は、最適化手法の名前と設定値。loss は、損失関数。
epochRows は、エポックごとの、入力の行の SHA-256。 -/
structure TrainingCheck where
  function : String
  optimizer : String
  optimizerSettings : List (String × String)
  loss : String
  epochRows : List (List String)
  deriving DecidableEq, Inhabited

/-- 推論の関数の呼び出しごとの、モデルの重みの SHA-256（呼び出しの前と後）と、推論のモード（"train" か "eval"）。 -/
structure ModelState where
  function : String
  before : String
  after : String
  mode : String
  deriving DecidableEq, Inhabited

/-- selective inference 検証器の結果。corrected は、選択を条件付けて補正しているか。 -/
structure SelectiveCheck where
  function : String
  corrected : Bool
  deriving DecidableEq, Inhabited

/-- 論文の照合の結果。source と mainClaim は、照合に使った、論文のファイルと、メインの主張の番号。buildCommit は、論文のビルドの run の commit。
sourceMatchesBuildCommit は、ビルドに使った論文のファイルが、その commit のものと同じか。
schemaMatchesVerificationOutput は、その commit のスキーマが、検証の workflow が出力したスキーマと同じか。
embeddedValueChecksums と linkChecksums は、論文が使う埋め込みごとの、ビルドに使った定義の、書く文字と、リンクの先の SHA-256（埋め込みの名前との組）。
schemaValueChecksums と sourceLineChecksums は、同じ名前について、その commit のスキーマから作り直した、書く文字と、元の行の URL の SHA-256。
writtenNumbers は、本文（著者の欄と文献の一覧を除く）に、埋め込み以外で書かれた数。embeddedVerdicts と embeddedClaims は、判定と番号を埋め込んだ主張。
nonTrueClaims は、メインの主張の下の主張のうち、判定が真でないもの。 -/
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
  deriving DecidableEq, Inhabited

/-- 論文についての、LLM の判定。verdict は、"same"（スキーマの意味のとおりに書かれている）、"different"、"inconclusive" のどれか。 -/
structure PaperJudgement where
  verdict : String
  reason : String
  deriving DecidableEq, Inhabited

/-- 取得した文献のファイル。source は、識別子と版。checksum は、SHA-256。 -/
structure Literature where
  source : String
  checksum : String
  deriving DecidableEq, Inhabited

/-- 文献から読んだ記載。location は場所、content は記載、headers は表の行と列の見出し（表でなければ空）。 -/
structure LiteratureEntry where
  source : String
  location : String
  content : String
  headers : List String
  deriving DecidableEq, Inhabited

/-- 文献についての判定。aspect は、"meaning"（引用した文が、宣言した意味を支える）、"definition"（実験コードが、文献の定義のとおりに書かれている）、
"claim"（引用した文が、論文の主張を支える）のどれか。verdict は、"same"（そのとおり）、"different"、"inconclusive" のどれか。 -/
structure LiteratureJudgement where
  location : String
  aspect : String
  verdict : String
  deriving DecidableEq, Inhabited

/-- 文献との照合。aspect は、"comparison"（この研究のデータ、評価器、指標と、文献がその数を出したときのもの）、"source"（取得元とチェックサム）、
"declaration"、"code"（引用する研究の宣言、実験コードとの比較）のどれか。differingItems は、違う項目。 -/
structure LiteratureComparison where
  location : String
  aspect : String
  differingItems : List String
  deriving DecidableEq, Inhabited

/-! ## 宣言する値の型 -/

/-- 計算機の OS、CPU、メモリ、GPU、台数。 -/
structure Environment where
  osName : String
  osVersion : String
  kernelRelease : String
  cpuModel : String
  cpuArchitecture : String
  physicalCoreCount : ℕ
  logicalCpuCount : ℕ
  memoryGibibytes : ℕ
  gpuNames : List String
  nodeCount : ℕ
  deriving DecidableEq, Inhabited

/-- 並列数。 -/
structure Parallelism where
  threadCount : ℕ
  processCount : ℕ
  gpuCount : ℕ
  deriving DecidableEq, Inhabited

/-- プロセスの実行中に測った、最大の値。 -/
structure SampledUsage where
  peakMemoryMebibytes : ℕ
  peakThreadCount : ℕ
  peakProcessCount : ℕ
  peakGpuProcessCount : ℕ
  deriving DecidableEq, Inhabited

/-- ハードウェア・OS について宣言する値。 -/
structure DeclaredHardwareAndOs where
  environment : Environment
  memoryUsageLimitMebibytes : ℕ
  parallelism : Parallelism
  deriving DecidableEq, Inhabited

/-- 言語、依存ライブラリ、実行の値。gitDependencies は、git から入れたライブラリの、名前、取得元、commit。 -/
structure DeclaredCode where
  language : String
  dependencies : List (String × String)
  gitDependencies : List (List String)
  setupCommand : List String
  command : List String
  environmentVariables : List (String × String)
  deriving DecidableEq, Inhabited

/-- 場所のブラックリスト。locations は、場所（URL またはパス）。rowHashes は、その中身の、行ごとのハッシュ値。 -/
structure Blacklist where
  locations : List String
  rowHashes : List String
  deriving DecidableEq, Inhabited

/-- 読み込みについて宣言する値。callCount は、呼び出しの数。features と targets は、説明変数と目的変数の項目。
answerFile は、正解のファイルの手元のパス（正解が別のファイルでなければ none）。evaluationFunctions は、評価指標の関数の名前（評価指標の計算の宣言と同じ値）。
testData は、テストデータのブラックリスト（分割の関数があれば空）。 -/
structure DeclaredLoad where
  function : DeclaredFunction
  callCount : ℕ
  features : List String
  targets : List String
  answerFile : Option String
  evaluationFunctions : List String
  testData : Blacklist
  deriving DecidableEq, Inhabited

/-- 前処理の統計量の計算について宣言する値。 -/
structure DeclaredStatisticsComputation where
  function : DeclaredFunction
  deriving DecidableEq, Inhabited

/-- 前処理について宣言する値。callCount は、呼び出しの数。seed と generator は、シードと乱数生成器の名前（乱数を使わなければ none）。 -/
structure DeclaredPreprocess where
  function : DeclaredFunction
  callCount : ℕ
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 分割について宣言する値。callCount は、呼び出しの数。trainCount と testCount は、宣言した割合から決まる、訓練データとテストデータの件数。
testData は、テストデータのブラックリスト。 -/
structure DeclaredSplit where
  function : DeclaredFunction
  callCount : ℕ
  trainCount : ℕ
  testCount : ℕ
  testData : Blacklist
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 初期化について宣言する値。layers は、モデルの構造（層の種類と大きさ）。 -/
structure DeclaredInitialize where
  function : DeclaredFunction
  layers : List Layer
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 学習について宣言する値（関数の側）。optimizer と optimizerSettings は、最適化手法の名前と設定値。loss は、損失関数。 -/
structure DeclaredTraining where
  function : DeclaredFunction
  optimizer : String
  optimizerSettings : List (String × String)
  loss : String
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 学習の設定値。settings は、引数（設定値）。epochs は、エポック数。
ranges は、設定値をその場で生成する探索の、設定値の名前と範囲（下限、上限）。探索でなければ none。 -/
structure DeclaredTrainingSettings where
  settings : List (String × String)
  epochs : ℕ
  ranges : Option (List (String × ℚ × ℚ))
  deriving DecidableEq, Inhabited

/-- モデル選択について宣言する値。trialFunction は、試行の関数。trialCount は、試行の回数。maximize は、選択の基準の指標が大きいほどよいか。
選択の基準の指標の名前は、function の設定値に置く。 -/
structure DeclaredSelection where
  function : DeclaredFunction
  trialFunction : String
  trialCount : ℕ
  maximize : Bool
  deriving DecidableEq, Inhabited

/-- 保存と読み込みについて宣言する値。save は、保存の関数（引数に保存先のパス、仕様 S）。load は、読み込みの関数の名前。
path は、保存先のパス。epoch は、保存する時点（エポック数）。 -/
structure DeclaredSaveLoad where
  save : DeclaredFunction
  load : String
  path : String
  epoch : ℕ
  deriving DecidableEq, Inhabited

/-- 推論について宣言する値。mode は、推論のモード（"train" か "eval"）。targets は、目的変数の項目（読み込みの宣言と同じ値。目的変数の無いデータセットでは空）。 -/
structure DeclaredInference where
  function : DeclaredFunction
  mode : String
  targets : List String
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 推論サーバーについて宣言する値。chatTemplateChecksum は、chat template の SHA-256。thinking は、思考の有無。 -/
structure DeclaredInferenceServer where
  archiveChecksum : String
  command : List String
  parallelism : Parallelism
  memoryUsageLimitMebibytes : ℕ
  contextLength : ℕ
  concurrentRequestCount : ℕ
  chatTemplateChecksum : String
  thinking : Bool
  deriving DecidableEq, Inhabited

/-- プロンプトのひな形。placeholder は、その中の、データを入れる印。 -/
structure PromptTemplate where
  template : String
  placeholder : String
  deriving DecidableEq, Inhabited

/-- プロンプトの作成について宣言する値。promptWrites は、プロンプトのフォルダに書く関数と、ファイルの数。template は、ひな形（使わなければ none）。 -/
structure DeclaredPromptCreation where
  function : DeclaredFunction
  promptWrites : FolderUse
  template : Option PromptTemplate
  deriving DecidableEq, Inhabited

/-- LLM の呼び出しについて宣言する値（関数の側）。endpoint は、送り先。connections は、実験のプロセスが接続してよい相手。requestCount は、呼び出しの数。 -/
structure DeclaredLlmCall where
  function : DeclaredFunction
  promptReads : FolderUse
  responseWrites : FolderUse
  endpoint : String
  connections : List (String × ℕ)
  requestCount : ℕ
  deriving DecidableEq, Inhabited

/-- LLM の設定値。request は、リクエストの欄（messages を除く。モデルの名前、出力の上限など）。sampling は、推論サーバーの応答に載るサンプリングの設定値。
seed と serverVersion は、シードと、推論サーバーが応答に載せる版（乱数を使わなければ、どちらも none）。 -/
structure DeclaredLlmSettings where
  request : List (String × String)
  sampling : List String
  seed : Option ℕ
  serverVersion : Option String
  deriving DecidableEq, Inhabited

/-- 取り出しについて宣言する値。outputCount は、出力の数（取り出せなかったものも含む）。 -/
structure DeclaredExtract where
  function : DeclaredFunction
  responseReads : FolderUse
  outputWrites : FolderUse
  outputCount : ℕ
  deriving DecidableEq, Inhabited

/-- 評価指標の計算について宣言する値。failedValue は、評価指標を計算できなかった出力に与える値。
output と flagOutput は、artifact の出力のうち、評価指標の値と、計算できたかどうかの並びの名前。outputFile と outputWriters は、実験の出力のファイルと、それに書いてよい関数。 -/
structure DeclaredEvaluate where
  function : DeclaredFunction
  failedValue : ℚ
  output : String
  flagOutput : String
  outputFile : String
  outputWriters : List String
  deriving DecidableEq, Inhabited

/-- 集計について宣言する値。compute は、集計の方法（入力の値から、集計値を計算する式）。tolerance は、浮動小数点の丸めの差として許す幅。
runCount は、本番の run の数。output は、artifact の出力のうち、集計値の名前。 -/
structure DeclaredAggregate where
  function : DeclaredFunction
  compute : List ℚ → ℚ
  tolerance : ℚ
  runCount : ℕ
  output : String
  outputFile : String
  outputWriters : List String
  deriving Inhabited

/-- 統計的評価について宣言する値。candidateCount は、検定の前に選んだ候補の数（選んでいなければ none）。 -/
structure DeclaredStatisticalEvaluation where
  function : DeclaredFunction
  candidateCount : Option ℕ
  deriving DecidableEq, Inhabited

/-- スキーマ。commit は、検証の結果を置いた commit。 -/
structure Schema where
  commit : String
  deriving DecidableEq, Inhabited

/-- 論文。source は、論文のファイル。mainClaim は、メインの主張の番号。 -/
structure DeclaredPaper where
  source : String
  mainClaim : String
  deriving DecidableEq, Inhabited

/-- 使う文献。source は、識別子と版。checksum は、ファイルの SHA-256。givenByUser は、利用者が渡した文献か。 -/
structure DeclaredLiterature where
  source : String
  checksum : String
  givenByUser : Bool
  deriving DecidableEq, Inhabited

/-- 記載の種類。 -/
inductive EntryKind where
  | table | sentence | formula | figure
  deriving DecidableEq, Inhabited

/-- 参照する記載。location は、場所（表の行と列、本文の文、数式、図）。content は、記載（値、引用する文、定義）。
meaning は、記載の意味（対象、指標、条件。表なら、行と列の見出し）。 -/
structure DeclaredEntry where
  location : String
  kind : EntryKind
  content : String
  meaning : List String
  deriving DecidableEq, Inhabited

/-- 文献の用途。 -/
inductive Purpose where
  | comparison | definition | source | setting | claim | difference
  deriving DecidableEq, Inhabited

/-- 用途。value は、設定値の出典のときの、宣言した設定値（ほかは空）。differences は、引用する研究との違いを言うときの、違いの項目（ほかは空）。 -/
structure DeclaredUse where
  purpose : Purpose
  value : String
  differences : List String
  deriving DecidableEq, Inhabited

/-- 推論サーバーについて観測した値。 -/
structure ServerRecord where
  archive : ObservedFile
  command : List String
  parallelism : Parallelism
  sampledUsage : SampledUsage
  maxMemoryMebibytes : ℕ
  contextLength : ℕ
  concurrentRequestCount : ℕ
  loadedModelChecksum : String
  processedRequestCount : ℕ
  chatTemplateCheck : ChatTemplateCheck
  deriving DecidableEq, Inhabited

/-- 中継が記録した、LLM の API との 1 回のやりとり。function は、そのリクエストを送った実験コードの関数。upstream は、送り先。
settings は、リクエストの欄（messages を除く）の名前と値。prompt は、リクエストのプロンプトの文の SHA-256。status は、HTTP の状態。
response は、レスポンスの文の SHA-256（状態が 200 でなければ、空の文の SHA-256）。model は、レスポンスのモデルの名前。
sampling、seed、serverVersion は、推論サーバーの応答に載るサンプリングの設定値、シード、版（載らなければ none）。
truncated は、コンテキスト長に達して生成を打ち切ったか。cachedTokenCount は、キャッシュから使い回したトークンの数。
answerLineCount は、プロンプトの行のうち、正解だけにある行の数。 -/
structure Exchange where
  function : String
  upstream : String
  settings : List (String × String)
  prompt : String
  status : ℕ
  response : String
  model : String
  sampling : List String
  seed : Option ℕ
  serverVersion : Option String
  truncated : Bool
  cachedTokenCount : ℕ
  answerLineCount : ℕ
  deriving DecidableEq, Inhabited

/-! ## Lean に渡された記録 -/

/-- 検証器から Lean に渡された値のすべて（Values.lean に書く）。declaredCommit だけは、宣言の値。
runValueChecks は、関数ごとの、本番の run の評価指標の値が、失敗したものも含めて、そのまま渡された run の数（GitHub と、agent のログの照合）。
rows は、値の場所ごとの、行の SHA-256（行に分けられる値だけ）。modelStructures は、モデルの場所ごとの構造。
trialScores は、試行の場所ごとの、選択の基準の指標の値。saveEpochs は、保存の関数の呼び出しごとの、その時点のエポック数。 -/
structure Record where
  artifact : Artifact
  downloadedArtifactDigest : String
  declaredCommit : String
  verifiedCommit : String
  declarationChecksumAtExperimentRun : String
  declarationChecksumAtVerification : String
  environment : Environment
  parallelism : Parallelism
  sampledUsage : SampledUsage
  maxMemoryMebibytes : ℕ
  code : ObservedCode
  datasetDownloads : List ObservedDatasetFile
  modelDownloads : List ObservedFile
  calls : List Call
  folderOperations : List FolderOperation
  fileWriters : List (String × List String)
  connections : List (String × ℕ)
  codeChecks : List CodeCheck
  server : ServerRecord
  exchanges : List Exchange
  promptTemplateChecks : List PromptTemplateCheck
  extractionChecks : List ExtractionCheck
  outputs : List (String × List ℚ)
  outputFlags : List (String × List Bool)
  experimentRunCount : ℕ
  runValueChecks : List (String × ℕ)
  agentLog : AgentLogCheck
  rows : List (String × List String)
  modelStructures : List (String × List Layer)
  trainingChecks : List TrainingCheck
  trialScores : List (String × ℚ)
  saveEpochs : List (String × ℕ)
  modelStates : List ModelState
  selectiveChecks : List SelectiveCheck
  paperCheck : PaperCheck
  paperJudgement : PaperJudgement
  literatureDownloads : List Literature
  literatureEntries : List LiteratureEntry
  literatureJudgements : List LiteratureJudgement
  literatureComparisons : List LiteratureComparison

/-! ## R の中で使う補助の定義 -/

/-- 関数 f の呼び出し（呼んだ順）。 -/
abbrev Record.callsOf (record : Record) (f : String) : List Call := record.calls.filter (·.function == f)

/-- 関数 f が送ったリクエスト（中継の記録）。 -/
abbrev Record.exchangesOf (record : Record) (f : String) : List Exchange := record.exchanges.filter (·.function == f)

/-- フォルダ folder を、operation（"read" か "write"）した関数と、ファイルの数。 -/
abbrev Record.operationsOn (record : Record) (operation folder : String) : List (String × ℕ) :=
  (record.folderOperations.filter (fun o => o.operation == operation && o.folder == folder)).map (fun o => (o.function, o.fileCount))

/-- 値の集まり ds の、行の SHA-256。 -/
abbrev Record.rowsOf (record : Record) (ds : List ObservedValue) : List String :=
  ds.flatMap (fun d => (List.lookup d.location record.rows).getD [])

/-- 関数 f の呼び出しで、入力に xs の i 番目があり、出力に ys の i 番目があるものが、どの i にもある。 -/
abbrev CallsMap (record : Record) (f : String) (input output : Call → List ObservedValue) (xs ys : List ObservedValue) : Prop :=
  xs.length = ys.length ∧ ∀ p ∈ xs.zip ys, ∃ c ∈ record.calls, c.function = f ∧ p.1 ∈ input c ∧ p.2 ∈ output c

/-- 関数 F のどの呼び出しでも、宣言した引数（設定値）が、同じ値で渡されている。 -/
abbrev DeclaredFunction.settingsMatch (record : Record) (F : DeclaredFunction) : Prop :=
  ∀ c ∈ record.callsOf F.name, ∀ s ∈ F.settings, s ∈ c.settings

/-- agent のログの照合で、hook の値が付いていない呼び出し、合わない値、ログのブランチの書き換えと削除が、どれも無い。 -/
abbrev AgentLogIntact (record : Record) : Prop :=
  record.agentLog.unanchoredToolCallCount = 0 ∧ record.agentLog.mismatchedAnchorCount = 0 ∧ record.agentLog.rewriteCount = 0

/-- agent のログの照合で、ログは改変されておらず、実験の run の起動より後にもログが足され、照合したブラックリストに B があり、
B の場所は、道具の呼び出しの引数にも、戻り値の中身の行にも、現れていない。 -/
abbrev AgentDidNotView (record : Record) (B : Blacklist) : Prop :=
  AgentLogIntact record ∧ 0 < record.agentLog.pushCountAfterRunStart
  ∧ (∀ l ∈ B.locations, l ∈ record.agentLog.checkedLocations ∧ l ∉ record.agentLog.locationHits ∧ l ∉ record.agentLog.contentHits)
  ∧ ∀ h ∈ B.rowHashes, h ∈ record.agentLog.checkedRowHashes

/-! ## 公理に置く記号 -/

/-- その値は、AIRAS のパーサーが、artifact の決められた場所から読んだものである。 -/
opaque ParsedFromArtifact {α : Type} (artifact : Artifact) (value : α) : Prop

/-- Lean に渡すその値は、読んだ値を、機械的に直したものである。 -/
opaque ConvertedMechanically {α : Type} (value : α) : Prop

/-- 推論サーバーは、版、依存ライブラリの版、設定、デバイス、モデルの形式、指定したシードが同じなら、同じ乱数生成器を使い、同じ乱数を作る。 -/
opaque ServerRandomReproducible : Prop

/-- 図の場所 location から読んだ値は、記載 content と一致する。 -/
opaque FigureValueRead (location content : String) : Prop

/-! ## 共通の信頼性条件の定義

どの小分類でも同じ文で入る行（artifact の digest、仕様 S、乱数）。 -/

/-- artifact からの読み取り条件（GitHub）：取得した artifact の digest は、GitHub が記録した digest と一致する。 -/
abbrev DigestMatches (record : Record) : Prop := record.downloadedArtifactDigest = record.artifact.digest

namespace Specification
/-- コードの条件（Lean）：この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している。 -/
abbrev complete (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.specificationCheck.built = true
    ∧ k.specificationCheck.declarationsOutsideLibrary = [] ∧ k.specificationCheck.namesMissingFromLibrary = []
/-- コードの条件（形式化の忠実性検証（機械的検証））：仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある。 -/
abbrev codeAtLocation (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.codeLocationFound = true
/-- コードの条件（形式化の忠実性検証（機械的検証））：この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する。 -/
abbrev typesCorrespond (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.typeCheck.verdict = "pass"
/-- コードの条件（形式化の忠実性検証（機械的検証））：この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する。 -/
abbrev rangesMatch (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.rangeCheck.verdict = "pass"
/-- コードの条件（形式化の忠実性検証（機械的検証））：仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある。 -/
abbrev configurationInCode (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.configurationCheck.missingFromCode = []
/-- コードの条件（形式化の忠実性検証（機械的検証））：この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く）。 -/
abbrev callsInConfiguration (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.configurationCheck.outsideConfiguration = []
/-- コードの条件（形式化の忠実性検証（機械的検証））：この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す。 -/
abbrev failuresReported (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.behaviorCheck.hiddenFailures = []
/-- コードの条件（形式化の忠実性検証（機械的検証））：この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない）。 -/
abbrev sideEffectsDeclared (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.behaviorCheck.undeclaredSideEffects = []
/-- コードの条件（形式化の忠実性検証（LLM as a judge））：LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した。 -/
abbrev judgedSame (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.judgement.verdict = "same"
end Specification

/-- 乱数の条件（Lean）：Lean に渡されたシードは、宣言と一致する。 -/
abbrev SeedMatches (record : Record) (f : String) (seed : Option ℕ) : Prop := ∀ c ∈ record.callsOf f, c.seed = seed

/-- 乱数の条件（Lean）：Lean に渡された乱数生成器（ライブラリの生成器の名前）は、宣言と一致する。 -/
abbrev GeneratorMatches (record : Record) (f : String) (generator : Option String) : Prop :=
  ∀ c ∈ record.callsOf f, c.generator = generator

/-! ## 共通の補題（L01） -/

namespace L01
/-- artifact への記録条件（公理）：workflow ファイルが checkout した commit は、artifact に記録される。 -/
opaque checkoutRecorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された commit を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.verifiedCommit
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.verifiedCommit
/-- 宣言一致の条件（Lean）：対象の commit と、Lean に渡された commit が一致する。 -/
abbrev commitMatches (record : Record) : Prop := record.verifiedCommit = record.declaredCommit
/-- HARKing の条件（GitHub）：宣言は、実験の run が始まる前の commit に含まれている。 -/
abbrev declarationBeforeRun (record : Record) : Prop :=
  record.declarationChecksumAtVerification = record.declarationChecksumAtExperimentRun
end L01

/-- 共通の補題（commit の条件、HARKing の条件）。対象の commit は、宣言した commit（record.declaredCommit）。 -/
abbrev L01 (record : Record) : Prop :=
  L01.checkoutRecorded record.artifact ∧ DigestMatches record ∧ L01.parsed record ∧ L01.converted record
  ∧ L01.commitMatches record ∧ L01.declarationBeforeRun record

/-! ## ハードウェア・OS -/

/-! ### 信頼性条件の定義 -/
namespace UsesEnvironment
/-- artifact への記録条件（公理）：実験に使われた計算機の値（OS の名前と版、カーネルの版、CPU と GPU のデバイス名、コア数、スレッド数、メモリの容量、台数）は、プロセスの外で観測され、artifact に記録される。 -/
opaque machineRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：並列数（スレッド数、プロセス数、使う GPU の数）は、起動時に実験のプロセスに渡され、artifact に記録される。 -/
opaque parallelismRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：実験のプロセスの実行中の値（スレッド数、プロセス数、GPU を使うプロセスの数、メモリ使用量）は、実行中に観測され、artifact に記録される。 -/
opaque usageRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：実験のプロセスの最大メモリ使用量は、終了時に観測され、artifact に記録される。 -/
opaque maxMemoryRecorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.environment ∧ ParsedFromArtifact record.artifact record.parallelism
  ∧ ParsedFromArtifact record.artifact record.sampledUsage ∧ ParsedFromArtifact record.artifact record.maxMemoryMebibytes
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop :=
  ConvertedMechanically record.environment ∧ ConvertedMechanically record.parallelism
  ∧ ConvertedMechanically record.sampledUsage ∧ ConvertedMechanically record.maxMemoryMebibytes
/-- 宣言一致の条件（Lean）：Lean に渡された計算機の値は、宣言と一致する。 -/
abbrev environmentMatches (record : Record) (E : DeclaredHardwareAndOs) : Prop := record.environment = E.environment
/-- 宣言一致の条件（Lean）：Lean に渡された並列数は、宣言と一致する。 -/
abbrev parallelismMatches (record : Record) (E : DeclaredHardwareAndOs) : Prop := record.parallelism = E.parallelism
/-- 宣言一致の条件（Lean）：Lean に渡された実行中の値は、Lean に渡された並列数を超えない。 -/
abbrev usageWithinParallelism (record : Record) : Prop :=
  record.sampledUsage.peakThreadCount ≤ record.parallelism.threadCount * record.parallelism.processCount
  ∧ record.sampledUsage.peakProcessCount ≤ record.parallelism.processCount
  ∧ record.sampledUsage.peakGpuProcessCount ≤ record.parallelism.gpuCount
/-- 宣言一致の条件（Lean）：Lean に渡された実行中のメモリ使用量は、Lean に渡された最大メモリ使用量を超えない。 -/
abbrev usageWithinMaxMemory (record : Record) : Prop := record.sampledUsage.peakMemoryMebibytes ≤ record.maxMemoryMebibytes
/-- 宣言一致の条件（Lean）：Lean に渡された最大メモリ使用量は、宣言した上限以下である。 -/
abbrev maxMemoryWithinLimit (record : Record) (E : DeclaredHardwareAndOs) : Prop := record.maxMemoryMebibytes ≤ E.memoryUsageLimitMebibytes
end UsesEnvironment

/-! ### 定義 -/
/-- 計算環境 E を使用する。 -/
abbrev UsesEnvironment (record : Record) (E : DeclaredHardwareAndOs) : Prop :=
  L01 record
  ∧ UsesEnvironment.machineRecorded record.artifact ∧ UsesEnvironment.parallelismRecorded record.artifact
  ∧ UsesEnvironment.usageRecorded record.artifact ∧ UsesEnvironment.maxMemoryRecorded record.artifact
  ∧ DigestMatches record ∧ UsesEnvironment.parsed record ∧ UsesEnvironment.converted record
  ∧ UsesEnvironment.environmentMatches record E ∧ UsesEnvironment.parallelismMatches record E
  ∧ UsesEnvironment.usageWithinParallelism record ∧ UsesEnvironment.usageWithinMaxMemory record
  ∧ UsesEnvironment.maxMemoryWithinLimit record E

/-! ## コード・依存ライブラリ -/

/-! ### 信頼性条件の定義 -/
namespace UsesCode
/-- artifact への記録条件（公理）：実験に使われた言語と依存ライブラリの値（言語、ランタイムの版、依存ライブラリの名前と版、git から入れたライブラリの取得元と commit）は、プロセスの外で観測され、artifact に記録される。 -/
opaque languageRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：実行の値（実行コマンド、引数、設定）は、起動時に実験のプロセスに渡され、artifact に記録される。 -/
opaque executionRecorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.code
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.code
/-- 宣言一致の条件（Lean）：Lean に渡された言語と依存ライブラリの値は、宣言と一致する。 -/
abbrev languageMatches (record : Record) (K : DeclaredCode) : Prop :=
  record.code.language = K.language ∧ record.code.dependencies = K.dependencies
/-- 宣言一致の条件（Lean）：Lean に渡された git から入れたライブラリの取得元と commit は、宣言と一致する。 -/
abbrev gitDependenciesMatch (record : Record) (K : DeclaredCode) : Prop := record.code.gitDependencies = K.gitDependencies
/-- 宣言一致の条件（Lean）：Lean に渡された実行の値は、宣言と一致する。 -/
abbrev executionMatches (record : Record) (K : DeclaredCode) : Prop :=
  record.code.setupCommand = K.setupCommand ∧ record.code.command = K.command
  ∧ record.code.environmentVariables = K.environmentVariables
end UsesCode

/-! ### 定義 -/
/-- コードと依存ライブラリ K を使用する。 -/
abbrev UsesCode (record : Record) (K : DeclaredCode) : Prop :=
  L01 record ∧ UsesCode.languageRecorded record.artifact ∧ UsesCode.executionRecorded record.artifact
  ∧ DigestMatches record ∧ UsesCode.parsed record ∧ UsesCode.converted record
  ∧ UsesCode.languageMatches record K ∧ UsesCode.gitDependenciesMatch record K ∧ UsesCode.executionMatches record K

/-! ## データセットのダウンロード -/

/-! ### 信頼性条件の定義 -/
namespace DownloadsDataset
/-- artifact への記録条件（公理）：実験の前にダウンロードしたファイルの値（URL またはパス、ファイルのチェックサム、件数、項目）は、プロセスの外で観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.datasetDownloads
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.datasetDownloads
/-- 入力と出力の条件（Lean）：Lean に渡された、ダウンロードしたファイルの値（パス、チェックサム、件数、項目）は、ファイル Z の値と一致する。 -/
abbrev inRecord (record : Record) (Z : ObservedDatasetFile) : Prop := Z ∈ record.datasetDownloads
/-- 宣言一致の条件（Lean）：宣言したデータセットの URL またはパスは、Lean に渡された URL またはパスにある。 -/
abbrev declaredInRecord (record : Record) (X : DeclaredDataset) : Prop := ∃ d ∈ record.datasetDownloads, d.location = X.location
/-- 宣言一致の条件（Lean）：Lean に渡された URL またはパスは、宣言したデータセットのものである。 -/
abbrev onlyDeclared (record : Record) (X : DeclaredDataset) : Prop := ∀ d ∈ record.datasetDownloads, d.location = X.location
/-- 宣言一致の条件（Lean）：Lean に渡されたデータセットのファイルのチェックサムは、宣言と一致する。 -/
abbrev checksumMatches (record : Record) (X : DeclaredDataset) : Prop := ∀ d ∈ record.datasetDownloads, d.checksum = X.checksum
/-- 宣言一致の条件（Lean）：Lean に渡されたデータの件数と項目（名前、型、形）は、宣言と一致する。 -/
abbrev fieldsMatch (record : Record) (X : DeclaredDataset) : Prop :=
  ∀ d ∈ record.datasetDownloads, d.fields.length = X.fields.length ∧ ∀ field ∈ d.fields, field ∈ X.fields
end DownloadsDataset

/-! ### 定義 -/
/-- データセット X をダウンロードし、ファイル Z を得る。 -/
abbrev DownloadsDataset (record : Record) (X : DeclaredDataset) (Z : ObservedDatasetFile) : Prop :=
  L01 record ∧ DownloadsDataset.recorded record.artifact
  ∧ DigestMatches record ∧ DownloadsDataset.parsed record ∧ DownloadsDataset.converted record
  ∧ DownloadsDataset.inRecord record Z
  ∧ DownloadsDataset.declaredInRecord record X ∧ DownloadsDataset.onlyDeclared record X
  ∧ DownloadsDataset.checksumMatches record X ∧ DownloadsDataset.fieldsMatch record X

/-! ## データセットの読み込み -/

/-! ### 信頼性条件の定義 -/
namespace LoadsDataset
/-- artifact への記録条件（公理）：実験のプロセスの読み込みの値（関数の名前、引数、読み込んだファイルのチェックサム、読み込んだデータの件数、項目、値、読み書きした関数、読み書きしたファイル）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.folderOperations
  ∧ ParsedFromArtifact record.artifact record.rows
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop :=
  ConvertedMechanically record.calls ∧ ConvertedMechanically record.folderOperations ∧ ConvertedMechanically record.rows
/-- コードの条件（Lean）：Lean に渡された読み込みの呼び出しの数は、宣言した数と一致する。 -/
abbrev callCountMatches (record : Record) (F : DeclaredLoad) : Prop := (record.callsOf F.function.name).length = F.callCount
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredLoad) : Prop := F.function.settingsMatch record
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、読んだファイルがファイル Z、戻り値がデータセット Y のものがある。 -/
abbrev callMaps (record : Record) (Z : ObservedDatasetFile) (F : DeclaredLoad) (Y : List ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∃ d ∈ c.reads, d.checksum = some Z.checksum) ∧ c.returned = Y
/-- 入力と出力の条件（Lean）：データセット Y の件数と項目は、ファイル Z の件数と項目と一致する。 -/
abbrev shapeMatches (Z : ObservedDatasetFile) (Y : List ObservedValue) : Prop :=
  (∀ field ∈ Z.fields, field.count = Y.length) ∧ ∀ y ∈ Y, y.fields = Z.fields.map (·.name)
/-- 入力と出力の条件（Lean）：データセット Y の値は、ファイル Z の値と一致する。 -/
abbrev valuesMatch (Z : ObservedDatasetFile) (Y : List ObservedValue) : Prop := Y.map (·.checksum) = Z.rows.map some
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、ファイル Z のフォルダへの書き込みは無い。 -/
abbrev folderUnchanged (record : Record) (Z : ObservedDatasetFile) : Prop := record.operationsOn "write" Z.folder = []
/-- 宣言一致の条件（Lean）：宣言した説明変数と目的変数の項目は、データセット Y の項目と一致する。 -/
abbrev fieldsDeclared (F : DeclaredLoad) (Y : List ObservedValue) : Prop := ∀ y ∈ Y, y.fields.Perm (F.features ++ F.targets)
/-- リーク防止の条件（Lean）：（正解が別のファイルの場合）Lean に渡された正解のファイルの読み込みの関数は、評価指標の関数だけである。 -/
abbrev answerReadOnlyByEvaluation (record : Record) (F : DeclaredLoad) : Prop :=
  ∀ a ∈ F.answerFile.toList, ∀ c ∈ record.calls, (∃ d ∈ c.reads, d.location = a) → c.function ∈ F.evaluationFunctions
/-- リーク防止の条件（Agentのログを検証する（ブラックリストとの照合、ログの改変の検知））：（分割の関数が無い場合）agent は、テストデータの中身を閲覧していない。 -/
abbrev testDataNotViewed (record : Record) (F : DeclaredLoad) : Prop := F.testData.locations ≠ [] → AgentDidNotView record F.testData
end LoadsDataset

/-! ### 定義 -/
/-- ファイル Z を、関数 F で読み込み、データセット Y を得る。 -/
abbrev LoadsDataset (record : Record) (Z : ObservedDatasetFile) (F : DeclaredLoad) (Y : List ObservedValue) : Prop :=
  L01 record ∧ LoadsDataset.recorded record.artifact
  ∧ DigestMatches record ∧ LoadsDataset.parsed record ∧ LoadsDataset.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ LoadsDataset.callCountMatches record F ∧ LoadsDataset.functionMatches record F
  ∧ LoadsDataset.callMaps record Z F Y ∧ LoadsDataset.shapeMatches Z Y ∧ LoadsDataset.valuesMatch Z Y
  ∧ LoadsDataset.folderUnchanged record Z ∧ LoadsDataset.fieldsDeclared F Y
  ∧ LoadsDataset.answerReadOnlyByEvaluation record F ∧ LoadsDataset.testDataNotViewed record F

/-! ## 前処理の統計量の計算 -/

/-! ### 信頼性条件の定義 -/
namespace ComputesStatistics
/-- artifact への記録条件（公理）：実験のプロセスの統計量の計算の値（関数の名前、引数、渡されたデータ、返した統計量）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredStatisticsComputation) : Prop := F.function.settingsMatch record
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、入力がデータセット X、戻り値が統計量 S のものがある。 -/
abbrev callMaps (record : Record) (X : List ObservedValue) (F : DeclaredStatisticsComputation) (S : List ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ x ∈ X, x ∈ c.inputs) ∧ c.returned = S
/-- リーク防止の条件（Lean）：Lean に渡された記録で、関数 F に渡されたデータは、データセット X だけである。 -/
abbrev onlyInputData (record : Record) (X : List ObservedValue) (F : DeclaredStatisticsComputation) : Prop :=
  ∀ c ∈ record.callsOf F.function.name, ∀ d ∈ c.inputs, d ∈ X
end ComputesStatistics

/-! ### 定義 -/
/-- データセット X から、関数 F で、前処理の統計量 S を計算する。 -/
abbrev ComputesStatistics (record : Record) (X : List ObservedValue) (F : DeclaredStatisticsComputation) (S : List ObservedValue) : Prop :=
  L01 record ∧ ComputesStatistics.recorded record.artifact
  ∧ DigestMatches record ∧ ComputesStatistics.parsed record ∧ ComputesStatistics.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ ComputesStatistics.functionMatches record F ∧ ComputesStatistics.callMaps record X F S
  ∧ ComputesStatistics.onlyInputData record X F

/-! ## データセットの前処理 -/

/-! ### 信頼性条件の定義 -/
namespace Preprocesses
/-- artifact への記録条件（公理）：実験のプロセスの前処理の値（関数の名前、引数、渡されたデータ、渡された統計量、返したデータ、渡されたシード、使われた乱数生成器の名前）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
/-- コードの条件（Lean）：Lean に渡された前処理の呼び出しの数は、宣言した数と一致する。 -/
abbrev callCountMatches (record : Record) (F : DeclaredPreprocess) : Prop := (record.callsOf F.function.name).length = F.callCount
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredPreprocess) : Prop := F.function.settingsMatch record
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、入力がデータセット X と統計量 S、戻り値がデータセット Y のものがある。 -/
abbrev callMaps (record : Record) (X S : List ObservedValue) (F : DeclaredPreprocess) (Y : List ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ x ∈ X, x ∈ c.inputs) ∧ (∀ s ∈ S, s ∈ c.inputs) ∧ c.returned = Y
end Preprocesses

/-! ### 定義 -/
/-- データセット X を、統計量 S を使い、関数 F で前処理し、データセット Y を得る（統計量を使わない前処理では、S は空）。 -/
abbrev Preprocesses (record : Record) (X S : List ObservedValue) (F : DeclaredPreprocess) (Y : List ObservedValue) : Prop :=
  L01 record ∧ Preprocesses.recorded record.artifact
  ∧ DigestMatches record ∧ Preprocesses.parsed record ∧ Preprocesses.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ Preprocesses.callCountMatches record F ∧ Preprocesses.functionMatches record F
  ∧ Preprocesses.callMaps record X S F Y
  ∧ SeedMatches record F.function.name F.seed ∧ GeneratorMatches record F.function.name F.generator

/-! ## データセットの分割 -/

/-! ### 信頼性条件の定義 -/
namespace Splits
/-- artifact への記録条件（公理）：実験のプロセスの分割の値（関数の名前、引数、渡されたデータ、返したデータ、渡されたシード、使われた乱数生成器の名前）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.rows
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.rows
/-- コードの条件（Lean）：Lean に渡された分割の呼び出しの数は、宣言した数と一致する。 -/
abbrev callCountMatches (record : Record) (F : DeclaredSplit) : Prop := (record.callsOf F.function.name).length = F.callCount
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredSplit) : Prop := F.function.settingsMatch record
/-- コードの条件（Lean）：Lean に渡された分割の出力の行は、Lean に渡された分割の入力の行のどれかと一致する。 -/
abbrev outputRowsFromInput (record : Record) (X Y₁ Y₂ : List ObservedValue) : Prop :=
  ∀ r ∈ record.rowsOf (Y₁ ++ Y₂), r ∈ record.rowsOf X
/-- コードの条件（Lean）：Lean に渡された分割の出力のデータの件数は、宣言した割合のとおりである。 -/
abbrev countsMatch (record : Record) (F : DeclaredSplit) (Y₁ Y₂ : List ObservedValue) : Prop :=
  (record.rowsOf Y₁).length = F.trainCount ∧ (record.rowsOf Y₂).length = F.testCount
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、入力がデータセット X、戻り値が訓練データ Y₁ とテストデータ Y₂ のものがある。 -/
abbrev callMaps (record : Record) (X : List ObservedValue) (F : DeclaredSplit) (Y₁ Y₂ : List ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ x ∈ X, x ∈ c.inputs) ∧ c.returned = Y₁ ++ Y₂
/-- リーク防止の条件（Lean）：Lean に渡された分割の出力のデータの行は、互いに重ならない。 -/
abbrev noOverlap (record : Record) (Y₁ Y₂ : List ObservedValue) : Prop := ∀ r ∈ record.rowsOf Y₁, r ∉ record.rowsOf Y₂
/-- リーク防止の条件（Agentのログを検証する（ブラックリストとの照合、ログの改変の検知））：agent は、テストデータの中身を閲覧していない。 -/
abbrev testDataNotViewed (record : Record) (F : DeclaredSplit) : Prop := F.testData.locations ≠ [] ∧ AgentDidNotView record F.testData
/-- チェリーピックの条件（Lean）：Lean に渡された分割の出力のデータの行を合わせると、Lean に渡された分割の入力のデータの全件になる。 -/
abbrev allRowsUsed (record : Record) (X Y₁ Y₂ : List ObservedValue) : Prop := (record.rowsOf (Y₁ ++ Y₂)).Perm (record.rowsOf X)
end Splits

/-! ### 定義 -/
/-- データセット X を、関数 F で分割し、訓練データ Y₁ とテストデータ Y₂ を得る。 -/
abbrev Splits (record : Record) (X : List ObservedValue) (F : DeclaredSplit) (Y₁ Y₂ : List ObservedValue) : Prop :=
  L01 record ∧ Splits.recorded record.artifact
  ∧ DigestMatches record ∧ Splits.parsed record ∧ Splits.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ Splits.callCountMatches record F ∧ Splits.functionMatches record F
  ∧ Splits.outputRowsFromInput record X Y₁ Y₂ ∧ Splits.countsMatch record F Y₁ Y₂
  ∧ Splits.callMaps record X F Y₁ Y₂ ∧ Splits.noOverlap record Y₁ Y₂ ∧ Splits.testDataNotViewed record F
  ∧ Splits.allRowsUsed record X Y₁ Y₂
  ∧ SeedMatches record F.function.name F.seed ∧ GeneratorMatches record F.function.name F.generator

/-! ## モデルのダウンロード -/

/-! ### 信頼性条件の定義 -/
namespace DownloadsModel
/-- artifact への記録条件（公理）：実験の前にダウンロードしたモデルのファイルの値（URL またはパス（識別子、revision）、ファイルのチェックサム）は、プロセスの外で観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.modelDownloads
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.modelDownloads
/-- 入力と出力の条件（Lean）：Lean に渡された、ダウンロードしたモデルのファイルの値（パス、チェックサム）は、ファイル Z の値と一致する。 -/
abbrev inRecord (record : Record) (Z : ObservedFile) : Prop := Z ∈ record.modelDownloads
/-- 宣言一致の条件（Lean）：宣言したモデルの重みの URL またはパス（識別子、revision）は、Lean に渡された URL またはパスにある。 -/
abbrev declaredInRecord (record : Record) (M : DeclaredModel) : Prop := ∃ d ∈ record.modelDownloads, d.location = M.location
/-- 宣言一致の条件（Lean）：Lean に渡されたモデルのファイルのチェックサムは、宣言と一致する。 -/
abbrev checksumMatches (record : Record) (M : DeclaredModel) : Prop :=
  ∀ d ∈ record.modelDownloads, d.location = M.location → d.checksum = M.checksum
end DownloadsModel

/-! ### 定義 -/
/-- モデル M をダウンロードし、ファイル Z を得る。 -/
abbrev DownloadsModel (record : Record) (M : DeclaredModel) (Z : ObservedFile) : Prop :=
  L01 record ∧ DownloadsModel.recorded record.artifact
  ∧ DigestMatches record ∧ DownloadsModel.parsed record ∧ DownloadsModel.converted record
  ∧ DownloadsModel.inRecord record Z ∧ DownloadsModel.declaredInRecord record M ∧ DownloadsModel.checksumMatches record M

/-! ## モデルの初期化 -/

/-! ### 信頼性条件の定義 -/
namespace InitializesModel
/-- artifact への記録条件（公理）：実験のプロセスの初期化の値（関数の名前、引数、読み込んだ重みのチェックサム、返したモデルの構造、渡されたシード、使われた乱数生成器の名前）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.modelStructures
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.modelStructures
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredInitialize) : Prop := F.function.settingsMatch record
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、（重みを読む場合は）読んだ重みのファイルがファイル Z、戻り値がモデル M のものがある。 -/
abbrev callMaps (record : Record) (F : DeclaredInitialize) (Z : Option ObservedFile) (M : ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name
    ∧ (∀ z ∈ Z.toList, ∃ d ∈ c.reads, d.checksum = some z.checksum) ∧ M ∈ c.returned
/-- 宣言一致の条件（Lean）：Lean に渡されたモデルの構造（層の種類と大きさ）は、宣言と一致する。 -/
abbrev layersMatch (record : Record) (F : DeclaredInitialize) (M : ObservedValue) : Prop :=
  List.lookup M.location record.modelStructures = some F.layers
end InitializesModel

/-! ### 定義 -/
/-- 関数 F でモデルを初期化し、モデル M を得る（重みを読む場合は、ファイル Z から）。 -/
abbrev InitializesModel (record : Record) (F : DeclaredInitialize) (Z : Option ObservedFile) (M : ObservedValue) : Prop :=
  L01 record ∧ InitializesModel.recorded record.artifact
  ∧ DigestMatches record ∧ InitializesModel.parsed record ∧ InitializesModel.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ InitializesModel.functionMatches record F ∧ InitializesModel.callMaps record F Z M ∧ InitializesModel.layersMatch record F M
  ∧ SeedMatches record F.function.name F.seed ∧ GeneratorMatches record F.function.name F.generator

/-! ## 学習・フィッティング -/

/-! ### 信頼性条件の定義 -/
namespace Trains
/-- artifact への記録条件（公理）：実験のプロセスの学習の値（関数の名前、引数（設定値）、渡されたモデル、渡されたデータ、使われた最適化手法と損失関数、エポックごとの入力の行、繰り返した回数、渡されたシード、使われた乱数生成器の名前）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.trainingChecks
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.trainingChecks
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数（設定値）は、宣言と一致する。 -/
abbrev settingsMatch (record : Record) (F : DeclaredTraining) (θ : DeclaredTrainingSettings) : Prop :=
  ∀ c ∈ record.callsOf F.function.name, ∀ s ∈ θ.settings, s ∈ c.settings
/-- コードの条件（Lean）：Lean に渡された最適化手法（名前、設定値）と損失関数は、宣言と一致する。 -/
abbrev optimizerMatches (record : Record) (F : DeclaredTraining) : Prop :=
  ∃ k ∈ record.trainingChecks, k.function = F.function.name ∧ k.optimizer = F.optimizer
    ∧ k.optimizerSettings = F.optimizerSettings ∧ k.loss = F.loss
/-- コードの条件（Lean）：（設定値をその場で生成する探索の場合）Lean に渡された引数（設定値）は、どの試行でも、宣言した範囲に入っている。 -/
abbrev settingsInRanges (record : Record) (F : DeclaredTraining) (θ : DeclaredTrainingSettings) : Prop :=
  ∀ ranges ∈ θ.ranges.toList, ∀ c ∈ record.callsOf F.function.name, ∀ r ∈ ranges,
    ∃ v ∈ (List.lookup r.1 c.numericSettings).toList, r.2.1 ≤ v ∧ v ≤ r.2.2
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、入力がモデル M とデータ D、戻り値がモデル M′ のものがある。 -/
abbrev callMaps (record : Record) (M : ObservedValue) (D : List ObservedValue) (F : DeclaredTraining) (M' : ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ M ∈ c.inputs ∧ (∀ d ∈ D, d ∈ c.inputs) ∧ M' ∈ c.returned
/-- リーク防止の条件（Lean）：Lean に渡された記録で、関数 F に渡されたデータは、データ D だけである。 -/
abbrev onlyInputData (record : Record) (M : ObservedValue) (D : List ObservedValue) (F : DeclaredTraining) : Prop :=
  ∀ c ∈ record.callsOf F.function.name, ∀ d ∈ c.inputs, d ≠ M → d ∈ D
/-- チェリーピックの条件（Lean）：Lean に渡された学習の繰り返しの回数は、宣言したエポック数と一致する。 -/
abbrev epochCountMatches (record : Record) (F : DeclaredTraining) (θ : DeclaredTrainingSettings) : Prop :=
  ∀ k ∈ record.trainingChecks, k.function = F.function.name → k.epochRows.length = θ.epochs
/-- チェリーピックの条件（Lean）：どのエポックでも、Lean に渡された学習の入力の行は、データ D の行と一致する。 -/
abbrev epochRowsMatch (record : Record) (D : List ObservedValue) (F : DeclaredTraining) : Prop :=
  ∀ k ∈ record.trainingChecks, k.function = F.function.name → ∀ e ∈ k.epochRows, e.Perm (record.rowsOf D)
end Trains

/-! ### 定義 -/
/-- モデル M を、データ D で、関数 F（設定値 θ）で学習し、モデル M′ を得る。 -/
abbrev Trains (record : Record) (M : ObservedValue) (D : List ObservedValue) (F : DeclaredTraining) (θ : DeclaredTrainingSettings) (M' : ObservedValue) : Prop :=
  L01 record ∧ Trains.recorded record.artifact
  ∧ DigestMatches record ∧ Trains.parsed record ∧ Trains.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ Trains.settingsMatch record F θ ∧ Trains.optimizerMatches record F ∧ Trains.settingsInRanges record F θ
  ∧ Trains.callMaps record M D F M' ∧ Trains.onlyInputData record M D F
  ∧ Trains.epochCountMatches record F θ ∧ Trains.epochRowsMatch record D F
  ∧ SeedMatches record F.function.name F.seed ∧ GeneratorMatches record F.function.name F.generator

/-! ## モデル選択 -/

/-! ### 信頼性条件の定義 -/
namespace SelectsModel
/-- artifact への記録条件（公理）：実験のプロセスの選択の値（関数の名前、引数（設定値）、実行された試行、渡された試行、渡されたデータ、選ばれた試行）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.trialScores
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.trialScores
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数（設定値）は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredSelection) : Prop := F.function.settingsMatch record
/-- コードの条件（Lean）：Lean に渡された選択の出力の試行は、Lean に渡された選択の入力の試行の中で、宣言した基準で最もよいものである。 -/
abbrev bestSelected (record : Record) (Θ : List ObservedValue) (F : DeclaredSelection) (M : ObservedValue) : Prop :=
  M ∈ Θ ∧ (∀ t ∈ Θ, (List.lookup t.location record.trialScores).isSome)
  ∧ ∀ s ∈ (List.lookup M.location record.trialScores).toList, ∀ t ∈ Θ, ∀ u ∈ (List.lookup t.location record.trialScores).toList,
      (F.maximize = true → u ≤ s) ∧ (F.maximize = false → s ≤ u)
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、入力が試行の集まり Θ、戻り値がモデル M のものがある。 -/
abbrev callMaps (record : Record) (Θ : List ObservedValue) (F : DeclaredSelection) (M : ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ t ∈ Θ, t ∈ c.inputs) ∧ M ∈ c.returned
/-- リーク防止の条件（Lean）：Lean に渡された記録で、関数 F に渡されたものは、試行の集まり Θ だけである。 -/
abbrev onlyTrials (record : Record) (Θ : List ObservedValue) (F : DeclaredSelection) : Prop :=
  ∀ c ∈ record.callsOf F.function.name, ∀ d ∈ c.inputs, d ∈ Θ
/-- チェリーピックの条件（Lean）：Lean に渡された試行の実行の回数は、宣言した試行の回数と一致する。 -/
abbrev trialCountMatches (record : Record) (F : DeclaredSelection) : Prop := (record.callsOf F.trialFunction).length = F.trialCount
/-- チェリーピックの条件（Lean）：リポジトリの本番の run で実行された試行は、失敗したものも含めて、選択に渡されている。 -/
abbrev trialsPassed (record : Record) (Θ : List ObservedValue) (F : DeclaredSelection) : Prop :=
  (record.callsOf F.trialFunction).length = Θ.length ∧ ∀ c ∈ record.callsOf F.trialFunction, ∀ r ∈ c.returned, r ∈ Θ
end SelectsModel

/-! ### 定義 -/
/-- 試行の集まり Θ から、関数 F でモデルを選択し、モデル M を得る。 -/
abbrev SelectsModel (record : Record) (Θ : List ObservedValue) (F : DeclaredSelection) (M : ObservedValue) : Prop :=
  L01 record ∧ SelectsModel.recorded record.artifact
  ∧ DigestMatches record ∧ SelectsModel.parsed record ∧ SelectsModel.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ SelectsModel.functionMatches record F ∧ SelectsModel.bestSelected record Θ F M
  ∧ SelectsModel.callMaps record Θ F M ∧ SelectsModel.onlyTrials record Θ F
  ∧ SelectsModel.trialCountMatches record F ∧ SelectsModel.trialsPassed record Θ F

/-! ## モデルの保存・読み込み -/

/-! ### 信頼性条件の定義 -/
namespace SavesAndLoadsModel
/-- artifact への記録条件（公理）：実験のプロセスの保存と読み込みの値（関数の名前、引数（保存先のパス）、渡されたモデル、呼ばれた時点、読み込んだファイル、返したモデル）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.saveEpochs
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.saveEpochs
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数（保存先のパス）は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredSaveLoad) : Prop := F.save.settingsMatch record
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の保存の呼び出しで、入力がモデル M、保存先が宣言したパスのものがある。 -/
abbrev saveMaps (record : Record) (M : ObservedValue) (F : DeclaredSaveLoad) : Prop :=
  ∃ c ∈ record.calls, c.function = F.save.name ∧ M ∈ c.inputs ∧ ∃ w ∈ c.writes, w.location = F.path
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の読み込みの呼び出しで、読んだファイルが宣言した保存先のパスのファイル、戻り値がモデル M′ のものがある。 -/
abbrev loadMaps (record : Record) (F : DeclaredSaveLoad) (M' : ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.load ∧ (∃ r ∈ c.reads, r.location = F.path) ∧ M' ∈ c.returned
/-- 入力と出力の条件（Lean）：保存されたファイルのチェックサムは、実験時に読み込んだモデルのファイルのチェックサムと一致する。 -/
abbrev savedFileLoaded (record : Record) (F : DeclaredSaveLoad) : Prop :=
  ∀ c ∈ record.callsOf F.save.name, ∀ w ∈ c.writes, w.location = F.path →
    ∀ c' ∈ record.callsOf F.load, ∀ r ∈ c'.reads, r.location = F.path → r.checksum = w.checksum
/-- チェリーピックの条件（Lean）：Lean に渡された保存の呼び出しの時点は、宣言したエポック数と一致する。 -/
abbrev saveEpochMatches (record : Record) (F : DeclaredSaveLoad) : Prop :=
  (record.saveEpochs.filter (·.1 == F.save.name)).length = (record.callsOf F.save.name).length
  ∧ ∀ p ∈ record.saveEpochs, p.1 = F.save.name → p.2 = F.epoch
end SavesAndLoadsModel

/-! ### 定義 -/
/-- モデル M を、関数 F で保存し、読み込み、モデル M′ を得る。 -/
abbrev SavesAndLoadsModel (record : Record) (M : ObservedValue) (F : DeclaredSaveLoad) (M' : ObservedValue) : Prop :=
  L01 record ∧ SavesAndLoadsModel.recorded record.artifact
  ∧ DigestMatches record ∧ SavesAndLoadsModel.parsed record ∧ SavesAndLoadsModel.converted record
  ∧ Specification.complete record F.save.specification ∧ Specification.codeAtLocation record F.save.specification
  ∧ Specification.typesCorrespond record F.save.specification ∧ Specification.rangesMatch record F.save.specification
  ∧ Specification.configurationInCode record F.save.specification ∧ Specification.callsInConfiguration record F.save.specification
  ∧ Specification.failuresReported record F.save.specification ∧ Specification.sideEffectsDeclared record F.save.specification
  ∧ Specification.judgedSame record F.save.specification
  ∧ SavesAndLoadsModel.functionMatches record F
  ∧ SavesAndLoadsModel.saveMaps record M F ∧ SavesAndLoadsModel.loadMaps record F M' ∧ SavesAndLoadsModel.savedFileLoaded record F
  ∧ SavesAndLoadsModel.saveEpochMatches record F

/-! ## 推論・予測 -/

/-! ### 信頼性条件の定義 -/
namespace Infers
/-- artifact への記録条件（公理）：実験のプロセスの推論の値（関数の名前、引数（設定値）、渡されたモデル、推論の後のモデル、推論のモード、渡されたデータ、返した予測値、渡されたシード、使われた乱数生成器の名前）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.modelStates
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.modelStates
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数（設定値）は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredInference) : Prop := F.function.settingsMatch record
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、入力がモデル M とデータ D、戻り値が予測値 Ŷ のものがある。 -/
abbrev callMaps (record : Record) (M : ObservedValue) (D : List ObservedValue) (F : DeclaredInference) (Yhat : List ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ M ∈ c.inputs ∧ (∀ d ∈ D, d ∈ c.inputs) ∧ c.returned = Yhat
/-- リーク防止の条件（Lean）：Lean に渡された推論の入力のデータに、宣言した目的変数の項目は含まれていない。 -/
abbrev noTargetsInInput (record : Record) (F : DeclaredInference) : Prop :=
  ∀ c ∈ record.callsOf F.function.name, ∀ d ∈ c.inputs, ∀ t ∈ F.targets, t ∉ d.fields
/-- リーク防止の条件（Lean）：Lean に渡された推論の後のモデルは、Lean に渡された推論の前のモデルと一致する。 -/
abbrev modelUnchanged (record : Record) (F : DeclaredInference) : Prop :=
  (record.modelStates.filter (·.function == F.function.name)).length = (record.callsOf F.function.name).length
  ∧ ∀ s ∈ record.modelStates, s.function = F.function.name → s.before = s.after
/-- リーク防止の条件（Lean）：Lean に渡された推論のモード（学習モードか、評価モードか）は、宣言と一致する。 -/
abbrev modeMatches (record : Record) (F : DeclaredInference) : Prop :=
  ∀ s ∈ record.modelStates, s.function = F.function.name → s.mode = F.mode
end Infers

/-! ### 定義 -/
/-- モデル M で、データ D を、関数 F で推論し、予測値 Ŷ を得る。 -/
abbrev Infers (record : Record) (M : ObservedValue) (D : List ObservedValue) (F : DeclaredInference) (Yhat : List ObservedValue) : Prop :=
  L01 record ∧ Infers.recorded record.artifact
  ∧ DigestMatches record ∧ Infers.parsed record ∧ Infers.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ Infers.functionMatches record F ∧ Infers.callMaps record M D F Yhat ∧ Infers.noTargetsInInput record F
  ∧ Infers.modelUnchanged record F ∧ Infers.modeMatches record F
  ∧ SeedMatches record F.function.name F.seed ∧ GeneratorMatches record F.function.name F.generator

/-! ## 推論サーバー -/

/-! ### 信頼性条件の定義 -/
namespace RunsInferenceServer
/-- artifact への記録条件（公理）：実験の前にダウンロードした推論サーバーのアーカイブの値（URL またはパス、ファイルのチェックサム）は、プロセスの外で観測され、artifact に記録される。 -/
opaque archiveRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：推論サーバーの実行の値（実行コマンド、引数）は、起動時に推論サーバーのプロセスに渡され、artifact に記録される。 -/
opaque executionRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：推論サーバーの並列数（スレッド数、プロセス数、使う GPU の数）は、起動時に推論サーバーのプロセスに渡され、artifact に記録される。 -/
opaque parallelismRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：推論サーバーのプロセスの実行中の値（スレッド数、プロセス数、GPU を使うプロセスの数、メモリ使用量）は、実行中に観測され、artifact に記録される。 -/
opaque usageRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：推論サーバーのプロセスの最大メモリ使用量は、終了時に観測され、artifact に記録される。 -/
opaque maxMemoryRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：推論サーバーが問い合わせに答えた値（コンテキスト長、リクエストの同時処理数、読み込んだモデルのファイルのパス）は、起動の後にプロセスの外で観測され、artifact に記録される。 -/
opaque answerRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：推論サーバーが読み込んだと答えたパスのファイルのチェックサムは、プロセスの外で観測され、artifact に記録される。 -/
opaque loadedModelRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：推論サーバーの出力のうち、リクエストの処理の終わりの行は、プロセスの外で観測され、artifact に記録される。 -/
opaque logRecorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.server ∧ ParsedFromArtifact record.artifact record.exchanges
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.server ∧ ConvertedMechanically record.exchanges
/-- コードの条件（なし（計算の順番は観測できない））：浮動小数点の計算の順番は、実行ごとに同じである。 -/
opaque floatingPointOrderFixed : Prop
/-- 入力と出力の条件（Lean）：Lean に渡された、推論サーバーが読み込んだモデルのファイルのチェックサムは、ファイル Z のチェックサムと一致する。 -/
abbrev loadedModelMatches (record : Record) (Z : ObservedFile) : Prop := record.server.loadedModelChecksum = Z.checksum
/-- 入力と出力の条件（Lean）：Lean に渡されたモデルの入力のプロンプトは、中継が記録したリクエストのプロンプトに、宣言した chat template と思考の有無を当てたものと一致する。 -/
abbrev chatTemplateApplied (record : Record) (H : DeclaredInferenceServer) : Prop :=
  record.server.chatTemplateCheck.templateChecksum = H.chatTemplateChecksum ∧ record.server.chatTemplateCheck.thinking = H.thinking
  ∧ record.server.chatTemplateCheck.mismatchedPromptCount = 0
/-- 入力と出力の条件（Lean）：Lean に渡された、推論サーバーがコンテキスト長に達して生成を打ち切ったレスポンスの数は、0 である。 -/
abbrev noTruncation (record : Record) : Prop := ∀ e ∈ record.exchanges, e.truncated = false
/-- 入力と出力の条件（Lean）：Lean に渡された、推論サーバーが処理したリクエストの数は、中継が記録したリクエストの数と一致する。 -/
abbrev processedCountMatches (record : Record) : Prop := record.server.processedRequestCount = record.exchanges.length
/-- 宣言一致の条件（Lean）：Lean に渡された推論サーバーのアーカイブのチェックサムは、宣言と一致する。 -/
abbrev archiveMatches (record : Record) (H : DeclaredInferenceServer) : Prop := record.server.archive.checksum = H.archiveChecksum
/-- 宣言一致の条件（Lean）：Lean に渡された推論サーバーの実行の値（実行コマンド、引数）は、宣言と一致する。 -/
abbrev commandMatches (record : Record) (H : DeclaredInferenceServer) : Prop := record.server.command = H.command
/-- 宣言一致の条件（Lean）：Lean に渡された推論サーバーの並列数は、宣言と一致する。 -/
abbrev parallelismMatches (record : Record) (H : DeclaredInferenceServer) : Prop := record.server.parallelism = H.parallelism
/-- 宣言一致の条件（Lean）：Lean に渡された推論サーバーの実行中の値は、Lean に渡された推論サーバーの並列数を超えない。 -/
abbrev usageWithinParallelism (record : Record) : Prop :=
  record.server.sampledUsage.peakThreadCount ≤ record.server.parallelism.threadCount * record.server.parallelism.processCount
  ∧ record.server.sampledUsage.peakProcessCount ≤ record.server.parallelism.processCount
  ∧ record.server.sampledUsage.peakGpuProcessCount ≤ record.server.parallelism.gpuCount
/-- 宣言一致の条件（Lean）：Lean に渡された推論サーバーの実行中のメモリ使用量は、Lean に渡された推論サーバーの最大メモリ使用量を超えない。 -/
abbrev usageWithinMaxMemory (record : Record) : Prop :=
  record.server.sampledUsage.peakMemoryMebibytes ≤ record.server.maxMemoryMebibytes
/-- 宣言一致の条件（Lean）：Lean に渡された推論サーバーの最大メモリ使用量は、宣言した上限以下である。 -/
abbrev maxMemoryWithinLimit (record : Record) (H : DeclaredInferenceServer) : Prop :=
  record.server.maxMemoryMebibytes ≤ H.memoryUsageLimitMebibytes
/-- 宣言一致の条件（Lean）：Lean に渡された推論サーバーのコンテキスト長は、宣言と一致する。 -/
abbrev contextLengthMatches (record : Record) (H : DeclaredInferenceServer) : Prop := record.server.contextLength = H.contextLength
/-- 宣言一致の条件（Lean）：Lean に渡された推論サーバーのリクエストの同時処理数は、宣言と一致する。 -/
abbrev concurrencyMatches (record : Record) (H : DeclaredInferenceServer) : Prop :=
  record.server.concurrentRequestCount = H.concurrentRequestCount
/-- 宣言一致の条件（Lean）：Lean に渡された推論サーバーがキャッシュから使い回したトークンの数は、すべてのリクエストで、0 である。 -/
abbrev noCachedTokens (record : Record) : Prop := ∀ e ∈ record.exchanges, e.cachedTokenCount = 0
end RunsInferenceServer

/-! ### 定義 -/
/-- 推論サーバー H で、ファイル Z のモデルを動かす。 -/
abbrev RunsInferenceServer (record : Record) (H : DeclaredInferenceServer) (Z : ObservedFile) : Prop :=
  L01 record
  ∧ RunsInferenceServer.archiveRecorded record.artifact ∧ RunsInferenceServer.executionRecorded record.artifact
  ∧ RunsInferenceServer.parallelismRecorded record.artifact ∧ RunsInferenceServer.usageRecorded record.artifact
  ∧ RunsInferenceServer.maxMemoryRecorded record.artifact ∧ RunsInferenceServer.answerRecorded record.artifact
  ∧ RunsInferenceServer.loadedModelRecorded record.artifact ∧ RunsInferenceServer.logRecorded record.artifact
  ∧ DigestMatches record ∧ RunsInferenceServer.parsed record ∧ RunsInferenceServer.converted record
  ∧ RunsInferenceServer.floatingPointOrderFixed
  ∧ RunsInferenceServer.loadedModelMatches record Z ∧ RunsInferenceServer.chatTemplateApplied record H
  ∧ RunsInferenceServer.noTruncation record ∧ RunsInferenceServer.processedCountMatches record
  ∧ RunsInferenceServer.archiveMatches record H ∧ RunsInferenceServer.commandMatches record H
  ∧ RunsInferenceServer.parallelismMatches record H ∧ RunsInferenceServer.usageWithinParallelism record
  ∧ RunsInferenceServer.usageWithinMaxMemory record ∧ RunsInferenceServer.maxMemoryWithinLimit record H
  ∧ RunsInferenceServer.contextLengthMatches record H ∧ RunsInferenceServer.concurrencyMatches record H
  ∧ RunsInferenceServer.noCachedTokens record

/-! ## プロンプトの作成 -/

/-! ### 信頼性条件の定義 -/
namespace CreatesPrompts
/-- artifact への記録条件（公理）：実験のプロセスのプロンプトの作成の値（読み書きした関数、読み書きしたファイル）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.folderOperations
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.folderOperations
/-- コードの条件（Lean）：Lean に渡されたプロンプトの書き込みの関数とファイルの数は、宣言と一致する。 -/
abbrev writesMatch (record : Record) (F : DeclaredPromptCreation) : Prop :=
  record.operationsOn "write" F.promptWrites.folder = F.promptWrites.functions
/-- 入力と出力の条件（Lean）：Lean に渡された記録で、関数 F が読んだデータはデータ D、書き込んだプロンプトはプロンプト P と一致する。 -/
abbrev callsMap (record : Record) (D : List ObservedValue) (F : DeclaredPromptCreation) (P : List ObservedValue) : Prop :=
  CallsMap record F.function.name Call.inputs Call.writes D P
/-- 入力と出力の条件（Lean）：（ひな形を使う場合）プロンプト P は、宣言したプロンプトのひな形に、データ D を埋め込んだものと一致する。 -/
abbrev templateApplied (record : Record) (D : List ObservedValue) (F : DeclaredPromptCreation) (P : List ObservedValue) : Prop :=
  ∀ t ∈ F.template.toList, ∃ k ∈ record.promptTemplateChecks,
    k.template = t.template ∧ k.placeholder = t.placeholder ∧ k.pairs = D.zip P ∧ k.mismatched = []
end CreatesPrompts

/-! ### 定義 -/
/-- データ D から、関数 F で、プロンプト P を作る。 -/
abbrev CreatesPrompts (record : Record) (D : List ObservedValue) (F : DeclaredPromptCreation) (P : List ObservedValue) : Prop :=
  L01 record ∧ CreatesPrompts.recorded record.artifact
  ∧ DigestMatches record ∧ CreatesPrompts.parsed record ∧ CreatesPrompts.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ CreatesPrompts.writesMatch record F ∧ CreatesPrompts.callsMap record D F P ∧ CreatesPrompts.templateApplied record D F P

/-! ## LLM の呼び出し -/

/-! ### 信頼性条件の定義 -/
namespace CallsLlm
/-- artifact への記録条件（公理）：実験のプロセスの LLM の呼び出しの値（読み書きした関数、読み書きしたファイル、接続先）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact への記録条件（公理）：実験のプロセスの通信の値（送り先、リクエスト、レスポンス）は、プロセスの外の中継で観測され、artifact に記録される。 -/
opaque exchangesRecorded (artifact : Artifact) : Prop
/-- artifact への記録条件（Lean）：Lean に渡された実験のプロセスの接続先は、中継だけである。 -/
abbrev connectionsOnlyRelay (record : Record) (F : DeclaredLlmCall) : Prop := record.connections = F.connections
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.folderOperations
  ∧ ParsedFromArtifact record.artifact record.connections ∧ ParsedFromArtifact record.artifact record.exchanges
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop :=
  ConvertedMechanically record.calls ∧ ConvertedMechanically record.folderOperations
  ∧ ConvertedMechanically record.connections ∧ ConvertedMechanically record.exchanges
/-- コードの条件（Lean）：Lean に渡されたレスポンスの書き込みの関数とファイルの数は、宣言と一致する。 -/
abbrev responseWritesMatch (record : Record) (F : DeclaredLlmCall) : Prop :=
  record.operationsOn "write" F.responseWrites.folder = F.responseWrites.functions
/-- コードの条件（Lean）：Lean に渡されたリクエストの送り先と設定（モデルの名前、出力の上限）は、すべてのリクエストで、宣言と一致する。 -/
abbrev requestsMatch (record : Record) (F : DeclaredLlmCall) (θ : DeclaredLlmSettings) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.upstream = F.endpoint ∧ e.settings = θ.request
/-- コードの条件（Lean）：Lean に渡されたプロンプトの読み込みの関数とファイルの数は、宣言と一致する。 -/
abbrev promptReadsMatch (record : Record) (F : DeclaredLlmCall) : Prop :=
  record.operationsOn "read" F.promptReads.folder = F.promptReads.functions
/-- 入力と出力の条件（Lean）：関数 F のリクエストのプロンプトはすべてプロンプト P と一致する（並びは問わない）。 -/
abbrev requestPromptsMatch (record : Record) (P : List ObservedValue) (F : DeclaredLlmCall) : Prop :=
  ((record.exchangesOf F.function.name).map (fun e => some e.prompt)).Perm (P.map (·.checksum))
/-- 入力と出力の条件（Lean）：Lean に渡された、関数 F が書き込んだレスポンスは、中継が記録したレスポンスと一致する。 -/
abbrev writtenResponsesMatchRelay (record : Record) (F : DeclaredLlmCall) : Prop :=
  (((record.callsOf F.function.name).flatMap (·.writes)).map (·.checksum)).Perm
    ((record.exchangesOf F.function.name).map (fun e => some e.response))
/-- 入力と出力の条件（Lean）：Lean に渡された、関数 F が書き込んだレスポンスは、レスポンス A と一致する。 -/
abbrev callsMap (record : Record) (P : List ObservedValue) (F : DeclaredLlmCall) (A : List ObservedValue) : Prop :=
  CallsMap record F.function.name Call.inputs Call.writes P A
/-- 宣言一致の条件（Lean）：Lean に渡されたレスポンスのモデルの名前は、宣言と一致する。 -/
abbrev modelMatches (record : Record) (F : DeclaredLlmCall) (M : String) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.status = 200 → e.model = M
/-- 宣言一致の条件（Lean）：Lean に渡された推論サーバーの応答のサンプリングの設定値（温度、top-k、top-p、min-p、繰り返しのペナルティ、サンプラーの並び）は、宣言と一致する。すべてのリクエストで同じである。 -/
abbrev samplingMatches (record : Record) (F : DeclaredLlmCall) (θ : DeclaredLlmSettings) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.status = 200 → e.sampling = θ.sampling
/-- 宣言一致の条件（なし（提供元の側の記録が無い））：受け取ったレスポンスは、宣言したモデルが生成したものである。 -/
opaque generatedByDeclaredModel (M : String) : Prop
/-- リーク防止の条件（Lean）：Lean に渡されたリクエストのプロンプトに、正解のデータ（正解だけにある行）は含まれていない。 -/
abbrev noAnswerInPrompts (record : Record) (F : DeclaredLlmCall) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.answerLineCount = 0
/-- チェリーピックの条件（Lean）：Lean に渡された呼び出しの数は、失敗した呼び出しも含めて、宣言した数と一致する。 -/
abbrev requestCountMatches (record : Record) (F : DeclaredLlmCall) : Prop :=
  (record.exchangesOf F.function.name).length = F.requestCount
/-- 乱数の条件（Lean）：Lean に渡されたシードは、宣言と一致する。 -/
abbrev seedMatches (record : Record) (F : DeclaredLlmCall) (θ : DeclaredLlmSettings) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.status = 200 → e.seed = θ.seed
/-- 乱数の条件（Lean）：Lean に渡された、推論サーバーが返した版は、宣言と一致する。すべてのリクエストで同じである。 -/
abbrev serverVersionMatches (record : Record) (F : DeclaredLlmCall) (θ : DeclaredLlmSettings) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.status = 200 → e.serverVersion = θ.serverVersion
/-- 乱数の条件（なし（推論サーバーの中の処理は観測できない））：推論サーバー（llama.cpp、TGI、vLLM、SGLang、Ollama）は、版、依存ライブラリの版、設定、デバイス、モデルの形式、指定したシードが同じなら、同じ乱数生成器を使い、同じ乱数を作る。 -/
abbrev randomReproducible (θ : DeclaredLlmSettings) : Prop := θ.seed.isSome = true → ServerRandomReproducible
end CallsLlm

/-! ### 定義 -/
/-- プロンプト P を、関数 F で、LLM（モデル M、設定値 θ）に送り、レスポンス A を受け取る。 -/
abbrev CallsLlm (record : Record) (P : List ObservedValue) (F : DeclaredLlmCall) (M : String) (θ : DeclaredLlmSettings) (A : List ObservedValue) : Prop :=
  L01 record ∧ CallsLlm.recorded record.artifact ∧ CallsLlm.exchangesRecorded record.artifact ∧ CallsLlm.connectionsOnlyRelay record F
  ∧ DigestMatches record ∧ CallsLlm.parsed record ∧ CallsLlm.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ CallsLlm.responseWritesMatch record F ∧ CallsLlm.requestsMatch record F θ ∧ CallsLlm.promptReadsMatch record F
  ∧ CallsLlm.requestPromptsMatch record P F ∧ CallsLlm.writtenResponsesMatchRelay record F ∧ CallsLlm.callsMap record P F A
  ∧ CallsLlm.modelMatches record F M ∧ CallsLlm.samplingMatches record F θ ∧ CallsLlm.generatedByDeclaredModel M
  ∧ CallsLlm.noAnswerInPrompts record F ∧ CallsLlm.requestCountMatches record F
  ∧ CallsLlm.seedMatches record F θ ∧ CallsLlm.serverVersionMatches record F θ ∧ CallsLlm.randomReproducible θ

/-! ## LLM の出力 -/

/-! ### 信頼性条件の定義 -/
namespace ExtractsOutputs
/-- artifact への記録条件（公理）：実験のプロセスの取り出しの値（関数の名前、引数、読み書きした関数、読み書きしたファイル）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.folderOperations
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.folderOperations
/-- コードの条件（Lean）：Lean に渡された出力の書き込みの関数とファイルの数は、宣言と一致する。 -/
abbrev outputWritesMatch (record : Record) (F : DeclaredExtract) : Prop :=
  record.operationsOn "write" F.outputWrites.folder = F.outputWrites.functions
/-- コードの条件（Lean）：Lean に渡されたレスポンスの読み込みの関数とファイルの数は、宣言と一致する。 -/
abbrev responseReadsMatch (record : Record) (F : DeclaredExtract) : Prop :=
  record.operationsOn "read" F.responseReads.folder = F.responseReads.functions
/-- 入力と出力の条件（Lean）：Lean に渡された記録で、関数 F が読んだレスポンスはレスポンス A、書き込んだ出力は出力 O と一致する。 -/
abbrev callsMap (record : Record) (A : List ObservedValue) (F : DeclaredExtract) (O : List ObservedValue) : Prop :=
  CallsMap record F.function.name Call.inputs Call.writes A O
/-- 入力と出力の条件（Lean）：関数 F の取り出しの出力はすべて O であり、どれも空か F に渡されたものの文だけから成る。 -/
abbrev fromInputs (record : Record) (F : DeclaredExtract) (O : List ObservedValue) : Prop :=
  ∃ k ∈ record.extractionChecks, k.function = F.function.name ∧ k.outputs = O ∧ ∀ o ∈ O, o.isEmpty = true ∨ o ∈ k.fromInputs
/-- チェリーピックの条件（Lean）：Lean に渡された取り出しの出力の数は、取り出せなかったものも含めて、宣言した数と一致する。 -/
abbrev outputCountMatches (F : DeclaredExtract) (O : List ObservedValue) : Prop := O.length = F.outputCount
end ExtractsOutputs

/-! ### 定義 -/
/-- LLM のレスポンス A から、関数 F で、出力 O を取り出す。 -/
abbrev ExtractsOutputs (record : Record) (A : List ObservedValue) (F : DeclaredExtract) (O : List ObservedValue) : Prop :=
  L01 record ∧ ExtractsOutputs.recorded record.artifact
  ∧ DigestMatches record ∧ ExtractsOutputs.parsed record ∧ ExtractsOutputs.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ ExtractsOutputs.outputWritesMatch record F ∧ ExtractsOutputs.responseReadsMatch record F
  ∧ ExtractsOutputs.callsMap record A F O ∧ ExtractsOutputs.fromInputs record F O ∧ ExtractsOutputs.outputCountMatches F O

/-! ## 評価指標の計算 -/

/-! ### 信頼性条件の定義 -/
namespace ComputesMetric
/-- artifact への記録条件（公理）：実験のプロセスの評価指標の値（関数の名前、引数（設定値）、渡された予測値、渡された目的変数、返した値、読み書きした関数、読み書きしたファイル）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact への記録条件（GitHub）：artifact の宣言した出力の名前の値は評価指標の関数が返した値 V だけである（並びも同じ）。 -/
abbrev valuesOutput (record : Record) (F : DeclaredEvaluate) (V : List ObservedValue) : Prop :=
  List.lookup F.output record.outputs = some (V.filterMap (·.number))
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.fileWriters
  ∧ ParsedFromArtifact record.artifact record.outputs ∧ ParsedFromArtifact record.artifact record.outputFlags
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop :=
  ConvertedMechanically record.calls ∧ ConvertedMechanically record.fileWriters
  ∧ ConvertedMechanically record.outputs ∧ ConvertedMechanically record.outputFlags
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数（設定値）は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredEvaluate) : Prop := F.function.settingsMatch record
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、入力が予測値 Ŷ と正解 Y、戻り値が値 V のものがある。 -/
abbrev callsMap (record : Record) (Yhat Y : List ObservedValue) (F : DeclaredEvaluate) (V : List ObservedValue) : Prop :=
  Yhat.length = V.length
  ∧ ∀ p ∈ (Yhat.zip Y).zip V, ∃ c ∈ record.calls, c.function = F.function.name
      ∧ p.1.1 ∈ c.inputs ∧ p.1.2 ∈ c.inputs ∧ p.2 ∈ c.returned
/-- 入力と出力の条件（Lean）：予測値 Ŷ と正解 Y の行は、対応している。 -/
abbrev rowsAligned (record : Record) (Yhat Y : List ObservedValue) (F : DeclaredEvaluate) : Prop :=
  Yhat.length = Y.length ∧ ∀ p ∈ Yhat.zip Y, ∃ c ∈ record.callsOf F.function.name, p.1 ∈ c.inputs ∧ p.2 ∈ c.inputs
/-- チェリーピックの条件（Lean）：artifact の失敗の印の並びは値 V と 1 つずつ対応し、計算できなかった出力の値は宣言した値と一致する。 -/
abbrev failedValueMatches (record : Record) (F : DeclaredEvaluate) (V : List ObservedValue) : Prop :=
  (List.lookup F.flagOutput record.outputFlags).isSome
  ∧ ∀ flags ∈ (List.lookup F.flagOutput record.outputFlags).toList,
      flags.length = V.length ∧ ∀ p ∈ V.zip flags, p.2 = false → p.1.number = some F.failedValue
/-- チェリーピックの条件（Lean）：予測値 Ŷ のうち、空のものの数は、Lean に渡された、評価指標を計算できなかった出力の数以下である。 -/
abbrev emptyPredictionsFailed (record : Record) (Yhat : List ObservedValue) (F : DeclaredEvaluate) : Prop :=
  ∀ flags ∈ (List.lookup F.flagOutput record.outputFlags).toList, Yhat.countP ObservedValue.isEmpty ≤ flags.count false
/-- artifact への記録条件（Lean）：Lean に渡された実験の出力の書き込みの関数は、宣言と一致する。 -/
abbrev outputWritersMatch (record : Record) (F : DeclaredEvaluate) : Prop :=
  List.lookup F.outputFile record.fileWriters = some F.outputWriters
end ComputesMetric

/-! ### 定義 -/
/-- 予測値 Ŷ と正解 Y から、関数 F で評価指標を計算し、値 V を得る。 -/
abbrev ComputesMetric (record : Record) (Yhat Y : List ObservedValue) (F : DeclaredEvaluate) (V : List ObservedValue) : Prop :=
  L01 record ∧ ComputesMetric.recorded record.artifact ∧ ComputesMetric.valuesOutput record F V
  ∧ DigestMatches record ∧ ComputesMetric.parsed record ∧ ComputesMetric.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ ComputesMetric.functionMatches record F ∧ ComputesMetric.callsMap record Yhat Y F V ∧ ComputesMetric.rowsAligned record Yhat Y F
  ∧ ComputesMetric.failedValueMatches record F V ∧ ComputesMetric.emptyPredictionsFailed record Yhat F
  ∧ ComputesMetric.outputWritersMatch record F

/-! ## 集計 -/

/-! ### 信頼性条件の定義 -/
namespace Aggregates
/-- artifact への記録条件（公理）：実験のプロセスの集計の値（関数の名前、引数（設定値）、渡された値、返した値、読み書きした関数、読み書きしたファイル）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact への記録条件（GitHub）：artifact の宣言した出力の名前の値は集計の関数が返した値 G だけである。 -/
abbrev valueOutput (record : Record) (F : DeclaredAggregate) (G : ObservedValue) : Prop := List.lookup F.output record.outputs = some G.number.toList
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.fileWriters
  ∧ ParsedFromArtifact record.artifact record.outputs
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop :=
  ConvertedMechanically record.calls ∧ ConvertedMechanically record.fileWriters ∧ ConvertedMechanically record.outputs
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数（設定値）は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredAggregate) : Prop := F.function.settingsMatch record
/-- コードの条件（Lean）：Lean に渡された集計の出力の値は、Lean に渡された集計の入力の値から、宣言した方法で計算した値と、宣言した幅の中で一致する。 -/
abbrev computedAsDeclared (V : List ObservedValue) (F : DeclaredAggregate) (G : ObservedValue) : Prop :=
  (∀ v ∈ V, v.number.isSome) ∧ G.number.isSome
  ∧ ∀ g ∈ G.number.toList, |g - F.compute (V.filterMap (·.number))| ≤ F.tolerance
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、入力が値の集まり V、戻り値が集計値 G のものがある。 -/
abbrev callMaps (record : Record) (V : List ObservedValue) (F : DeclaredAggregate) (G : ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ v ∈ V, v ∈ c.inputs) ∧ G ∈ c.returned
/-- チェリーピックの条件（GitHub、Agentのログを検証する）：リポジトリの本番の run の評価指標の値は、失敗したものも含めて、そのまま集計に渡されている。 -/
abbrev runValuesPassed (record : Record) (F : DeclaredAggregate) : Prop :=
  List.lookup F.function.name record.runValueChecks = some record.experimentRunCount
/-- チェリーピックの条件（Lean）：Lean に渡された本番の run の数は、失敗した run も含めて、宣言した数と一致する。 -/
abbrev runCountMatches (record : Record) (F : DeclaredAggregate) : Prop := record.experimentRunCount = F.runCount
/-- artifact への記録条件（Lean）：Lean に渡された実験の出力の書き込みの関数は、宣言と一致する。 -/
abbrev outputWritersMatch (record : Record) (F : DeclaredAggregate) : Prop :=
  List.lookup F.outputFile record.fileWriters = some F.outputWriters
end Aggregates

/-! ### 定義 -/
/-- 評価指標の値の集まり V を、関数 F で集計し、集計値 G を得る。 -/
abbrev Aggregates (record : Record) (V : List ObservedValue) (F : DeclaredAggregate) (G : ObservedValue) : Prop :=
  L01 record ∧ Aggregates.recorded record.artifact ∧ Aggregates.valueOutput record F G
  ∧ DigestMatches record ∧ Aggregates.parsed record ∧ Aggregates.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ Aggregates.functionMatches record F ∧ Aggregates.computedAsDeclared V F G ∧ Aggregates.callMaps record V F G
  ∧ Aggregates.runValuesPassed record F ∧ Aggregates.runCountMatches record F ∧ Aggregates.outputWritersMatch record F

/-! ## 統計的評価 -/

/-! ### 信頼性条件の定義 -/
namespace EvaluatesStatistically
/-- artifact への記録条件（公理）：実験のプロセスの統計的評価の値（関数の名前、引数（設定値）、渡された値、返した値）は、OS レベルで観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
/-- コードの条件（Lean）：Lean に渡された関数の名前と引数（設定値）は、宣言と一致する。 -/
abbrev functionMatches (record : Record) (F : DeclaredStatisticalEvaluation) : Prop := F.function.settingsMatch record
/-- 入力と出力の条件（Lean）：Lean に渡された記録に、関数 F の呼び出しで、入力が値の集まり V、戻り値が結果 B のものがある。 -/
abbrev callMaps (record : Record) (V : List ObservedValue) (F : DeclaredStatisticalEvaluation) (B : ObservedValue) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ v ∈ V, v ∈ c.inputs) ∧ B ∈ c.returned
/-- チェリーピックの条件（GitHub、Agentのログを検証する）：リポジトリの本番の run の評価指標の値は、失敗したものも含めて、そのまま統計的評価に渡されている。 -/
abbrev runValuesPassed (record : Record) (F : DeclaredStatisticalEvaluation) : Prop :=
  List.lookup F.function.name record.runValueChecks = some record.experimentRunCount
/-- チェリーピックの条件（selective inference 検証器）：複数の候補から選んだ後に検定する場合、選択を条件付けて補正している。 -/
abbrev selectionCorrected (record : Record) (F : DeclaredStatisticalEvaluation) : Prop :=
  F.candidateCount.isSome = true → ∃ k ∈ record.selectiveChecks, k.function = F.function.name ∧ k.corrected = true
end EvaluatesStatistically

/-! ### 定義 -/
/-- 評価指標の値の集まり V を、関数 F で統計的に評価し、結果 B を得る。 -/
abbrev EvaluatesStatistically (record : Record) (V : List ObservedValue) (F : DeclaredStatisticalEvaluation) (B : ObservedValue) : Prop :=
  L01 record ∧ EvaluatesStatistically.recorded record.artifact
  ∧ DigestMatches record ∧ EvaluatesStatistically.parsed record ∧ EvaluatesStatistically.converted record
  ∧ Specification.complete record F.function.specification ∧ Specification.codeAtLocation record F.function.specification
  ∧ Specification.typesCorrespond record F.function.specification ∧ Specification.rangesMatch record F.function.specification
  ∧ Specification.configurationInCode record F.function.specification ∧ Specification.callsInConfiguration record F.function.specification
  ∧ Specification.failuresReported record F.function.specification ∧ Specification.sideEffectsDeclared record F.function.specification
  ∧ Specification.judgedSame record F.function.specification
  ∧ EvaluatesStatistically.functionMatches record F ∧ EvaluatesStatistically.callMaps record V F B
  ∧ EvaluatesStatistically.runValuesPassed record F ∧ EvaluatesStatistically.selectionCorrected record F

/-! ## 文献の取得 -/

/-! ### 信頼性条件の定義 -/
namespace RetrievesLiterature
/-- artifact への記録条件（公理）：検索の MCP ツールが受けた値と返した値（MCP ツールの名前、検索の語、返した文献）は、agent の実行環境で観測され、hook によって GitHub の agent のログに記録される。 -/
opaque searchRecorded : Prop
/-- artifact への記録条件（公理）：実験の前に取得した文献のファイルの値（識別子と版、ファイルのチェックサム）は、プロセスの外で観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.literatureDownloads
/-- artifact からの読み取り条件（公理）：AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.literatureDownloads
/-- 宣言一致の条件（Lean）：Lean に渡された識別子と版は、宣言と一致する。 -/
abbrev sourceMatches (record : Record) (L : DeclaredLiterature) : Prop := ∃ d ∈ record.literatureDownloads, d.source = L.source
/-- 宣言一致の条件（Lean）：Lean に渡された文献のファイルのチェックサムは、宣言と一致する。 -/
abbrev checksumMatches (record : Record) (L : DeclaredLiterature) : Prop :=
  ∀ d ∈ record.literatureDownloads, d.source = L.source → d.checksum = L.checksum
/-- チェリーピックの条件（Agentのログを検証する（ブラックリストとの照合、ログの改変の検知））：agent のログは改変されていない。 -/
abbrev logIntact (record : Record) : Prop := AgentLogIntact record
/-- チェリーピックの条件（Agentのログを検証する（検索の結果との照合））：宣言した、使う文献は、agent のログにある検索の MCP ツールの結果に含まれている。 -/
abbrev inSearchResults (record : Record) (L : DeclaredLiterature) : Prop :=
  L.givenByUser = false → L.source ∈ record.agentLog.searchResults
/-- チェリーピックの条件（Agentのログを検証する（ブラックリストとの照合、ログの改変の検知））：agent は、検索の MCP ツールを通さずに、文献を取得していない。 -/
abbrev noRetrievalOutsideSearch (record : Record) : Prop := record.agentLog.retrievalsOutsideSearch = 0
/-- チェリーピックの条件（Agentのログを検証する（利用者の発言との照合））：（利用者が文献を渡した場合）宣言した、使う文献（識別子と版）は、agent のログにある利用者の発言の URL と一致する。 -/
abbrev userGiven (record : Record) (L : DeclaredLiterature) : Prop := L.givenByUser = true → L.source ∈ record.agentLog.userUrls
end RetrievesLiterature

/-! ### 定義 -/
/-- AIRAS の検索の MCP ツールから、文献 L を取得する。 -/
abbrev RetrievesLiterature (record : Record) (L : DeclaredLiterature) : Prop :=
  L01 record ∧ RetrievesLiterature.searchRecorded ∧ RetrievesLiterature.recorded record.artifact
  ∧ DigestMatches record ∧ RetrievesLiterature.parsed record ∧ RetrievesLiterature.converted record
  ∧ RetrievesLiterature.sourceMatches record L ∧ RetrievesLiterature.checksumMatches record L
  ∧ RetrievesLiterature.logIntact record ∧ RetrievesLiterature.inSearchResults record L
  ∧ RetrievesLiterature.noRetrievalOutsideSearch record ∧ RetrievesLiterature.userGiven record L

/-! ## 文献の参照 -/

/-! ### 信頼性条件の定義 -/
namespace RefersToEntry
/-- 文献の条件（Lean）：宣言した場所について Lean に渡された記載は、宣言した記載と一致する（表の欄、引用した文）。 -/
abbrev contentMatches (record : Record) (L : DeclaredLiterature) (Q : DeclaredEntry) : Prop :=
  ∃ e ∈ record.literatureEntries, e.source = L.source ∧ e.location = Q.location ∧ e.content = Q.content
/-- 文献の条件（Lean）：Lean に渡された表の行と列の見出しは、宣言した意味（対象、指標、条件）と一致する。 -/
abbrev headersMatch (record : Record) (L : DeclaredLiterature) (Q : DeclaredEntry) : Prop :=
  Q.kind = EntryKind.table →
    ∃ e ∈ record.literatureEntries, e.source = L.source ∧ e.location = Q.location ∧ e.headers = Q.meaning
/-- 文献の条件（LLM as a judge）：（本文の文の場合）引用した文は、宣言した意味を支えている。 -/
abbrev sentenceSupportsMeaning (record : Record) (Q : DeclaredEntry) : Prop :=
  Q.kind = EntryKind.sentence →
    ∃ j ∈ record.literatureJudgements, j.location = Q.location ∧ j.aspect = "meaning" ∧ j.verdict = "same"
/-- 文献の条件（なし（公理に置く））：（図の場合）図から読んだ値は、宣言した記載と一致する。 -/
abbrev figureRead (Q : DeclaredEntry) : Prop := Q.kind = EntryKind.figure → FigureValueRead Q.location Q.content
end RefersToEntry

/-! ### 定義 -/
/-- 文献 L の記載 Q を参照する。 -/
abbrev RefersToEntry (record : Record) (L : DeclaredLiterature) (Q : DeclaredEntry) : Prop :=
  L01 record ∧ RefersToEntry.contentMatches record L Q ∧ RefersToEntry.headersMatch record L Q
  ∧ RefersToEntry.sentenceSupportsMeaning record Q ∧ RefersToEntry.figureRead Q

/-! ## 文献の利用 -/

/-! ### 信頼性条件の定義 -/
namespace UsesEntry
/-- 文献の条件（Lean）：（比べる数の場合）Lean に渡されたこの研究のデータ、評価器、指標は、文献がその数を出したときのものと一致する。 -/
abbrev comparisonBasisMatches (record : Record) (Q : DeclaredEntry) (U : DeclaredUse) : Prop :=
  U.purpose = Purpose.comparison →
    ∃ k ∈ record.literatureComparisons, k.location = Q.location ∧ k.aspect = "comparison" ∧ k.differingItems = []
/-- 文献の条件（Lean）：（データセット、コードの出典の場合）Lean に渡された取得元とチェックサム（commit）は、文献が示すものと一致する。 -/
abbrev sourceMatches (record : Record) (Q : DeclaredEntry) (U : DeclaredUse) : Prop :=
  U.purpose = Purpose.source →
    ∃ k ∈ record.literatureComparisons, k.location = Q.location ∧ k.aspect = "source" ∧ k.differingItems = []
/-- 文献の条件（Lean）：（設定値の出典の場合）宣言した設定値は、文献が示す値と一致する。 -/
abbrev settingMatches (Q : DeclaredEntry) (U : DeclaredUse) : Prop := U.purpose = Purpose.setting → U.value = Q.content
/-- 文献の条件（形式化の忠実性検証（LLM as a judge））：（指標や手法の定義の場合）実験コードは、文献が示す定義のとおりに書かれている。 -/
abbrev definitionFollowed (record : Record) (Q : DeclaredEntry) (U : DeclaredUse) : Prop :=
  U.purpose = Purpose.definition →
    ∃ j ∈ record.literatureJudgements, j.location = Q.location ∧ j.aspect = "definition" ∧ j.verdict = "same"
/-- 文献の条件（LLM as a judge）：（主張の根拠の場合）引用した文は、論文の主張を支えている。 -/
abbrev claimSupported (record : Record) (Q : DeclaredEntry) (U : DeclaredUse) : Prop :=
  U.purpose = Purpose.claim →
    ∃ j ∈ record.literatureJudgements, j.location = Q.location ∧ j.aspect = "claim" ∧ j.verdict = "same"
/-- 文献の条件（Lean）：（引用する研究との違いを言う場合）Lean に渡されたこの研究の宣言は、宣言した違いの項目を除いて、引用する研究の宣言と一致する。 -/
abbrev declarationsDifferOnly (record : Record) (Q : DeclaredEntry) (U : DeclaredUse) : Prop :=
  U.purpose = Purpose.difference →
    ∃ k ∈ record.literatureComparisons, k.location = Q.location ∧ k.aspect = "declaration" ∧ ∀ i ∈ k.differingItems, i ∈ U.differences
/-- 文献の条件（Lean）：（引用する研究との違いを言う場合）Lean に渡されたこの研究の実験コードは、宣言した違いの項目を除いて、引用する研究の実験コードと一致する。 -/
abbrev codeDiffersOnly (record : Record) (Q : DeclaredEntry) (U : DeclaredUse) : Prop :=
  U.purpose = Purpose.difference →
    ∃ k ∈ record.literatureComparisons, k.location = Q.location ∧ k.aspect = "code" ∧ ∀ i ∈ k.differingItems, i ∈ U.differences
end UsesEntry

/-! ### 定義 -/
/-- 参照した記載 Q を、用途 U に使う。 -/
abbrev UsesEntry (record : Record) (Q : DeclaredEntry) (U : DeclaredUse) : Prop :=
  L01 record ∧ UsesEntry.comparisonBasisMatches record Q U ∧ UsesEntry.sourceMatches record Q U
  ∧ UsesEntry.settingMatches Q U ∧ UsesEntry.definitionFollowed record Q U ∧ UsesEntry.claimSupported record Q U
  ∧ UsesEntry.declarationsDifferOnly record Q U ∧ UsesEntry.codeDiffersOnly record Q U

/-! ## 論文の作成 -/

/-! ### 信頼性条件の定義 -/
namespace WritesPaper
/-- artifact への記録条件（GitHub）：論文の PDF は、workflow が、検証の結果を置いた commit でビルドしたものである。 -/
abbrev builtFromVerifiedCommit (record : Record) (J : Schema) (W : DeclaredPaper) : Prop :=
  record.paperCheck.source = W.source ∧ record.paperCheck.buildCommit = J.commit
  ∧ record.paperCheck.sourceMatchesBuildCommit = true ∧ record.paperCheck.schemaMatchesVerificationOutput = true
/-- 工程間の一致の条件（Lean）：Lean に渡された、論文に埋め込まれた値のチェックサムと、スキーマの値のチェックサムが一致する。 -/
abbrev embeddedValuesMatch (record : Record) : Prop :=
  record.paperCheck.embeddedValueChecksums = record.paperCheck.schemaValueChecksums
/-- 工程間の一致の条件（Lean）：Lean に渡された、論文の本文（著者の欄と文献の一覧を除く）にある、埋め込み以外で書かれた数の個数は、0 である。 -/
abbrev noWrittenNumbers (record : Record) : Prop := record.paperCheck.writtenNumbers = []
/-- 工程間の一致の条件（Lean）：Lean に渡された、論文に埋め込まれた値のリンクの先のチェックサムは、検証の結果を置いた commit のスキーマの、その値の元の行の URL のチェックサムと一致する。 -/
abbrev linksMatch (record : Record) : Prop := record.paperCheck.linkChecksums = record.paperCheck.sourceLineChecksums
/-- 工程間の一致の条件（LLM as a judge）：LLM as a judge は、論文が、スキーマ（主張の Lean の式、値、判定）の意味のとおりに書かれていると判定した。 -/
abbrev judgedSame (record : Record) : Prop := record.paperJudgement.verdict = "same"
/-- チェリーピックの条件（Lean）：Lean に渡された、論文に埋め込まれた値は、宣言したメインの主張の判定と、判定が真でない主張の番号を、すべて含む。 -/
abbrev verdictsIncluded (record : Record) (W : DeclaredPaper) : Prop :=
  record.paperCheck.mainClaim = W.mainClaim ∧ W.mainClaim ∈ record.paperCheck.embeddedVerdicts
  ∧ ∀ c ∈ record.paperCheck.nonTrueClaims, c ∈ record.paperCheck.embeddedClaims
end WritesPaper

/-! ### 定義 -/
/-- スキーマ J（主張の Lean の式、値、判定）から、論文 W を作る。 -/
abbrev WritesPaper (record : Record) (J : Schema) (W : DeclaredPaper) : Prop :=
  L01 record ∧ WritesPaper.builtFromVerifiedCommit record J W ∧ WritesPaper.embeddedValuesMatch record
  ∧ WritesPaper.noWrittenNumbers record ∧ WritesPaper.linksMatch record ∧ WritesPaper.judgedSame record
  ∧ WritesPaper.verdictsIncluded record W

end MlReliabilityConditions
