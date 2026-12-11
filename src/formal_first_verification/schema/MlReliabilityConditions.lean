import Mathlib
/-! ML研究の信頼性条件（docs/ml_reliability_conditions.md）を、Lean で定義したもの。研究によらない。

小分類ごとに、工程を表す文を、その「検証するもの」（R）の論理積として定義する。どの定義も、先頭に共通の補題（L01）を持つ。
R は、Lean に渡された記録（record）と、文の変数の一部を受け取る。検証器が公理の行は、中身の無い記号（opaque）で置く。 -/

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
structure Dataset where
  name : String
  location : String
  checksum : String
  fields : List Field
  deriving DecidableEq, Inhabited

/-- 実験の前にダウンロードしたデータセットのファイル。path は、手元のパス。rows は、行ごとの、値を決まった形の JSON に直したものの SHA-256。 -/
structure DownloadedDataset where
  location : String
  checksum : String
  fields : List Field
  path : String
  rows : List String
  deriving DecidableEq, Inhabited

/-- 実験の前にダウンロードしたファイル（モデル、推論サーバーのアーカイブ）。location は、URL またはパス。checksum は、SHA-256。 -/
structure DownloadedFile where
  location : String
  checksum : String
  deriving DecidableEq, Inhabited

/-- 記録した値。location は、ファイルなら手元のパス、メモリの値なら場所。checksum は、中身の SHA-256（ファイル、文字列、bytes、配列。読めなければ none）。
number は、数の値（数でなければ none）。fields は、表や辞書の値の、項目の名前（ほかは空）。 -/
structure Data where
  location : String
  checksum : Option String
  number : Option ℚ
  fields : List String
  deriving DecidableEq, Inhabited

/-- 長さ 0 のバイト列の SHA-256。中身が空の値は、checksum がこれである。 -/
def emptyChecksum : String := "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

/-- 中身が空の値か。 -/
def Data.isEmpty (d : Data) : Bool := d.checksum == some emptyChecksum

/-- 実験コードの関数の、1 回の呼び出し（OS レベルの観測）。function は、関数の名前（ファイルの名前.関数の名前）。
settings は、引数のうち、値が数、文字列、真偽、None のものの、名前と値（JSON の表記）。numericSettings は、そのうち値が数のものの、名前と値。
arguments は、渡された値（並びは要素に分ける）。returned は、戻り値（並びは要素に分ける。例外で抜けたら空）。raised は、例外で抜けたか。
reads と writes は、その呼び出しの中で、中身をすべて読んだファイルと、書いたファイル。
seed と generator は、その呼び出しの中で、乱数生成器に渡されたシード（渡していなければ none）と、使われた乱数生成器の名前（使っていなければ none）。 -/
structure Call where
  function : String
  settings : List (String × String)
  numericSettings : List (String × ℚ)
  arguments : List Data
  returned : List Data
  raised : Bool
  reads : List Data
  writes : List Data
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 呼び出しの入力（渡された値と、読んだファイル）。 -/
abbrev Call.inputs (c : Call) : List Data := c.arguments ++ c.reads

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

/-- 構成の検証の結果。violations は、違反。forwardedToJudge は、機械的に決まらず、LLM as a judge に回したもの。 -/
structure ConfigurationCheck where
  violations : List String
  forwardedToJudge : List String
  deriving DecidableEq, Inhabited

/-- 振る舞いの検証の結果。violations は、違反（失敗を隠す書き方、宣言した経路の外の副作用）。 -/
structure BehaviorCheck where
  violations : List String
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
pushCountAfterRunStart は、実験の run の起動より後に、ログのブランチに足された数。checkedLocations は、照合した場所のブラックリスト。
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
  pairs : List (Data × Data)
  mismatched : List (Data × Data)
  deriving DecidableEq, Inhabited

/-- 取り出しの出力の照合。responses、data、outputs は、照合したレスポンス、データ、出力（同じ番目が同じ問題）。
fromSources は、出力のうち、空でなく、どの行も、同じ番目のレスポンスか、データの行であるもの。 -/
structure ExtractionCheck where
  responses : List Data
  data : List Data
  outputs : List Data
  fromSources : List Data
  deriving DecidableEq, Inhabited

/-- 本番の run の評価指標の値の照合（GitHub と、agent のログ）。passedRunCount は、評価指標の値が、そのまま集計に渡された run の数。 -/
structure RunValueCheck where
  passedRunCount : ℕ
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
structure HardwareAndOs where
  environment : Environment
  memoryUsageLimitMebibytes : ℕ
  parallelism : Parallelism
  deriving DecidableEq, Inhabited

/-- 言語、依存ライブラリ、実行の値。gitDependencies は、git から入れたライブラリの、名前、取得元、commit。 -/
structure Code where
  language : String
  dependencies : List (String × String)
  gitDependencies : List (List String)
  setupCommand : List String
  command : List String
  environmentVariables : List (String × String)
  deriving DecidableEq, Inhabited

/-- 読み込みについて宣言する値。callCount は、呼び出しの数。features と targets は、説明変数と目的変数の項目。
answerFile は、正解のファイルの手元のパス（正解が別のファイルでなければ none）。answerReaders は、それを読んでよい関数。
testDataLocation は、テストデータの URL またはパス（読み込むデータをテストデータに使うのでなければ none）。 -/
structure Load where
  function : DeclaredFunction
  callCount : ℕ
  features : List String
  targets : List String
  answerFile : Option String
  answerReaders : List String
  testDataLocation : Option String
  deriving DecidableEq, Inhabited

/-- 推論サーバーについて宣言する値。chatTemplateChecksum は、chat template の SHA-256。thinking は、思考の有無。 -/
structure InferenceServer where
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
structure PromptCreation where
  function : DeclaredFunction
  promptWrites : FolderUse
  template : Option PromptTemplate
  deriving DecidableEq, Inhabited

/-- LLM の呼び出しについて宣言する値（関数の側）。endpoint は、送り先。connections は、実験のプロセスが接続してよい相手。requestCount は、呼び出しの数。 -/
structure LlmCall where
  function : DeclaredFunction
  promptReads : FolderUse
  responseWrites : FolderUse
  endpoint : String
  connections : List (String × ℕ)
  requestCount : ℕ
  deriving DecidableEq, Inhabited

/-- LLM の設定値。request は、リクエストの欄（messages を除く。モデルの名前、出力の上限など）。sampling は、推論サーバーの応答に載るサンプリングの設定値。
seed と serverVersion は、シードと、推論サーバーが応答に載せる版（乱数を使わなければ、どちらも none）。 -/
structure LlmSettings where
  request : List (String × String)
  sampling : List String
  seed : Option ℕ
  serverVersion : Option String
  deriving DecidableEq, Inhabited

/-- 取り出しについて宣言する値。outputCount は、出力の数（取り出せなかったものも含む）。 -/
structure Extract where
  function : DeclaredFunction
  responseReads : FolderUse
  outputWrites : FolderUse
  outputCount : ℕ
  deriving DecidableEq, Inhabited

/-- 評価指標の計算について宣言する値。failedValue は、評価指標を計算できなかった出力に与える値。
output と flagOutput は、artifact の出力のうち、評価指標の値と、計算できたかどうかの並びの名前。outputFile と outputWriters は、実験の出力のファイルと、それに書いてよい関数。 -/
structure Evaluate where
  function : DeclaredFunction
  failedValue : ℚ
  output : String
  flagOutput : String
  outputFile : String
  outputWriters : List String
  deriving DecidableEq, Inhabited

/-- 集計について宣言する値。compute は、集計の方法（入力の値から、集計値を計算する式）。tolerance は、浮動小数点の丸めの差として許す幅。
runCount は、本番の run の数。output は、artifact の出力のうち、集計値の名前。 -/
structure Aggregate where
  function : DeclaredFunction
  compute : List ℚ → ℚ
  tolerance : ℚ
  runCount : ℕ
  output : String
  outputFile : String
  outputWriters : List String
  deriving Inhabited

