# ML研究の信頼性条件

ML 研究でよく取る工程について、宣言するものと、検証するものを、先に決めておく辞書。Lean の定義は `src/formal_first_verification/schema/MlReliabilityConditions.lean`（表の「Lean」の列が、その名前）。

- ML 研究での一般的な工程を、クラスタ（小分類）に分ける
- 小分類ごとに、工程を表す文を、「検証するもの」がすべて真であること、と定義する。文の変数は、工程の入力（データセット X など）、宣言するもの（関数 F など）、出力（データセット Y など）を表す。「宣言と一致する」は、宣言するものの変数の値と一致すること
- Lean では、小分類ごとに、まず信頼性条件の定義（R。表の 1 行に 1 つ）を表と同じ順に並べ、その後に定義を置く。R の説明の文は、表の「条件名（検証器）：検証するもの」
- 定義は、ほかの工程を見ない。工程どうしのつながりは、ターゲット主張の中で、前の工程の出力の変数を、次の工程の入力の変数に渡して表す（例: 読み込みの Y を、プロンプトの作成の D に渡す）。工程の順番も、この渡し方で決まる
- 宣言した関数と出力の名前は 1 つの工程でだけ使う
- 「検証するもの」の読み方
  - 検証器が「公理」の行が、いちばん下にある
  - 「Lean に渡された〜」の行は、Lean に渡された記録についての命題で、Lean が決める
  - 実験について言えるのは、この 2 つを合わせたときである。例: 「Lean に渡された記録に、関数 F の呼び出しで、読んだファイルがファイル Z、戻り値がデータセット Y のものがある」（検証）と、「実験のプロセスの読み込みの値は、OS レベルで観測され、artifact に記録される」「AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される」（公理）から、「実験で、F に Z を読ませたら Y が返った」が言える
- Lean に渡された記録（`record : Record`）は、検証器から Lean に渡された値のすべて。研究ごとに、値を 1 つ、Lean の値のファイルに書く。宣言した commit だけは、宣言の値
- その工程で使わないもの（シード、正解のファイル、ブラックリストなど）は、宣言を空（none、空の並び）にする。行は、空のときも置く
- どの定義も、先頭に共通の補題（L01）を持つ
- 条件は列挙し切れない（随時、修正・拡張する）ので、この表にあるものを満たすことを、「信頼できる」とする
- artifact への記録
  - 実験のプロセスの外で観測する: 別の step で、OS のコマンドで読む（公理。AIRAS の仕組み）
  - 実験のプロセスの実行中に観測する: 別のプロセスが、一定の間隔で、OS から読む（公理。AIRAS の仕組み）
  - 実験のプロセスの起動時に渡す: 環境変数として渡す（公理。AIRAS の仕組み）
  - 実験のプロセスの終了時に観測する: OS の返り値を受け取る（公理。AIRAS の仕組み）
  - 実験のプロセスを OS レベルで観測する: 実験のプロセスを子として起動し、ファイルの読み書き、外への接続、実験コードの関数の呼び出し（引数、戻り値、シード、乱数生成器）を、外から記録する（公理。AIRAS の仕組み）
  - 実験のプロセスの通信を中継で観測する: 実験のプロセスの外で、LLM の API との通信を中継し、リクエストとレスポンスを記録する（公理。AIRAS の仕組み）
  - agent のログに残る: 呼び出しと結果は、agent の実行環境がログに記録し、hook が GitHub に足す（公理。agent の実行環境と AIRAS の仕組み）
- グローバルな仮定
  - Lean の形式化器は信用できる（仕様 S が、元の文と合っているかは、この仮定に移る）

## 共通の補題（L01）

commit の条件と、HARKing の条件。対象の commit は、宣言した commit。Lean: `L01 record`

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| artifact への記録条件 | workflow ファイルが checkout した commit は、artifact に記録される | 公理（AIRAS の仕組み） | `L01.checkoutRecorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された commit を読む | 公理（AIRAS の仕組み） | `L01.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `L01.converted` |
| 宣言一致の条件 | 対象の commit と、Lean に渡された commit が一致する | Lean | `L01.commitMatches` |
| HARKing の条件 | 宣言は、実験の run が始まる前の commit に含まれている | GitHub | `L01.declarationBeforeRun` |

## 共通の信頼性条件の定義

どの小分類でも同じ文で入る行。小分類の表では、同じ Lean の名前で入る。

### artifact の digest

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |

### 仕様 S の条件

引数 s は、その工程の仕様 S の名前。

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |

### 乱数

引数 f は関数の名前。宣言が none なら、シードを渡していない、乱数生成器を使っていない、を確かめる。

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 乱数の条件 | Lean に渡されたシードは、宣言と一致する | Lean | `SeedMatches` |
| 〃 | Lean に渡された乱数生成器（ライブラリの生成器の名前）は、宣言と一致する | Lean | `GeneratorMatches` |

### agent がその場所の中身を閲覧していない（R の中で使う補助）

Lean: `AgentDidNotView record B`（B は、場所と、行ごとのハッシュ値のブラックリスト）。検証器は、Agentのログを検証する（ブラックリストとの照合、ログの改変の検知）。

- agent のログにある道具の呼び出しには、すべて、hook の値が付いている
- 積み上がったログから計算し直したハッシュチェーンの値は、hook が足した値と、すべて合う
- ログのブランチに、書き換え（force push）と削除は無い
- 実験の run の起動より後に、ログのブランチに足された commit がある
- 照合したブラックリストに、B の場所と、行ごとのハッシュ値がある
- 道具の呼び出しの引数に、B の場所は無い
- 道具の戻り値に、B の場所の中身の行は無い

## 計算環境

### ハードウェア・OS

