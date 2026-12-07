# LLM の API との通信の中継

役目: 実験のプロセスの外で、LLM の API との通信を中継する。鍵を足して上流に送り、リクエストとレスポンスを記録する。実験のプロセスには、鍵を渡さない。

元のコード: `observation/llm_proxy.py`、`observation/run.py` の `_start_llm_proxy`。

## 入力

`execution.json` の `llm_proxy`。

| 欄 | 中身 |
|---|---|
| `upstream` | 上流の URL |
| `key_variable` | 鍵の環境変数の名前。上流が、鍵の要らない、自前の推論サーバー（[inference_server.md](inference_server.md)）のときは、書かない |
| `base_url_variable` | 実験に、中継の場所を渡す環境変数の名前 |
| `port` | 中継の番号 |

## 仕組み

1. `execute` が、中継を起動し、応答するまで待つ（GET に 501 が返れば、起動している）。
2. 実験の環境から、鍵の環境変数を除く。`base_url_variable` に、`http://127.0.0.1:<port>/v1` を入れる。
3. 中継は、POST だけを受ける。
   - パスから `/v1` を除き、上流の URL に付ける。
   - `Authorization: Bearer <鍵>` を足して送る（`key_variable` が無ければ、足さない）。待つのは 1800 秒まで。
4. 上流の HTTP のエラーは、そのまま実験に返す。上流に届かなければ、502 と理由を返す。
5. 1 回のやりとりごとに、1 行の JSON を `llm_exchanges.jsonl` に書く。
   - 欄は `time`、`path`、`url`（送り先）、`request`（本文）、`status`、`response`（本文）。
   - 本文が JSON として読めなければ、文字のまま残す。
   - 鍵は書かない。
6. 実験が終わったら、止める。

## 出力

`run-output/llm_exchanges.jsonl`。実験の出力との照合は、[../verifiers/communication.md](../verifiers/communication.md)。

## 見つけられないもの

- 中継を通さない通信は、ここでは分からない。OS の観測の接続の記録（`observed_connections`）で見る。
- 実験の環境から除く鍵は、`key_variable` の 1 つだけ。実験が、別の手段（ファイル、ほかの環境変数）で鍵を得ることは、止めない。
- POST 以外（モデルの一覧の GET など）は、受けない。

## テスト

- `tests/test_scigym_pieces.py` の `test_the_proxy_adds_the_key_and_records_without_it`（上流は、手元に立てた作り物）。
- `tests/test_inference_server.py` の `test_the_proxy_adds_no_key_when_none_is_given`。
