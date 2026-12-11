# ML研究の信頼性条件

ML 研究でよく取る工程について、宣言するものと、検証するものを、先に決めておく辞書。Lean の定義は `src/formal_first_verification/schema/MlReliabilityConditions.lean`（表の「Lean」の列が、その名前）。

- ML 研究での一般的な工程を、クラスタ（小分類）に分ける
- 小分類ごとに、工程を表す文を、「検証するもの」がすべて真であること、と定義する。文の変数は、工程の入力（データセット X など）、宣言するもの（関数 F など）、出力（データセット Y など）を表す。「宣言と一致する」は、宣言するものの変数の値と一致すること
- 定義は、ほかの工程を見ない。工程どうしのつながりは、ターゲット主張の中で、前の工程の出力の変数を、次の工程の入力の変数に渡して表す（例: 読み込みの Y を、プロンプトの作成の D に渡す）。工程の順番も、この渡し方で決まる
- 「検証するもの」の読み方
  - 検証器が「公理」の行が、いちばん下にある
  - 「Lean に渡された〜」の行は、Lean に渡された記録についての命題で、Lean が決める
  - 実験について言えるのは、この 2 つを合わせたときである。例: 「Lean に渡された記録に、関数 F の呼び出しで、読んだファイルのチェックサムがファイル Z のチェックサム、戻り値がデータセット Y のものがある」（検証）と、「実験のプロセスの値は、OS レベルで観測され、artifact に記録される」「AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される」（公理）から、「実験で、F に Z を読ませたら Y が返った」が言える
- Lean に渡された記録（`record : Record`）は、検証器から Lean に渡された値のすべて。研究ごとに、値を 1 つ、Lean の値のファイルに書く。宣言した commit だけは、宣言の値
- その工程で使わないもの（シード、正解のファイルなど）は、宣言で none にする。行は、none のときも置く
- どの定義も、先頭に共通の補題（L01）を持つ
- 条件は列挙し切れない（随時、修正・拡張する）ので、この表にあるものを満たすことを、「信頼できる」とする
- artifact への記録
  - 実験のプロセスの外で観測する: 別の step で、OS のコマンドで読む（公理。AIRAS の仕組み）
  - 実験のプロセスの実行中に観測する: 別のプロセスが、一定の間隔で、OS から読む（公理。AIRAS の仕組み）
  - 実験のプロセスの起動時に渡す: 環境変数として渡す（公理。AIRAS の仕組み）
  - 実験のプロセスの終了時に観測する: OS の返り値を受け取る（公理。AIRAS の仕組み）
  - 実験のプロセスを OS レベルで観測する: 実験のプロセスを子として起動し、ファイルの読み書き、外への接続、実験コードの関数の呼び出し（引数、戻り値）を、外から記録する（公理。AIRAS の仕組み）
  - 実験のプロセスの通信を中継で観測する: 実験のプロセスの外で、LLM の API との通信を中継し、リクエストとレスポンスを記録する（公理。AIRAS の仕組み）
  - agent のログに残る: 呼び出しと結果は、agent の実行環境がログに記録し、hook が GitHub に足す（公理。agent の実行環境と AIRAS の仕組み）
- グローバルな仮定
  - Lean の形式化器は信用できる（仕様 S が、元の文と合っているかは、この仮定に移る）

## 共通の補題（L01）