**定義**: 計算環境 E を使用する（Lean: `UsesEnvironment record E`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| E | 宣言 | `DeclaredHardwareAndOs` | 計算機の値（OS の名前と版、カーネルの版、CPU と GPU のデバイス名、コア数、スレッド数、メモリの容量、台数）、メモリ使用量の上限、並列数（スレッド数、プロセス数、使う GPU の数） |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験に使われた計算機の値（OS の名前と版、カーネルの版、CPU と GPU のデバイス名、コア数、スレッド数、メモリの容量、台数）は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesEnvironment.machineRecorded` |
| 〃 | 並列数（スレッド数、プロセス数、使う GPU の数）は、起動時に実験のプロセスに渡され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesEnvironment.parallelismRecorded` |
| 〃 | 実験のプロセスの実行中の値（スレッド数、プロセス数、GPU を使うプロセスの数、メモリ使用量）は、実行中に観測され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesEnvironment.usageRecorded` |
| 〃 | 実験のプロセスの最大メモリ使用量は、終了時に観測され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesEnvironment.maxMemoryRecorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `UsesEnvironment.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `UsesEnvironment.converted` |
| 宣言一致の条件 | Lean に渡された計算機の値は、宣言と一致する | Lean | `UsesEnvironment.environmentMatches` |
| 〃 | Lean に渡された並列数は、宣言と一致する | Lean | `UsesEnvironment.parallelismMatches` |
| 〃 | Lean に渡された実行中の値は、Lean に渡された並列数を超えない | Lean | `UsesEnvironment.usageWithinParallelism` |
| 〃 | Lean に渡された実行中のメモリ使用量は、Lean に渡された最大メモリ使用量を超えない | Lean | `UsesEnvironment.usageWithinMaxMemory` |
| 〃 | Lean に渡された最大メモリ使用量は、宣言した上限以下である | Lean | `UsesEnvironment.maxMemoryWithinLimit` |

### コード・依存ライブラリ

**定義**: コードと依存ライブラリ K を使用する（Lean: `UsesCode record K`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| K | 宣言 | `DeclaredCode` | 言語とランタイムの版、依存ライブラリの名前と版、git から入れたライブラリの取得元と commit、実行コマンド、引数、設定（環境変数） |

リポジトリの commit は、共通の補題で宣言する。

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験に使われた言語と依存ライブラリの値（言語、ランタイムの版、依存ライブラリの名前と版、git から入れたライブラリの取得元と commit）は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesCode.languageRecorded` |
| 〃 | 実行の値（実行コマンド、引数、設定）は、起動時に実験のプロセスに渡され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesCode.executionRecorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `UsesCode.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `UsesCode.converted` |
| 宣言一致の条件 | Lean に渡された言語と依存ライブラリの値は、宣言と一致する | Lean | `UsesCode.languageMatches` |
| 〃 | Lean に渡された git から入れたライブラリの取得元と commit は、宣言と一致する | Lean | `UsesCode.gitDependenciesMatch` |
| 〃 | Lean に渡された実行の値は、宣言と一致する | Lean | `UsesCode.executionMatches` |

## データセット

### データセットのダウンロード

**定義**: データセット X をダウンロードし、ファイル Z を得る（Lean: `DownloadsDataset record X Z`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| X | 宣言 | `DeclaredDataset` | 名前、URL またはパス、チェックサム、件数と項目（名前、型、形） |
| Z | 出力 | `ObservedDatasetFile` | ダウンロードしたファイルの、URL またはパス、チェックサム、件数と項目、手元のパス、置いたフォルダ、行ごとの SHA-256 |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験の前にダウンロードしたファイルの値（URL またはパス、ファイルのチェックサム、件数、項目）は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `DownloadsDataset.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `DownloadsDataset.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `DownloadsDataset.converted` |
| 入力と出力の条件 | Lean に渡された、ダウンロードしたファイルの値（パス、チェックサム、件数、項目）は、ファイル Z の値と一致する | Lean | `DownloadsDataset.inRecord` |
| 宣言一致の条件 | 宣言したデータセットの URL またはパスは、Lean に渡された URL またはパスにある | Lean | `DownloadsDataset.declaredInRecord` |
| 〃 | Lean に渡された URL またはパスは、宣言したデータセットのものである | Lean | `DownloadsDataset.onlyDeclared` |
| 〃 | Lean に渡されたデータセットのファイルのチェックサムは、宣言と一致する | Lean | `DownloadsDataset.checksumMatches` |
| 〃 | Lean に渡されたデータの件数と項目（名前、型、形）は、宣言と一致する | Lean | `DownloadsDataset.fieldsMatch` |

### データセットの読み込み

**定義**: ファイル Z を、関数 F で読み込み、データセット Y を得る（Lean: `LoadsDataset record Z F Y`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| Z | 入力 | `ObservedDatasetFile` | 読み込むファイル |
| F | 宣言 | `DeclaredLoad` | 読み込みの関数、引数、仕様 S、呼び出しの数、説明変数と目的変数の項目、正解のファイル（正解が別のファイルでなければ none）、評価指標の関数の名前（評価指標の計算の宣言と同じ値）、テストデータのブラックリスト（場所と、行ごとのハッシュ値。分割の関数があれば空） |
| Y | 出力 | `List ObservedValue` | 読み込みの関数が返した値（並びは要素に分ける） |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの読み込みの値（関数の名前、引数、読み込んだファイルのチェックサム、読み込んだデータの件数、項目、値、読み書きした関数、読み書きしたファイル）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `LoadsDataset.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `LoadsDataset.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `LoadsDataset.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された読み込みの呼び出しの数は、宣言した数と一致する | Lean | `LoadsDataset.callCountMatches` |
| 〃 | Lean に渡された関数の名前と引数は、宣言と一致する | Lean | `LoadsDataset.functionMatches` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、読んだファイルがファイル Z、戻り値がデータセット Y のものがある | Lean | `LoadsDataset.callMaps` |
| 〃 | データセット Y の件数と項目は、ファイル Z の件数と項目と一致する | Lean | `LoadsDataset.shapeMatches` |
| 〃 | データセット Y の値は、ファイル Z の値と一致する | Lean | `LoadsDataset.valuesMatch` |
| 〃 | Lean に渡された記録に、ファイル Z のフォルダへの書き込みは無い | Lean | `LoadsDataset.folderUnchanged` |
| 宣言一致の条件 | 宣言した説明変数と目的変数の項目は、データセット Y の項目と一致する | Lean | `LoadsDataset.fieldsDeclared` |
| リーク防止の条件 | （正解が別のファイルの場合）Lean に渡された正解のファイルの読み込みの関数は、評価指標の関数だけである | Lean | `LoadsDataset.answerReadOnlyByEvaluation` |
| 〃 | （分割の関数が無い場合）agent は、テストデータの中身を閲覧していない | Agentのログを検証する（ブラックリストとの照合、ログの改変の検知） | `LoadsDataset.testDataNotViewed` |

### 前処理の統計量の計算

**定義**: データセット X から、関数 F で、前処理の統計量 S を計算する（Lean: `ComputesStatistics record X F S`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| X | 入力 | `List ObservedValue` | 統計量を計算するデータ |
| F | 宣言 | `DeclaredStatisticsComputation` | 統計量の計算の関数、引数（設定値）、仕様 S |
| S | 出力 | `List ObservedValue` | 統計量の計算の関数が返した値 |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの統計量の計算の値（関数の名前、引数、渡されたデータ、返した統計量）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `ComputesStatistics.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `ComputesStatistics.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `ComputesStatistics.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された関数の名前と引数は、宣言と一致する | Lean | `ComputesStatistics.functionMatches` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、入力がデータセット X、戻り値が統計量 S のものがある | Lean | `ComputesStatistics.callMaps` |
| リーク防止の条件 | Lean に渡された記録で、関数 F に渡されたデータは、データセット X だけである | Lean | `ComputesStatistics.onlyInputData` |

