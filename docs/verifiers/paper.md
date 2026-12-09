# 論文の照合

役目: 論文（LaTeX）に、スキーマ（`formal/claims.json`）の値を、埋め込みとして入れる。ビルドした論文を、その commit のスキーマと照らす。

元のコード: `verifiers/paper.py`、`__main__.py` の `paper_values` と `paper_review_view`。LLM の判定は、[llm_judge.md](llm_judge.md)。

## 埋め込み

論文には、値、判定、主張の番号を、じかに書かず、`\schema{<名前>}` と書く。

| 名前 | 書かれるもの | リンクの先（スキーマの行） |
|---|---|---|
| `value:<変数>[.<たどり方>]` | 検証された値 | `variables` の、その変数の行 |
| `declared:<宣言の番号>.<欄>` | 宣言の値。宣言の Lean の文の「`<欄> := <値>`」から読む（数と文字列だけ。その宣言に 1 つだけあること） | `declarations` の、その宣言の `lean` の行 |
| `verdict:<主張の番号>` | 主張の判定（真、偽、公理、検証不能、値が取れない、決められない） | `claims` の、その主張の結果の、`verdict`（無ければ `status`）の行 |
| `claim:<主張の番号>` | 主張の番号 | `claims` の、その主張の `id` の行 |
| `count:<判定の種類>` | メインの主張の下の主張のうち、その種類のものの数 | `claims` の行 |
| `list:<判定の種類>` | その種類の主張の番号の並び（「、」で区切る） | 番号ごとに、その主張の `id` の行 |

- たどり方は、「.」で区切る。欄の名前、並びの番号。組の並びでは、残りの文字を、組の最初の値として探す（複数あれば、並びになる）。
- 判定の種類は、`true`、`judged`（`true` のうち、LLM as a judge の行）、`false`、`axiom`、`unverifiable`、`unverified`、`inconclusive`、`all`。
- メインの主張の下の主張は、メインの主張から、前提（`premises`）をたどって着くもの。
- 小数（有理数）は、小数第 4 位に丸めて書く。値が並びなら、1 つずつを、改行（`\newline`）で区切る。
- TeX の特別な字（`\ { } $ & # _ % ^ ~ < > |`）は、逃がして書く。

## ターゲット主張に当たる文

ターゲット主張（[../target_claims.md](../target_claims.md)）に当たる文は、`\target{<ターゲット主張の番号>}{<文>}` と書く。1 つの文に、ターゲット主張を 1 つ当てる。

- 論文では、文をそのまま出す（定義は `paper_values` が書く）。
- 開発用の版では、ターゲット主張の判定で、文の色を決める（`paper_review_view`）。
- 文が、ターゲット主張の式の言うことだけを言っているかは、確かめない。

## paper_values <論文のファイル> <書き出すファイル>

論文のファイルが使う埋め込みの定義を、今のスキーマから作って、書き出す。ビルドの workflow が、ビルドの前に動かす。

- 環境変数 `GITHUB_REPOSITORY` と `GITHUB_SHA` から、リンクの先（`https://github.com/<リポジトリ>/blob/<commit>/formal/claims.json#L<行>`）を作る。
- 名前を読めない埋め込み、スキーマに無い埋め込みが 1 つでもあれば、止まる。
- 書き出すファイルは、1 行目が `\schema` の定義、2 行目が `\target` の定義（文をそのまま出す）、3 行目からが、埋め込みごとの定義（`\expandafter\def\csname schema@<名前>\endcsname{…}`）。論文は、これを `\input` で読む。リンクには、`hyperref` が要る。
- 書く文字は、空白、`>`、`/` の後ろと、16 字ごとに分けて、分けたものごとに、折り返さない箱（`\mbox`）に入れたリンクにする。リンクが行やページをまたぐと、図や表の前後で、dvipdfmx がリンクを作れない。長い URL やチェックサムは、分けないと段からはみ出す。

## paper_review_view <論文のファイル> <書き出すファイル>

論文のファイルと、ターゲット主張の判定（`formal/target_claims.json`。無ければ、どの文も赤）から、開発用の版を作って、書き出す。どの文が、真のターゲット主張に当たっていないかを、人が見るためのもの。論文のファイルそのものには、印を入れない。検証には、使わない。