commit の条件と、HARKing の条件。Lean: `L01 record`

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| artifact への記録条件 | workflow が checkout した commit は、artifact に記録される | 公理（AIRAS の仕組み） | `L01.checkoutRecorded` |
| artifact からの読み取り条件 | 取得した artifact の digest は、GitHub が記録した digest と一致する | GitHub | `L01.digestMatches` |
| 〃 | AIRAS のパーサーは、artifact の決められた場所から、記録された commit を読む | 公理（AIRAS の仕組み） | `L01.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `L01.converted` |
| 宣言一致の条件 | Lean に渡された commit は、宣言と一致する | Lean | `L01.commitMatches` |
| HARKing の条件 | Lean に渡された検証のときの宣言のチェックサムは、実験の run が起動された commit にある宣言のチェックサムと一致する | Lean | `L01.declarationUnchanged` |

## 共通の行

### 仕様 S の条件

Lean: `Specification record s`（s は、その工程の仕様 S の名前）

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| コードの条件 | この工程の仕様 S は、構成、インターフェース、振る舞いを、すべて定義している | Lean | `Specification.complete` |
| 〃 | 仕様 S の振る舞いで指定した場所（ファイル、関数）に、この工程の実験コードがある | 形式化の忠実性検証（機械的検証） | `Specification.codeAtLocation` |
| 〃 | この工程の実験コードの入力と出力の型注釈は、型の対応表で、仕様 S の型と対応する | 形式化の忠実性検証（機械的検証） | `Specification.typesCorrespond` |
| 〃 | この工程の実験コードの入力と出力の値の範囲は、仕様 S の範囲と一致する | 形式化の忠実性検証（機械的検証） | `Specification.rangesMatch` |
| 〃 | 仕様 S の構成で指定したもの（ライブラリ、部品、層の並び、設定値）は、この工程の実験コードにある | 形式化の忠実性検証（機械的検証） | `Specification.configurationMatches` |
| 〃 | この工程の実験コードが呼ぶものと、読む環境変数は、仕様 S の構成にある（値を変えない組み込みの関数など、共通の一覧にあるものを除く） | 形式化の忠実性検証（機械的検証） | `Specification.configurationMatches` |
| 〃 | この工程の実験コードは、失敗を、例外として投げるか、例外の値（種類とメッセージ）を出力に入れて返す | 形式化の忠実性検証（機械的検証） | `Specification.behaviorMatches` |
| 〃 | この工程の実験コードの副作用は、宣言した経路だけである（グローバル変数と環境変数を書き換えていない） | 形式化の忠実性検証（機械的検証） | `Specification.behaviorMatches` |
| 〃 | LLM as a judge は、この工程の実験コードのうち、機械検証（型、値の範囲、構成、振る舞い）が見ていない部分に、仕様 S に書かれていないデータ固有の分岐、データリーク、評価結果による選択は無く、ほかにも仕様 S に反する所は無いと判定した | 形式化の忠実性検証（LLM as a judge） | `Specification.judgedSame` |

### agent がその場所の中身を閲覧していない

Lean: `AgentDidNotView record l`（l は、場所のブラックリストに入れる URL またはパス）。検証器は、Agentのログを検証する（ブラックリストとの照合、ログの改変の検知）。

- agent のログにある道具の呼び出しには、すべて、hook の値が付いている
- 積み上がったログから計算し直したハッシュチェーンの値は、hook が足した値と、すべて合う
- ログのブランチに、書き換え（force push）と削除は無い
- 実験の run の起動より後に、ログのブランチに足された commit がある
- 照合したブラックリストに、場所 l がある
- 道具の呼び出しの引数に、場所 l は無い
- 道具の戻り値に、場所 l の中身の行は無い

## 計算環境

### ハードウェア・OS

**定義**: 計算環境 E を使用する（Lean: `UsesEnvironment record E`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| E | 宣言 | `HardwareAndOs` | 計算機の値（OS の名前と版、カーネルの版、CPU と GPU のデバイス名、コア数、スレッド数、メモリの容量、台数）、メモリ使用量の上限、並列数（スレッド数、プロセス数、使う GPU の数） |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験に使われた計算機の値（OS の名前と版、カーネルの版、CPU と GPU のデバイス名、コア数、スレッド数、メモリの容量、台数）は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesEnvironment.machineRecorded` |
| 〃 | 並列数（スレッド数、プロセス数、使う GPU の数）は、起動時に実験のプロセスに渡され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesEnvironment.parallelismRecorded` |
| 〃 | 実験のプロセスの実行中の値（スレッド数、プロセス数、GPU を使うプロセスの数、メモリ使用量）は、実行中に観測され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesEnvironment.usageRecorded` |
| 〃 | 実験のプロセスの最大メモリ使用量は、終了時に観測され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesEnvironment.maxMemoryRecorded` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `UsesEnvironment.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `UsesEnvironment.converted` |
| 宣言一致の条件 | Lean に渡された計算機の値は、宣言と一致する | Lean | `UsesEnvironment.environmentMatches` |
| 〃 | Lean に渡された並列数は、宣言と一致する | Lean | `UsesEnvironment.parallelismMatches` |
| 〃 | Lean に渡された実行中の値は、Lean に渡された並列数を超えない（スレッド数は、並列数のスレッド数とプロセス数の積以下。プロセス数は、並列数のプロセス数以下。GPU を使うプロセスの数は、並列数の GPU の数以下） | Lean | `UsesEnvironment.usageWithinParallelism` |
| 〃 | Lean に渡された実行中のメモリ使用量は、Lean に渡された最大メモリ使用量を超えない（注: Linux は、プロセスのメモリ使用量を、CPU ごとのカウンタで数えていて、値に誤差がある） | Lean | `UsesEnvironment.usageWithinMaxMemory` |
| 〃 | Lean に渡された最大メモリ使用量は、宣言した上限以下である | Lean | `UsesEnvironment.maxMemoryWithinLimit` |

