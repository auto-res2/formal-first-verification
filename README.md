# formal-first-verification

形式化ファーストの研究の、検証機構。実験リポジトリとは別に置き、実験リポジトリは、この検証機構の commit を指定して使う。

## 中身

| 置き場 | 役目 |
|---|---|
| `src/formal_first_verification/schema/` | スキーマ。宣言のファイル（`formal/claims.json`）を読み、Lean のファイルに直す |
| `src/formal_first_verification/verifiers/` | 各検証器。GitHub の検証器（検証される値を、run と artifact から取る）、Lean の検証器（claim ごとに真偽を出す）、仕様 S の検査、コードの場所の検査、型の検証、値の範囲の検証、構成の検証、振る舞いの検証（実行前に、構文木で、実験の信頼性を損なう書き方を探す）、LLM as a judge（機械的検証が見ていない所を、観点ごとに判定）、書き込みの検証、通信の検証、文献の照合、Agent のログの照合 |
| `src/formal_first_verification/observation/` | 観測機構。実行の入口、プロセスの外で測る部分、OS の観測（ファイルの読み書き、外への接続、関数の呼び出しを、外から見る）、LLM の API との通信の中継、Agent のログの hook |

テーマごとの説明（仕組み、見つけられないもの、テスト）は、[docs/](docs/README.md) にある。

関数の呼び出しの記録は、プロセスの中（Python のフック）では取らない。OS の観測（ptrace と py-spy）で、実験コードの関数の呼び出しと、その引数と戻り値（Python 3.12 以降）、どの関数がどのファイルを読み書きしたかを、外から記録する。

## 使い方

実験リポジトリの一番上で動かす。

```sh
python -m formal_first_verification run full|sanity      # 宣言が指定する commit を取り出し、その中身だけで実験を実行する
python -m formal_first_verification execute full|sanity  # データを用意し、実験を実行し、観測したものを run-output/ に集める
python -m formal_first_verification lean                 # 宣言と claims の形式化から、Spec.lean を書き出す
python -m formal_first_verification verify full|sanity   # 値を検証器から取り、Lean で各 claim を判定し、結果を宣言のファイルに書く
python -m formal_first_verification verify_target_claims  # ターゲット主張を、スキーマの判定（C の定理）を引いて、命題と文の条件の 2 段で Lean に判定させる
python -m formal_first_verification target_paper <論文> <開発用の版>  # 論文に出すターゲット主張から、論文を組む
python -m formal_first_verification verify_target_paper <本番の検証の run のあるリポジトリ>  # ビルドした論文を、その commit のファイルと照らし、論文全体の条件を Lean で判定する
```

実験リポジトリは、テンプレート（`auto-res2/formal-first-experiment-template`）から作る。テンプレートには、実行用と検証用の workflow、Lean のプロジェクトの設定、agent の hook の設定が入っている。どれも、この検証機構を、commit を指定して入れる。

```sh
uv run --no-project --with "git+https://github.com/auto-res2/formal-first-verification@<commit>" python -m formal_first_verification verify full
```

実験リポジトリの側に要るもの。

| もの | 置き場 |
|---|---|
| 宣言 | `formal/claims.json`。対象ごとの仕様 S（`specifications`）と、仕様が使う宣言（`specification_preamble`）を含む。これまでの研究で宣言を書き出した道具は、[declaration_generators/](declaration_generators/README.md) にある |
| 実行の設定 | `formal/execution.json` |
| Lean のプロジェクトの設定 | `formal/lean/`（`lakefile.toml`、`lean-toolchain`、`lake-manifest.json`） |
| agent のログ | ブランチ `agent-log`。hook が、道具の呼び出しのたびに、生ログの増えた分と、ハッシュチェーンの値を足す |
| LLM の鍵 | リポジトリの secret。`RIKYU_API_KEY`（LLM の名前が `rikyu/<名前>` のとき）、`VERCEL_AI_GATEWAY_API_KEY`（それ以外） |