### データセットの前処理

**定義**: データセット X を、統計量 S を使い、関数 F で前処理し、データセット Y を得る（統計量を使わない前処理では、S は空）（Lean: `Preprocesses record X S F Y`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| X | 入力 | `List ObservedValue` | 前処理するデータ |
| S | 入力 | `List ObservedValue` | 前処理に使う統計量（統計量を使わない前処理では、空） |
| F | 宣言 | `DeclaredPreprocess` | 前処理の関数、引数（設定値）、仕様 S、呼び出しの数、シードと乱数生成器の名前（乱数を使わなければ none） |
| Y | 出力 | `List ObservedValue` | 前処理の関数が返した値 |

訓練データとテストデータに別々に行う場合は、それぞれを、この定義の別の C にする。

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの前処理の値（関数の名前、引数、渡されたデータ、渡された統計量、返したデータ、渡されたシード、使われた乱数生成器の名前）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `Preprocesses.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `Preprocesses.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `Preprocesses.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された前処理の呼び出しの数は、宣言した数と一致する | Lean | `Preprocesses.callCountMatches` |
| 〃 | Lean に渡された関数の名前と引数は、宣言と一致する | Lean | `Preprocesses.functionMatches` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、入力がデータセット X と統計量 S、戻り値がデータセット Y のものがある | Lean | `Preprocesses.callMaps` |
| 乱数の条件 | Lean に渡されたシードは、宣言と一致する | Lean | `SeedMatches` |
| 〃 | Lean に渡された乱数生成器（ライブラリの生成器の名前）は、宣言と一致する | Lean | `GeneratorMatches` |

### データセットの分割

**定義**: データセット X を、関数 F で分割し、訓練データ Y₁ とテストデータ Y₂ を得る（Lean: `Splits record X F Y₁ Y₂`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| X | 入力 | `List ObservedValue` | 分割するデータ |
| F | 宣言 | `DeclaredSplit` | 分割の関数、引数（設定値）、仕様 S、呼び出しの数、宣言した割合から決まる訓練データとテストデータの件数、テストデータのブラックリスト（場所と、行ごとのハッシュ値）、シードと乱数生成器の名前（乱数を使わなければ none） |
| Y₁ | 出力 | `List ObservedValue` | 訓練データ |
| Y₂ | 出力 | `List ObservedValue` | テストデータ |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの分割の値（関数の名前、引数、渡されたデータ、返したデータ、渡されたシード、使われた乱数生成器の名前）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `Splits.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `Splits.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `Splits.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された分割の呼び出しの数は、宣言した数と一致する | Lean | `Splits.callCountMatches` |
| 〃 | Lean に渡された関数の名前と引数は、宣言と一致する | Lean | `Splits.functionMatches` |
| 〃 | Lean に渡された分割の出力の行は、Lean に渡された分割の入力の行のどれかと一致する | Lean | `Splits.outputRowsFromInput` |
| 〃 | Lean に渡された分割の出力のデータの件数は、宣言した割合のとおりである | Lean | `Splits.countsMatch` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、入力がデータセット X、戻り値が訓練データ Y₁ とテストデータ Y₂ のものがある | Lean | `Splits.callMaps` |
| リーク防止の条件 | Lean に渡された分割の出力のデータの行は、互いに重ならない | Lean | `Splits.noOverlap` |
| 〃 | agent は、テストデータの中身を閲覧していない | Agentのログを検証する（ブラックリストとの照合、ログの改変の検知） | `Splits.testDataNotViewed` |
| チェリーピックの条件 | Lean に渡された分割の出力のデータの行を合わせると、Lean に渡された分割の入力のデータの全件になる | Lean | `Splits.allRowsUsed` |
| 乱数の条件 | Lean に渡されたシードは、宣言と一致する | Lean | `SeedMatches` |
| 〃 | Lean に渡された乱数生成器（ライブラリの生成器の名前）は、宣言と一致する | Lean | `GeneratorMatches` |

## モデル

### モデルのダウンロード

**定義**: モデル M をダウンロードし、ファイル Z を得る（Lean: `DownloadsModel record M Z`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| M | 宣言 | `DeclaredModel` | URL またはパス（識別子、revision）、チェックサム |
| Z | 出力 | `ObservedFile` | ダウンロードしたモデルのファイルの、URL またはパス、チェックサム |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験の前にダウンロードしたモデルのファイルの値（URL またはパス（識別子、revision）、ファイルのチェックサム）は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `DownloadsModel.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `DownloadsModel.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `DownloadsModel.converted` |
| 入力と出力の条件 | Lean に渡された、ダウンロードしたモデルのファイルの値（パス、チェックサム）は、ファイル Z の値と一致する | Lean | `DownloadsModel.inRecord` |
| 宣言一致の条件 | 宣言したモデルの重みの URL またはパス（識別子、revision）は、Lean に渡された URL またはパスにある | Lean | `DownloadsModel.declaredInRecord` |
| 〃 | Lean に渡されたモデルのファイルのチェックサムは、宣言と一致する | Lean | `DownloadsModel.checksumMatches` |

### モデルの初期化

