# 実行の入口（run、execute）

役目: 宣言が指定する commit の中身だけで、実験を実行する。実験コードの外で測ったものと、観測したものを、`run-output/` に集める。

元のコード: `observation/run.py`、`observation/library_names.py`、`observation/mapping_driver.py`、`observation/sanity_sbml.py`、`npz.py`。

## 入力

- 宣言の `L01.value`（実験コードの commit）と、仕様 S が名前で指すライブラリの部品。
- `formal/execution.json`（取り出した commit の中のもの）。欄は [../declaration.md](../declaration.md)。

## run

1. 宣言の `L01.value` から、commit を読む。
2. `git worktree add --detach execution <commit>` で取り出す。
3. 取り出した中で、`execute <mode>` を動かす。
4. `execution/run-output/` を、`run-output/` に写す。
5. `repository_commit.json` を書く。取り出した中身の commit（`git describe --dirty`）。取り出した後に書き換えたファイルがあれば、`-dirty` が付く。
6. `library_names.json` を書く。仕様 S が名前で指すライブラリの部品（`axiom Library.<名前>`）が、実験の環境にあるか。
   - 実験の Python で `library_names.py` を動かす。
   - モジュールとして読める所まで import し、残りを属性としてたどる。
   - 見つからない理由（import の失敗など）も残す。

## execute

1. データを用意し、`prepared.json` に記録する。
   - npz:
     - 本番は、`location`（URL かパス）から取る。
     - 試運転は、乱数の配列を書く（シード 0。1 次元の配列は 0〜9、ほかは 0〜255）。本番のデータで、先に実験しないため。
     - 記録は、名前、取得元、チェックサム（SHA-256）、配列ごとの名前・型・件数・1 件の形、テストデータの行ごとのハッシュ値（`testRowSha256s`）。1 件が 1 つの値の配列（ラベル）は、行として短すぎるので、ハッシュ値を取らない。
   - parquet（表）:
     - 本番は、URL から取る。
     - 試運転は、合成の行を作る（`sanity_sbml.py`。SciGym と同じ列の SBML）。
     - 行ごとに、列の中身を `<書く場所>/<行の名前>/<ファイルの名前>` に書き分ける。正解の列は、実験の入力とは別の場所に書く。
     - 記録は、上と同じ項目と、正解だけにある行（20 文字以上）のハッシュ値（`testLineSha256s`）。
2. `setup_command` で、環境を作る。
3. 並列数を、スレッドの数の環境変数（`OMP_NUM_THREADS`、`OPENBLAS_NUM_THREADS`、`MKL_NUM_THREADS`）と、`CUDA_VISIBLE_DEVICES` で渡す。
4. `inference_server` があれば、推論サーバーを用意して起動し、応答するまで待つ（[inference_server.md](inference_server.md)）。
5. `llm_proxy` があれば、中継を起動する。鍵の環境変数を実験の環境から除き、中継の場所を渡す（[llm_proxy.md](llm_proxy.md)）。
6. 実験のコマンドを、見張り役の下で動かす（[os_trace.md](os_trace.md)）。
   - 書き込みを見る範囲は `outputs` と `watch_writes`、読み込みを見る範囲は `watch_reads`。
   - 関数を付ける範囲は、`code_paths`。
7. 動いている間、10 ミリ秒ごとに、実験のプロセスの木を測り、最大を残す。メモリ（`VmRSS`）、スレッドの数、プロセスの数、GPU を使うプロセスの数。
   - 終了時の最大メモリは、見張り役が OS から受け取る。
   - どちらも `usage.json` に書く。宣言した並列数（`configured`）も一緒に書く。
   - 推論サーバーがあれば、そのプロセスの木も、同じ間隔で別に測る。実験が終わったら、サーバーを止め、`inference_server.json` と `inference_server.log` を書く。
8. `environment.json` を書く。OS、カーネル、CPU、コアの数、メモリ、GPU。実験コードではなく、ここで測る。
9. `code.json` を書く。言語と版、入っているライブラリと版、git から入れたライブラリの取得元と commit、`setup_command`、`command`、渡した環境変数。
10. `mapping_outputs.json` を書く。入出力の検証の入力で、実験コードの関数を呼んだ出力（[../verifiers/mapping.md](../verifiers/mapping.md)）。
11. `outputs` のファイルを、`run-output/outputs/` に写す。

## 出力（run-output/）

| ファイル | 書く所 | 読む問い合わせ |
|---|---|---|
| `prepared.json` | `execute` の 1 | `prepared_dataset`、`llm_exchange_check`、`agent_log_check` |
| `inference_server.json`、`inference_server.log` | `execute` の 4 と 7 | `artifact_json`、`artifact_line_count` |
| `observed_operations.json` | 見張り役 | `observed_writers`、`observed_operations`、`observed_connections`、`observed_problem_correspondence`（関数の呼び出しの `calls` を読む問い合わせは、まだ無い） |
| `llm_exchanges.jsonl` | 中継 | `llm_exchange_check`、`llm_response_values`、`chat_template_check` |
| `usage.json`、`environment.json`、`code.json`、`repository_commit.json` | `execute`、`run` | `artifact_json` |
| `library_names.json` | `run` | `specification_check` |
| `mapping_outputs.json` | `execute` | `mapping_input_output_check` |
| `outputs/` | `execute`（写し） | `experiment_output`、`output_json_values`、`file_array_checksums`、`llm_exchange_check`、`submission_check` |

## 見つけられないもの

- 宣言の commit を取り出すのは、`run` を通したときだけ。`execute` を直接動かせば、手元の中身で動く（`repository_commit.json` も書かれない）。
- 測る間隔は 10 ミリ秒。それより短い山は、`sampled` に出ない。`final` の最大メモリは OS の値なので、落ちない。
- GPU は、`nvidia-smi` で見る。それ以外の GPU は、空になる。
- 試運転の合成データは、npz（乱数の配列）と SBML の表の 2 種類だけ。
- 本番のデータの取得元とチェックサムは、記録するだけ。宣言と比べるのは、`prepared_dataset` を使う claim。

## テスト

- `tests/test_scigym_pieces.py` の `test_a_parquet_is_split_into_inputs_and_answers`（表の書き分けと、正解だけにある行）。
- `run` と `execute` を通しで動かすテストは無い。実験リポジトリの workflow で動く。
