# formal-first-verification

形式化ファーストの研究の、検証機構。実験リポジトリとは別に置き、実験リポジトリは、この検証機構の commit を指定して使う。

## 中身

| 置き場 | 役目 |
|---|---|
| `src/formal_first_verification/schema/` | スキーマ。宣言のファイル（`formal/claims.json`）を読み、Lean のファイルに直す |
| `src/formal_first_verification/verifiers/` | 各検証器。GitHub の検証器（検証される値を、run と artifact から取る）、Lean の検証器（claim ごとに真偽を出す）、仕様 S の検査、写像の検証（入出力の検証、LLM as a judge）、書き込みの検証、Agent のログの照合 |
| `src/formal_first_verification/observation/` | 観測機構。実行の入口、プロセスの外で測る部分、プロセスの中の記録、OS の観測（ファイルへの書き込みを、外から見る）、Agent のログの hook |

## 使い方

実験リポジトリの一番上で動かす。

```sh
python -m formal_first_verification run full|sanity      # 宣言が指定する commit を取り出し、その中身だけで実験を実行する
python -m formal_first_verification execute full|sanity  # データを用意し、実験を実行し、観測したものを run-output/ に集める
python -m formal_first_verification lean                 # 宣言と claims の形式化から、Spec.lean を書き出す
python -m formal_first_verification verify full|sanity   # 値を検証器から取り、Lean で各 claim を判定し、結果を宣言のファイルに書く
```

実験リポジトリは、テンプレート（`auto-res2/formal-first-experiment-template`）から作る。テンプレートには、実行用と検証用の workflow、Lean のプロジェクトの設定、agent の hook の設定が入っている。どれも、この検証機構を、commit を指定して入れる。

```sh
uv run --no-project --with "git+https://github.com/auto-res2/formal-first-verification@<commit>" python -m formal_first_verification verify full
```

実験リポジトリの側に要るもの。

| もの | 置き場 |
|---|---|
| 宣言 | `formal/claims.json`。対象ごとの仕様 S（`specifications`）と、仕様が使う宣言（`specification_preamble`）を含む |
| 実行の設定 | `formal/execution.json` |
| Lean のプロジェクトの設定 | `formal/lean/`（`lakefile.toml`、`lean-toolchain`、`lake-manifest.json`） |
| agent のログ | ブランチ `agent-log`。hook が、道具の呼び出しのたびに、生ログの増えた分と、ハッシュチェーンの値を足す |
| LLM の鍵 | リポジトリの secret。`RIKYU_API_KEY`（LLM の名前が `rikyu/<名前>` のとき）、`VERCEL_AI_GATEWAY_API_KEY`（それ以外） |

## Agent のログの hook

agent の実行環境の設定（実験リポジトリの `.claude/settings.json`）から、道具を使う前と、応答を終えるときに呼ぶ。そのプロジェクトの origin のリポジトリの、ブランチ `agent-log` に、commit を 1 つ足す。commit のファイルは、前回から増えたログの行（生ログ）。commit の文は、道具の番号と、ログごとの行数とハッシュチェーンの値。

検証（問い合わせ `agent_log_check`）は、ブランチに積み上がったログを読む。積み上がった行から計算し直したハッシュチェーンの値を、commit の文の値と比べる。ブランチの書き換えと削除、足された時刻は、GitHub の操作の記録から取る。ログを、別に提出する手順は、無い。

GitHub に出したくない文字（メールアドレスなど）は、手元のファイル `~/.config/formal-first-verification/hidden.txt` に、1 行に 1 つ書いておく。hook は、その文字を `[hidden]` に伏せてから足す。ハッシュチェーンの値は、伏せる前のログから取るので、伏せた行より後ろの値は、足したログと合わなくなる。検証は、「agent のログは改変されていない」を偽にする。

```sh
python -m formal_first_verification.observation.agent_log_hook   # hook の入力は、標準入力の JSON。プロジェクトは、環境変数 CLAUDE_PROJECT_DIR
```

## 仕様 S の検査

仕様 S は、テンプレート（`schema/specification_template.lean`）の型で書く。欄は、構成、入力、出力、入力の範囲、出力の範囲、振る舞い。振る舞いの無い対象は、`none` と書く。

| 検査 | 見ること | 見る所 |
|---|---|---|
| 1 | 仕様が、テンプレートの型の定義として、Lean を通る | 検証のとき |
| 2 | 仕様が頼る、中身の無い宣言は、`Library` の下のものだけである | 検証のとき |
| 3 | `Library` の下の名前は、実験の環境の、ライブラリにある | 実験の実行のとき（`library_names.json` に記録する） |

検証される値は、問い合わせ `specification_check`（検証器の名前は「仕様 S の検査」）で取る。値の型は、宣言の側で、次の形に定義する。

```lean
structure SpecificationCheck where
  built : Bool
  declarationsOutsideLibrary : List String
  namesMissingFromLibrary : List String
  deriving DecidableEq
```

## 出どころ

`auto-res2/formal-first-mnist-mlp`（commit `74dbc7e`）の `formal/` を、動きを変えずに移したもの。