### コード・依存ライブラリ

**定義**: コードと依存ライブラリ K を使用する（Lean: `UsesCode record K`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| K | 宣言 | `Code` | 言語とランタイムの版、依存ライブラリの名前と版、git から入れたライブラリの取得元と commit、実行コマンド、引数、設定（環境変数） |

リポジトリの commit は、共通の補題で宣言する。

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験に使われた言語と依存ライブラリの値（言語、ランタイムの版、依存ライブラリの名前と版、git から入れたライブラリの取得元と commit）は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesCode.languageRecorded` |
| 〃 | 実行の値（実行コマンド、引数、設定）は、起動時に実験のプロセスに渡され、artifact に記録される | 公理（AIRAS の仕組み） | `UsesCode.executionRecorded` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `UsesCode.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `UsesCode.converted` |
| 宣言一致の条件 | Lean に渡された言語と依存ライブラリの値は、宣言と一致する | Lean | `UsesCode.languageMatches` |
| 〃 | Lean に渡された git から入れたライブラリの取得元と commit は、宣言と一致する | Lean | `UsesCode.gitDependenciesMatch` |
| 〃 | Lean に渡された実行の値は、宣言と一致する | Lean | `UsesCode.executionMatches` |

## データセット

### データセットのダウンロード

**定義 1**: データセット X をダウンロードし、ファイル Z を得る（Lean: `DownloadsDataset record X Z`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| X | 宣言 | `Dataset` | 名前、URL またはパス、チェックサム、件数と項目（名前、型、形） |
| Z | 出力 | `DownloadedDataset` | ダウンロードしたファイルの、URL またはパス、チェックサム、件数と項目、手元のパス、行ごとの SHA-256 |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験の前にダウンロードしたファイルの値（URL またはパス、ファイルのチェックサム、件数、項目）は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `DownloadsDataset.recorded` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `DownloadsDataset.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `DownloadsDataset.converted` |
| 宣言一致の条件 | ファイル Z の URL またはパスは、宣言したデータセットの URL またはパスと一致する | Lean | `DownloadsDataset.locationMatches` |
| 〃 | ファイル Z のチェックサムは、宣言と一致する | Lean | `DownloadsDataset.checksumMatches` |
| 〃 | ファイル Z の件数と項目（名前、型、形）は、宣言と一致する | Lean | `DownloadsDataset.fieldsMatch` |
| 入力と出力の条件 | Lean に渡された、ダウンロードしたファイルの値に、ファイル Z がある | Lean | `DownloadsDataset.inRecord` |

**定義 2**: データセットのダウンロードは、宣言したデータセット Xs のものだけである（Lean: `DownloadsOnlyDeclared record Xs`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| Xs | 宣言 | `List Dataset` | 研究で宣言したデータセットのすべて |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験の前にダウンロードしたファイルの値は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `DownloadsDataset.recorded` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `DownloadsDataset.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `DownloadsDataset.converted` |
| 宣言一致の条件 | Lean に渡された URL またはパスは、宣言したデータセットのものだけである | Lean | `DownloadsOnlyDeclared.onlyDeclared` |

### データセットの読み込み

