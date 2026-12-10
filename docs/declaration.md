# 宣言のファイルと、Lean への変換

役目: 実験リポジトリの宣言（`formal/claims.json`）を読み、Lean のファイルに直す。実行の設定（`formal/execution.json`）の欄も、ここに書く。

元のコード: `schema/claims.py`、`schema/specification_template.lean`、`__main__.py` の `lean`。

## claims.json の欄

検証機構が読む欄だけを書く。ほかの欄（論文の生成などに使うもの）は、検証機構は読まない。

一番上の欄。

| 欄 | 中身 |
|---|---|
| `preamble` | `Spec.lean` の先頭に置く、共通の記号（Lean） |
| `declarations` | 宣言（値の定義）。`id`、`group`、`explanation`、`lean`。`L01.value` は、実験コードの commit（40 桁）。`run`、型の検証、値の範囲の検証、構成の検証、振る舞いの検証、LLM as a judge が、ここから commit を読む |
| `claims` | claim の並び（下の表） |
| `lean_order` | claims を `Spec.lean` に並べる順。前提は、それを使う claim より前 |
| `variables` | 検証される値（変数）ごとの、取り方。`verifier`、`query`、`args`、`type`。検証の後に `verified` が付く |
| `axioms` | 許す公理（Lean の標準の 3 つ） |
| `main_claim` | メインの claim の `id` |
| `specification_preamble` | 仕様 S が使う宣言（ライブラリの部品 `axiom Library.<ライブラリでの名前>`、型） |
| `specifications` | 対象ごとの仕様 S。`id`、`name`、`explanation`、`lean`、`inputs`（仕様の入力に当たる、実験コードの関数の引数の名前） |

claim の欄。

| 欄 | 中身 |
|---|---|
| `id` | claim の名前（`C01`、`R05` など） |
| `kind` | `axiom`（公理に置く）、`derived`（前提の「かつ」）、`llm`（LLM の判定を使う行）、空（値を比べる行） |
| `proposition` | 命題。`abbrev <id> (引数 : 型) … : Prop := …` |
| `definitions` | 命題の前に置く定義 |
| `explanation` | 命題の上に置く説明の文 |
| `premises` | `derived` の前提の `id` |
| `comparison` | `derived` の最後に、値の比較が 1 つ付くか |
| `declared` | 引数に入れる、宣言の値（`C03.value` など） |
| `received` | 引数に入れる、前の工程で検証される値の名前 |
| `axiom_kind` | 公理の種類。`unverifiable`（検証器が無くて置いた）か、それ以外（仕組みへの信頼として置いた） |
| `result` | 検証の結果。`verify` が書く |

## 読み込みの確かめ（`load_schema`）

1. 前の結果（`result`、`verified`）を除く。
2. 命題の引数を、`abbrev` の行から読む。引数が、変数にも `declared` にも `received` にも無ければ、止まる。
3. `lean_order` と claims が一致しなければ、止まる。
4. 前提が、それを使う claim より後にあれば、止まる。
5. どの claim にも使われない宣言（`<id>.value` が、どの `declared` にも無い）があれば、止まる。
6. メインの claim の前提が、ほかの宣言した主張（`C` と数字の番号のもの）すべてと一致しなければ、止まる。C の真偽どうしには依存が無いので、どの C を入れるかを選ばせない。

## 書き出すファイル

| ファイル | 中身 | 書く所 |
|---|---|---|
| `formal/lean/Spec.lean` | `preamble`、宣言（`group` と説明を付ける）、`lean_order` の順の claims（定義、説明、命題）。`namespace Spec` | `lean`、`verify` |
| `formal/lean/Specifications.lean` | 仕様のテンプレート、`specification_preamble`、対象ごとの仕様。`namespace Specifications`。検査の命令を後ろに付けて書くこともある（[verifiers/specification.md](verifiers/specification.md)、[verifiers/types.md](verifiers/types.md)、[verifiers/value_range.md](verifiers/value_range.md)、[verifiers/configuration.md](verifiers/configuration.md)） | `lean`、各検証器 |
| `formal/lean/Values.lean` | 検証される値 | `verify`（[verifiers/lean_judge.md](verifiers/lean_judge.md)） |
| `formal/lean/Theorems.lean` | 判定の付いた定理 | `verify`（同じ） |

- 値を Lean の式に直す（`lean_literal`）。`String`、`Bool`、`ℕ`、`ℚ`（分数）、組、`List`、`Spec.lean` の構造体（項目ごと）。
- 有理数は、宣言のファイルには `"分子/分母"` の文字で書く。

## 仕様 S のテンプレート

`schema/specification_template.lean` の `structure Specification` と `structure CodeLocation`。

| 欄 | 中身 |
|---|---|
| `Configuration`、`configuration` | 構成の型と、その値（何を使うか） |
| `Input`、`Output` | 入力と出力の型 |
| `inputRange`、`outputRange` | 入力と出力の範囲 |
| `behavior` | 振る舞い。実験コードそのもの。ここには、その場所（`CodeLocation` の `file` と `function`）を、文字の字面で書く。どの版かは、宣言の commit で決まる |

## execution.json の欄

| 欄 | 中身 | 使う所 |
|---|---|---|
| `setup_command`、`command` | 環境を作るコマンドと、実験のコマンド。`command` の最初の語が、実験の Python | [observation/run.md](observation/run.md) |
| `code_paths` | 実験コードの置き場。OS の観測は、ここの関数を、読み書きした関数として記録する | [observation/os_trace.md](observation/os_trace.md) |
| `parallelism` | 並列数（`threadCount`、`gpuCount` など） | [observation/run.md](observation/run.md) |
| `datasets` | データ。`kind` が `parquet` なら表、無ければ npz | [observation/run.md](observation/run.md) |
| `inference_server` | 自前の推論サーバー（配布物、モデルのファイル、実行コマンド、並列数、問い合わせ、残すログの行の形）。無ければ、起動しない | [observation/inference_server.md](observation/inference_server.md) |
| `llm_proxy` | LLM の API との通信の中継 | [observation/llm_proxy.md](observation/llm_proxy.md) |
| `outputs` | artifact に入れる、実験の出力（ファイルかフォルダ）。書き込みも見る | [observation/run.md](observation/run.md)、[observation/os_trace.md](observation/os_trace.md) |
| `watch_writes`、`watch_reads` | 書き込みと、読むために開くことを、OS の観測で見るファイルかフォルダ | [observation/os_trace.md](observation/os_trace.md) |

## 見つけられないもの

- 欄の型は、確かめない（JSON Schema などは無い）。欄が無いと、Python のエラーで止まる。
- 命題が、言いたいことを言っているか（形式化の忠実性）は、見ない。

## テスト

- 読み込みと書き出しを直接確かめるテストは無い。実験リポジトリの `lean` と `verify` で動く。
