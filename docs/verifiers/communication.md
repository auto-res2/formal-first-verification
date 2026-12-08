# 通信の検証と、提出の照合

役目: 実験が外とした通信を、中継の記録と OS の観測の記録から取り、実験の出力と照らす。

元のコード: `verifiers/github.py` の `observed_connections`、`llm_exchange_check`、`llm_response_values`、`chat_template_check`、`prompt_template_check`、`submission_check`。記録の取り方は、[../observation/llm_proxy.md](../observation/llm_proxy.md) と [../observation/os_trace.md](../observation/os_trace.md)。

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

## llm_response_values

中継が記録した、成功した（状態が 200 の）レスポンスごとに、指定した欄の値を、記録の順に並べて返す。推論サーバーが応答に入れる値（実際に使われた設定値、切り詰めの有無、キャッシュから使い回したトークンの数）を読むのに使う。欄の名前は、サーバーの種類で違うので、引数で渡す。

| 引数 | 中身 |
|---|---|
| `keys` | レスポンスの本文の中で、値がある場所（キーの並び） |
| `fields` | 空なら、その場所の値を、そのまま返す。空でなければ、その場所の値（欄の集まり）から、この欄だけを、この順に、JSON の文字で並べたものを返す |

llama.cpp のサーバー（詳しいログの設定で起動したもの）での例。

| 読むもの | `keys` | `fields` | 型 |
|---|---|---|---|
| シード | `["__verbose", "generation_settings", "seed"]` | `[]` | `List ℕ` |
| サンプリングの設定値 | `["__verbose", "generation_settings"]` | `["temperature", "top_k", "top_p", "min_p", "repeat_penalty", "samplers"]` | `List (List String)` |
| 入力を切り詰めたか | `["__verbose", "truncated"]` | `[]` | `List Bool` |
| キャッシュから使い回したトークンの数 | `["usage", "prompt_tokens_details", "cached_tokens"]` | `[]` | `List ℕ` |

- 「すべてのリクエストで同じ」は、Lean の側で、並びのすべてが宣言の値と等しいかを見る。
- 失敗したレスポンスは、並びに入らない。失敗の数は、`llm_exchange_check` の `failedCount`。

## chat_template_check

成功したやりとりごとに、リクエストの `messages` に、宣言した chat template を当てたものを、レスポンスにある、モデルの入力のプロンプトと比べる。

| 引数 | 中身 |
|---|---|
| `template` | 宣言した chat template（Jinja の文字） |
| `arguments` | 宣言した、template の引数（例: `{"enable_thinking": false}`）。無ければ `{}` |
| `prompt_keys` | レスポンスの本文の中で、モデルの入力のプロンプトがある場所（llama.cpp なら `["__verbose", "prompt"]`） |

| 返す値 | 中身 |
|---|---|
| `responseCount` | 成功したレスポンスの数 |
| `mismatchedPromptCount` | 当てたものが、モデルの入力のプロンプトと一致しない数 |

- template は、jinja2 で当てる（`trim_blocks` と `lstrip_blocks` を有効にした、書き換えのできない環境。Hugging Face の transformers と同じ設定）。
- template に渡すのは、`messages`、`add_generation_prompt`（真）、`arguments` だけ。日付を返す関数（`strftime_now`）などは、渡さない。
  - template が、渡していないものを呼ぶと、当てられないので、一致しない数に入る。プロンプトと template のほかのもの（日付など）がモデルの入力に入っていれば、ここで分かる。
- 手元の試しで保存した、llama.cpp のサーバー（b12977）と Qwen3-0.6B の応答 1 件では、jinja2 で当てたものと、サーバーの最終のプロンプトが一致した。

## prompt_template_check

実験が書いたプロンプトのファイルごとに、用意した入力に、ひな形を当てたもの（ひな形の中の `placeholder` を、その行の入力に置き換えたもの）と比べる。

| 引数 | 中身 |
|---|---|
| `prompts` | 実験が書いたプロンプトのフォルダ（`outputs/` の下）。ファイルの名前（拡張子を除く）が、行の名前 |
| `inputs`、`input_name` | 用意した入力のファイル（`outputs/<inputs>/<行の名前>/<input_name>`） |
| `template`、`placeholder` | プロンプトのひな形と、その中の、入力を入れる印 |

| 返す値 | 中身 |
|---|---|
| `template`、`placeholder` | 渡されたものを、そのまま返す（宣言と同じかは、Lean が比べる） |
| `promptCount` | プロンプトのファイルの数 |
| `mismatchedPromptCount` | 当てたものと一致しない数。入力が無い行のプロンプトも、ここに入る |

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
- `prompt_template_check` が扱うのは、印を、入力のファイルの中身に、そのまま置き換える形だけ。入力を加工してから入れるひな形、印が 2 種類以上あるひな形は、扱わない。
- `llm_response_values` が読むのは、サーバーが応答に書いた値。サーバーが、書いた値のとおりに動いたかは、見ない。
- `llm_response_values` は、欄が無いレスポンスが 1 つでもあると、値が取れない（その変数を使う claim が、未検証になる）。
- `chat_template_check` が template に渡すのは、`messages` と `arguments` だけ。道具の定義（`tools`）を使うリクエストは、扱わない。
- サーバーは、template を自前の実装で当てる。jinja2 と結果が違う template では、宣言どおりでも、一致しない数に入る。

## テスト

`tests/test_scigym_pieces.py`（artifact を読む部分を、作り物に差し替える）。

- `test_llm_exchanges_are_matched_with_the_written_files`: やりとりと、書いたファイルの照合。
- `test_operations_and_submissions_are_counted`: 接続の一覧と、提出の数。
- `test_written_prompts_are_compared_with_the_template_applied_to_the_inputs`: プロンプトのひな形の照合。

`tests/test_inference_server.py`。

- `test_values_of_the_successful_responses_are_listed_in_order`: レスポンスの欄の値の並び。
- `test_lines_of_a_stored_text_are_counted_by_pattern`: ログの行の数。
- `test_the_served_prompt_is_compared_with_the_declared_template`、`test_a_template_that_uses_something_not_given_does_not_match`: chat template の照合。