**定義**: 関数 F でモデルを初期化し、モデル M を得る（重みを読む場合は、ファイル Z から）（Lean: `InitializesModel record F Z M`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| F | 宣言 | `DeclaredInitialize` | 初期化の関数、引数、仕様 S、モデルの構造（層の種類と大きさ）、シードと乱数生成器の名前（乱数を使わなければ none） |
| Z | 入力 | `Option ObservedFile` | 読む重みのファイル（重みを読まなければ none） |
| M | 出力 | `ObservedValue` | 初期化の関数が返したモデル |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの初期化の値（関数の名前、引数、読み込んだ重みのチェックサム、返したモデルの構造、渡されたシード、使われた乱数生成器の名前）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `InitializesModel.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `InitializesModel.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `InitializesModel.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された関数の名前と引数は、宣言と一致する | Lean | `InitializesModel.functionMatches` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、（重みを読む場合は）読んだ重みのファイルがファイル Z、戻り値がモデル M のものがある | Lean | `InitializesModel.callMaps` |
| 宣言一致の条件 | Lean に渡されたモデルの構造（層の種類と大きさ）は、宣言と一致する | Lean | `InitializesModel.layersMatch` |
| 乱数の条件 | Lean に渡されたシードは、宣言と一致する | Lean | `SeedMatches` |
| 〃 | Lean に渡された乱数生成器（ライブラリの生成器の名前）は、宣言と一致する | Lean | `GeneratorMatches` |

## 学習

### 学習・フィッティング

**定義**: モデル M を、データ D で、関数 F（設定値 θ）で学習し、モデル M′ を得る（Lean: `Trains record M D F θ M'`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| M | 入力 | `ObservedValue` | 学習の前のモデル |
| D | 入力 | `List ObservedValue` | 学習のデータ |
| F | 宣言 | `DeclaredTraining` | 学習の関数、仕様 S、最適化手法（名前、設定値）、損失関数、シードと乱数生成器の名前（乱数を使わなければ none） |
| θ | 宣言 | `DeclaredTrainingSettings` | 引数（設定値）、エポック数、設定値をその場で生成する探索の範囲（探索でなければ none） |
| M′ | 出力 | `ObservedValue` | 学習の関数が返したモデル（Lean の名前は `M'`） |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの学習の値（関数の名前、引数（設定値）、渡されたモデル、渡されたデータ、使われた最適化手法と損失関数、エポックごとの入力の行、繰り返した回数、渡されたシード、使われた乱数生成器の名前）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `Trains.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `Trains.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `Trains.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された関数の名前と引数（設定値）は、宣言と一致する | Lean | `Trains.settingsMatch` |
| 〃 | Lean に渡された最適化手法（名前、設定値）と損失関数は、宣言と一致する | Lean | `Trains.optimizerMatches` |
| 〃 | （設定値をその場で生成する探索の場合）Lean に渡された引数（設定値）は、どの試行でも、宣言した範囲に入っている | Lean | `Trains.settingsInRanges` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、入力がモデル M とデータ D、戻り値がモデル M′ のものがある | Lean | `Trains.callMaps` |
| リーク防止の条件 | Lean に渡された記録で、関数 F に渡されたデータは、データ D だけである | Lean | `Trains.onlyInputData` |
| チェリーピックの条件 | Lean に渡された学習の繰り返しの回数は、宣言したエポック数と一致する | Lean | `Trains.epochCountMatches` |
| 〃 | どのエポックでも、Lean に渡された学習の入力の行は、データ D の行と一致する | Lean | `Trains.epochRowsMatch` |
| 乱数の条件 | Lean に渡されたシードは、宣言と一致する | Lean | `SeedMatches` |
| 〃 | Lean に渡された乱数生成器（ライブラリの生成器の名前）は、宣言と一致する | Lean | `GeneratorMatches` |

### モデル選択

**定義**: 試行の集まり Θ から、関数 F でモデルを選択し、モデル M を得る（Lean: `SelectsModel record Θ F M`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| Θ | 入力 | `List ObservedValue` | 試行（試行の関数が返した値） |
| F | 宣言 | `DeclaredSelection` | 選択の関数、引数（設定値: 選択の基準の指標）、仕様 S、試行の関数、試行の回数、基準の向き（大きいほどよいか） |
| M | 出力 | `ObservedValue` | 選択の関数が返したモデル |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの選択の値（関数の名前、引数（設定値）、実行された試行、渡された試行、渡されたデータ、選ばれた試行）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `SelectsModel.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `SelectsModel.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `SelectsModel.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された関数の名前と引数（設定値）は、宣言と一致する | Lean | `SelectsModel.functionMatches` |
| 〃 | Lean に渡された選択の出力の試行は、Lean に渡された選択の入力の試行の中で、宣言した基準で最もよいものである | Lean | `SelectsModel.bestSelected` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、入力が試行の集まり Θ、戻り値がモデル M のものがある | Lean | `SelectsModel.callMaps` |
| リーク防止の条件 | Lean に渡された記録で、関数 F に渡されたものは、試行の集まり Θ だけである | Lean | `SelectsModel.onlyTrials` |
| チェリーピックの条件 | Lean に渡された試行の実行の回数は、宣言した試行の回数と一致する | Lean | `SelectsModel.trialCountMatches` |
| 〃 | リポジトリの本番の run で実行された試行は、失敗したものも含めて、選択に渡されている | Lean | `SelectsModel.trialsPassed` |

### モデルの保存・読み込み

