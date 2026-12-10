"""推論サーバーを使う研究のために足した部品の確かめ。サーバーの用意（配布物か、宣言した tag から組む）と起動と記録、GPU の測り方、
鍵の無い上流への中継、レスポンスの欄の値、chat template の照合。

本物の推論サーバーと、本物のモデルは使わない（サーバーは、応答を返すだけの作り物）。"""
import hashlib
import json
import os
import socket
import subprocess
import sys
import tarfile
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from formal_first_verification.observation import llm_proxy, run
from formal_first_verification.verifiers import github

# 作り物のサーバー。起動のときに 2 行を出力し、/health と、読み込んだモデルのパスを返す問い合わせに答える
FAKE_SERVER = '''
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
print("load_model: initializing, n_slots = 1", flush=True)
print("a line that is not kept", flush=True)
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"status": "ok"} if self.path == "/health" else {"model_path": sys.argv[2], "total_slots": 1}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *arguments):
        pass
HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
'''


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def test_the_server_is_prepared_started_measured_and_recorded(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run.RUN_OUTPUT.mkdir()
    Path("source").mkdir()
    Path("source/fake_server.py").write_text(FAKE_SERVER)
    with tarfile.open("source/server.tar.gz", "w:gz") as archive:
        archive.add("source/fake_server.py", arcname="fake_server.py")
    Path("source/model.bin").write_bytes(b"weights")
    port = free_port()
    server = {"archive": {"location": "source/server.tar.gz", "path": "server/server.tar.gz", "extract_to": "server"},
              "model": {"location": "source/model.bin", "path": "models/model.bin"},
              "command": [sys.executable, "server/fake_server.py", str(port), "models/model.bin"],
              "parallelism": {"threadCount": 1, "processCount": 1, "gpuCount": 0},
              "ready_url": f"http://127.0.0.1:{port}/health", "queries": {"props": f"http://127.0.0.1:{port}/props"},
              "loaded_model_keys": ["props", "model_path"], "log_pattern": "n_slots"}
    started, record = run._start_inference_server(server)
    try:
        sampled = run._new_peak()
        run._sample(sampled, started.pid, {})
        run._stop_inference_server(started, server, record, sampled)
    finally:
        started.kill()
    written = json.loads((run.RUN_OUTPUT / "inference_server.json").read_text())
    assert written["archive"] == {"location": "source/server.tar.gz", "checksum": hashlib.sha256(Path("source/server.tar.gz").read_bytes()).hexdigest()}
    assert written["model"] == {"location": "source/model.bin", "path": "models/model.bin", "checksum": hashlib.sha256(b"weights").hexdigest()}
    assert written["queries"] == {"props": {"model_path": "models/model.bin", "total_slots": 1}}
    assert written["loadedModel"] == {"path": "models/model.bin", "checksum": hashlib.sha256(b"weights").hexdigest()}
    assert written["command"] == server["command"]
    assert ["OMP_NUM_THREADS", "1"] in written["environmentVariables"]
    usage = written["usage"]
    assert usage["configured"] == server["parallelism"]
    assert usage["sampled"]["peakProcessCount"] == 1 and usage["sampled"]["peakThreadCount"] >= 1 and usage["sampled"]["peakMemoryMebibytes"] > 0
    assert usage["final"]["maxMemoryMebibytes"] >= usage["sampled"]["peakMemoryMebibytes"]
    # ログは、宣言した形に合う行だけが残り、すべての出力のファイルは残らない
    assert (run.RUN_OUTPUT / "inference_server.log").read_text() == "load_model: initializing, n_slots = 1\n"
    assert not run.INFERENCE_SERVER_FULL_LOG.exists()
    assert started.poll() is not None


def tagged_repository(tmp_path) -> tuple[str, str]:
    """作り物のサーバーを置いて、tag v1 を付けたリポジトリ。その場所（URL）と commit。"""
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    (upstream / "fake_server.py").write_text(FAKE_SERVER)
    git = ["git", "-C", str(upstream), "-c", "user.name=test", "-c", "user.email=test@example.com"]
    subprocess.run(["git", "init", "--quiet", str(upstream)], check=True)
    subprocess.run(git + ["add", "."], check=True)
    subprocess.run(git + ["commit", "--quiet", "-m", "server"], check=True)
    subprocess.run(git + ["tag", "v1"], check=True)
    return upstream.as_uri(), subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def declared_source(location: str, commit: str) -> dict:
    # 組む手順の代わりに、写すだけ。版の表示は、取り出した commit の頭を出す
    return {"repository": location, "tag": "v1", "commit": commit, "path": "server/src", "modules": ["cuda/12.9.2"],
            "configure": [sys.executable, "-c", "import os; os.makedirs('server/build', exist_ok=True)"],
            "build": [sys.executable, "-c", "import shutil; shutil.copy('server/src/fake_server.py', 'server/build/fake_server.py')"],
            "version_command": ["git", "-C", "server/src", "log", "-1", "--format=version: 1 (%h)"]}


def test_the_server_is_built_from_the_declared_tag(tmp_path, monkeypatch):
    location, commit = tagged_repository(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOADEDMODULES", "gcc/13:cuda/12.9.2")
    Path("source").mkdir()
    Path("source/model.bin").write_bytes(b"weights")
    port = free_port()
    server = {"source": declared_source(location, commit), "model": {"location": "source/model.bin", "path": "models/model.bin"},
              "command": [sys.executable, "server/build/fake_server.py", str(port), "models/model.bin"],
              "parallelism": {"threadCount": 1, "processCount": 1, "gpuCount": 0},
              "ready_url": f"http://127.0.0.1:{port}/health", "queries": {"props": f"http://127.0.0.1:{port}/props"},
              "loaded_model_keys": ["props", "model_path"], "log_pattern": "n_slots"}
    started, record = run._start_inference_server(server)
    started.kill()
    started.wait()
    short = subprocess.run(["git", "-C", "server/src", "rev-parse", "--short", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    assert "archive" not in record
    assert record["source"] == {"repository": location, "tag": "v1", "commit": commit, "loadedModules": ["gcc/13", "cuda/12.9.2"],
                                "configure": server["source"]["configure"], "build": server["source"]["build"], "version": f"version: 1 ({short})"}
    assert record["loadedModel"] == {"path": "models/model.bin", "checksum": hashlib.sha256(b"weights").hexdigest()}


@pytest.mark.parametrize("change", [{"commit": "0" * 40}, {"modules": ["cuda/13.0"]},
                                    {"version_command": [sys.executable, "-c", "print('version: 0 (unknown)')"]}])
def test_a_build_that_differs_from_the_declaration_stops(tmp_path, monkeypatch, change):
    location, commit = tagged_repository(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOADEDMODULES", "cuda/12.9.2")
    with pytest.raises(SystemExit):
        run._build_from_source(declared_source(location, commit) | change)


def test_gpu_memory_is_summed_over_the_process_tree(tmp_path, monkeypatch):
    # 作り物の nvidia-smi。このプロセスが GPU 2 枚を使い、ほかのプロセス（1 番）の値は、数を返さない
    fake = tmp_path / "bin/nvidia-smi"
    fake.parent.mkdir()
    fake.write_text(f"#!/bin/sh\necho '{os.getpid()}, 1500'\necho '{os.getpid()}, 500'\necho '1, [N/A]'\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}{os.pathsep}{os.environ['PATH']}")
    processes = run._gpu_processes()
    assert processes == {os.getpid(): 2000, 1: 0}
    peak = run._new_peak()
    run._sample(peak, os.getpid(), processes)
    assert peak["peakGpuProcessCount"] == 1 and peak["peakGpuMemoryMebibytes"] == 2000


def test_the_proxy_adds_no_key_when_none_is_given(tmp_path):
    seen = {}

    class Upstream(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["authorization"] = self.headers["Authorization"]
            body = b"{}"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *arguments):
            pass

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    proxy = llm_proxy.serve(f"http://127.0.0.1:{upstream.server_port}/v1", None, 0, tmp_path / "log.jsonl")
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    request = urllib.request.Request(f"http://127.0.0.1:{proxy.server_port}/v1/chat/completions", data=b'{"messages": []}', method="POST")
    assert urllib.request.urlopen(request).status == 200
    assert seen == {"authorization": None}
    upstream.shutdown()
    proxy.shutdown()


# 改行は、モデルの template と同じく、文字の中に書く（{%- は、前の空白と改行を除く）
TEMPLATE = ("{%- for message in messages %}{{- '<|' + message.role + '|>' + message.content + '<|end|>\\n' }}{%- endfor %}"
            "{%- if add_generation_prompt %}{{- '<|assistant|>' }}{%- if enable_thinking is false %}{{- '<think></think>' }}{%- endif %}{%- endif %}")


def exchange(prompt, served_prompt, status=200, seed=7, truncated=False, cached=0):
    response = {"usage": {"prompt_tokens_details": {"cached_tokens": cached}},
                "__verbose": {"prompt": served_prompt, "truncated": truncated,
                              "generation_settings": {"seed": seed, "temperature": 0.0, "samplers": ["top_k", "temperature"], "other": 1}}}
    return json.dumps({"request": {"messages": [{"role": "user", "content": prompt}]}, "status": status,
                       "response": response if status == 200 else {"error": "too long"}})


def test_values_of_the_successful_responses_are_listed_in_order(stored):
    stored({"llm_exchanges.jsonl": "\n".join([exchange("a", "", seed=7), exchange("b", "", status=500), exchange("c", "", seed=8, truncated=True, cached=3)]) + "\n"})
    assert github.llm_response_values("r", "sanity", "v", ["__verbose", "generation_settings", "seed"], []) == [7, 8]
    assert github.llm_response_values("r", "sanity", "v", ["__verbose", "truncated"], []) == [False, True]
    assert github.llm_response_values("r", "sanity", "v", ["usage", "prompt_tokens_details", "cached_tokens"], []) == [0, 3]
    assert github.llm_response_values("r", "sanity", "v", ["__verbose", "generation_settings"], ["temperature", "samplers"]) == [
        ["0.0", '["top_k", "temperature"]'], ["0.0", '["top_k", "temperature"]']]
    # 欄が無いレスポンスがあれば、値は取れない
    with pytest.raises(KeyError):
        github.llm_response_values("r", "sanity", "v", ["__verbose", "missing"], [])


def test_lines_of_a_stored_text_are_counted_by_pattern(stored):
    stored({"inference_server.log": "slot release: id 0 | task 0 | stop processing\nslot launch\nslot release: id 0 | task 9 | stop processing\n"})
    assert github.artifact_line_count("r", "sanity", "v", "inference_server.log", r"release: .* stop processing") == 2


def test_the_served_prompt_is_compared_with_the_declared_template(stored):
    stored({"llm_exchanges.jsonl": "\n".join([exchange("a", "<|user|>a<|end|>\n<|assistant|><think></think>"),
                                              exchange("b", "<|user|>b<|end|>\n<|assistant|>"),  # 思考を切る指定が、当たっていない
                                              exchange("c", "", status=500)]) + "\n"})
    arguments = (TEMPLATE, {"enable_thinking": False}, ["__verbose", "prompt"])
    assert github.chat_template_check("r", "sanity", "v", *arguments) == {"responseCount": 2, "mismatchedPromptCount": 1}


def test_a_template_that_uses_something_not_given_does_not_match(stored):
    # 日付を返す関数は、渡さない。それを呼ぶ template は、当てられず、一致しない数に入る
    stored({"llm_exchanges.jsonl": exchange("a", "07 Dec 2026<|user|>a<|end|>\n<|assistant|>") + "\n"})
    dated = "{{ strftime_now('%d %b %Y') }}" + TEMPLATE
    assert github.chat_template_check("r", "sanity", "v", dated, {}, ["__verbose", "prompt"]) == {"responseCount": 1, "mismatchedPromptCount": 1}
