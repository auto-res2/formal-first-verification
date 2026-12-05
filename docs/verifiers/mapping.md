# 写像の検証

役目: 対象 X の実験コードが、仕様 S のとおりに書かれているかを見る。方法は 2 つ。入出力の検証（機械的）と、LLM as a judge（意味）。

元のコード: `verifiers/mapping.py`、`observation/mapping_driver.py`。

- 2026-12-05 の時点の方針（artifact「検証器の分類と claims」のシステムの限界のタブ）では、仕様 S → 実験コードの写像はなくし、振る舞いは実験コードそのものとする。このモジュールは、論文 4・5 で使った形のまま。
- `execution.json` の `mapping_checks`（入出力の検証の入力）は、今は使っていない。

## 入出力の検証（mapping_input_output_check）

入力:

- 問い合わせの `args`: `specification`（仕様の名前）。
- `execution.json` の `mapping_checks`。`function`、`specification`、`count`、`length`（長さの範囲）、`arguments`（引数ごとの `minimum`、`maximum`、`numpy_type`）、`seed`。

仕組み:

1. 実行のとき（`execute`）: シードから、入力の並びを決める（`generate_cases`）。実験の環境の Python で、関数を呼ぶ（`mapping_driver.py`）。引数は numpy の配列、出力は float の `repr`。`mapping_outputs.json` に書く。
2. 検証のとき: 同じ入力で、仕様 S の `behavior` を、Lean の `#eval` で動かす（出力は `ℚ`）。合言葉の付いた行だけを読む。
3. 仕様の出力（分数）を小数に直して、実験コードの出力と、等しいかで比べる。`behavior` が `none` なら、食い違いに数える。

出力: `{testedCount, mismatchCount}`。

見つけられないもの:

- 試した入力の外。
- 入力は `ℕ` の並び、出力は `ℚ` の 1 つ、の形だけ（評価指標の計算で使った形）。
- 比べは float の等しさ。丸めの差も、食い違いになる。

## LLM as a judge（mapping_llm_judgement）

入力:

- 問い合わせの `args`: `specification`（仕様の名前）、`model`（LLM の名前）。
- LLM に渡すもの。
  - 仕様 S: テンプレート、`specification_preamble`、その仕様の `lean`。
  - 宣言した呼び出し: 仕様と同じ `id` の宣言の `lean`。
  - 実験コード: 宣言の commit（`L01.value`）のファイルから、宣言した関数かクラスの部分だけ。

仕組み:

1. 指示の文（英語、`INSTRUCTION`）と一緒に、LLM に渡す。
   - 振る舞いのとおりか（構成を、振る舞いのとおりに使っているか）を判定させる。
   - 違いとして挙げるもの（結果を変える処理、無い処理、違う部品、違う設定値、結果を変える順の違い）と、挙げないもの（値を変えない入れ物や数の表現の変換、同じ計算の書き方の違い）を決めてある。
   - 答えは、JSON の `{"verdict", "reason"}`。
2. 呼ぶ先: 名前が `rikyu/<名前>` なら RIKYU（鍵は `RIKYU_API_KEY`）、それ以外は Vercel の AI Gateway（鍵は `VERCEL_AI_GATEWAY_API_KEY`）。
3. 返答を、決まった形で読めなければ、`inconclusive` にする。理由の制御文字は、空白にする（Lean の文字列に入れるため）。

出力: `{verdict, reason, model, instructionSha256, response}`。`verdict` は `same`、`different`、`inconclusive`。`same` 以外は、理由が付く。

- Lean の側では、`kind` が `llm` の行として、機械的検証とは別の枠（`judged`）にする（[lean_judge.md](lean_judge.md)）。

見つけられないもの:

- 渡すのは、宣言した関数（クラス）のソースだけ。そこから呼ぶ自前の関数は、渡さない（LLM が `inconclusive` と答えうる）。
- 判定は LLM に頼る。同じ入力でも、答えが変わりうる。
- 宣言した引数が、実際に渡されたかは、見ない（宣言と、観測した呼び出しを比べる行が、別にある）。

## テスト

- `tests/test_mapping.py`（Lean と LLM は呼ばない）。
  - 入力が、宣言で決まる。
  - 合言葉の付いた行だけを読む。
  - 名前の関数の部分を取る。
  - 判定に、LLM の名前、指示の文のハッシュ値、返答が残る。
  - 読めない返答は、`inconclusive`。
- `tests/live/judge_two_examples.py`: 本物の LLM で 2 回呼ぶ（鍵が要る）。workflow `live_llm_judge.yml` を、手で起動する。