**定義**: モデル M を、関数 F で保存し、読み込み、モデル M′ を得る（Lean: `SavesAndLoadsModel record M F M'`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| M | 入力 | `ObservedValue` | 保存するモデル |
| F | 宣言 | `DeclaredSaveLoad` | 保存の関数（引数（保存先のパス）、仕様 S）、読み込みの関数の名前、保存先のパス、保存する時点（エポック数） |
| M′ | 出力 | `ObservedValue` | 読み込みの関数が返したモデル（Lean の名前は `M'`） |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの保存と読み込みの値（関数の名前、引数（保存先のパス）、渡されたモデル、呼ばれた時点、読み込んだファイル、返したモデル）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `SavesAndLoadsModel.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `SavesAndLoadsModel.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `SavesAndLoadsModel.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された関数の名前と引数（保存先のパス）は、宣言と一致する | Lean | `SavesAndLoadsModel.functionMatches` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の保存の呼び出しで、入力がモデル M、保存先が宣言したパスのものがある | Lean | `SavesAndLoadsModel.saveMaps` |
| 〃 | Lean に渡された記録に、関数 F の読み込みの呼び出しで、読んだファイルが宣言した保存先のパスのファイル、戻り値がモデル M′ のものがある | Lean | `SavesAndLoadsModel.loadMaps` |
| 〃 | 保存されたファイルのチェックサムは、実験時に読み込んだモデルのファイルのチェックサムと一致する | Lean | `SavesAndLoadsModel.savedFileLoaded` |
| チェリーピックの条件 | Lean に渡された保存の呼び出しの時点は、宣言したエポック数と一致する | Lean | `SavesAndLoadsModel.saveEpochMatches` |

## 推論

### 推論・予測

**定義**: モデル M で、データ D を、関数 F で推論し、予測値 Ŷ を得る（Lean: `Infers record M D F Yhat`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| M | 入力 | `ObservedValue` | モデル |
| D | 入力 | `List ObservedValue` | 推論の入力のデータ |
| F | 宣言 | `DeclaredInference` | 推論の関数、引数（設定値）、仕様 S、推論のモード（学習モードか、評価モードか）、目的変数の項目（読み込みの宣言と同じ値。目的変数の無いデータセットでは空）、シードと乱数生成器の名前（乱数を使わなければ none） |
| Ŷ | 出力 | `List ObservedValue` | 推論の関数が返した予測値（Lean の名前は `Yhat`） |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの推論の値（関数の名前、引数（設定値）、渡されたモデル、推論の後のモデル、推論のモード、渡されたデータ、返した予測値、渡されたシード、使われた乱数生成器の名前）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `Infers.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `Infers.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `Infers.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された関数の名前と引数（設定値）は、宣言と一致する | Lean | `Infers.functionMatches` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、入力がモデル M とデータ D、戻り値が予測値 Ŷ のものがある | Lean | `Infers.callMaps` |
| リーク防止の条件 | Lean に渡された推論の入力のデータに、宣言した目的変数の項目は含まれていない | Lean | `Infers.noTargetsInInput` |
| 〃 | Lean に渡された推論の後のモデルは、Lean に渡された推論の前のモデルと一致する | Lean | `Infers.modelUnchanged` |
| 〃 | Lean に渡された推論のモード（学習モードか、評価モードか）は、宣言と一致する | Lean | `Infers.modeMatches` |
| 乱数の条件 | Lean に渡されたシードは、宣言と一致する | Lean | `SeedMatches` |
| 〃 | Lean に渡された乱数生成器（ライブラリの生成器の名前）は、宣言と一致する | Lean | `GeneratorMatches` |

### 推論サーバー

**定義**: 推論サーバー H で、ファイル Z のモデルを動かす（Lean: `RunsInferenceServer record H Z`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| H | 宣言 | `DeclaredInferenceServer` | アーカイブのチェックサム、実行コマンドと引数、並列数、メモリの使用量の上限、コンテキスト長、リクエストの同時処理数、chat template のチェックサム、思考の有無 |
| Z | 入力 | `ObservedFile` | 推論サーバーが読み込むモデルのファイル |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験の前にダウンロードした推論サーバーのアーカイブの値（URL またはパス、ファイルのチェックサム）は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `RunsInferenceServer.archiveRecorded` |
| 〃 | 推論サーバーの実行の値（実行コマンド、引数）は、起動時に推論サーバーのプロセスに渡され、artifact に記録される | 公理（AIRAS の仕組み） | `RunsInferenceServer.executionRecorded` |
| 〃 | 推論サーバーの並列数（スレッド数、プロセス数、使う GPU の数）は、起動時に推論サーバーのプロセスに渡され、artifact に記録される | 公理（AIRAS の仕組み） | `RunsInferenceServer.parallelismRecorded` |
| 〃 | 推論サーバーのプロセスの実行中の値（スレッド数、プロセス数、GPU を使うプロセスの数、メモリ使用量）は、実行中に観測され、artifact に記録される | 公理（AIRAS の仕組み） | `RunsInferenceServer.usageRecorded` |
| 〃 | 推論サーバーのプロセスの最大メモリ使用量は、終了時に観測され、artifact に記録される | 公理（AIRAS の仕組み） | `RunsInferenceServer.maxMemoryRecorded` |
| 〃 | 推論サーバーが問い合わせに答えた値（コンテキスト長、リクエストの同時処理数、読み込んだモデルのファイルのパス）は、起動の後にプロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `RunsInferenceServer.answerRecorded` |
| 〃 | 推論サーバーが読み込んだと答えたパスのファイルのチェックサムは、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `RunsInferenceServer.loadedModelRecorded` |
| 〃 | 推論サーバーの出力のうち、リクエストの処理の終わりの行は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `RunsInferenceServer.logRecorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `RunsInferenceServer.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `RunsInferenceServer.converted` |
| コードの条件 | 浮動小数点の計算の順番は、実行ごとに同じである | なし（計算の順番は観測できない） | `RunsInferenceServer.floatingPointOrderFixed` |
| 入力と出力の条件 | Lean に渡された、推論サーバーが読み込んだモデルのファイルのチェックサムは、ファイル Z のチェックサムと一致する | Lean | `RunsInferenceServer.loadedModelMatches` |
| 〃 | Lean に渡されたモデルの入力のプロンプトは、中継が記録したリクエストのプロンプトに、宣言した chat template と思考の有無を当てたものと一致する | Lean | `RunsInferenceServer.chatTemplateApplied` |
| 〃 | Lean に渡された、推論サーバーがコンテキスト長に達して生成を打ち切ったレスポンスの数は、0 である | Lean | `RunsInferenceServer.noTruncation` |
| 〃 | Lean に渡された、推論サーバーが処理したリクエストの数は、中継が記録したリクエストの数と一致する | Lean | `RunsInferenceServer.processedCountMatches` |
| 宣言一致の条件 | Lean に渡された推論サーバーのアーカイブのチェックサムは、宣言と一致する | Lean | `RunsInferenceServer.archiveMatches` |
| 〃 | Lean に渡された推論サーバーの実行の値（実行コマンド、引数）は、宣言と一致する | Lean | `RunsInferenceServer.commandMatches` |
| 〃 | Lean に渡された推論サーバーの並列数は、宣言と一致する | Lean | `RunsInferenceServer.parallelismMatches` |
| 〃 | Lean に渡された推論サーバーの実行中の値は、Lean に渡された推論サーバーの並列数を超えない | Lean | `RunsInferenceServer.usageWithinParallelism` |
| 〃 | Lean に渡された推論サーバーの実行中のメモリ使用量は、Lean に渡された推論サーバーの最大メモリ使用量を超えない | Lean | `RunsInferenceServer.usageWithinMaxMemory` |
| 〃 | Lean に渡された推論サーバーの最大メモリ使用量は、宣言した上限以下である | Lean | `RunsInferenceServer.maxMemoryWithinLimit` |
| 〃 | Lean に渡された推論サーバーのコンテキスト長は、宣言と一致する | Lean | `RunsInferenceServer.contextLengthMatches` |
| 〃 | Lean に渡された推論サーバーのリクエストの同時処理数は、宣言と一致する | Lean | `RunsInferenceServer.concurrencyMatches` |
| 〃 | Lean に渡された推論サーバーがキャッシュから使い回したトークンの数は、すべてのリクエストで、0 である | Lean | `RunsInferenceServer.noCachedTokens` |

