# 検証機構の文書

検証機構の、テーマごとの説明。各文書は、役目、入力、仕組み、出力、見つけられないもの、テストの順に書く。

- 見つけられないもののうち、「試して確かめた」と書いたものは、小さな例を回して、実際に見つからないことを確かめたもの。
- それ以外は、コードを読んで分かったもの。

## 全体の流れ

実験リポジトリの一番上で、次の命令を動かす（`__main__.py`）。

| 命令 | すること | 文書 |
|---|---|---|
| `run full\|sanity` | 宣言が指定する commit を取り出し、その中で `execute` を動かす | [observation/run.md](observation/run.md) |
| `execute full\|sanity` | データを用意し、実験を見張り役の下で実行し、観測したものを `run-output/` に集める | [observation/run.md](observation/run.md)、[observation/os_trace.md](observation/os_trace.md)、[observation/llm_proxy.md](observation/llm_proxy.md)、[observation/inference_server.md](observation/inference_server.md) |
| `lean` | 宣言から、`Spec.lean` と `Specifications.lean` を書き出す | [declaration.md](declaration.md) |
| `verify full\|sanity <主張の番号>` | その主張と、その下の主張について、変数の値を検証器に問い合わせ、Lean で claim ごとに判定し、結果を宣言のファイルに書く | [verifiers/lean_judge.md](verifiers/lean_judge.md) と、各検証器 |
| `verify_target_claims` | 宣言した主張ごとのターゲット主張を作り直し、ターゲット主張を、スキーマの判定（C の定理）を引いて、命題、文の条件の 2 段で Lean に判定させ、結果をターゲット主張のファイルに書く | [target_claims.md](target_claims.md) |
| `target_paper <論文のファイル> <開発用の版のファイル>` | 文の条件を満たすターゲット主張（真、偽、判定の決まらないもの）から、論文と、開発用の版（証明のツリー付き）を書く | [target_claims.md](target_claims.md) |
| `verify_target_paper <本番の検証の run のあるリポジトリ>` | ターゲット主張の論文のビルドの run を、その commit のファイルと照らし、論文全体の条件を Lean で判定する | [target_claims.md](target_claims.md) |
| `paper_values <論文のファイル> <書き出すファイル>` | 論文が使う埋め込みの定義を、今のスキーマから作る | [verifiers/paper.md](verifiers/paper.md) |
| `paper_review_view <論文のファイル> <書き出すファイル>` | 論文から、開発用の版（文の番号と、真のターゲット主張に当たらない文の色分け）を作る | [verifiers/paper.md](verifiers/paper.md) |

- 実験の workflow（テンプレートの側）が `run` を動かし、`run-output/` を artifact（名前は `run-output`）として GitHub に上げる。
- 検証の workflow が `verify` を動かす。検証器は、その artifact と、GitHub の記録から値を取る。
- 論文を書く研究では、検証の結果をリポジトリに置いた後に、論文のビルドの workflow が `paper_values` を動かして PDF を作り、論文の検証の workflow が、論文の主張について `verify` を動かす。

### Actions の runner で動くもの

workflow は、テンプレート（実験リポジトリの `.github/workflows/`）にある。どちらも `workflow_dispatch` で、`mode`（`full` か `sanity`）を受け取る。

| workflow | runner ですること | 残すもの |
|---|---|---|
| `run_experiment.yml` | 履歴をすべて取って checkout する（宣言の commit を取り出すため）→ uv を入れる → `run <mode>` | artifact `run-output`（`run-output/`） |
| `verify_claims.yml` | checkout → uv を入れる → elan で Lean を入れる（版は `formal/lean/lean-toolchain`）→ `lake exe cache get`（Mathlib のビルド済みのファイル）→ `verify <mode> <メインの主張の番号>` | artifact `verified-values`（`formal/claims.json`、`formal/lean/` の `Spec.lean`、`Specifications.lean`、`Values.lean`、`Theorems.lean`） |
| `build_paper.yml`（論文を書く研究） | checkout → uv と TeX を入れる → `paper_values` → `paper_review_view` → 論文と、開発用の版の PDF をビルドする | artifact `paper`（論文のファイル、`values.tex`、PDF）、artifact `paper-review-view`（開発用の版のファイルと PDF） |
| `verify_paper.yml`（論文を書く研究） | `verify_claims.yml` と同じ用意 → `verify <mode> <論文の主張の番号>` | artifact `verified-paper`（`verified-values` と同じファイル） |

