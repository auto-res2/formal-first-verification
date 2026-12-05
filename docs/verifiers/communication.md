# 通信の検証と、提出の照合

役目: 実験が外とした通信を、中継の記録と OS の観測の記録から取り、実験の出力と照らす。

元のコード: `verifiers/github.py` の `observed_connections`、`llm_exchange_check`、`submission_check`。記録の取り方は、[../observation/llm_proxy.md](../observation/llm_proxy.md) と [../observation/os_trace.md](../observation/os_trace.md)。

## 入力

- artifact の `observed_operations.json`、`llm_exchanges.jsonl`、`prepared.json`、`outputs/`（値の元の run の選び方は、[github.md](github.md)）。
- 問い合わせの `args`（下の各節）。

## observed_connections

- 返す値: 実験のプロセス（子プロセスを含む）が接続した相手（住所、番号）の一覧。重なりを除いて、順に並べる。
- 中継（`127.0.0.1:<port>`）以外の相手があれば、中継を通さない通信がある。

## llm_exchange_check

`args`。

| 引数 | 中身 |
|---|---|
| `prompts`、`responses` | 実験が書いたプロンプトとレスポンスのフォルダ（`outputs/` の下）。ファイルの名前（拡張子を除く）が、行の名前 |
| `inputs`、`input_name` | 用意した入力のファイル（`outputs/<inputs>/<行の名前>/<input_name>`） |
| `dataset` | 正解だけにある行のハッシュ値（`testLineSha256s`）を取る、データセットの名前 |

リクエストの本文は、`messages` が、利用者の発言 1 つ（プロンプト）である形を見る。

| 返す値 | 中身 |
|---|---|
| `requestCount` | 中継が記録したリクエストの数 |
| `failedCount` | 状態が 200 でない数 |
| `upstreams` | 送り先の URL |
| `requestSettings` | 最初のリクエストの、`messages` 以外の欄（`model`、`temperature` など） |
| `settingsDifferCount` | その欄が、最初のリクエストと違うリクエストの数 |
| `responseModels` | 成功したレスポンスの、モデルの名前 |
| `unmatchedRequestCount` | プロンプトが、実験が書いたどのプロンプトとも一致しないリクエストの数 |
| `unsentPromptCount` | 実験が書いたが、送られていないプロンプトの数 |
| `mismatchedResponseCount` | 実験が書いたレスポンスが、受け取ったもの（最初の選択肢の文。失敗なら空）と違う数 |
| `promptWithoutInputCount` | 用意した入力を、文の中に含まないプロンプトの数 |
| `answerLineCount` | 送ったプロンプトの行のうち、正解だけにある行の数 |

## submission_check

`args`: `responses`、`submissions`（実験が書いた提出のフォルダ）、`inputs`、`input_name`。

| 返す値 | 中身 |
|---|---|
| `submissionCount` | 提出のファイルの数 |
| `emptyCount` | 空の提出の数 |
| `fromResponseAndInputCount` | 空でなく、どの行も（前後の空白を除いて）、同じ名前のレスポンスか入力の中にある提出の数 |

## 見つけられないもの

- `messages` が 2 つ以上のリクエスト（対話を続ける形）は、プロンプトとして読まず、一致しない数に入る。
- 正解の行の照合は、行がそのまま入っているときだけ（20 文字以上で、正解にだけある行）。言い換え、一部だけ、形式を変えたものは、見つけられない。
- 提出の照合は、提出の各行が、レスポンスか入力のどこかにあるかだけ。どの行を選んだか、並べ方は、見ない。
- 接続の記録は、IPv4 と IPv6 だけ（[../observation/os_trace.md](../observation/os_trace.md)）。

## テスト

`tests/test_scigym_pieces.py`（artifact を読む部分を、作り物に差し替える）。

- `test_llm_exchanges_are_matched_with_the_written_files`: やりとりと、書いたファイルの照合。
- `test_operations_and_submissions_are_counted`: 接続の一覧と、提出の数。
