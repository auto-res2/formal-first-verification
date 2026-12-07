# GitHub の検証器

役目: 検証される値を、GitHub の記録（実験の run、その artifact、commit のファイル）から取る。真偽は出さない（[lean_judge.md](lean_judge.md) が出す）。

元のコード: `verifiers/github.py`。このファイルの問い合わせのうち、読み書きの記録は [file_access.md](file_access.md)、通信と提出は [communication.md](communication.md)、agent のログは [agent_log.md](agent_log.md) に書く。

## 入力

- 問い合わせは、`(repository, mode, 変数の名前, **args)` を受ける。`mode` は `full`（本番）か `sanity`（試運転）。
- `args` は、宣言の `variables.<名前>.args`。

## 値の元になる run と artifact

1. 実験の workflow（`run_experiment.yml`）の、ブランチ `main` の run を、新しい順に取る（100 件まで）。
2. run の名前の最後の語が、`mode` のものに絞る。
3. 成功した run のうち、一番新しいものを、値の元にする。run の番号は、宣言に書かない。
4. その run の artifact のうち、名前が `run-output` で、期限切れでないものが、ちょうど 1 つあること。
5. artifact の zip を取得し、SHA-256 が、GitHub が記録した digest と一致することを確かめる。一致しなければ止まる（その run の値は、どれも取れない）。
6. zip の中のファイルから、問い合わせごとに値を取る。

## 問い合わせ

| 問い合わせ | `args` | 返す値 | 読むもの |
|---|---|---|---|
| `artifact_digest` | なし | `{digest}`。GitHub が記録した digest | run の artifact の記録 |
| `downloaded_artifact_digest` | なし | 取得した zip から計算した digest。`artifact_digest` と、Lean が比べる | zip |
| `declaration_checksum` | `at_experiment_run_commit` | 宣言の部分（`result` と `verified` を除いたもの）の SHA-256。`true` なら、実験の run が起動された commit（run の `head_sha`）の `claims.json`。`false` なら、検証する `claims.json` | GitHub の commit のファイルか、手元のファイル |
| `experiment_output` | `key` | `outputs/results/metrics.json` の、キーの値。小数は、書かれた桁のままの有理数 | artifact |
| `artifact_json` | `path`、`keys` | artifact の JSON の、キーをたどった先の値 | artifact |
| `artifact_line_count` | `path`、`pattern` | artifact の文字のファイルの、正規表現 `pattern` に合う行の数。推論サーバーのログ（`inference_server.log`）から、処理したリクエストの数を数えるのに使う | artifact |
| `prepared_dataset` | `name` | その名前のデータセットの、用意の記録（ちょうど 1 つ） | `prepared.json` |
| `file_array_checksums` | `path`、`keys` | npz の、配列ごとの値の SHA-256（`keys` の順） | artifact の npz |
| `output_json_values` | `folder`、`key` | 出力のフォルダの下の JSON の、キーの値を、ファイルの名前の順に並べたもの。小数は有理数 | artifact の `outputs/` |
| `experiment_run_count` | なし | その `mode` の run の数（失敗したもの、途中のものも含む） | GitHub の run の記録 |

- 値が取れない（例外が出た）変数は、理由を残し、その変数を使う claim だけが未検証になる（[lean_judge.md](lean_judge.md)）。
- `file_array_checksums` の説明の文にある、プロセスの中の記録（`formal/observe/sitecustomize.py`）は、今の観測機構には無い（関数の記録は、OS の観測に移した）。

## 見つけられないもの

- run が 100 件を超えると、古い run は見ない（ページをめくっていない）。`experiment_run_count` は、100 件で頭打ちになる。
- 値は、成功した最新の run からだけ取る。失敗した run や、前の成功した run の値は見ない。何回走らせたかは、`experiment_run_count` で別に見る。
- digest の一致が言うのは、取得した zip が、GitHub の記録と同じこと。run の中で、artifact に何が入ったか（実験コードが、記録のファイルを書き換えたか）は、ここでは見ない（[file_access.md](file_access.md)）。
- `mode` は、run の名前の最後の語で決める。run の名前の付け方（テンプレートの workflow）に頼る。

## テスト

- GitHub を呼ぶ部分の単体テストは無い。実験リポジトリの検証の workflow で動く。
- 照合の問い合わせ（[file_access.md](file_access.md)、[communication.md](communication.md)）は、`tests/test_scigym_pieces.py` で、artifact を読む部分を作り物に差し替えて確かめている。