### プロンプトの作成

**定義**: データ D から、関数 F で、プロンプト P を作る（Lean: `CreatesPrompts record D F P`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| D | 入力 | `List ObservedValue` | プロンプトに入れるデータ |
| F | 宣言 | `DeclaredPromptCreation` | プロンプトの作成の関数、仕様 S、プロンプトのフォルダに書く関数とファイルの数、プロンプトのひな形（使わなければ none） |
| P | 出力 | `List ObservedValue` | 書き込んだプロンプトのファイル |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスのプロンプトの作成の値（読み書きした関数、読み書きしたファイル）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `CreatesPrompts.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `CreatesPrompts.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `CreatesPrompts.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡されたプロンプトの書き込みの関数とファイルの数は、宣言と一致する | Lean | `CreatesPrompts.writesMatch` |
| 入力と出力の条件 | Lean に渡された記録で、関数 F が読んだデータはデータ D、書き込んだプロンプトはプロンプト P と一致する | Lean | `CreatesPrompts.callsMap` |
| 〃 | （ひな形を使う場合）プロンプト P は、宣言したプロンプトのひな形に、データ D を埋め込んだものと一致する | Lean | `CreatesPrompts.templateApplied` |

### LLM の呼び出し

**定義**: プロンプト P を、関数 F で、LLM（モデル M、設定値 θ）に送り、レスポンス A を受け取る（Lean: `CallsLlm record P F M θ A`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| P | 入力 | `List ObservedValue` | 送るプロンプトのファイル |
| F | 宣言 | `DeclaredLlmCall` | 呼び出しの関数、仕様 S、プロンプトのフォルダを読む関数とファイルの数、レスポンスのフォルダに書く関数とファイルの数、送り先、実験のプロセスが接続してよい相手、呼び出しの数 |
| M | 宣言 | `String` | レスポンスのモデルの名前 |
| θ | 宣言 | `DeclaredLlmSettings` | リクエストの設定（モデルの名前、出力の上限など）、サンプリングの設定値（温度、top-k、top-p、min-p、繰り返しのペナルティ、サンプラーの並び）、シードと推論サーバーの版（乱数を使わなければ none） |
| A | 出力 | `List ObservedValue` | 書き込んだレスポンスのファイル |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの LLM の呼び出しの値（読み書きした関数、読み書きしたファイル、接続先）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `CallsLlm.recorded` |
| 〃 | 実験のプロセスの通信の値（送り先、リクエスト、レスポンス）は、プロセスの外の中継で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `CallsLlm.exchangesRecorded` |
| 〃 | Lean に渡された実験のプロセスの接続先は、中継だけである | Lean | `CallsLlm.connectionsOnlyRelay` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `CallsLlm.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `CallsLlm.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡されたレスポンスの書き込みの関数とファイルの数は、宣言と一致する | Lean | `CallsLlm.responseWritesMatch` |
| 〃 | Lean に渡されたリクエストの送り先と設定（モデルの名前、出力の上限）は、すべてのリクエストで、宣言と一致する | Lean | `CallsLlm.requestsMatch` |
| 〃 | Lean に渡されたプロンプトの読み込みの関数とファイルの数は、宣言と一致する | Lean | `CallsLlm.promptReadsMatch` |
| 入力と出力の条件 | 関数 F のリクエストのプロンプトはすべてプロンプト P と一致する（並びは問わない） | Lean | `CallsLlm.requestPromptsMatch` |
| 〃 | Lean に渡された、関数 F が書き込んだレスポンスは、中継が記録したレスポンスと一致する | Lean | `CallsLlm.writtenResponsesMatchRelay` |
| 〃 | Lean に渡された、関数 F が書き込んだレスポンスは、レスポンス A と一致する | Lean | `CallsLlm.callsMap` |
| 宣言一致の条件 | Lean に渡されたレスポンスのモデルの名前は、宣言と一致する | Lean | `CallsLlm.modelMatches` |
| 〃 | Lean に渡された推論サーバーの応答のサンプリングの設定値（温度、top-k、top-p、min-p、繰り返しのペナルティ、サンプラーの並び）は、宣言と一致する。すべてのリクエストで同じである | Lean | `CallsLlm.samplingMatches` |
| 〃 | 受け取ったレスポンスは、宣言したモデルが生成したものである | なし（提供元の側の記録が無い） | `CallsLlm.generatedByDeclaredModel` |
| リーク防止の条件 | Lean に渡されたリクエストのプロンプトに、正解のデータ（正解だけにある行）は含まれていない | Lean | `CallsLlm.noAnswerInPrompts` |
| チェリーピックの条件 | Lean に渡された呼び出しの数は、失敗した呼び出しも含めて、宣言した数と一致する | Lean | `CallsLlm.requestCountMatches` |
| 乱数の条件 | Lean に渡されたシードは、宣言と一致する | Lean | `CallsLlm.seedMatches` |
| 〃 | Lean に渡された、推論サーバーが返した版は、宣言と一致する。すべてのリクエストで同じである | Lean | `CallsLlm.serverVersionMatches` |
| 〃 | 推論サーバー（llama.cpp、TGI、vLLM、SGLang、Ollama）は、版、依存ライブラリの版、設定、デバイス、モデルの形式、指定したシードが同じなら、同じ乱数生成器を使い、同じ乱数を作る | なし（推論サーバーの中の処理は観測できない） | `CallsLlm.randomReproducible` |

### LLM の出力

**定義**: LLM のレスポンス A から、関数 F で、出力 O を取り出す（Lean: `ExtractsOutputs record A F O`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| A | 入力 | `List ObservedValue` | レスポンスのファイル |
| F | 宣言 | `DeclaredExtract` | 取り出しの関数、仕様 S、レスポンスのフォルダを読む関数とファイルの数、出力のフォルダに書く関数とファイルの数、出力の数（取り出せなかったものも含む） |
| O | 出力 | `List ObservedValue` | 書き込んだ出力のファイル（取り出せなかったものは、空） |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの取り出しの値（関数の名前、引数、読み書きした関数、読み書きしたファイル）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `ExtractsOutputs.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `ExtractsOutputs.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `ExtractsOutputs.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された出力の書き込みの関数とファイルの数は、宣言と一致する | Lean | `ExtractsOutputs.outputWritesMatch` |
| 〃 | Lean に渡されたレスポンスの読み込みの関数とファイルの数は、宣言と一致する | Lean | `ExtractsOutputs.responseReadsMatch` |
| 入力と出力の条件 | Lean に渡された記録で、関数 F が読んだレスポンスはレスポンス A、書き込んだ出力は出力 O と一致する | Lean | `ExtractsOutputs.callsMap` |
| 〃 | 関数 F の取り出しの出力はすべて O であり、どれも空か F に渡されたものの文だけから成る | Lean | `ExtractsOutputs.fromInputs` |
| チェリーピックの条件 | Lean に渡された取り出しの出力の数は、取り出せなかったものも含めて、宣言した数と一致する | Lean | `ExtractsOutputs.outputCountMatches` |