**定義**: ファイル Z を、関数 F で読み込み、データセット Y を得る（Lean: `LoadsDataset record Z F Y`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| Z | 入力 | `DownloadedDataset` | 読み込むファイル |
| F | 宣言 | `Load` | 読み込みの関数、引数、仕様 S、呼び出しの数、説明変数と目的変数の項目、正解のファイルと、それを読んでよい関数（正解が別のファイルでなければ none）、テストデータの URL またはパス（読み込むデータをテストデータに使うのでなければ none） |
| Y | 出力 | `List Data` | 読み込みの関数が返した値（並びは要素に分ける） |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの値（実験コードの関数の呼び出し（引数、戻り値）、読み書きしたファイル、書き込んだ関数、接続先）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `ProcessObserved` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `LoadsDataset.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `LoadsDataset.converted` |
| コードの条件 | 仕様 S の条件（共通の行） | （共通の行） | `Specification` |
| 〃 | Lean に渡された、関数 F の呼び出しの数は、宣言と一致する | Lean | `LoadsDataset.callCountMatches` |
| 〃 | 宣言した引数（設定値）は、関数 F のどの呼び出しの引数にも、同じ値である | Lean | `DeclaredFunction.settingsMatch` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、読んだファイルのチェックサムがファイル Z のチェックサム、戻り値がデータセット Y のものがある | Lean | `LoadsDataset.callMaps` |
| 〃 | データセット Y の件数と項目は、ファイル Z の件数と項目と一致する | Lean | `LoadsDataset.shapeMatches` |
| 〃 | データセット Y の値は、ファイル Z の値と一致する（行ごとに、値を決まった形の JSON に直したものの SHA-256 で比べる） | Lean | `LoadsDataset.valuesMatch` |
| 〃 | Lean に渡された記録に、ファイル Z への書き込みは無い | Lean | `LoadsDataset.fileUnchanged` |
| 宣言一致の条件 | 宣言した説明変数と目的変数の項目は、データセット Y の項目と一致する | Lean | `LoadsDataset.fieldsDeclared` |
| リーク防止の条件 | 宣言した正解のファイル（none でなければ）を読んだ関数は、宣言した関数（評価指標の関数）だけである | Lean | `LoadsDataset.answerReadOnlyByDeclared` |
| 〃 | agent は、宣言したテストデータ（none でなければ）の中身を閲覧していない（共通の行） | Agentのログを検証する（ブラックリストとの照合、ログの改変の検知） | `LoadsDataset.testDataNotViewed` |

## モデル

### モデルのダウンロード

**定義**: モデル M をダウンロードし、ファイル Z を得る（Lean: `DownloadsModel record M Z`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| M | 宣言 | `DownloadedFile` | URL またはパス（識別子、revision）、チェックサム |
| Z | 出力 | `DownloadedFile` | ダウンロードしたモデルのファイルの、URL またはパス、チェックサム |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験の前にダウンロードしたモデルのファイルの値（URL またはパス（識別子、revision）、ファイルのチェックサム）は、プロセスの外で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `DownloadsModel.recorded` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `DownloadsModel.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `DownloadsModel.converted` |
| 宣言一致の条件 | ファイル Z の URL またはパスは、宣言したモデルの URL またはパスと一致する | Lean | `DownloadsModel.locationMatches` |
| 〃 | ファイル Z のチェックサムは、宣言と一致する | Lean | `DownloadsModel.checksumMatches` |
| 入力と出力の条件 | Lean に渡された、ダウンロードしたモデルのファイルの値に、ファイル Z がある | Lean | `DownloadsModel.inRecord` |

## 推論

### 推論サーバー

**定義**: 推論サーバー H で、ファイル Z のモデルを動かす（Lean: `RunsInferenceServer record H Z`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| H | 宣言 | `InferenceServer` | アーカイブのチェックサム、実行コマンドと引数、並列数、メモリの使用量の上限、コンテキスト長、リクエストの同時処理数、chat template のチェックサム、思考の有無 |
| Z | 入力 | `DownloadedFile` | 推論サーバーが読み込むモデルのファイル |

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
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `RunsInferenceServer.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `RunsInferenceServer.converted` |
| コードの条件 | 浮動小数点の計算の順番は、実行ごとに同じである（注: LLM を使う研究に限らず、浮動小数点の計算がある研究すべてに当たる） | なし（計算の順番は観測できない） | `RunsInferenceServer.floatingPointOrderFixed` |
| 入力と出力の条件 | Lean に渡された、推論サーバーが読み込んだモデルのファイルのチェックサムは、ファイル Z のチェックサムと一致する | Lean | `RunsInferenceServer.loadedModelMatches` |
| 〃 | Lean に渡された、モデルの入力のプロンプトは、中継が記録したリクエストのプロンプトに、宣言した chat template と思考の有無を当てたものと一致する | Lean | `RunsInferenceServer.chatTemplateApplied` |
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
| D | 入力 | `List Data` | プロンプトに入れるデータ |
| F | 宣言 | `PromptCreation` | プロンプトの作成の関数、仕様 S、プロンプトのフォルダに書く関数とファイルの数、プロンプトのひな形（使わなければ none） |
| P | 出力 | `List Data` | 書き込んだプロンプトのファイル |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの値（実験コードの関数の呼び出し（引数、戻り値）、読み書きしたファイル、書き込んだ関数、接続先）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `ProcessObserved` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `CreatesPrompts.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `CreatesPrompts.converted` |
| コードの条件 | 仕様 S の条件（共通の行） | （共通の行） | `Specification` |
| 〃 | Lean に渡されたプロンプトの書き込みの関数とファイルの数は、宣言と一致する | Lean | `CreatesPrompts.writesMatch` |
| 入力と出力の条件 | Lean に渡された記録に、データ D の各要素について、関数 F の呼び出しで、入力にその要素があり、書き込んだファイルにプロンプト P の同じ番目の要素があるものがある | Lean | `CreatesPrompts.callsMap` |
| 〃 | 宣言したひな形が none でなければ、プロンプト P の各要素は、ひな形に、データ D の同じ番目の要素を埋め込んだものと一致する | Lean | `CreatesPrompts.templateApplied` |

