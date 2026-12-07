# 検証機構の文書

検証機構の、テーマごとの説明。各文書は、役目、入力、仕組み、出力、見つけられないもの、テストの順に書く。

- 見つけられないもののうち、「試して確かめた」と書いたものは、小さな例を回して、実際に見つからないことを確かめたもの。
- それ以外は、コードを読んで分かったもの。

## 全体の流れ

実験リポジトリの一番上で、4 つの命令を動かす（`__main__.py`）。

| 命令 | すること | 文書 |
|---|---|---|
| `run full\|sanity` | 宣言が指定する commit を取り出し、その中で `execute` を動かす | [observation/run.md](observation/run.md) |
| `execute full\|sanity` | データを用意し、実験を見張り役の下で実行し、観測したものを `run-output/` に集める | [observation/run.md](observation/run.md)、[observation/os_trace.md](observation/os_trace.md)、[observation/llm_proxy.md](observation/llm_proxy.md)、[observation/inference_server.md](observation/inference_server.md) |
| `lean` | 宣言から、`Spec.lean` と `Specifications.lean` を書き出す | [declaration.md](declaration.md) |
| `verify full\|sanity` | 変数の値を検証器に問い合わせ、Lean で claim ごとに判定し、結果を宣言のファイルに書く | [verifiers/lean_judge.md](verifiers/lean_judge.md) と、各検証器 |

- 実験の workflow（テンプレートの側）が `run` を動かし、`run-output/` を artifact（名前は `run-output`）として GitHub に上げる。
- 検証の workflow が `verify` を動かす。検証器は、その artifact と、GitHub の記録から値を取る。

### Actions の runner で動くもの

workflow は、テンプレート（実験リポジトリの `.github/workflows/`）にある。どちらも `workflow_dispatch` で、`mode`（`full` か `sanity`）を受け取る。

| workflow | runner ですること | 残すもの |
|---|---|---|
| `run_experiment.yml` | 履歴をすべて取って checkout する（宣言の commit を取り出すため）→ uv を入れる → `run <mode>` | artifact `run-output`（`run-output/`） |
| `verify_claims.yml` | checkout → uv を入れる → elan で Lean を入れる（版は `formal/lean/lean-toolchain`）→ `lake exe cache get`（Mathlib のビルド済みのファイル）→ `verify <mode>` | artifact `verified-values`（`formal/claims.json`、`formal/lean/` の `Spec.lean`、`Specifications.lean`、`Values.lean`、`Theorems.lean`） |

- 命令は、どちらも、検証機構を commit で指して動かす。

  ```yaml
  env:
    VERIFICATION: git+https://github.com/auto-res2/formal-first-verification@<commit>
  steps:
    - run: uv run --no-project --python 3.13 --with "$VERIFICATION" python -m formal_first_verification verify ${{ inputs.mode }}
  ```

  - 検証機構に足した検証器は、テンプレートのこの commit を上げるまで、実験では使われない。
- `verify_claims` に入るのは、Lean と、検証のパッケージだけ。実験のライブラリは入らない。
- 実験コードを読む検証器（型の検証、値の範囲の検証、構成の検証、振る舞いの検証）は、`verify_claims` の中で、宣言の commit のファイルを GitHub から読み、構文木にする。実験コードは実行しない。
- agent のログは、実験とは別に、hook が GitHub のブランチ `agent-log` に足す（[observation/agent_log_hook.md](observation/agent_log_hook.md)）。

## 文書の一覧