/-- 前処理について宣言する値。callCount は、呼び出しの数。seed と generator は、シードと乱数生成器の名前（乱数を使わなければ none）。 -/
structure Preprocess where
  function : DeclaredFunction
  callCount : ℕ
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 分割について宣言する値。trainCount と testCount は、宣言した割合から決まる、訓練データとテストデータの件数。
testDataLocation は、テストデータを含むファイルの URL またはパス（agent に閲覧させない場所）。 -/
structure Split where
  function : DeclaredFunction
  callCount : ℕ
  trainCount : ℕ
  testCount : ℕ
  testDataLocation : String
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 初期化について宣言する値。layers は、モデルの構造（層の種類と大きさ）。 -/
structure Initialize where
  function : DeclaredFunction
  layers : List Layer
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 学習について宣言する値（関数の側）。optimizer と optimizerSettings は、最適化手法の名前と設定値。loss は、損失関数。 -/
structure Training where
  function : DeclaredFunction
  optimizer : String
  optimizerSettings : List (String × String)
  loss : String
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 学習の設定値。settings は、引数（設定値）。epochs は、エポック数。
ranges は、設定値をその場で生成する探索の、設定値の名前と範囲（下限、上限）。探索でなければ none。 -/
structure TrainingSettings where
  settings : List (String × String)
  epochs : ℕ
  ranges : Option (List (String × ℚ × ℚ))
  deriving DecidableEq, Inhabited

/-- モデル選択について宣言する値。trialFunction は、試行の関数。trialCount は、試行の回数。maximize は、選択の基準の指標が大きいほどよいか。
選択の基準の指標の名前は、function の設定値に置く。 -/
structure Selection where
  function : DeclaredFunction
  trialFunction : String
  trialCount : ℕ
  maximize : Bool
  deriving DecidableEq, Inhabited

/-- 保存と読み込みについて宣言する値。path は、保存先のパス。epoch は、保存する時点（エポック数）。 -/
structure SaveLoad where
  save : DeclaredFunction
  load : DeclaredFunction
  path : String
  epoch : ℕ
  deriving DecidableEq, Inhabited

/-- 推論について宣言する値。mode は、推論のモード（"train" か "eval"）。targets は、目的変数の項目。 -/
structure Inference where
  function : DeclaredFunction
  mode : String
  targets : List String
  seed : Option ℕ
  generator : Option String
  deriving DecidableEq, Inhabited

/-- 統計的評価について宣言する値。candidateCount は、検定の前に選んだ候補の数（選んでいなければ none）。 -/
structure StatisticalEvaluation where
  function : DeclaredFunction
  candidateCount : Option ℕ
  deriving DecidableEq, Inhabited

/-- スキーマ。commit は、検証の結果を置いた commit。 -/
structure Schema where
  commit : String
  deriving DecidableEq, Inhabited

/-- 論文。source は、論文のファイル。mainClaim は、メインの主張の番号。 -/
structure Paper where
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
structure Entry where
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
structure Use where
  purpose : Purpose
  value : String
  differences : List String
  deriving DecidableEq, Inhabited

/-- 推論サーバーについて観測した値。 -/
structure ServerRecord where
  archive : DownloadedFile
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
rows は、値の場所ごとの、行の SHA-256（行に分けられる値だけ）。statisticRows は、前処理の関数ごとの、統計量の計算に使った行の SHA-256。
modelStructures は、モデルの場所ごとの構造。trialScores は、試行の場所ごとの、選択の基準の指標の値。saveEpochs は、保存の関数の呼び出しごとの、その時点のエポック数。 -/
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
  code : Code
  datasetDownloads : List DownloadedDataset
  modelDownloads : List DownloadedFile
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
  runValueCheck : RunValueCheck
  agentLog : AgentLogCheck
  rows : List (String × List String)
  statisticRows : List (String × List String)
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

/-- 関数 f の呼び出し（呼んだ順）。 -/
abbrev Record.callsOf (record : Record) (f : String) : List Call := record.calls.filter (·.function == f)

/-- 関数 f が送ったリクエスト（中継の記録）。 -/
abbrev Record.exchangesOf (record : Record) (f : String) : List Exchange := record.exchanges.filter (·.function == f)

/-- フォルダ folder を、operation（"read" か "write"）した関数と、ファイルの数。 -/
abbrev Record.operationsOn (record : Record) (operation folder : String) : List (String × ℕ) :=
  (record.folderOperations.filter (fun o => o.operation == operation && o.folder == folder)).map (fun o => (o.function, o.fileCount))

/-- 値の集まり ds の、行の SHA-256。 -/
abbrev Record.rowsOf (record : Record) (ds : List Data) : List String :=
  ds.flatMap (fun d => (List.lookup d.location record.rows).getD [])

/-- 関数 f の呼び出しで、入力に xs の i 番目があり、出力に ys の i 番目があるものが、どの i にもある。 -/
abbrev CallsMap (record : Record) (f : String) (input output : Call → List Data) (xs ys : List Data) : Prop :=
  xs.length = ys.length ∧ ∀ p ∈ xs.zip ys, ∃ c ∈ record.calls, c.function = f ∧ p.1 ∈ input c ∧ p.2 ∈ output c

/-! ## 公理に置く記号 -/

/-- その値は、AIRAS のパーサーが、artifact の決められた場所から読んだものである。 -/
opaque ParsedFromArtifact {α : Type} (artifact : Artifact) (value : α) : Prop

/-- Lean に渡すその値は、読んだ値を、機械的に直したものである。 -/
opaque ConvertedMechanically {α : Type} (value : α) : Prop

/-- 実験のプロセスの値（実験コードの関数の呼び出し（引数、戻り値、シード、乱数生成器）、読み書きしたファイル、書き込んだ関数、接続先）は、OS レベルで観測され、artifact に記録される。 -/
opaque ProcessObserved (artifact : Artifact) : Prop

/-! ## 共通の補題（L01） -/

namespace L01
/-- workflow が checkout した commit は、artifact に記録される。 -/
opaque checkoutRecorded (artifact : Artifact) : Prop
/-- 取得した artifact の digest は、GitHub が記録した digest と一致する。 -/
abbrev digestMatches (record : Record) : Prop := record.downloadedArtifactDigest = record.artifact.digest
/-- AIRAS のパーサーは、artifact の決められた場所から、記録された commit を読む。 -/
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.verifiedCommit
/-- AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される。 -/
abbrev converted (record : Record) : Prop := ConvertedMechanically record.verifiedCommit
/-- Lean に渡された commit は、宣言と一致する。 -/
abbrev commitMatches (record : Record) : Prop := record.verifiedCommit = record.declaredCommit
/-- Lean に渡された検証のときの宣言のチェックサムは、実験の run が起動された commit にある宣言のチェックサムと一致する。 -/
abbrev declarationUnchanged (record : Record) : Prop :=
  record.declarationChecksumAtVerification = record.declarationChecksumAtExperimentRun
end L01

/-- 共通の補題（commit の条件、HARKing の条件）。 -/
abbrev L01 (record : Record) : Prop :=
  L01.checkoutRecorded record.artifact ∧ L01.digestMatches record ∧ L01.parsed record ∧ L01.converted record
  ∧ L01.commitMatches record ∧ L01.declarationUnchanged record

/-! ## 共通の行 -/