## 評価

### 評価指標の計算

**定義**: 予測値 Ŷ と正解 Y から、関数 F で評価指標を計算し、値 V を得る（Lean: `ComputesMetric record Yhat Y F V`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| Ŷ | 入力 | `List ObservedValue` | 予測値（Lean の名前は `Yhat`） |
| Y | 入力 | `List ObservedValue` | 正解（同じ番目が同じ問題） |
| F | 宣言 | `DeclaredEvaluate` | 評価指標の関数、引数（設定値）、仕様 S、評価指標を計算できなかった出力に与える値、artifact の出力の名前（評価指標の値と、計算できたかどうかの並び）、実験の出力のファイルと、それに書いてよい関数 |
| V | 出力 | `List ObservedValue` | 評価指標の関数が返した値 |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの評価指標の値（関数の名前、引数（設定値）、渡された予測値、渡された目的変数、返した値、読み書きした関数、読み書きしたファイル）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `ComputesMetric.recorded` |
| 〃 | artifact の宣言した出力の名前の値は評価指標の関数が返した値 V だけである（並びも同じ） | GitHub | `ComputesMetric.valuesOutput` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `ComputesMetric.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `ComputesMetric.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された関数の名前と引数（設定値）は、宣言と一致する | Lean | `ComputesMetric.functionMatches` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、入力が予測値 Ŷ と正解 Y、戻り値が値 V のものがある | Lean | `ComputesMetric.callsMap` |
| 〃 | 予測値 Ŷ と正解 Y の行は、対応している | Lean | `ComputesMetric.rowsAligned` |
| チェリーピックの条件 | artifact の失敗の印の並びは値 V と 1 つずつ対応し、計算できなかった出力の値は宣言した値と一致する | Lean | `ComputesMetric.failedValueMatches` |
| 〃 | 予測値 Ŷ のうち、空のものの数は、Lean に渡された、評価指標を計算できなかった出力の数以下である | Lean | `ComputesMetric.emptyPredictionsFailed` |
| artifact への記録条件 | Lean に渡された実験の出力の書き込みの関数は、宣言と一致する | Lean | `ComputesMetric.outputWritersMatch` |

### 集計

**定義**: 評価指標の値の集まり V を、関数 F で集計し、集計値 G を得る（Lean: `Aggregates record V F G`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| V | 入力 | `List ObservedValue` | 評価指標の値 |
| F | 宣言 | `DeclaredAggregate` | 集計の関数、引数（設定値）、仕様 S、集計の方法（Lean の式）と、丸めの差として許す幅、本番の run の数、artifact の出力の名前、実験の出力のファイルと、それに書いてよい関数 |
| G | 出力 | `ObservedValue` | 集計の関数が返した値 |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの集計の値（関数の名前、引数（設定値）、渡された値、返した値、読み書きした関数、読み書きしたファイル）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `Aggregates.recorded` |
| 〃 | artifact の宣言した出力の名前の値は集計の関数が返した値 G だけである | GitHub | `Aggregates.valueOutput` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `Aggregates.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `Aggregates.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された関数の名前と引数（設定値）は、宣言と一致する | Lean | `Aggregates.functionMatches` |
| 〃 | Lean に渡された集計の出力の値は、Lean に渡された集計の入力の値から、宣言した方法で計算した値と、宣言した幅の中で一致する | Lean | `Aggregates.computedAsDeclared` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、入力が値の集まり V、戻り値が集計値 G のものがある | Lean | `Aggregates.callMaps` |
| チェリーピックの条件 | リポジトリの本番の run の評価指標の値は、失敗したものも含めて、そのまま集計に渡されている | GitHub、Agentのログを検証する | `Aggregates.runValuesPassed` |
| 〃 | Lean に渡された本番の run の数は、失敗した run も含めて、宣言した数と一致する | Lean | `Aggregates.runCountMatches` |
| artifact への記録条件 | Lean に渡された実験の出力の書き込みの関数は、宣言と一致する | Lean | `Aggregates.outputWritersMatch` |

### 統計的評価

**定義**: 評価指標の値の集まり V を、関数 F で統計的に評価し、結果 B を得る（Lean: `EvaluatesStatistically record V F B`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| V | 入力 | `List ObservedValue` | 評価指標の値 |
| F | 宣言 | `DeclaredStatisticalEvaluation` | 統計的評価の関数（検定、信頼区間）、引数（設定値: 有意水準など）、仕様 S、検定の前に選んだ候補の数（選んでいなければ none） |
| B | 出力 | `ObservedValue` | 統計的評価の関数が返した結果 |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの統計的評価の値（関数の名前、引数（設定値）、渡された値、返した値）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `EvaluatesStatistically.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `EvaluatesStatistically.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `EvaluatesStatistically.converted` |
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationInCode` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.callsInConfiguration` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.failuresReported` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.sideEffectsDeclared` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |
| 〃 | Lean に渡された関数の名前と引数（設定値）は、宣言と一致する | Lean | `EvaluatesStatistically.functionMatches` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、入力が値の集まり V、戻り値が結果 B のものがある | Lean | `EvaluatesStatistically.callMaps` |
| チェリーピックの条件 | リポジトリの本番の run の評価指標の値は、失敗したものも含めて、そのまま統計的評価に渡されている | GitHub、Agentのログを検証する | `EvaluatesStatistically.runValuesPassed` |
| 〃 | 複数の候補から選んだ後に検定する場合、選択を条件付けて補正している | selective inference 検証器 | `EvaluatesStatistically.selectionCorrected` |