- 引用する研究と照合する研究では、`verify_claims.yml` が、この研究のリポジトリを履歴ごと取り出し、引用する研究のリポジトリを、履歴ごと `cited/<持ち主>/<名前>` に取り出す（[verifiers/cited.md](verifiers/cited.md)）。

- 命令は、どれも、検証機構を commit で指して動かす。commit は、実験リポジトリの `formal/verification_mechanism.txt` の 1 行にだけ書く。hook も、同じファイルから読む。

  ```text
  formal-first-verification @ git+https://github.com/auto-res2/formal-first-verification@<commit>
  ```

  ```yaml
  steps:
    - run: uv run --no-project --python 3.13 --with-requirements formal/verification_mechanism.txt python -m formal_first_verification verify ${{ inputs.mode }} <メインの主張の番号>
  ```

  - 検証機構に足した検証器は、実験リポジトリのこの commit を上げるまで、実験では使われない。
- `verify_claims` に入るのは、Lean と、検証のパッケージだけ。実験のライブラリは入らない。
- 実験コードを読む検証器（型の検証、値の範囲の検証、構成の検証、振る舞いの検証）は、`verify_claims` の中で、宣言の commit のファイルを GitHub から読み、構文木にする。実験コードは実行しない。
- agent のログは、実験とは別に、hook が GitHub のブランチ `agent-log` に足す（[observation/agent_log_hook.md](observation/agent_log_hook.md)）。

## 文書の一覧

| 文書 | テーマ | 元のコード |
|---|---|---|
| [declaration.md](declaration.md) | 宣言のファイル（`claims.json`、`execution.json`）と、Lean への変換 | `schema/claims.py`、`schema/specification_template.lean` |
| [observation/run.md](observation/run.md) | 実行の入口。commit の取り出し、データの用意、プロセスの外で測る部分、`run-output/` に集めるもの | `observation/run.py`、`library_names.py`、`sanity_sbml.py`、`npz.py` |
| [observation/os_trace.md](observation/os_trace.md) | OS の観測（ファイルの読み書きと、外への接続） | `observation/os_trace.py` |
| [observation/llm_proxy.md](observation/llm_proxy.md) | LLM の API との通信の中継 | `observation/llm_proxy.py` |
| [observation/inference_server.md](observation/inference_server.md) | 自前の推論サーバーの用意、起動、測定、記録 | `observation/run.py` の `_start_inference_server` ほか |
| [observation/agent_log_hook.md](observation/agent_log_hook.md) | agent のログの hook と、ハッシュチェーン | `observation/agent_log_hook.py` |
| [verifiers/github.md](verifiers/github.md) | GitHub の検証器。値を取る run と artifact の選び方、digest の確かめ、値を取り出す問い合わせ | `verifiers/github.py` |
| [verifiers/lean_judge.md](verifiers/lean_judge.md) | Lean の検証器（claim ごとの判定、公理の扱い） | `verifiers/lean_judge.py`、`__main__.py` の `verify` |
| [verifiers/specification.md](verifiers/specification.md) | 仕様 S の検査 | `verifiers/specification.py`、`schema/specification_check.lean` |
| [verifiers/code_location.md](verifiers/code_location.md) | コードの場所の検査（振る舞いが指すファイルと関数が、宣言の commit にあるか） | `verifiers/code_location.py` |
| [verifiers/types.md](verifiers/types.md) | 型の検証（入出力） | `verifiers/types.py` |
| [verifiers/value_range.md](verifiers/value_range.md) | 値の範囲の検証（入出力） | `verifiers/value_range.py` |
| [verifiers/configuration.md](verifiers/configuration.md) | 構成の検証（実行前） | `verifiers/configuration.py`、`verifiers/code_reading.py` |
| [verifiers/behavior.md](verifiers/behavior.md) | 振る舞いの検証（実行前） | `verifiers/behavior.py`、`verifiers/code_reading.py` |
| [verifiers/llm_judge.md](verifiers/llm_judge.md) | LLM as a judge（機械的検証が見ていない所を、観点ごとに判定） | `verifiers/llm_judge.py` |
| [verifiers/file_access.md](verifiers/file_access.md) | 書き込みと読み込みの検証 | `verifiers/github.py` の `observed_writers` ほか |
| [verifiers/communication.md](verifiers/communication.md) | 通信の検証（レスポンスの欄の値、chat template の照合を含む）と、提出の照合 | `verifiers/github.py` の `llm_exchange_check` ほか |
| [verifiers/agent_log.md](verifiers/agent_log.md) | agent のログの照合（改変、テストデータを見ていないか、利用者が示した文献） | `verifiers/agent_log.py`、`verifiers/github.py` の `agent_log_check` ほか |
| [verifiers/literature.md](verifiers/literature.md) | 文献の照合 | `verifiers/literature.py` |
| [verifiers/cited.md](verifiers/cited.md) | 引用する研究との照合（スキーマの値、宣言の違い、実験コードの違い） | `verifiers/cited.py` |
| [verifiers/paper.md](verifiers/paper.md) | 論文の照合（埋め込みの値とリンク、埋め込み以外の数） | `verifiers/paper.py` |