| 文書 | テーマ | 元のコード |
|---|---|---|
| [declaration.md](declaration.md) | 宣言のファイル（`claims.json`、`execution.json`）と、Lean への変換 | `schema/claims.py`、`schema/specification_template.lean` |
| [observation/run.md](observation/run.md) | 実行の入口。commit の取り出し、データの用意、プロセスの外で測る部分、`run-output/` に集めるもの | `observation/run.py`、`library_names.py`、`mapping_driver.py`、`sanity_sbml.py`、`npz.py` |
| [observation/os_trace.md](observation/os_trace.md) | OS の観測（ファイルの読み書きと、外への接続） | `observation/os_trace.py` |
| [observation/llm_proxy.md](observation/llm_proxy.md) | LLM の API との通信の中継 | `observation/llm_proxy.py` |
| [observation/inference_server.md](observation/inference_server.md) | 自前の推論サーバーの用意、起動、測定、記録 | `observation/run.py` の `_start_inference_server` ほか |
| [observation/agent_log_hook.md](observation/agent_log_hook.md) | agent のログの hook と、ハッシュチェーン | `observation/agent_log_hook.py` |
| [verifiers/github.md](verifiers/github.md) | GitHub の検証器。値を取る run と artifact の選び方、digest の確かめ、値を取り出す問い合わせ | `verifiers/github.py` |
| [verifiers/lean_judge.md](verifiers/lean_judge.md) | Lean の検証器（claim ごとの判定、公理の扱い） | `verifiers/lean_judge.py`、`__main__.py` の `verify` |
| [verifiers/specification.md](verifiers/specification.md) | 仕様 S の検査 | `verifiers/specification.py`、`schema/specification_check.lean` |
| [verifiers/types.md](verifiers/types.md) | 型の検証（入出力） | `verifiers/types.py` |
| [verifiers/value_range.md](verifiers/value_range.md) | 値の範囲の検証（入出力） | `verifiers/value_range.py` |
| [verifiers/configuration.md](verifiers/configuration.md) | 構成の検証（実行前） | `verifiers/configuration.py`、`verifiers/code_reading.py` |
| [verifiers/behavior.md](verifiers/behavior.md) | 振る舞いの検証（実行前） | `verifiers/behavior.py`、`verifiers/code_reading.py` |
| [verifiers/mapping.md](verifiers/mapping.md) | 写像の検証（入出力の比べ、LLM as a judge） | `verifiers/mapping.py`、`observation/mapping_driver.py` |
| [verifiers/llm_judge.md](verifiers/llm_judge.md) | LLM as a judge（機械的検証が見ていない所を、観点ごとに判定） | `verifiers/llm_judge.py` |
| [verifiers/file_access.md](verifiers/file_access.md) | 書き込みと読み込みの検証 | `verifiers/github.py` の `observed_writers` ほか |
| [verifiers/communication.md](verifiers/communication.md) | 通信の検証（レスポンスの欄の値、chat template の照合を含む）と、提出の照合 | `verifiers/github.py` の `llm_exchange_check` ほか |
| [verifiers/agent_log.md](verifiers/agent_log.md) | agent のログの照合（改変、テストデータを見ていないか、利用者が示した文献） | `verifiers/agent_log.py`、`verifiers/github.py` の `agent_log_check` ほか |
| [verifiers/literature.md](verifiers/literature.md) | 文献の照合 | `verifiers/literature.py` |

## 検証器と問い合わせ

宣言の `variables` の各変数は、`verifier`（検証器の名前）と `query`（問い合わせの名前）で、値の取り方を指す。一覧は `verifiers/lean_judge.py` の `QUERIES`。

| `verifier` | `query` | 文書 |
|---|---|---|
| `GitHub` | `artifact_digest`、`downloaded_artifact_digest`、`declaration_checksum`、`experiment_output`、`artifact_json`、`artifact_line_count`、`prepared_dataset`、`file_array_checksums`、`output_json_values`、`experiment_run_count` | [verifiers/github.md](verifiers/github.md) |
| `GitHub` | `observed_writers`、`observed_operations`、`observed_problem_correspondence` | [verifiers/file_access.md](verifiers/file_access.md) |
| `GitHub` | `observed_connections`、`llm_exchange_check`、`llm_response_values`、`chat_template_check`、`submission_check` | [verifiers/communication.md](verifiers/communication.md) |
| `GitHub` | `agent_log_check`、`user_arxiv_ids` | [verifiers/agent_log.md](verifiers/agent_log.md) |
| `仕様 S の検査` | `specification_check` | [verifiers/specification.md](verifiers/specification.md) |
| `型の検証` | `type_check` | [verifiers/types.md](verifiers/types.md) |
| `値の範囲の検証` | `range_check` | [verifiers/value_range.md](verifiers/value_range.md) |
| `構成の検証` | `configuration_check` | [verifiers/configuration.md](verifiers/configuration.md) |
| `振る舞いの検証` | `behavior_check` | [verifiers/behavior.md](verifiers/behavior.md) |
| `写像の検証` | `mapping_input_output_check`、`mapping_llm_judgement` | [verifiers/mapping.md](verifiers/mapping.md) |
| `LLM as a judge` | `code_llm_judgement` | [verifiers/llm_judge.md](verifiers/llm_judge.md) |
| `文献の照合` | `literature_check` | [verifiers/literature.md](verifiers/literature.md) |