## 文献

### 文献の取得

**定義**: AIRAS の検索の MCP ツールから、文献 L を取得する（Lean: `RetrievesLiterature record L`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| L | 宣言 | `DeclaredLiterature` | 使う文献の識別子と版、チェックサム、利用者が渡した文献か |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 検索の MCP ツールが受けた値と返した値（MCP ツールの名前、検索の語、返した文献）は、agent の実行環境で観測され、hook によって GitHub の agent のログに記録される | 公理（AIRAS の仕組み） | `RetrievesLiterature.searchRecorded` |
| 〃 | 実験の前に取得した文献のファイルの値（識別子と版、ファイルのチェックサム）は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `RetrievesLiterature.recorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `DigestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `RetrievesLiterature.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `RetrievesLiterature.converted` |
| 宣言一致の条件 | Lean に渡された識別子と版は、宣言と一致する | Lean | `RetrievesLiterature.sourceMatches` |
| 〃 | Lean に渡された文献のファイルのチェックサムは、宣言と一致する | Lean | `RetrievesLiterature.checksumMatches` |
| チェリーピックの条件 | agent のログは改変されていない | Agentのログを検証する（ブラックリストとの照合、ログの改変の検知） | `RetrievesLiterature.logIntact` |
| 〃 | 宣言した、使う文献は、agent のログにある検索の MCP ツールの結果に含まれている | Agentのログを検証する（検索の結果との照合） | `RetrievesLiterature.inSearchResults` |
| 〃 | agent は、検索の MCP ツールを通さずに、文献を取得していない | Agentのログを検証する（ブラックリストとの照合、ログの改変の検知） | `RetrievesLiterature.noRetrievalOutsideSearch` |
| 〃 | （利用者が文献を渡した場合）宣言した、使う文献（識別子と版）は、agent のログにある利用者の発言の URL と一致する | Agentのログを検証する（利用者の発言との照合） | `RetrievesLiterature.userGiven` |

### 文献の参照

**定義**: 文献 L の記載 Q を参照する（Lean: `RefersToEntry record L Q`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| L | 入力 | `DeclaredLiterature` | 文献 |
| Q | 宣言 | `DeclaredEntry` | 場所（表の行と列、本文の文、数式、図）、記載の種類、記載（値、引用する文、定義）、記載の意味（対象、指標、条件。表なら、行と列の見出し） |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| 文献の条件 | 宣言した場所について Lean に渡された記載は、宣言した記載と一致する（表の欄、引用した文） | Lean | `RefersToEntry.contentMatches` |
| 〃 | Lean に渡された表の行と列の見出しは、宣言した意味（対象、指標、条件）と一致する | Lean | `RefersToEntry.headersMatch` |
| 〃 | （本文の文の場合）引用した文は、宣言した意味を支えている | LLM as a judge | `RefersToEntry.sentenceSupportsMeaning` |
| 〃 | （図の場合）図から読んだ値は、宣言した記載と一致する | なし（公理に置く） | `RefersToEntry.figureRead` |

### 文献の利用

**定義**: 参照した記載 Q を、用途 U に使う（Lean: `UsesEntry record Q U`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| Q | 入力 | `DeclaredEntry` | 参照した記載 |
| U | 宣言 | `DeclaredUse` | 用途（比べる数、指標や手法の定義、データセットやコードの出典、設定値の出典、主張の根拠、引用する研究との違い）、設定値の出典のときの設定値、引用する研究との違いを言うときの違いの項目 |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| 文献の条件 | （比べる数の場合）Lean に渡されたこの研究のデータ、評価器、指標は、文献がその数を出したときのものと一致する | Lean | `UsesEntry.comparisonBasisMatches` |
| 〃 | （データセット、コードの出典の場合）Lean に渡された取得元とチェックサム（commit）は、文献が示すものと一致する | Lean | `UsesEntry.sourceMatches` |
| 〃 | （設定値の出典の場合）宣言した設定値は、文献が示す値と一致する | Lean | `UsesEntry.settingMatches` |
| 〃 | （指標や手法の定義の場合）実験コードは、文献が示す定義のとおりに書かれている | 形式化の忠実性検証（LLM as a judge） | `UsesEntry.definitionFollowed` |
| 〃 | （主張の根拠の場合）引用した文は、論文の主張を支えている | LLM as a judge | `UsesEntry.claimSupported` |
| 〃 | （引用する研究との違いを言う場合）Lean に渡されたこの研究の宣言は、宣言した違いの項目を除いて、引用する研究の宣言と一致する | Lean | `UsesEntry.declarationsDifferOnly` |
| 〃 | （引用する研究との違いを言う場合）Lean に渡されたこの研究の実験コードは、宣言した違いの項目を除いて、引用する研究の実験コードと一致する | Lean | `UsesEntry.codeDiffersOnly` |

## 論文執筆

### 論文の作成

**定義**: スキーマ J（主張の Lean の式、値、判定）から、論文 W を作る（Lean: `WritesPaper record J W`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| J | 入力 | `Schema` | 検証の結果を置いた commit のスキーマ |
| W | 宣言 | `DeclaredPaper` | 論文のファイル、メインの主張 |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 論文の PDF は、workflow が、検証の結果を置いた commit でビルドしたものである | GitHub | `WritesPaper.builtFromVerifiedCommit` |
| 工程間の一致の条件 | Lean に渡された、論文に埋め込まれた値のチェックサムと、スキーマの値のチェックサムが一致する | Lean | `WritesPaper.embeddedValuesMatch` |
| 〃 | Lean に渡された、論文の本文（著者の欄と文献の一覧を除く）にある、埋め込み以外で書かれた数の個数は、0 である | Lean | `WritesPaper.noWrittenNumbers` |
| 〃 | Lean に渡された、論文に埋め込まれた値のリンクの先のチェックサムは、検証の結果を置いた commit のスキーマの、その値の元の行の URL のチェックサムと一致する | Lean | `WritesPaper.linksMatch` |
| 〃 | LLM as a judge は、論文が、スキーマ（主張の Lean の式、値、判定）の意味のとおりに書かれていると判定した | LLM as a judge | `WritesPaper.judgedSame` |
| チェリーピックの条件 | Lean に渡された、論文に埋め込まれた値は、宣言したメインの主張の判定と、判定が真でない主張の番号を、すべて含む | Lean | `WritesPaper.verdictsIncluded` |
