# LLM as a judge（観点ごとの判定）

役目: 機械的検証が見ていない所を、LLM に、観点ごとに判定させる。実験コード（仕様 S と照らす。`code_llm_judgement`）と、論文（スキーマと照らす。`paper_llm_judgement`）。

「入力」から「出力」までは、実験コードの判定。論文の判定は、その後ろの節。

元のコード: `verifiers/llm_judge.py`。

## 入力

問い合わせ `code_llm_judgement` の `args`。

| 引数 | 中身 |
|---|---|
| `specification_name` | 仕様の名前 |
| `connecting_path` | 工程をつなぐ部分のファイル（工程の関数を順に呼ぶ所。例: `src/run_experiment.py`） |
| `model` | LLM の名前。`rikyu/<名前>` なら RIKYU（鍵は `RIKYU_API_KEY`）、それ以外は Vercel の AI Gateway（鍵は `VERCEL_AI_GATEWAY_API_KEY`） |

LLM に渡すもの。実験コードは、宣言の commit（`L01.value`）のものを、GitHub から読む。

| 渡すもの | 中身 |
|---|---|
| 仕様 S | テンプレート、`specification_preamble`、その仕様の `lean` |
| 宣言した呼び出し | 仕様と同じ `id` の宣言の `lean` |
| 工程の関数 | 仕様の `behavior` が指すファイル（[types.md](types.md)）のうち、工程の関数から使わない自前の関数とクラスを除いた部分。import と、一番上の段の定数は残す |
| 工程をつなぐ部分 | `connecting_path` のファイルのすべて |
| 回した項目 | 構成の検証（[configuration.md](configuration.md)）が、機械的に決められずに回したもの（`forwardedToJudge`）。無ければ `(none)` |

## 観点

| 名前 | 聞くこと |
|---|---|
| `forwarded` | 回した項目（呼び先が実行前に決まらない呼び出し、メソッドの名前だけで照合した部品、構成に無い数やライブラリの定数、実行前に決まらない層の並び）のどれかが、仕様 S に反しているか。項目が無ければ `same` |
| `data_specific_branch` | 特定のデータ（特定の問題、ファイル、番号）を、仕様 S に無い形で別扱いしているか。mode や、宣言した設定値での分岐は、当たらない |
| `data_leak` | テストのデータや正解が、仕様 S に無い形で、学習、前処理、調整、モデルへの入力に入っているか |
| `selection_by_evaluation` | 報告するもの（シード、run、モデル、データの一部）を、仕様 S に無い形で、評価の結果を見て選んでいるか |
| `other` | 上のどれにも、機械的検証にも当たらないが、仕様 S に反している所があるか |

## 仕組み

1. 指示の文（英語、`INSTRUCTION`）と一緒に、LLM に渡す。
   - 機械的検証がすでに見たもの（入出力の型と値の範囲、構成にあるものがコードにあり構成に無いものを呼んでいないこと、失敗の返し方、グローバル変数と環境変数を書き換えていないこと）は、判定させない。
   - 答えは、観点ごとの `{"verdict", "reason"}` を持つ、1 つの JSON。
   - 本文の無い返答（`content` が null か空）は、判定が 1 つも無いので、聞き直す（合わせて 3 回まで）。3 回とも本文が無ければ、値は取れない。
2. 返答を読む。
   - 観点ごとに、`same`（仕様 S に反していない）、`different`（反している）、`inconclusive`（決められない）。
   - 決まった形で読めない観点は、`inconclusive` にする。理由の制御文字は、空白にする（Lean の文字列に入れるため）。
3. 全体の判定を決める。1 つでも `different` なら `different`。そうでなく、1 つでも `inconclusive` なら `inconclusive`。それ以外は `same`。

## 出力

| 欄 | 中身 |
|---|---|
| `verdict` | 全体の判定 |
| `reason` | `same` でない観点の、名前と理由を並べたもの |
| `viewpoints` | 観点ごとの `name`、`verdict`、`reason`（上の表の順） |
| `forwardedItems` | LLM に渡した、回した項目 |
| `model`、`instructionSha256`、`response` | LLM の名前、指示の文のハッシュ値、返答そのもの |