## 検証器と問い合わせ

宣言の `variables` の各変数は、`verifier`（検証器の名前）と `query`（問い合わせの名前）で、値の取り方を指す。一覧は `verifiers/lean_judge.py` の `QUERIES`。

| `verifier` | `query` | 文書 |
|---|---|---|
| `GitHub` | `artifact_digest`、`downloaded_artifact_digest`、`declaration_checksum`、`experiment_output`、`artifact_json`、`artifact_line_count`、`prepared_dataset`、`file_array_checksums`、`output_json_values`、`experiment_run_count` | [verifiers/github.md](verifiers/github.md) |
| `GitHub` | `observed_writers`、`observed_operations`、`observed_problem_correspondence` | [verifiers/file_access.md](verifiers/file_access.md) |
| `GitHub` | `observed_connections`、`llm_exchange_check`、`llm_response_values`、`chat_template_check`、`prompt_template_check`、`submission_check` | [verifiers/communication.md](verifiers/communication.md) |
| `GitHub` | `agent_log_check`、`user_arxiv_ids`、`user_github_commits` | [verifiers/agent_log.md](verifiers/agent_log.md) |
| `仕様 S の検査` | `specification_check` | [verifiers/specification.md](verifiers/specification.md) |
| `コードの場所の検査` | `code_location_check` | [verifiers/code_location.md](verifiers/code_location.md) |
| `型の検証` | `type_check` | [verifiers/types.md](verifiers/types.md) |
| `値の範囲の検証` | `range_check` | [verifiers/value_range.md](verifiers/value_range.md) |
| `構成の検証` | `configuration_check` | [verifiers/configuration.md](verifiers/configuration.md) |
| `振る舞いの検証` | `behavior_check` | [verifiers/behavior.md](verifiers/behavior.md) |
| `LLM as a judge` | `code_llm_judgement`、`paper_llm_judgement` | [verifiers/llm_judge.md](verifiers/llm_judge.md) |
| `文献の照合` | `literature_check` | [verifiers/literature.md](verifiers/literature.md) |
| `引用する研究との照合` | `cited_study_check`、`cited_declaration_check`、`cited_code_check` | [verifiers/cited.md](verifiers/cited.md) |
| `論文の照合` | `paper_check` | [verifiers/paper.md](verifiers/paper.md) |