## 実行の設定（formal/execution.json）

| 欄 | 中身 |
|---|---|
| `setup_command`、`command` | 環境を作るコマンドと、実験のコマンド |
| `code_paths` | 実験コードの置き場。OS の観測は、ここの関数を、読み書きした関数として記録する |
| `parallelism` | 並列数（スレッド、プロセス、GPU） |
| `datasets` | データ。`kind` が `parquet` なら、表の行ごとに、列の中身をファイルに書き分ける（正解の列は、実験の入力とは別の場所に）。無ければ npz |
| `inference_server` | 自前の推論サーバー（配布物、モデルのファイル、実行コマンド、並列数、問い合わせ、残すログの行の形）。実験のプロセスの外で起動し、記録する。無ければ、起動しない |
| `llm_proxy` | LLM の API との通信の中継（上流の URL、鍵の環境変数の名前、実験に中継の場所を渡す環境変数の名前、番号）。鍵は、実験のプロセスに渡さない。上流が自前の推論サーバーなら、鍵の環境変数の名前は書かない |
| `outputs` | artifact に入れる、実験の出力（ファイルかフォルダ）。書き込みは OS の観測で見る |
| `watch_writes`、`watch_reads` | 書き込みと、読むために開くことを、OS の観測で見るファイルかフォルダ |

## 通信の検証

中継（`observation/llm_proxy.py`）は、実験のプロセスの外で動き、鍵を足して上流に送り、リクエストとレスポンスを `llm_exchanges.jsonl` に書く。
問い合わせ `llm_exchange_check` は、それを、実験が書いたプロンプトとレスポンスのファイルと照らす。中継を通さない通信は、OS の観測の接続の記録（`observed_connections`）で見る。

## 文献の照合

問い合わせ `literature_check`（検証器の名前は「文献の照合」）は、宣言した arXiv の識別子と版の原稿（e-print）を取得し、チェックサムと、
宣言した表の行と見出しの行（TeX のまま引用したもの）が、同じ表の中に、この順にあるかを見る。値は、見出しの列と同じ位置の、行のセル。
利用者が渡した文献は、問い合わせ `user_arxiv_ids` で、agent のログの利用者の発言から読む。

## Agent のログの hook

agent の実行環境の設定（実験リポジトリの `.claude/settings.json`）から、道具を使う前と、応答を終えるときに呼ぶ。そのプロジェクトの origin のリポジトリの、ブランチ `agent-log` に、commit を 1 つ足す。commit のファイルは、前回から増えたログの行（生ログ）。commit の文は、道具の番号と、ログごとの行数とハッシュチェーンの値。

検証（問い合わせ `agent_log_check`）は、ブランチに積み上がったログを読む。積み上がった行から計算し直したハッシュチェーンの値を、commit の文の値と比べる。ブランチの書き換えと削除、足された時刻は、GitHub の操作の記録から取る。ログを、別に提出する手順は、無い。

GitHub に出したくない文字（メールアドレスなど）は、手元のファイル `~/.config/formal-first-verification/hidden.txt` に、1 行に 1 つ書いておく。hook は、その文字を `[hidden]` に伏せてから足す。ハッシュチェーンの値は、伏せる前のログから取るので、伏せた行より後ろの値は、足したログと合わなくなる。検証は、「agent のログは改変されていない」を偽にする。

```sh
python -m formal_first_verification.observation.agent_log_hook   # hook の入力は、標準入力の JSON。プロジェクトは、環境変数 CLAUDE_PROJECT_DIR
```

## 仕様 S の検査

仕様 S は、テンプレート（`schema/specification_template.lean`）の型で書く。欄は、構成、入力、出力、入力の範囲、出力の範囲、振る舞い。振る舞いは、実験コードそのもので、その場所（ファイルと、関数の名前）を書く。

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