namespace Specification
/-- この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している。 -/
abbrev complete (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.specificationCheck.built = true
    ∧ k.specificationCheck.declarationsOutsideLibrary = [] ∧ k.specificationCheck.namesMissingFromLibrary = []
/-- 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある。 -/
abbrev codeAtLocation (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.codeLocationFound = true
/-- この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する。 -/
abbrev typesCorrespond (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.typeCheck.verdict = "pass"
/-- この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する。 -/
abbrev rangesMatch (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.rangeCheck.verdict = "pass"
/-- 仕様 S の構成で指定したものは、この工程の実験コードにある。この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある。 -/
abbrev configurationMatches (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.configurationCheck.violations = []
/-- この工程の実験コードは、失敗を、例外として投げるか、例外の値を出力に入れて返す。副作用は、宣言した経路だけである。 -/
abbrev behaviorMatches (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.behaviorCheck.violations = []
/-- LLM as a judge は、機械検証が見ていない部分に、仕様 S に反する所は無いと判定した。 -/
abbrev judgedSame (record : Record) (s : String) : Prop :=
  ∃ k ∈ record.codeChecks, k.specification = s ∧ k.judgement.verdict = "same"
end Specification

/-- 仕様 S の条件（9 行）。 -/
abbrev Specification (record : Record) (s : String) : Prop :=
  Specification.complete record s ∧ Specification.codeAtLocation record s ∧ Specification.typesCorrespond record s
  ∧ Specification.rangesMatch record s ∧ Specification.configurationMatches record s ∧ Specification.behaviorMatches record s
  ∧ Specification.judgedSame record s

/-- 宣言した引数（設定値）は、関数 F のどの呼び出しの引数にも、同じ値である。 -/
abbrev DeclaredFunction.settingsMatch (record : Record) (F : DeclaredFunction) : Prop :=
  ∀ c ∈ record.callsOf F.name, ∀ s ∈ F.settings, s ∈ c.settings

/-- agent のログは改変されていない。 -/
abbrev AgentLogIntact (record : Record) : Prop :=
  record.agentLog.unanchoredToolCallCount = 0 ∧ record.agentLog.mismatchedAnchorCount = 0 ∧ record.agentLog.rewriteCount = 0

/-- agent は、場所 l の中身を閲覧していない。 -/
abbrev AgentDidNotView (record : Record) (l : String) : Prop :=
  AgentLogIntact record ∧ 0 < record.agentLog.pushCountAfterRunStart ∧ l ∈ record.agentLog.checkedLocations
  ∧ l ∉ record.agentLog.locationHits ∧ l ∉ record.agentLog.contentHits

/-- Lean に渡された、関数 f の呼び出しのシードは、宣言と一致する（宣言が none なら、シードを渡していない）。 -/
abbrev SeedMatches (record : Record) (f : String) (seed : Option ℕ) : Prop := ∀ c ∈ record.callsOf f, c.seed = seed

/-- Lean に渡された、関数 f の呼び出しで使われた乱数生成器の名前は、宣言と一致する（宣言が none なら、乱数生成器を使っていない）。 -/
abbrev GeneratorMatches (record : Record) (f : String) (generator : Option String) : Prop :=
  ∀ c ∈ record.callsOf f, c.generator = generator

/-- リポジトリの本番の run の評価指標の値は、失敗したものも含めて、そのまま渡されている。 -/
abbrev RunValuesPassed (record : Record) : Prop := record.runValueCheck.passedRunCount = record.experimentRunCount

/-! ## 計算環境 -/

namespace UsesEnvironment
opaque machineRecorded (artifact : Artifact) : Prop
opaque parallelismRecorded (artifact : Artifact) : Prop
opaque usageRecorded (artifact : Artifact) : Prop
opaque maxMemoryRecorded (artifact : Artifact) : Prop
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.environment ∧ ParsedFromArtifact record.artifact record.parallelism
  ∧ ParsedFromArtifact record.artifact record.sampledUsage ∧ ParsedFromArtifact record.artifact record.maxMemoryMebibytes
abbrev converted (record : Record) : Prop :=
  ConvertedMechanically record.environment ∧ ConvertedMechanically record.parallelism
  ∧ ConvertedMechanically record.sampledUsage ∧ ConvertedMechanically record.maxMemoryMebibytes
abbrev environmentMatches (record : Record) (E : HardwareAndOs) : Prop := record.environment = E.environment
abbrev parallelismMatches (record : Record) (E : HardwareAndOs) : Prop := record.parallelism = E.parallelism
abbrev usageWithinParallelism (record : Record) : Prop :=
  record.sampledUsage.peakThreadCount ≤ record.parallelism.threadCount * record.parallelism.processCount
  ∧ record.sampledUsage.peakProcessCount ≤ record.parallelism.processCount
  ∧ record.sampledUsage.peakGpuProcessCount ≤ record.parallelism.gpuCount
abbrev usageWithinMaxMemory (record : Record) : Prop := record.sampledUsage.peakMemoryMebibytes ≤ record.maxMemoryMebibytes
abbrev maxMemoryWithinLimit (record : Record) (E : HardwareAndOs) : Prop := record.maxMemoryMebibytes ≤ E.memoryUsageLimitMebibytes
end UsesEnvironment

/-- 計算環境 E を使用する。 -/
abbrev UsesEnvironment (record : Record) (E : HardwareAndOs) : Prop :=
  L01 record
  ∧ UsesEnvironment.machineRecorded record.artifact ∧ UsesEnvironment.parallelismRecorded record.artifact
  ∧ UsesEnvironment.usageRecorded record.artifact ∧ UsesEnvironment.maxMemoryRecorded record.artifact
  ∧ UsesEnvironment.parsed record ∧ UsesEnvironment.converted record
  ∧ UsesEnvironment.environmentMatches record E ∧ UsesEnvironment.parallelismMatches record E
  ∧ UsesEnvironment.usageWithinParallelism record ∧ UsesEnvironment.usageWithinMaxMemory record
  ∧ UsesEnvironment.maxMemoryWithinLimit record E

namespace UsesCode
opaque languageRecorded (artifact : Artifact) : Prop
opaque executionRecorded (artifact : Artifact) : Prop
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.code
abbrev converted (record : Record) : Prop := ConvertedMechanically record.code
abbrev languageMatches (record : Record) (K : Code) : Prop :=
  record.code.language = K.language ∧ record.code.dependencies = K.dependencies
abbrev gitDependenciesMatch (record : Record) (K : Code) : Prop := record.code.gitDependencies = K.gitDependencies
abbrev executionMatches (record : Record) (K : Code) : Prop :=
  record.code.setupCommand = K.setupCommand ∧ record.code.command = K.command
  ∧ record.code.environmentVariables = K.environmentVariables
end UsesCode

/-- コードと依存ライブラリ K を使用する。 -/
abbrev UsesCode (record : Record) (K : Code) : Prop :=
  L01 record ∧ UsesCode.languageRecorded record.artifact ∧ UsesCode.executionRecorded record.artifact
  ∧ UsesCode.parsed record ∧ UsesCode.converted record
  ∧ UsesCode.languageMatches record K ∧ UsesCode.gitDependenciesMatch record K ∧ UsesCode.executionMatches record K

/-! ## データセット -/

namespace DownloadsDataset
opaque recorded (artifact : Artifact) : Prop
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.datasetDownloads
abbrev converted (record : Record) : Prop := ConvertedMechanically record.datasetDownloads
abbrev locationMatches (X : Dataset) (Z : DownloadedDataset) : Prop := Z.location = X.location
abbrev checksumMatches (X : Dataset) (Z : DownloadedDataset) : Prop := Z.checksum = X.checksum
abbrev fieldsMatch (X : Dataset) (Z : DownloadedDataset) : Prop :=
  Z.fields.length = X.fields.length ∧ ∀ field ∈ Z.fields, field ∈ X.fields
abbrev inRecord (record : Record) (Z : DownloadedDataset) : Prop := Z ∈ record.datasetDownloads
end DownloadsDataset

/-- データセット X をダウンロードし、ファイル Z を得る。 -/
abbrev DownloadsDataset (record : Record) (X : Dataset) (Z : DownloadedDataset) : Prop :=
  L01 record ∧ DownloadsDataset.recorded record.artifact ∧ DownloadsDataset.parsed record ∧ DownloadsDataset.converted record
  ∧ DownloadsDataset.locationMatches X Z ∧ DownloadsDataset.checksumMatches X Z
  ∧ DownloadsDataset.fieldsMatch X Z ∧ DownloadsDataset.inRecord record Z

namespace DownloadsOnlyDeclared
abbrev onlyDeclared (record : Record) (Xs : List Dataset) : Prop :=
  ∀ d ∈ record.datasetDownloads, ∃ X ∈ Xs, d.location = X.location
end DownloadsOnlyDeclared

/-- データセットのダウンロードは、宣言したデータセット Xs のものだけである。 -/
abbrev DownloadsOnlyDeclared (record : Record) (Xs : List Dataset) : Prop :=
  L01 record ∧ DownloadsDataset.recorded record.artifact ∧ DownloadsDataset.parsed record ∧ DownloadsDataset.converted record
  ∧ DownloadsOnlyDeclared.onlyDeclared record Xs

namespace LoadsDataset
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.fileWriters
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.fileWriters
abbrev callCountMatches (record : Record) (F : Load) : Prop := (record.callsOf F.function.name).length = F.callCount
abbrev callMaps (record : Record) (Z : DownloadedDataset) (F : Load) (Y : List Data) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∃ d ∈ c.reads, d.checksum = some Z.checksum) ∧ c.returned = Y
abbrev shapeMatches (Z : DownloadedDataset) (Y : List Data) : Prop :=
  (∀ field ∈ Z.fields, field.count = Y.length) ∧ ∀ y ∈ Y, y.fields = Z.fields.map (·.name)
abbrev valuesMatch (Z : DownloadedDataset) (Y : List Data) : Prop := Y.map (·.checksum) = Z.rows.map some
abbrev fileUnchanged (record : Record) (Z : DownloadedDataset) : Prop := ∀ w ∈ record.fileWriters, w.1 ≠ Z.path
abbrev fieldsDeclared (F : Load) (Y : List Data) : Prop := ∀ y ∈ Y, y.fields.Perm (F.features ++ F.targets)
abbrev answerReadOnlyByDeclared (record : Record) (F : Load) : Prop :=
  ∀ a ∈ F.answerFile.toList, ∀ c ∈ record.calls, (∃ d ∈ c.reads, d.location = a) → c.function ∈ F.answerReaders
abbrev testDataNotViewed (record : Record) (F : Load) : Prop := ∀ l ∈ F.testDataLocation.toList, AgentDidNotView record l
end LoadsDataset

/-- ファイル Z を、関数 F で読み込み、データセット Y を得る。 -/
abbrev LoadsDataset (record : Record) (Z : DownloadedDataset) (F : Load) (Y : List Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ LoadsDataset.parsed record ∧ LoadsDataset.converted record
  ∧ Specification record F.function.specification
  ∧ LoadsDataset.callCountMatches record F ∧ F.function.settingsMatch record
  ∧ LoadsDataset.callMaps record Z F Y ∧ LoadsDataset.shapeMatches Z Y ∧ LoadsDataset.valuesMatch Z Y
  ∧ LoadsDataset.fileUnchanged record Z ∧ LoadsDataset.fieldsDeclared F Y
  ∧ LoadsDataset.answerReadOnlyByDeclared record F ∧ LoadsDataset.testDataNotViewed record F

namespace Preprocesses
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
abbrev callCountMatches (record : Record) (F : Preprocess) : Prop := (record.callsOf F.function.name).length = F.callCount
abbrev callMaps (record : Record) (X : List Data) (F : Preprocess) (Y : List Data) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ x ∈ X, x ∈ c.inputs) ∧ c.returned = Y
abbrev statisticsWithoutTest (record : Record) (F : Preprocess) (T : List Data) : Prop :=
  (List.lookup F.function.name record.statisticRows).isSome
  ∧ ∀ rows ∈ (List.lookup F.function.name record.statisticRows).toList, ∀ r ∈ record.rowsOf T, r ∉ rows
end Preprocesses

/-- データセット X を、関数 F で前処理し、データセット Y を得る（T は、テストデータ）。 -/
abbrev Preprocesses (record : Record) (X : List Data) (F : Preprocess) (Y T : List Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ Preprocesses.parsed record ∧ Preprocesses.converted record
  ∧ Specification record F.function.specification
  ∧ Preprocesses.callCountMatches record F ∧ F.function.settingsMatch record
  ∧ Preprocesses.callMaps record X F Y ∧ Preprocesses.statisticsWithoutTest record F T
  ∧ SeedMatches record F.function.name F.seed ∧ GeneratorMatches record F.function.name F.generator

namespace Splits
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
abbrev callCountMatches (record : Record) (F : Split) : Prop := (record.callsOf F.function.name).length = F.callCount
abbrev callMaps (record : Record) (X : List Data) (F : Split) (Y₁ Y₂ : List Data) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ x ∈ X, x ∈ c.inputs) ∧ c.returned = Y₁ ++ Y₂
abbrev outputRowsFromInput (record : Record) (X Y₁ Y₂ : List Data) : Prop :=
  ∀ r ∈ record.rowsOf (Y₁ ++ Y₂), r ∈ record.rowsOf X
abbrev noOverlap (record : Record) (Y₁ Y₂ : List Data) : Prop := ∀ r ∈ record.rowsOf Y₁, r ∉ record.rowsOf Y₂
abbrev allRowsUsed (record : Record) (X Y₁ Y₂ : List Data) : Prop := (record.rowsOf (Y₁ ++ Y₂)).Perm (record.rowsOf X)
abbrev countsMatch (record : Record) (F : Split) (Y₁ Y₂ : List Data) : Prop :=
  (record.rowsOf Y₁).length = F.trainCount ∧ (record.rowsOf Y₂).length = F.testCount
abbrev testDataNotViewed (record : Record) (F : Split) : Prop := AgentDidNotView record F.testDataLocation
end Splits

/-- データセット X を、関数 F で分割し、訓練データ Y₁ とテストデータ Y₂ を得る。 -/
abbrev Splits (record : Record) (X : List Data) (F : Split) (Y₁ Y₂ : List Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ Splits.parsed record ∧ Splits.converted record
  ∧ Specification record F.function.specification
  ∧ Splits.callCountMatches record F ∧ F.function.settingsMatch record
  ∧ Splits.callMaps record X F Y₁ Y₂ ∧ Splits.outputRowsFromInput record X Y₁ Y₂ ∧ Splits.countsMatch record F Y₁ Y₂
  ∧ Splits.noOverlap record Y₁ Y₂ ∧ Splits.testDataNotViewed record F ∧ Splits.allRowsUsed record X Y₁ Y₂
  ∧ SeedMatches record F.function.name F.seed ∧ GeneratorMatches record F.function.name F.generator

/-! ## モデル -/

namespace DownloadsModel
opaque recorded (artifact : Artifact) : Prop
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.modelDownloads
abbrev converted (record : Record) : Prop := ConvertedMechanically record.modelDownloads
abbrev locationMatches (M Z : DownloadedFile) : Prop := Z.location = M.location
abbrev checksumMatches (M Z : DownloadedFile) : Prop := Z.checksum = M.checksum
abbrev inRecord (record : Record) (Z : DownloadedFile) : Prop := Z ∈ record.modelDownloads
end DownloadsModel

/-- モデル M をダウンロードし、ファイル Z を得る。 -/
abbrev DownloadsModel (record : Record) (M Z : DownloadedFile) : Prop :=
  L01 record ∧ DownloadsModel.recorded record.artifact ∧ DownloadsModel.parsed record ∧ DownloadsModel.converted record
  ∧ DownloadsModel.locationMatches M Z ∧ DownloadsModel.checksumMatches M Z ∧ DownloadsModel.inRecord record Z

namespace InitializesModel
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
abbrev callMaps (record : Record) (F : Initialize) (Z : Option DownloadedFile) (M : Data) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name
    ∧ (∀ z ∈ Z.toList, ∃ d ∈ c.reads, d.checksum = some z.checksum) ∧ M ∈ c.returned
abbrev layersMatch (record : Record) (F : Initialize) (M : Data) : Prop :=
  List.lookup M.location record.modelStructures = some F.layers
end InitializesModel

/-- 関数 F でモデルを初期化し、モデル M を得る（重みを読む場合は、ファイル Z から。読まなければ none）。 -/
abbrev InitializesModel (record : Record) (F : Initialize) (Z : Option DownloadedFile) (M : Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ InitializesModel.parsed record ∧ InitializesModel.converted record
  ∧ Specification record F.function.specification ∧ F.function.settingsMatch record
  ∧ InitializesModel.callMaps record F Z M ∧ InitializesModel.layersMatch record F M
  ∧ SeedMatches record F.function.name F.seed ∧ GeneratorMatches record F.function.name F.generator

/-! ## 学習 -/

namespace Trains
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
abbrev settingsMatch (record : Record) (F : Training) (θ : TrainingSettings) : Prop :=
  ∀ c ∈ record.callsOf F.function.name, ∀ s ∈ θ.settings, s ∈ c.settings
abbrev optimizerMatches (record : Record) (F : Training) : Prop :=
  ∃ k ∈ record.trainingChecks, k.function = F.function.name ∧ k.optimizer = F.optimizer
    ∧ k.optimizerSettings = F.optimizerSettings ∧ k.loss = F.loss
abbrev settingsInRanges (record : Record) (F : Training) (θ : TrainingSettings) : Prop :=
  ∀ ranges ∈ θ.ranges.toList, ∀ c ∈ record.callsOf F.function.name, ∀ r ∈ ranges,
    ∃ v ∈ (List.lookup r.1 c.numericSettings).toList, r.2.1 ≤ v ∧ v ≤ r.2.2
abbrev callMaps (record : Record) (M : Data) (D : List Data) (F : Training) (M' : Data) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ M ∈ c.inputs ∧ (∀ d ∈ D, d ∈ c.inputs) ∧ M' ∈ c.returned
abbrev noTestRows (record : Record) (F : Training) (T : List Data) : Prop :=
  ∀ k ∈ record.trainingChecks, k.function = F.function.name → ∀ e ∈ k.epochRows, ∀ r ∈ record.rowsOf T, r ∉ e
abbrev epochCountMatches (record : Record) (F : Training) (θ : TrainingSettings) : Prop :=
  ∀ k ∈ record.trainingChecks, k.function = F.function.name → k.epochRows.length = θ.epochs
abbrev epochRowsMatch (record : Record) (D : List Data) (F : Training) : Prop :=
  ∀ k ∈ record.trainingChecks, k.function = F.function.name → ∀ e ∈ k.epochRows, e.Perm (record.rowsOf D)
end Trains

/-- モデル M を、データ D で、関数 F（設定値 θ）で学習し、モデル M′ を得る（T は、テストデータ）。 -/
abbrev Trains (record : Record) (M : Data) (D : List Data) (F : Training) (θ : TrainingSettings) (T : List Data) (M' : Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ Trains.parsed record ∧ Trains.converted record
  ∧ Specification record F.function.specification
  ∧ Trains.settingsMatch record F θ ∧ Trains.optimizerMatches record F ∧ Trains.settingsInRanges record F θ
  ∧ Trains.callMaps record M D F M' ∧ Trains.noTestRows record F T
  ∧ Trains.epochCountMatches record F θ ∧ Trains.epochRowsMatch record D F
  ∧ SeedMatches record F.function.name F.seed ∧ GeneratorMatches record F.function.name F.generator

namespace SelectsModel
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
abbrev trialCountMatches (record : Record) (F : Selection) : Prop := (record.callsOf F.trialFunction).length = F.trialCount
abbrev trialsPassed (record : Record) (Θ : List Data) (F : Selection) : Prop :=
  (record.callsOf F.trialFunction).length = Θ.length ∧ ∀ c ∈ record.callsOf F.trialFunction, ∀ r ∈ c.returned, r ∈ Θ
abbrev callMaps (record : Record) (Θ : List Data) (F : Selection) (M : Data) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ t ∈ Θ, t ∈ c.inputs) ∧ M ∈ c.returned
abbrev noTestRows (record : Record) (F : Selection) (T : List Data) : Prop :=
  ∀ c ∈ record.callsOf F.function.name, ∀ r ∈ record.rowsOf T, r ∉ record.rowsOf c.inputs
abbrev bestSelected (record : Record) (Θ : List Data) (F : Selection) (M : Data) : Prop :=
  M ∈ Θ ∧ (∀ t ∈ Θ, (List.lookup t.location record.trialScores).isSome)
  ∧ ∀ s ∈ (List.lookup M.location record.trialScores).toList, ∀ t ∈ Θ, ∀ u ∈ (List.lookup t.location record.trialScores).toList,
      (F.maximize = true → u ≤ s) ∧ (F.maximize = false → s ≤ u)
end SelectsModel

/-- 試行の集まり Θ から、関数 F でモデルを選択し、モデル M を得る（T は、テストデータ）。 -/
abbrev SelectsModel (record : Record) (Θ : List Data) (F : Selection) (T : List Data) (M : Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ SelectsModel.parsed record ∧ SelectsModel.converted record
  ∧ Specification record F.function.specification ∧ F.function.settingsMatch record
  ∧ SelectsModel.bestSelected record Θ F M ∧ SelectsModel.callMaps record Θ F M ∧ SelectsModel.noTestRows record F T
  ∧ SelectsModel.trialCountMatches record F ∧ SelectsModel.trialsPassed record Θ F

namespace SavesAndLoadsModel
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
abbrev saveMaps (record : Record) (M : Data) (F : SaveLoad) : Prop :=
  ∃ c ∈ record.calls, c.function = F.save.name ∧ M ∈ c.inputs ∧ ∃ w ∈ c.writes, w.location = F.path
abbrev loadMaps (record : Record) (F : SaveLoad) (M' : Data) : Prop :=
  ∃ c ∈ record.calls, c.function = F.load.name ∧ (∃ r ∈ c.reads, r.location = F.path) ∧ M' ∈ c.returned
abbrev saveEpochMatches (record : Record) (F : SaveLoad) : Prop :=
  (record.saveEpochs.filter (·.1 == F.save.name)).length = (record.callsOf F.save.name).length
  ∧ ∀ p ∈ record.saveEpochs, p.1 = F.save.name → p.2 = F.epoch
abbrev savedFileLoaded (record : Record) (F : SaveLoad) : Prop :=
  ∀ c ∈ record.callsOf F.save.name, ∀ w ∈ c.writes, w.location = F.path →
    ∀ c' ∈ record.callsOf F.load.name, ∀ r ∈ c'.reads, r.location = F.path → r.checksum = w.checksum
end SavesAndLoadsModel

/-- モデル M を、関数 F で保存し、読み込み、モデル M′ を得る。 -/
abbrev SavesAndLoadsModel (record : Record) (M : Data) (F : SaveLoad) (M' : Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ SavesAndLoadsModel.parsed record ∧ SavesAndLoadsModel.converted record
  ∧ Specification record F.save.specification ∧ Specification record F.load.specification
  ∧ F.save.settingsMatch record ∧ F.load.settingsMatch record
  ∧ SavesAndLoadsModel.saveMaps record M F ∧ SavesAndLoadsModel.loadMaps record F M'
  ∧ SavesAndLoadsModel.savedFileLoaded record F ∧ SavesAndLoadsModel.saveEpochMatches record F

/-! ## 推論 -/

namespace Infers
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
abbrev callMaps (record : Record) (M : Data) (D : List Data) (F : Inference) (Yhat : List Data) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ M ∈ c.inputs ∧ (∀ d ∈ D, d ∈ c.inputs) ∧ c.returned = Yhat
abbrev noTargetsInInput (D : List Data) (F : Inference) : Prop := ∀ d ∈ D, ∀ t ∈ F.targets, t ∉ d.fields
abbrev modelUnchanged (record : Record) (F : Inference) : Prop :=
  (record.modelStates.filter (·.function == F.function.name)).length = (record.callsOf F.function.name).length
  ∧ ∀ s ∈ record.modelStates, s.function = F.function.name → s.before = s.after
abbrev modeMatches (record : Record) (F : Inference) : Prop :=
  ∀ s ∈ record.modelStates, s.function = F.function.name → s.mode = F.mode
end Infers

/-- モデル M で、データ D を、関数 F で推論し、予測値 Ŷ（Yhat）を得る。 -/
abbrev Infers (record : Record) (M : Data) (D : List Data) (F : Inference) (Yhat : List Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ Infers.parsed record ∧ Infers.converted record
  ∧ Specification record F.function.specification ∧ F.function.settingsMatch record
  ∧ Infers.callMaps record M D F Yhat ∧ Infers.noTargetsInInput D F
  ∧ Infers.modelUnchanged record F ∧ Infers.modeMatches record F
  ∧ SeedMatches record F.function.name F.seed ∧ GeneratorMatches record F.function.name F.generator

/-! ## 推論（LLM） -/

namespace RunsInferenceServer
opaque archiveRecorded (artifact : Artifact) : Prop
opaque executionRecorded (artifact : Artifact) : Prop
opaque parallelismRecorded (artifact : Artifact) : Prop
opaque usageRecorded (artifact : Artifact) : Prop
opaque maxMemoryRecorded (artifact : Artifact) : Prop
opaque answerRecorded (artifact : Artifact) : Prop
opaque loadedModelRecorded (artifact : Artifact) : Prop
opaque logRecorded (artifact : Artifact) : Prop
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.server ∧ ParsedFromArtifact record.artifact record.exchanges
abbrev converted (record : Record) : Prop := ConvertedMechanically record.server ∧ ConvertedMechanically record.exchanges
/-- 浮動小数点の計算の順番は、実行ごとに同じである（検証器なし。計算の順番は観測できない）。 -/
opaque floatingPointOrderFixed : Prop
abbrev loadedModelMatches (record : Record) (Z : DownloadedFile) : Prop := record.server.loadedModelChecksum = Z.checksum
abbrev chatTemplateApplied (record : Record) (H : InferenceServer) : Prop :=
  record.server.chatTemplateCheck.templateChecksum = H.chatTemplateChecksum ∧ record.server.chatTemplateCheck.thinking = H.thinking
  ∧ record.server.chatTemplateCheck.mismatchedPromptCount = 0
abbrev noTruncation (record : Record) : Prop := ∀ e ∈ record.exchanges, e.truncated = false
abbrev processedCountMatches (record : Record) : Prop := record.server.processedRequestCount = record.exchanges.length
abbrev archiveMatches (record : Record) (H : InferenceServer) : Prop := record.server.archive.checksum = H.archiveChecksum
abbrev commandMatches (record : Record) (H : InferenceServer) : Prop := record.server.command = H.command
abbrev parallelismMatches (record : Record) (H : InferenceServer) : Prop := record.server.parallelism = H.parallelism
abbrev usageWithinParallelism (record : Record) : Prop :=
  record.server.sampledUsage.peakThreadCount ≤ record.server.parallelism.threadCount * record.server.parallelism.processCount
  ∧ record.server.sampledUsage.peakProcessCount ≤ record.server.parallelism.processCount
  ∧ record.server.sampledUsage.peakGpuProcessCount ≤ record.server.parallelism.gpuCount
abbrev usageWithinMaxMemory (record : Record) : Prop :=
  record.server.sampledUsage.peakMemoryMebibytes ≤ record.server.maxMemoryMebibytes
abbrev maxMemoryWithinLimit (record : Record) (H : InferenceServer) : Prop :=
  record.server.maxMemoryMebibytes ≤ H.memoryUsageLimitMebibytes
abbrev contextLengthMatches (record : Record) (H : InferenceServer) : Prop := record.server.contextLength = H.contextLength
abbrev concurrencyMatches (record : Record) (H : InferenceServer) : Prop :=
  record.server.concurrentRequestCount = H.concurrentRequestCount
abbrev noCachedTokens (record : Record) : Prop := ∀ e ∈ record.exchanges, e.cachedTokenCount = 0
end RunsInferenceServer

/-- 推論サーバー H で、ファイル Z のモデルを動かす。 -/
abbrev RunsInferenceServer (record : Record) (H : InferenceServer) (Z : DownloadedFile) : Prop :=
  L01 record
  ∧ RunsInferenceServer.archiveRecorded record.artifact ∧ RunsInferenceServer.executionRecorded record.artifact
  ∧ RunsInferenceServer.parallelismRecorded record.artifact ∧ RunsInferenceServer.usageRecorded record.artifact
  ∧ RunsInferenceServer.maxMemoryRecorded record.artifact ∧ RunsInferenceServer.answerRecorded record.artifact
  ∧ RunsInferenceServer.loadedModelRecorded record.artifact ∧ RunsInferenceServer.logRecorded record.artifact
  ∧ RunsInferenceServer.parsed record ∧ RunsInferenceServer.converted record
  ∧ RunsInferenceServer.floatingPointOrderFixed
  ∧ RunsInferenceServer.loadedModelMatches record Z ∧ RunsInferenceServer.chatTemplateApplied record H
  ∧ RunsInferenceServer.noTruncation record ∧ RunsInferenceServer.processedCountMatches record
  ∧ RunsInferenceServer.archiveMatches record H ∧ RunsInferenceServer.commandMatches record H
  ∧ RunsInferenceServer.parallelismMatches record H ∧ RunsInferenceServer.usageWithinParallelism record
  ∧ RunsInferenceServer.usageWithinMaxMemory record ∧ RunsInferenceServer.maxMemoryWithinLimit record H
  ∧ RunsInferenceServer.contextLengthMatches record H ∧ RunsInferenceServer.concurrencyMatches record H
  ∧ RunsInferenceServer.noCachedTokens record

namespace CreatesPrompts
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.folderOperations
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.folderOperations
abbrev writesMatch (record : Record) (F : PromptCreation) : Prop :=
  record.operationsOn "write" F.promptWrites.folder = F.promptWrites.functions
abbrev callsMap (record : Record) (D : List Data) (F : PromptCreation) (P : List Data) : Prop :=
  CallsMap record F.function.name Call.inputs Call.writes D P
abbrev templateApplied (record : Record) (D : List Data) (F : PromptCreation) (P : List Data) : Prop :=
  ∀ t ∈ F.template.toList, ∃ k ∈ record.promptTemplateChecks,
    k.template = t.template ∧ k.placeholder = t.placeholder ∧ k.pairs = D.zip P ∧ k.mismatched = []
end CreatesPrompts

/-- データ D から、関数 F で、プロンプト P を作る。 -/
abbrev CreatesPrompts (record : Record) (D : List Data) (F : PromptCreation) (P : List Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ CreatesPrompts.parsed record ∧ CreatesPrompts.converted record
  ∧ Specification record F.function.specification
  ∧ CreatesPrompts.writesMatch record F ∧ CreatesPrompts.callsMap record D F P ∧ CreatesPrompts.templateApplied record D F P

namespace CallsLlm
/-- 実験のプロセスの通信の値（送り先、リクエスト、レスポンス）は、プロセスの外の中継で観測され、artifact に記録される。 -/
opaque exchangesRecorded (artifact : Artifact) : Prop
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.folderOperations
  ∧ ParsedFromArtifact record.artifact record.connections ∧ ParsedFromArtifact record.artifact record.exchanges
abbrev converted (record : Record) : Prop :=
  ConvertedMechanically record.calls ∧ ConvertedMechanically record.folderOperations
  ∧ ConvertedMechanically record.connections ∧ ConvertedMechanically record.exchanges
abbrev connectionsOnlyRelay (record : Record) (F : LlmCall) : Prop := record.connections = F.connections
abbrev responseWritesMatch (record : Record) (F : LlmCall) : Prop :=
  record.operationsOn "write" F.responseWrites.folder = F.responseWrites.functions
abbrev requestsMatch (record : Record) (F : LlmCall) (θ : LlmSettings) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.upstream = F.endpoint ∧ e.settings = θ.request
abbrev promptReadsMatch (record : Record) (F : LlmCall) : Prop :=
  record.operationsOn "read" F.promptReads.folder = F.promptReads.functions
abbrev requestPromptsMatch (record : Record) (P : List Data) (F : LlmCall) : Prop :=
  ((record.exchangesOf F.function.name).map (fun e => some e.prompt)).Perm (P.map (·.checksum))
abbrev writtenResponsesMatchRelay (record : Record) (F : LlmCall) : Prop :=
  (((record.callsOf F.function.name).flatMap (·.writes)).map (·.checksum)).Perm
    ((record.exchangesOf F.function.name).map (fun e => some e.response))
abbrev callsMap (record : Record) (P : List Data) (F : LlmCall) (A : List Data) : Prop :=
  CallsMap record F.function.name Call.inputs Call.writes P A
abbrev modelMatches (record : Record) (F : LlmCall) (M : String) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.status = 200 → e.model = M
abbrev samplingMatches (record : Record) (F : LlmCall) (θ : LlmSettings) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.status = 200 → e.sampling = θ.sampling
/-- 受け取ったレスポンスは、宣言したモデル M が生成したものである（検証器なし。提供元の側の記録が無い）。 -/
opaque generatedByDeclaredModel (M : String) : Prop
abbrev noAnswerInPrompts (record : Record) (F : LlmCall) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.answerLineCount = 0
abbrev requestCountMatches (record : Record) (F : LlmCall) : Prop :=
  (record.exchangesOf F.function.name).length = F.requestCount
abbrev seedMatches (record : Record) (F : LlmCall) (θ : LlmSettings) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.status = 200 → e.seed = θ.seed
abbrev serverVersionMatches (record : Record) (F : LlmCall) (θ : LlmSettings) : Prop :=
  ∀ e ∈ record.exchangesOf F.function.name, e.status = 200 → e.serverVersion = θ.serverVersion
/-- 推論サーバーは、版、依存ライブラリの版、設定、デバイス、モデルの形式、指定したシードが同じなら、同じ乱数生成器を使い、同じ乱数を作る
（検証器なし。推論サーバーの中の処理は観測できない）。 -/
opaque serverRandomReproducible : Prop
abbrev randomReproducible (θ : LlmSettings) : Prop := θ.seed.isSome = true → serverRandomReproducible
end CallsLlm

/-- プロンプト P を、関数 F で、LLM（モデル M、設定値 θ）に送り、レスポンス A を受け取る。 -/
abbrev CallsLlm (record : Record) (P : List Data) (F : LlmCall) (M : String) (θ : LlmSettings) (A : List Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ CallsLlm.exchangesRecorded record.artifact ∧ CallsLlm.connectionsOnlyRelay record F
  ∧ CallsLlm.parsed record ∧ CallsLlm.converted record ∧ Specification record F.function.specification
  ∧ CallsLlm.responseWritesMatch record F ∧ CallsLlm.requestsMatch record F θ ∧ CallsLlm.promptReadsMatch record F
  ∧ CallsLlm.requestPromptsMatch record P F ∧ CallsLlm.writtenResponsesMatchRelay record F ∧ CallsLlm.callsMap record P F A
  ∧ CallsLlm.modelMatches record F M ∧ CallsLlm.samplingMatches record F θ ∧ CallsLlm.generatedByDeclaredModel M
  ∧ CallsLlm.noAnswerInPrompts record F ∧ CallsLlm.requestCountMatches record F
  ∧ CallsLlm.seedMatches record F θ ∧ CallsLlm.serverVersionMatches record F θ ∧ CallsLlm.randomReproducible θ

namespace ExtractsOutputs
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.folderOperations
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls ∧ ConvertedMechanically record.folderOperations
abbrev outputWritesMatch (record : Record) (F : Extract) : Prop :=
  record.operationsOn "write" F.outputWrites.folder = F.outputWrites.functions
abbrev responseReadsMatch (record : Record) (F : Extract) : Prop :=
  record.operationsOn "read" F.responseReads.folder = F.responseReads.functions
abbrev callsMap (record : Record) (A : List Data) (F : Extract) (O : List Data) : Prop :=
  CallsMap record F.function.name Call.inputs Call.writes A O
abbrev fromSources (record : Record) (A D O : List Data) : Prop :=
  ∃ k ∈ record.extractionChecks, k.responses = A ∧ k.data = D ∧ k.outputs = O ∧ ∀ o ∈ O, o.isEmpty = true ∨ o ∈ k.fromSources
abbrev emptyResponsesKept (A O : List Data) : Prop := A.countP Data.isEmpty ≤ O.countP Data.isEmpty
abbrev outputCountMatches (F : Extract) (O : List Data) : Prop := O.length = F.outputCount
end ExtractsOutputs

/-- LLM のレスポンス A から、関数 F で、出力 O を取り出す（使ってよいデータは、データ D）。 -/
abbrev ExtractsOutputs (record : Record) (A D : List Data) (F : Extract) (O : List Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ ExtractsOutputs.parsed record ∧ ExtractsOutputs.converted record
  ∧ Specification record F.function.specification
  ∧ ExtractsOutputs.outputWritesMatch record F ∧ ExtractsOutputs.responseReadsMatch record F
  ∧ ExtractsOutputs.callsMap record A F O ∧ ExtractsOutputs.fromSources record A D O
  ∧ ExtractsOutputs.emptyResponsesKept A O ∧ ExtractsOutputs.outputCountMatches F O

/-! ## 評価 -/

namespace ComputesMetric
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.fileWriters
  ∧ ParsedFromArtifact record.artifact record.outputs ∧ ParsedFromArtifact record.artifact record.outputFlags
abbrev converted (record : Record) : Prop :=
  ConvertedMechanically record.calls ∧ ConvertedMechanically record.fileWriters
  ∧ ConvertedMechanically record.outputs ∧ ConvertedMechanically record.outputFlags
abbrev callsMap (record : Record) (Yhat Y : List Data) (F : Evaluate) (V : List Data) : Prop :=
  Yhat.length = V.length ∧ Y.length = V.length
  ∧ ∀ p ∈ Yhat.zip (Y.zip V), ∃ c ∈ record.calls, c.function = F.function.name
      ∧ p.1 ∈ c.inputs ∧ p.2.1 ∈ c.inputs ∧ p.2.2 ∈ c.returned
abbrev valuesOutput (record : Record) (F : Evaluate) (V : List Data) : Prop :=
  List.lookup F.output record.outputs = some (V.filterMap (·.number))
abbrev failedValueMatches (record : Record) (F : Evaluate) (V : List Data) : Prop :=
  (List.lookup F.flagOutput record.outputFlags).isSome
  ∧ ∀ flags ∈ (List.lookup F.flagOutput record.outputFlags).toList,
      flags.length = V.length ∧ ∀ p ∈ V.zip flags, p.2 = false → p.1.number = some F.failedValue
abbrev emptyPredictionsFailed (record : Record) (Yhat : List Data) (F : Evaluate) : Prop :=
  ∀ flags ∈ (List.lookup F.flagOutput record.outputFlags).toList, Yhat.countP Data.isEmpty ≤ flags.count false
abbrev outputWritersMatch (record : Record) (F : Evaluate) : Prop :=
  List.lookup F.outputFile record.fileWriters = some F.outputWriters
end ComputesMetric

/-- 予測値 Ŷ（Yhat）と正解 Y から、関数 F で評価指標を計算し、値 V を得る。 -/
abbrev ComputesMetric (record : Record) (Yhat Y : List Data) (F : Evaluate) (V : List Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ ComputesMetric.parsed record ∧ ComputesMetric.converted record
  ∧ Specification record F.function.specification ∧ F.function.settingsMatch record
  ∧ ComputesMetric.callsMap record Yhat Y F V ∧ ComputesMetric.valuesOutput record F V
  ∧ ComputesMetric.failedValueMatches record F V ∧ ComputesMetric.emptyPredictionsFailed record Yhat F
  ∧ ComputesMetric.outputWritersMatch record F

namespace Aggregates
abbrev parsed (record : Record) : Prop :=
  ParsedFromArtifact record.artifact record.calls ∧ ParsedFromArtifact record.artifact record.fileWriters
  ∧ ParsedFromArtifact record.artifact record.outputs
abbrev converted (record : Record) : Prop :=
  ConvertedMechanically record.calls ∧ ConvertedMechanically record.fileWriters ∧ ConvertedMechanically record.outputs
abbrev callMaps (record : Record) (V : List Data) (F : Aggregate) (G : Data) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ v ∈ V, v ∈ c.inputs) ∧ G ∈ c.returned
abbrev runCountMatches (record : Record) (F : Aggregate) : Prop := record.experimentRunCount = F.runCount
abbrev computedAsDeclared (V : List Data) (F : Aggregate) (G : Data) : Prop :=
  (∀ v ∈ V, v.number.isSome) ∧ G.number.isSome
  ∧ ∀ g ∈ G.number.toList, |g - F.compute (V.filterMap (·.number))| ≤ F.tolerance
abbrev valueOutput (record : Record) (F : Aggregate) (G : Data) : Prop := List.lookup F.output record.outputs = some G.number.toList
abbrev outputWritersMatch (record : Record) (F : Aggregate) : Prop :=
  List.lookup F.outputFile record.fileWriters = some F.outputWriters
end Aggregates

/-- 評価指標の値の集まり V を、関数 F で集計し、集計値 G を得る。 -/
abbrev Aggregates (record : Record) (V : List Data) (F : Aggregate) (G : Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ Aggregates.parsed record ∧ Aggregates.converted record
  ∧ Specification record F.function.specification ∧ F.function.settingsMatch record
  ∧ Aggregates.callMaps record V F G ∧ RunValuesPassed record ∧ Aggregates.runCountMatches record F
  ∧ Aggregates.computedAsDeclared V F G ∧ Aggregates.valueOutput record F G ∧ Aggregates.outputWritersMatch record F

namespace EvaluatesStatistically
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.calls
abbrev converted (record : Record) : Prop := ConvertedMechanically record.calls
abbrev callMaps (record : Record) (V : List Data) (F : StatisticalEvaluation) (B : Data) : Prop :=
  ∃ c ∈ record.calls, c.function = F.function.name ∧ (∀ v ∈ V, v ∈ c.inputs) ∧ B ∈ c.returned
abbrev selectionCorrected (record : Record) (F : StatisticalEvaluation) : Prop :=
  F.candidateCount.isSome = true → ∃ k ∈ record.selectiveChecks, k.function = F.function.name ∧ k.corrected = true
end EvaluatesStatistically

/-- 評価指標の値の集まり V を、関数 F で統計的に評価し、結果 B を得る。 -/
abbrev EvaluatesStatistically (record : Record) (V : List Data) (F : StatisticalEvaluation) (B : Data) : Prop :=
  L01 record ∧ ProcessObserved record.artifact ∧ EvaluatesStatistically.parsed record ∧ EvaluatesStatistically.converted record
  ∧ Specification record F.function.specification ∧ F.function.settingsMatch record
  ∧ EvaluatesStatistically.callMaps record V F B ∧ RunValuesPassed record ∧ EvaluatesStatistically.selectionCorrected record F

/-! ## 文献 -/

namespace RetrievesLiterature
/-- 検索の MCP ツールが受けた値と返した値は、agent の実行環境で観測され、hook によって GitHub の agent のログに記録される。 -/
opaque searchRecorded : Prop
/-- 実験の前に取得した文献のファイルの値（識別子と版、ファイルのチェックサム）は、プロセスの外で観測され、artifact に記録される。 -/
opaque recorded (artifact : Artifact) : Prop
abbrev parsed (record : Record) : Prop := ParsedFromArtifact record.artifact record.literatureDownloads
abbrev converted (record : Record) : Prop := ConvertedMechanically record.literatureDownloads
abbrev sourceMatches (record : Record) (L : DeclaredLiterature) : Prop := ∃ d ∈ record.literatureDownloads, d.source = L.source
abbrev checksumMatches (record : Record) (L : DeclaredLiterature) : Prop :=
  ∀ d ∈ record.literatureDownloads, d.source = L.source → d.checksum = L.checksum
abbrev inSearchResults (record : Record) (L : DeclaredLiterature) : Prop :=
  L.givenByUser = false → L.source ∈ record.agentLog.searchResults
abbrev noRetrievalOutsideSearch (record : Record) : Prop := record.agentLog.retrievalsOutsideSearch = 0
abbrev userGiven (record : Record) (L : DeclaredLiterature) : Prop := L.givenByUser = true → L.source ∈ record.agentLog.userUrls
end RetrievesLiterature

/-- AIRAS の検索の MCP ツールから、文献 L を取得する。 -/
abbrev RetrievesLiterature (record : Record) (L : DeclaredLiterature) : Prop :=
  L01 record ∧ RetrievesLiterature.searchRecorded ∧ RetrievesLiterature.recorded record.artifact
  ∧ RetrievesLiterature.parsed record ∧ RetrievesLiterature.converted record
  ∧ RetrievesLiterature.sourceMatches record L ∧ RetrievesLiterature.checksumMatches record L
  ∧ AgentLogIntact record ∧ RetrievesLiterature.inSearchResults record L ∧ RetrievesLiterature.noRetrievalOutsideSearch record
  ∧ RetrievesLiterature.userGiven record L

namespace RefersToEntry
abbrev contentMatches (record : Record) (L : DeclaredLiterature) (Q : Entry) : Prop :=
  ∃ e ∈ record.literatureEntries, e.source = L.source ∧ e.location = Q.location ∧ e.content = Q.content
abbrev headersMatch (record : Record) (L : DeclaredLiterature) (Q : Entry) : Prop :=
  Q.kind = EntryKind.table →
    ∃ e ∈ record.literatureEntries, e.source = L.source ∧ e.location = Q.location ∧ e.headers = Q.meaning
abbrev sentenceSupportsMeaning (record : Record) (Q : Entry) : Prop :=
  Q.kind = EntryKind.sentence →
    ∃ j ∈ record.literatureJudgements, j.location = Q.location ∧ j.aspect = "meaning" ∧ j.verdict = "same"
/-- 図から読んだ値は、記載 content と一致する（検証器なし。公理に置く）。 -/
opaque figureValueRead (location content : String) : Prop
abbrev figureRead (Q : Entry) : Prop := Q.kind = EntryKind.figure → figureValueRead Q.location Q.content
end RefersToEntry

/-- 文献 L の記載 Q を参照する。 -/
abbrev RefersToEntry (record : Record) (L : DeclaredLiterature) (Q : Entry) : Prop :=
  L01 record ∧ RefersToEntry.contentMatches record L Q ∧ RefersToEntry.headersMatch record L Q
  ∧ RefersToEntry.sentenceSupportsMeaning record Q ∧ RefersToEntry.figureRead Q

namespace UsesEntry
abbrev comparisonBasisMatches (record : Record) (Q : Entry) (U : Use) : Prop :=
  U.purpose = Purpose.comparison →
    ∃ k ∈ record.literatureComparisons, k.location = Q.location ∧ k.aspect = "comparison" ∧ k.differingItems = []
abbrev sourceMatches (record : Record) (Q : Entry) (U : Use) : Prop :=
  U.purpose = Purpose.source →
    ∃ k ∈ record.literatureComparisons, k.location = Q.location ∧ k.aspect = "source" ∧ k.differingItems = []
abbrev settingMatches (Q : Entry) (U : Use) : Prop := U.purpose = Purpose.setting → U.value = Q.content
abbrev definitionFollowed (record : Record) (Q : Entry) (U : Use) : Prop :=
  U.purpose = Purpose.definition →
    ∃ j ∈ record.literatureJudgements, j.location = Q.location ∧ j.aspect = "definition" ∧ j.verdict = "same"
abbrev claimSupported (record : Record) (Q : Entry) (U : Use) : Prop :=
  U.purpose = Purpose.claim →
    ∃ j ∈ record.literatureJudgements, j.location = Q.location ∧ j.aspect = "claim" ∧ j.verdict = "same"
abbrev declarationsDifferOnly (record : Record) (Q : Entry) (U : Use) : Prop :=
  U.purpose = Purpose.difference →
    ∃ k ∈ record.literatureComparisons, k.location = Q.location ∧ k.aspect = "declaration" ∧ ∀ i ∈ k.differingItems, i ∈ U.differences
abbrev codeDiffersOnly (record : Record) (Q : Entry) (U : Use) : Prop :=
  U.purpose = Purpose.difference →
    ∃ k ∈ record.literatureComparisons, k.location = Q.location ∧ k.aspect = "code" ∧ ∀ i ∈ k.differingItems, i ∈ U.differences
end UsesEntry

/-- 参照した記載 Q を、用途 U に使う。 -/
abbrev UsesEntry (record : Record) (Q : Entry) (U : Use) : Prop :=
  L01 record ∧ UsesEntry.comparisonBasisMatches record Q U ∧ UsesEntry.sourceMatches record Q U
  ∧ UsesEntry.settingMatches Q U ∧ UsesEntry.definitionFollowed record Q U ∧ UsesEntry.claimSupported record Q U
  ∧ UsesEntry.declarationsDifferOnly record Q U ∧ UsesEntry.codeDiffersOnly record Q U

/-! ## 論文執筆 -/

namespace WritesPaper
abbrev builtFromVerifiedCommit (record : Record) (J : Schema) (W : Paper) : Prop :=
  record.paperCheck.source = W.source ∧ record.paperCheck.buildCommit = J.commit
  ∧ record.paperCheck.sourceMatchesBuildCommit = true ∧ record.paperCheck.schemaMatchesVerificationOutput = true
abbrev embeddedValuesMatch (record : Record) : Prop :=
  record.paperCheck.embeddedValueChecksums = record.paperCheck.schemaValueChecksums
abbrev noWrittenNumbers (record : Record) : Prop := record.paperCheck.writtenNumbers = []
abbrev linksMatch (record : Record) : Prop := record.paperCheck.linkChecksums = record.paperCheck.sourceLineChecksums
abbrev judgedSame (record : Record) : Prop := record.paperJudgement.verdict = "same"
abbrev verdictsIncluded (record : Record) (W : Paper) : Prop :=
  record.paperCheck.mainClaim = W.mainClaim ∧ W.mainClaim ∈ record.paperCheck.embeddedVerdicts
  ∧ ∀ c ∈ record.paperCheck.nonTrueClaims, c ∈ record.paperCheck.embeddedClaims
end WritesPaper

/-- スキーマ J（主張の Lean の式、値、判定）から、論文 W を作る。 -/
abbrev WritesPaper (record : Record) (J : Schema) (W : Paper) : Prop :=
  L01 record ∧ WritesPaper.builtFromVerifiedCommit record J W ∧ WritesPaper.embeddedValuesMatch record
  ∧ WritesPaper.noWrittenNumbers record ∧ WritesPaper.linksMatch record ∧ WritesPaper.judgedSame record
  ∧ WritesPaper.verdictsIncluded record W

end MlReliabilityConditions
