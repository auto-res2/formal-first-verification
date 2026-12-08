"""SciGym の研究のために足した部品の確かめ。中継、表のデータの用意、照合の問い合わせ、文献の照合、利用者の発言の URL。

本物の LLM の API と、本物のデータは使わない（中継の上流は、手元に立てた作り物）。"""
import hashlib
import io
import json
import tarfile
import threading
import urllib.request
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from formal_first_verification.observation import llm_proxy, run
from formal_first_verification.verifiers import agent_log, github, literature


def test_the_proxy_adds_the_key_and_records_without_it(tmp_path):
    seen = {}

    class Upstream(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["authorization"] = self.headers["Authorization"]
            seen["path"] = self.path
            body = json.dumps({"model": "glm", "choices": [{"message": {"content": "answer"}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *arguments):
            pass

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    proxy = llm_proxy.serve(f"http://127.0.0.1:{upstream.server_port}/v1", "secret-key", 0, tmp_path / "log.jsonl")
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    request = urllib.request.Request(f"http://127.0.0.1:{proxy.server_port}/v1/chat/completions", method="POST",
                                     data=json.dumps({"model": "glm", "messages": [{"role": "user", "content": "question"}]}).encode())
    assert json.loads(urllib.request.urlopen(request).read())["choices"][0]["message"]["content"] == "answer"
    assert seen == {"authorization": "Bearer secret-key", "path": "/v1/chat/completions"}
    recorded = (tmp_path / "log.jsonl").read_text()
    assert "secret-key" not in recorded
    entry = json.loads(recorded)
    assert entry["status"] == 200 and entry["request"]["messages"][0]["content"] == "question"
    assert entry["url"] == f"http://127.0.0.1:{upstream.server_port}/v1/chat/completions"


def test_a_parquet_is_split_into_inputs_and_answers(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dataset = {"name": "sbml", "kind": "parquet", "path": "data/small.parquet", "instance_column": "folder_name",
               "files": [{"column": "partial", "name": "partial.xml", "places": ["data/inputs", "data/answers"]},
                         {"column": "truth_xml", "name": "truth.xml", "places": ["data/answers"], "test": True},
                         {"column": "truth_sedml", "name": "truth.sedml", "places": ["data/answers"], "test": True}],
               "sanity": {"generator": "sbml", "extra_species_counts": [0, 40]}}
    prepared = run._prepare_dataset(dataset, "sanity")
    assert sorted(path.name for path in Path("data/inputs/SANITY0000").iterdir()) == ["partial.xml"]
    assert sorted(path.name for path in Path("data/answers/SANITY0001").iterdir()) == ["partial.xml", "truth.sedml", "truth.xml"]
    assert [Path(f"data/inputs/SANITY000{n}/partial.xml").read_text().count("<species ") for n in (0, 1)] == [3, 43]
    assert [field["name"] for field in prepared["fields"]] == ["folder_name", "truth_xml", "partial", "truth_sedml"]
    assert {field["count"] for field in prepared["fields"]} == {2}
    # 正解だけにある行（反応の行）は記録し、入力にもある行（種の行）は記録しない
    truth = Path("data/answers/SANITY0000/truth.xml").read_text().splitlines()
    digest = lambda line: hashlib.sha256(line.strip().encode()).hexdigest()
    assert digest(next(line for line in truth if "<reaction " in line)) in prepared["testLineSha256s"]
    assert digest(next(line for line in truth if "<listOfSpecies>" in line)) not in prepared["testLineSha256s"]


def exchange(prompt, content, status=200, temperature=0):
    return json.dumps({"request": {"model": "glm", "temperature": temperature, "messages": [{"role": "user", "content": prompt}]},
                       "status": status, "response": {"model": "glm-served", "choices": [{"message": {"content": content}}]}})


def test_llm_exchanges_are_matched_with_the_written_files(stored):
    answer = "<reaction id=\"r0\" reversible=\"false\">"
    stored({"llm_exchanges.jsonl": "\n".join([exchange("about A\nmodel-a", "reply a"), exchange("about B\nmodel-b", "", status=500),
                                              exchange("stray", "x", temperature=1)]) + "\n",
            "outputs/results/prompts/a.txt": "about A\nmodel-a", "outputs/results/prompts/b.txt": "about B\nmodel-b",
            "outputs/results/prompts/c.txt": f"about C\n{answer}",
            "outputs/results/responses/a.txt": "reply a", "outputs/results/responses/b.txt": "",
            "outputs/data/inputs/a/partial.xml": "model-a", "outputs/data/inputs/b/partial.xml": "model-b", "outputs/data/inputs/c/partial.xml": "other",
            "prepared.json": json.dumps([{"name": "sbml", "testLineSha256s": [hashlib.sha256(answer.encode()).hexdigest()]}])})
    checked = github.llm_exchange_check("r", "sanity", "v", "results/prompts", "results/responses", "data/inputs", "partial.xml", "sbml")
    assert checked == {"requestCount": 3, "failedCount": 1, "upstreams": [""], "requestSettings": [("model", '"glm"'), ("temperature", "0")], "settingsDifferCount": 1,
                       "responseModels": ["glm-served"], "unmatchedRequestCount": 1, "unsentPromptCount": 1, "mismatchedResponseCount": 0,
                       "promptWithoutInputCount": 1, "answerLineCount": 0}


def test_operations_and_submissions_are_counted(stored):
    events = [{"operation": "write", "path": "results/scores/a.json", "writer": "m.evaluate"},
              {"operation": "open", "path": "results/scores/b.json", "writer": "m.evaluate"},
              {"operation": "read", "path": "data/answers/a/truth.xml", "writer": "m.evaluate", "bytesRead": 10, "size": 10},
              {"operation": "read", "path": "data/answers/a/truth.xml", "writer": "m.evaluate", "bytesRead": 4, "size": 10},
              {"operation": "read", "path": "data/answers/c/truth.xml", "writer": "m.evaluate", "bytesRead": 4, "size": 10},
              {"operation": "read", "path": "data/answers/b/truth.xml", "writer": None, "bytesRead": 10, "size": 10},
              {"operation": "connect", "path": None, "address": "127.0.0.1", "port": 18080, "writer": "m.ask"}]
    stored({"observed_operations.json": json.dumps({"events": events}),
            "outputs/results/responses/a.txt": "text\n<reaction id=\"r\"/>\ntext", "outputs/results/responses/b.txt": "",
            "outputs/results/responses/c.txt": "nothing",
            "outputs/data/inputs/a/partial.xml": "<model>\n</model>", "outputs/data/inputs/c/partial.xml": "<model>\n</model>",
            "outputs/results/submissions/a.xml": "<model>\n  <reaction id=\"r\"/>\n</model>", "outputs/results/submissions/b.xml": "",
            "outputs/results/submissions/c.xml": "<model>\n<reaction id=\"made up\"/>\n</model>",
            "outputs/results/scores/a.json": '{"error": 0.25}', "outputs/results/scores/b.json": '{"error": 0.5}'})
    assert github.observed_operations("r", "sanity", "v", "write", "results/scores") == [("m.evaluate", 2)]
    assert github.observed_operations("r", "sanity", "v", "read", "data/answers") == [("(不明)", 1), ("m.evaluate", 1), ("m.evaluate（一部だけ読んだ）", 1)]
    assert github.observed_connections("r", "sanity", "v") == [("127.0.0.1", 18080)]
    assert github.submission_check("r", "sanity", "v", "results/responses", "results/submissions", "data/inputs", "partial.xml") == {
        "submissionCount": 3, "emptyCount": 1, "fromResponseAndInputCount": 1}
    assert github.output_json_values("r", "sanity", "v", "results/scores", "error") == [Fraction(1, 4), Fraction(1, 2)]


def e_print(text):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        data = text.encode()
        member = tarfile.TarInfo("section/results.tex")
        member.size = len(data)
        archive.addfile(member, io.BytesIO(data))
    return buffer.getvalue()


HEADER = r"\textbf{Model} & \textbf{STE $\downarrow$} & \textbf{RMS} \\"


def test_the_quoted_row_gives_the_value_under_the_header():
    source = e_print("\\begin{tabular}{lcc}\n" + HEADER + "\n\\midrule\nA & \\textbf{0.3212} & 0.1 \\\\\nB & 0.6007 & 0.2 \\\\\n\\end{tabular}\n")
    assert literature.find(source, "section/results.tex", HEADER, "B & 0.6007 & 0.2 \\\\", "STE") == (True, Fraction("0.6007"))
    assert literature.find(source, "section/results.tex", HEADER, "A & \\textbf{0.3212} & 0.1 \\\\", "STE") == (True, Fraction("0.3212"))
    assert literature.find(source, "section/results.tex", HEADER, "B & 0.6008 & 0.2 \\\\", "STE")[0] is False


def test_a_row_of_another_table_is_not_accepted():
    source = e_print("\\begin{tabular}{lcc}\n" + HEADER + "\n\\end{tabular}\n\\begin{tabular}{lcc}\nB & 0.6007 & 0.2 \\\\\n\\end{tabular}\n")
    assert literature.find(source, "section/results.tex", HEADER, "B & 0.6007 & 0.2 \\\\", "STE")[0] is False


def test_only_the_user_messages_give_arxiv_ids():
    lines = [json.dumps(entry).encode() + b"\n" for entry in [
        {"type": "user", "message": {"content": "この論文です https://arxiv.org/abs/2507.02083v2"}},
        {"type": "user", "message": {"content": [{"type": "text", "text": "and arxiv.org/pdf/1234.5678"}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t", "content": "https://arxiv.org/abs/9999.99999v1"}]}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "https://arxiv.org/abs/1111.11111v3"}]}}]]
    assert agent_log.user_arxiv_ids(lines) == ["arXiv:1234.5678", "arXiv:2507.02083v2"]


def test_text_lines_of_the_answers_are_found_in_tool_results():
    line = '<reaction id="r0" reversible="false" fast="false">'
    calls = [{"id": "t1", "name": "Bash", "result": f"  {line}  \nother"}, {"id": "t2", "name": "Bash", "result": "nothing"}]
    assert agent_log.content_hits(calls, set(), {hashlib.sha256(line.encode()).hexdigest()}) == [{"toolUseId": "t1", "tool": "Bash"}]


def test_each_written_score_follows_reads_of_the_same_problem(stored):
    read = lambda path: {"operation": "read", "path": path, "writer": "m.evaluate", "bytesRead": 1, "size": 1}
    write = lambda path: {"operation": "write", "path": path, "writer": "m.evaluate"}
    events = [read("data/answers/a/truth.xml"), read("results/submissions/a.xml"), write("results/scores/a.json"), write("results/scores/a.json"),
              read("data/answers/b/truth.xml"), read("results/submissions/a.xml"), write("results/scores/b.json"),
              read("data/answers/c/truth.xml"), write("results/scores/c.json")]
    stored({"observed_operations.json": json.dumps({"events": events})})
    # b は、別の問題の提出を読んだ。c は、提出を読んでいない
    assert github.observed_problem_correspondence("r", "sanity", "v", "results/scores", ["results/submissions", "data/answers"]) == {
        "writtenCount": 3, "matchedCount": 1}


def test_written_prompts_are_compared_with_the_template_applied_to_the_inputs(stored):
    stored({"outputs/results/prompts/a.txt": "Model:\nmodel-a\nEnd", "outputs/results/prompts/b.txt": "Model:\nmodel-b\nEnd and more",
            "outputs/results/prompts/c.txt": "Model:\nmodel-c\nEnd",
            "outputs/data/inputs/a/partial.xml": "model-a", "outputs/data/inputs/b/partial.xml": "model-b"})
    check = github.prompt_template_check("o/r", "sanity", "v", prompts="results/prompts", inputs="data/inputs", input_name="partial.xml",
                                         template="Model:\n{partial_model}\nEnd", placeholder="{partial_model}")
    # b は、ひな形に無い文が足されている。c は、入力が無い
    assert check == {"template": "Model:\n{partial_model}\nEnd", "placeholder": "{partial_model}", "promptCount": 3, "mismatchedPromptCount": 2}


def test_github_commits_are_read_only_from_what_the_user_said():
    commit = "0123456789abcdef0123456789abcdef01234567"
    lines = [json.dumps(entry).encode() for entry in [
        {"type": "user", "message": {"content": f"cite https://github.com/owner/study/tree/{commit}"}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t", "content": f"github.com/other/study/commit/{commit}"}]}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": f"https://github.com/third/study/blob/{commit}/a"}]}}]]
    assert agent_log.user_github_commits(lines) == [f"github:owner/study@{commit}"]