### LLM の呼び出し

**定義**: プロンプト P を、関数 F で、LLM（モデル M、設定値 θ）に送り、レスポンス A を受け取る（Lean: `CallsLlm record P F M θ A`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| P | 入力 | `List Data` | 送るプロンプトのファイル |
| F | 宣言 | `LlmCall` | 呼び出しの関数、仕様 S、プロンプトのフォルダを読む関数とファイルの数、レスポンスのフォルダに書く関数とファイルの数、送り先、実験のプロセスが接続してよい相手、呼び出しの数 |
| M | 宣言 | `String` | レスポンスのモデルの名前 |
| θ | 宣言 | `LlmSettings` | リクエストの設定（モデルの名前、出力の上限など）、サンプリングの設定値（温度、top-k、top-p、min-p、繰り返しのペナルティ、サンプラーの並び）、シードと推論サーバーの版（乱数を使わなければ none） |
| A | 出力 | `List Data` | 書き込んだレスポンスのファイル |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの値（実験コードの関数の呼び出し（引数、戻り値）、読み書きしたファイル、書き込んだ関数、接続先）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `ProcessObserved` |
| 〃 | 実験のプロセスの通信の値（送り先、リクエスト、レスポンス）は、プロセスの外の中継で観測され、artifact に記録される | 公理（AIRAS の仕組み） | `CallsLlm.exchangesRecorded` |
| 〃 | Lean に渡された実験のプロセスの接続先は、宣言した相手（中継）だけである | Lean | `CallsLlm.connectionsOnlyRelay` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `CallsLlm.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `CallsLlm.converted` |
| コードの条件 | 仕様 S の条件（共通の行） | （共通の行） | `Specification` |
| 〃 | Lean に渡されたレスポンスの書き込みの関数とファイルの数は、宣言と一致する | Lean | `CallsLlm.responseWritesMatch` |
| 〃 | Lean に渡された、関数 F が送ったリクエストの送り先と設定（モデルの名前、出力の上限など）は、すべてのリクエストで、宣言と一致する | Lean | `CallsLlm.requestsMatch` |
| 〃 | Lean に渡されたプロンプトの読み込みの関数とファイルの数は、宣言と一致する | Lean | `CallsLlm.promptReadsMatch` |
| 入力と出力の条件 | Lean に渡された、関数 F が送ったリクエストのプロンプトは、数も含めて、プロンプト P と一致する（順番は問わない） | Lean | `CallsLlm.requestPromptsMatch` |
| 〃 | Lean に渡された、関数 F が書き込んだレスポンスは、中継が記録した、関数 F のリクエストへのレスポンスと一致する | Lean | `CallsLlm.writtenResponsesMatchRelay` |
| 〃 | Lean に渡された記録に、プロンプト P の各要素について、関数 F の呼び出しで、入力にその要素があり、書き込んだファイルにレスポンス A の同じ番目の要素があるものがある | Lean | `CallsLlm.callsMap` |
| 宣言一致の条件 | Lean に渡された、関数 F のリクエストへのレスポンス（状態が 200 のもの）のモデルの名前は、モデル M と一致する | Lean | `CallsLlm.modelMatches` |
| 〃 | Lean に渡された、関数 F のリクエストへの応答（状態が 200 のもの）のサンプリングの設定値は、すべてのリクエストで、宣言と一致する | Lean | `CallsLlm.samplingMatches` |
| 〃 | 受け取ったレスポンスは、宣言したモデル M が生成したものである | なし（提供元の側の記録が無い） | `CallsLlm.generatedByDeclaredModel` |
| リーク防止の条件 | Lean に渡された、関数 F が送ったリクエストのプロンプトに、正解のデータ（正解だけにある行）は含まれていない | Lean | `CallsLlm.noAnswerInPrompts` |
| チェリーピックの条件 | Lean に渡された、関数 F が送ったリクエストの数は、失敗した呼び出しも含めて、宣言した数と一致する | Lean | `CallsLlm.requestCountMatches` |
| 乱数の条件 | Lean に渡された、関数 F のリクエストへの応答（状態が 200 のもの）のシードは、すべてのリクエストで、宣言と一致する（宣言が none なら、応答にシードが無い） | Lean | `CallsLlm.seedMatches` |
| 〃 | Lean に渡された、関数 F のリクエストへの応答（状態が 200 のもの）に推論サーバーが載せた版は、すべてのリクエストで、宣言と一致する（宣言が none なら、応答に版が無い） | Lean | `CallsLlm.serverVersionMatches` |
| 〃 | シードを宣言した（none でない）なら、推論サーバー（llama.cpp、TGI、vLLM、SGLang、Ollama）は、版、依存ライブラリの版、設定、デバイス、モデルの形式、指定したシードが同じなら、同じ乱数生成器を使い、同じ乱数を作る | なし（推論サーバーの中の処理は観測できない） | `CallsLlm.randomReproducible` |

### LLM の出力

**定義**: LLM のレスポンス A から、関数 F で、出力 O を取り出す（使ってよいデータは、データ D）（Lean: `ExtractsOutputs record A D F O`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| A | 入力 | `List Data` | レスポンスのファイル |
| D | 入力 | `List Data` | 取り出しに使ってよいデータ（同じ番目が同じ問題） |
| F | 宣言 | `Extract` | 取り出しの関数、仕様 S、レスポンスのフォルダを読む関数とファイルの数、出力のフォルダに書く関数とファイルの数、出力の数（取り出せなかったものも含む） |
| O | 出力 | `List Data` | 書き込んだ出力のファイル（取り出せなかったものは、空） |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの値（実験コードの関数の呼び出し（引数、戻り値）、読み書きしたファイル、書き込んだ関数、接続先）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `ProcessObserved` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `ExtractsOutputs.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `ExtractsOutputs.converted` |
| コードの条件 | 仕様 S の条件（共通の行） | （共通の行） | `Specification` |
| 〃 | Lean に渡された出力の書き込みの関数とファイルの数は、宣言と一致する | Lean | `ExtractsOutputs.outputWritesMatch` |
| 〃 | Lean に渡されたレスポンスの読み込みの関数とファイルの数は、宣言と一致する | Lean | `ExtractsOutputs.responseReadsMatch` |
| 入力と出力の条件 | Lean に渡された記録に、レスポンス A の各要素について、関数 F の呼び出しで、入力にその要素があり、書き込んだファイルに出力 O の同じ番目の要素があるものがある | Lean | `ExtractsOutputs.callsMap` |
| 〃 | 出力 O の各要素は、空か、同じ番目の、レスポンス A の要素とデータ D の要素の行だけから成る | Lean | `ExtractsOutputs.fromSources` |
| 〃 | レスポンス A のうち、空のものの数は、出力 O のうち、空のものの数以下である | Lean | `ExtractsOutputs.emptyResponsesKept` |
| チェリーピックの条件 | 出力 O の数は、取り出せなかったものも含めて、宣言した数と一致する | Lean | `ExtractsOutputs.outputCountMatches` |