- 要旨（`abstract`）と本文（`document`）の文の終わりに、上付きの通し番号を付ける。
- `\target` の文で、ターゲット主張が真のものは、黒のまま。ほかの文（偽、値が取れないなど、`\target` の無い文）は、暗い赤にする。埋め込みがあるかは、色に関わらない。
- `\target` の番号が、ターゲット主張のファイルに無ければ、止まる。
- 文は、「。」で終わるもの。続いた行を、「。」の後ろで分ける（文が行をまたいでもよい）。`\target` の文は、「。}」の後ろで分ける。「。」で終わらない残りには、印を付けない。
- 図（`figure`）、表（`table`）、文献の一覧（`thebibliography`）の中は、そのままにする。題、節の見出し（`\section` など）、コメント、箇条書きの項目（`\item` で始まる行）も、そのままにする。
- 印の定義（色、番号のカウンター、文を包む命令 `\backedsentence` と `\unbackedsentence`）は、要旨と本文のうち、先に始まるほうの前に入れる。色の指定は、dvipdfmx に合わせてある。
- 黒は、文に当てたターゲット主張が真である、ということしか示さない。文の言うことが、そのターゲット主張の言うことと同じかは、示さない。

## paper_check

`args`: `source`（論文のファイルのパス）、`main_claim`（メインの主張の番号）。

読むもの。

- 論文のビルドの workflow（`build_paper.yml`。run の名前の末尾が mode）の、その mode の、成功した最新の run の artifact（名前は `paper`。論文のファイル、`values.tex`、PDF）。digest を確かめて開く（[github.md](github.md)）。
- その run の commit（GitHub が run に記録したもの）の、スキーマと、論文のファイル。
- 検証の workflow（`verify_claims.yml`）の、その mode の、終わった最新の run の artifact（`verified-values`）のスキーマ。

| 返す値 | 中身 |
|---|---|
| `source`、`mainClaim` | 渡されたものを、そのまま返す（宣言と同じかは、Lean が比べる） |
| `buildCommit` | ビルドの run の commit |
| `sourceMatchesBuildCommit` | ビルドに使った論文のファイルが、その commit のものと同じか |
| `schemaMatchesVerificationOutput` | その commit のスキーマが、検証の workflow が出力したスキーマと同じか |
| `embeddedValues`、`links` | 論文が使う埋め込みごとの、ビルドに使った定義の、書く文字と、リンクの先 |
| `schemaValues`、`sourceLines` | 同じ名前について、その commit のスキーマから作り直した、書く文字と、元の行の URL |
| `writtenNumbers` | 本文に、埋め込み以外で書かれた数 |
| `embeddedVerdicts` | 判定を埋め込んだ主張の番号 |
| `embeddedClaims` | 番号を埋め込んだ主張（`claim:` と、`list:` が並べるもの） |
| `nonTrueClaims` | メインの主張の下の主張のうち、判定が真でないもの（偽、検証不能、値が取れない、決められない）。公理に置いた行は、入らない |

埋め込み以外で書かれた数の数え方。

- 半角と全角の数字の並び。間の「.」「,」は、1 つの数にまとめる。
- コメントは、見ない。
- 著者の欄（`\author`、`\affiliate`、`\jaddress` の引数）と、文献の一覧（`thebibliography`）は、見ない。
- 引数が本文の文字でない命令（`\documentclass`、`\usepackage`、`\input`、`\label`、`\ref`、`\cite`、`\begin`、`\end`、`\bibliographystyle`、`\bibliography`、`\vspace`、`\hspace`、`\schema`）の、すぐ後ろに続く引数（`[…]` と `{…}`）は、見ない。

## 見つけられないもの

- PDF の中身は、読まない。見るのは、ビルドに使った論文のファイルと、埋め込みの定義。PDF が、そのファイルから作られたことは、workflow の記録に頼る。
- 漢数字（「一度」「二つ」）と、数を表す語は、数えない。
- 上の一覧に無い命令の引数にある数字は、本文の数として数える（表の `\multicolumn{2}{c}{…}` の 2 など）。数えたくない命令は、使わない。
- 論文のほかのファイル（`\input` で読む別のファイル、図）は、見ない。本文は、1 つのファイルに書く。
- 埋め込みの前後の文が、その値の意味のとおりかは、見ない（LLM as a judge が見る）。
- 宣言の値は、Lean の文の字面から読む。「`<欄> := <値>`」が、数か文字列でないもの（分数の式、並び、構造体）は、埋め込めない。

## テスト

`tests/test_paper.py`（スキーマと論文は、小さな作り物。GitHub から読む部分は、差し替える）。

- `test_values_are_read_from_the_schema_with_the_line_they_come_from`、`test_verdicts_counts_and_lists_cover_the_claims_under_the_main_claim`: 埋め込みの中身と、元の行。
- `test_an_unknown_name_stops_the_build`: 読めない名前。
- `test_numbers_written_outside_the_embeddings_are_found`: 埋め込み以外の数。
- `test_the_review_view_numbers_sentences_and_colors_the_ones_not_backed_by_a_true_target_claim`: 開発用の版。
- `test_definitions_hold_the_text_and_the_link_for_each_used_name`: 定義のファイル。
- `test_a_paper_built_from_the_schema_matches_it`、`test_changed_values_links_and_files_are_found`: 照合の結果。