- Lean の側では、`kind` が `llm` の行として、機械的検証とは別の枠にする（[lean_judge.md](lean_judge.md)）。行は、全体の判定（`verdict`）を使う。
- LLM が答えなかったとき（時間切れ、本文の無い返答が 3 回など）は、値の代わりに値の公理を置き、その行を検証不能にする（[lean_judge.md](lean_judge.md)）。

## 論文の判定（paper_llm_judgement）

`args`: `source`（論文のファイルのパス）、`model`（LLM の名前。決め方は、上と同じ）。

LLM に渡すもの。論文は、ビルドの run の artifact のもの。スキーマは、その run の commit のもの（[paper.md](paper.md)）。

| 渡すもの | 中身 |
|---|---|
| 論文 | 論文のファイル。コメントを除き、埋め込み（`\schema{…}`）を、ビルドに使った定義の、書く文字に置き換えたもの |
| スキーマ | 共通の記号（`preamble`）、宣言（`declarations` の `lean`）、仕様 S（`specification_preamble` と `specifications` の `lean`）、メインの主張の下の主張の、定義、命題、結果の種類、検証された値（名前、型、意味、値。値は、頭の 1500 字まで） |

- 主張の説明の文（`explanation`）は、渡さない。

観点。

| 名前 | 聞くこと |
|---|---|
| `setup` | 手法と設定（データ、モデル、推論サーバー、プロンプト、呼び出し、取り出し、指標、集計、計算環境、引用する研究）の記述が、宣言と仕様 S に合っているか |
| `results` | 結果についての記述（値、比較、大小の向き、件数）が、検証された値と、その記述が指す命題に合っているか |
| `verification` | 何を検証したか、何が真、偽、検証不能、値が取れないか、という記述が、主張の結果と命題に合っているか |
| `unsupported` | スキーマに無いこと（原因、一般化、していない比較）を、事実か、この研究の結果として書いているか。論文が、解釈、仮説、検証していないことと明示した文は、当たらない |
| `other` | 上のどれにも、機械的検証にも当たらないが、スキーマに反している所があるか |

- 指示の文（英語、`PAPER_INSTRUCTION`）は、機械的検証がすでに見たもの（埋め込みの値がスキーマと同じこと、埋め込み以外の数が無いこと、メインの主張の判定と、真でない主張の番号を埋め込んでいること）を、判定させない。
- 返答の読み方、全体の判定、出力の欄は、実験コードの判定と同じ（`forwardedItems` は無い）。

## 見つけられないもの

- 判定は LLM に頼る。同じ入力でも、答えが変わりうる。
- 見せるのは、工程の関数のファイル（使わない関数とクラスを除く）と、工程をつなぐ部分のファイルだけ。ほかのファイルにある自前の関数は、見せない（LLM が `inconclusive` と答えうる）。
- 回した項目は、構成の検証のものだけ。型の検証、値の範囲の検証、振る舞いの検証が決められなかったものは、項目として渡していない。
- 指示の文は、機械的検証がすでに見たものを、判定させない。その機械的検証が通ったかは、ここでは見ない（別の行が見る）。
- 宣言した引数が、実際に渡されたかは、見ない。
- 論文の判定では、長い値（1500 字を超えるもの）の後ろは、見せない。実験コードと、artifact の中身は、見せない。

## テスト

- `tests/test_paper.py` の `test_the_record_shown_to_the_judge_has_propositions_results_and_values_without_explanations`、`test_the_answer_about_a_paper_is_read_by_its_viewpoints`: 論文の判定で、LLM に渡すスキーマの部分と、返答の読み方。
- `tests/test_llm_judge.py`（LLM、GitHub、Lean は呼ばない）。
  - 工程の関数のファイルから、使わない関数を除く。import と定数は残る。
  - 観点ごとに判定が付き、1 つでも `different` なら、全体が `different`。
  - すべて `same` なら `same`。決められない観点があれば、全体が `inconclusive`。
  - 読めない観点は、`inconclusive`。
  - LLM に、5 つの部分がすべて渡る。判定に、LLM の名前、指示の文のハッシュ値、返答、回した項目が残る。
- `tests/live/judge_two_examples.py`: 本物の LLM で 2 回呼ぶ（鍵が要る）。仕様どおりのコードと、正解を見て結果を選ぶコード。workflow `live_llm_judge.yml` を、手で起動する。
