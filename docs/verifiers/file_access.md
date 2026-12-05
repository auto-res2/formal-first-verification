# 書き込みと読み込みの検証

役目: OS の観測の記録（`observed_operations.json`）から、どの関数が、どのファイルを読み書きしたかを取る。

元のコード: `verifiers/github.py` の `observed_writers`、`observed_operations`、`observed_problem_correspondence`。記録の取り方は、[../observation/os_trace.md](../observation/os_trace.md)。

## 入力

- artifact の `observed_operations.json`（値の元の run の選び方は、[github.md](github.md)）。
- 問い合わせの `args`（下の表）。

## 問い合わせ

| 問い合わせ | `args` | 返す値 |
|---|---|---|
| `observed_writers` | `path` | そのファイル（フォルダなら、その下のファイル）に、書く操作（`open`、`write`、`truncate`、`rename`、`unlink`）をした関数の一覧。重なりを除いて、名前の順 |
| `observed_operations` | `operation`（`write` か `read`）、`folder` | フォルダの下のファイルに操作した関数と、その関数が操作したファイルの数。関数の名前の順 |
| `observed_problem_correspondence` | `write_folder`、`read_folders` | `write_folder` に書いたファイルごとに、その前に中身をすべて読んだ `read_folders` のファイルが、同じ問題のものだけだったか。`{writtenCount, matchedCount}` |

- 関数が読めなかった操作は、関数の名前を `"(不明)"` とする。
- `observed_operations` の `read` の数え方。
  - 中身をすべて読んだファイル（開いてから閉じるまでに読んだバイト数が、ファイルの大きさ以上）だけを数える。
  - すべては読まなかったファイルは、関数の名前に「（一部だけ読んだ）」を付けて、別に数える。
  - 一度でもすべて読んだファイルは、一部だけ読んだほうには数えない。
- `observed_problem_correspondence` の見方。
  - 問題の名前は、フォルダの直下の名前（ファイルなら、拡張子を除く）。
  - 書き込みごとに、一つ前の書き込みの後に、中身をすべて読んだファイルを集める。
  - すべての `read_folders` で、読んだ問題の名前が、書いた問題の名前 1 つだけなら、一致に数える。
  - 同じファイルへの、続きの書き込みは、1 つにまとめる。

## 見つけられないもの

- OS の観測の見落としを、そのまま受け継ぐ（試して確かめたものは [../observation/os_trace.md](../observation/os_trace.md)）。
  - 子プロセスの操作は、`"(不明)"` になる。
  - mmap と `shutil.copyfile` の読み込みは、「一部だけ読んだ」になる。
  - 見る範囲の外の読み書きは、記録に無い。
- 書いた中身が正しいかは、見ない（関数と、ファイルの数だけ）。
- `observed_problem_correspondence` は、記録の順だけで見る。工程を並列に動かすと、別の問題の読み込みが間に入り、一致しない数に入る。
- 「同じ問題」かは、名前で決める。中身は見ない。

## テスト

`tests/test_scigym_pieces.py`（artifact を読む部分を、作り物に差し替える）。

- `test_operations_and_submissions_are_counted`: 書いた関数とファイルの数、すべて読んだファイルと一部だけ読んだファイル。
- `test_each_written_score_follows_reads_of_the_same_problem`: 書いたファイルの前に、同じ問題のファイルだけを読んだか。