## 評価

### 評価指標の計算

**定義**: 予測値 Ŷ と正解 Y から、関数 F で評価指標を計算し、値 V を得る（Lean: `ComputesMetric record Yhat Y F V`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| Ŷ | 入力 | `List Data` | 予測値（Lean の名前は `Yhat`） |
| Y | 入力 | `List Data` | 正解（同じ番目が同じ問題） |
| F | 宣言 | `Evaluate` | 評価指標の関数、引数（設定値）、仕様 S、評価指標を計算できなかった出力に与える値、artifact の出力の名前（評価指標の値と、計算できたかどうかの並び）、実験の出力のファイルと、それに書いてよい関数 |
| V | 出力 | `List Data` | 評価指標の関数が返した値 |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの値（実験コードの関数の呼び出し（引数、戻り値）、読み書きしたファイル、書き込んだ関数、接続先）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `ProcessObserved` |
| 〃 | 値 V は、そのまま artifact に出力されている（宣言した出力の名前の値と一致する） | GitHub | `ComputesMetric.valuesOutput` |
| 〃 | Lean に渡された実験の出力の書き込みの関数は、宣言と一致する | Lean | `ComputesMetric.outputWritersMatch` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `ComputesMetric.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `ComputesMetric.converted` |
| コードの条件 | 仕様 S の条件（共通の行） | （共通の行） | `Specification` |
| 〃 | 宣言した引数（設定値）は、関数 F のどの呼び出しの引数にも、同じ値である | Lean | `DeclaredFunction.settingsMatch` |
| 入力と出力の条件 | Lean に渡された記録に、i 番目ごとに、関数 F の呼び出しで、入力に予測値 Ŷ の i 番目と正解 Y の i 番目があり、戻り値に値 V の i 番目があるものがある | Lean | `ComputesMetric.callsMap` |
| チェリーピックの条件 | 評価指標を計算できなかった出力の、値 V の要素は、宣言した値と一致する | Lean | `ComputesMetric.failedValueMatches` |
| 〃 | 予測値 Ŷ のうち、空のものの数は、評価指標を計算できなかった出力の数以下である | Lean | `ComputesMetric.emptyPredictionsFailed` |

### 集計

**定義**: 評価指標の値の集まり V を、関数 F で集計し、集計値 G を得る（Lean: `Aggregates record V F G`）

| 変数 | 役割 | Lean の型 | 中身 |
|---|---|---|---|
| V | 入力 | `List Data` | 評価指標の値 |
| F | 宣言 | `Aggregate` | 集計の関数、引数（設定値）、仕様 S、集計の方法（Lean の式）と、丸めの差として許す幅、本番の run の数、artifact の出力の名前、実験の出力のファイルと、それに書いてよい関数 |
| G | 出力 | `Data` | 集計の関数が返した値 |

| 条件名 | 検証するもの | 検証器 | Lean |
|---|---|---|---|
| 共通の補題 | 共通の補題（L01）が成り立つ | （L01 の各行） | `L01` |
| artifact への記録条件 | 実験のプロセスの値（実験コードの関数の呼び出し（引数、戻り値）、読み書きしたファイル、書き込んだ関数、接続先）は、OS レベルで観測され、artifact に記録される | 公理（AIRAS の仕組み） | `ProcessObserved` |
| 〃 | 集計値 G は、そのまま artifact に出力されている（宣言した出力の名前の値と一致する） | GitHub | `Aggregates.valueOutput` |
| 〃 | Lean に渡された実験の出力の書き込みの関数は、宣言と一致する | Lean | `Aggregates.outputWritersMatch` |
| artifact からの読み取り条件 | AIRAS のパーサーは、artifact の決められた場所から、記録された値を読む | 公理（AIRAS の仕組み） | `Aggregates.parsed` |
| 〃 | AIRAS のパーサーが読んだ値は、機械的に Lean の値のファイルに書き出され、Lean に渡される | 公理（AIRAS の仕組み） | `Aggregates.converted` |
| コードの条件 | 仕様 S の条件（共通の行） | （共通の行） | `Specification` |
| 〃 | 宣言した引数（設定値）は、関数 F のどの呼び出しの引数にも、同じ値である | Lean | `DeclaredFunction.settingsMatch` |
| 〃 | 集計値 G は、値の集まり V から、宣言した方法で計算した値と一致する（浮動小数点の丸めの差として、宣言した幅を許す） | Lean | `Aggregates.computedAsDeclared` |
| 入力と出力の条件 | Lean に渡された記録に、関数 F の呼び出しで、入力に値の集まり V のすべてがあり、戻り値に集計値 G があるものがある | Lean | `Aggregates.callMaps` |
| チェリーピックの条件 | リポジトリの本番の run の評価指標の値は、失敗したものも含めて、そのまま集計に渡されている | GitHub、Agentのログを検証する | `Aggregates.runValuesPassed` |
| 〃 | Lean に渡された本番の run の数は、失敗した run も含めて、宣言した数と一致する | Lean | `Aggregates.runCountMatches` |
