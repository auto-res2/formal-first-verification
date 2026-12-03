"""OS の観測。実験のプロセスを、子として起動し、決めたファイルへの書き込みと読み込み、外への接続を、外から見る。

見張り役（このプログラム）は、OS の機能（ptrace）で、相手が OS に頼みごと（ファイルを開く、書く、名前を変える、消す、接続する）をするたびに、相手を止める。
決めたファイルへの操作なら、止まっている間に、相手のメモリから、Python の呼び出しの並びを読む（py-spy）。見たものは、見張り役が書く。
見るファイルは、ファイルでも、フォルダ（その下のすべてのファイル）でもよい。--watch は書き込み、--watch-read は読み込みを見る。
読み込みは、開いてから閉じるまでに読んだバイト数と、閉じる時点のファイルの大きさを、開いた関数と一緒に記録する（中身をすべて読んだかが分かる）。
接続（connect と、相手を付けた sendto）は、IPv4 と IPv6 のものを、すべて記録する（中継を通さない通信を見つけるため）。
相手のプログラムには、何も入れない。スレッドと、子プロセスも追う。x86_64 と aarch64 で動く。

使い方: python -m formal_first_verification.observation.os_trace --output <記録> --process-id-file <ファイル>
          [--environment-file <実験に渡す環境変数>] --watch <見るファイル> ... [--watch-read <見るファイル> ...]
          --code <実験コードの置き場> ... -- <実験のコマンド>
"""
import argparse
import ctypes
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
from pathlib import Path

libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long
libc.prctl.argtypes = [ctypes.c_int] + [ctypes.c_ulong] * 4

PTRACE_TRACEME, PTRACE_SYSCALL, PTRACE_SETOPTIONS, PTRACE_GET_SYSCALL_INFO = 0, 24, 0x4200, 0x420E
# 頼みごとの停止を見分ける印、スレッドと子プロセスを追う、見張り役が終わったら相手も終わらせる
OPTIONS = 0x1 | 0x2 | 0x4 | 0x8 | 0x10 | 0x100000
WAIT_ALL = 0x40000000
PR_SET_PTRACER, ANY_PROCESS = 0x59616D61, (1 << 64) - 1
WRITE_FLAGS = 0o1 | 0o2 | 0o100 | 0o1000 | 0o2000  # 書くために開く、作る、切り詰める、書き足す
# 頼みごとの番号は、CPU の種類で違う
NUMBERS = {
    "x86_64": {"open": 2, "creat": 85, "openat": 257, "write": 1, "pwrite64": 18, "writev": 20, "pwritev": 296, "pwritev2": 328,
               "ftruncate": 77, "truncate": 76, "rename": 82, "renameat": 264, "renameat2": 316, "unlink": 87, "unlinkat": 263, "connect": 42, "sendto": 44,
               "read": 0, "pread64": 17, "readv": 19, "preadv": 295, "preadv2": 327, "close": 3},
    "aarch64": {"openat": 56, "write": 64, "pwrite64": 68, "writev": 66, "pwritev": 70, "pwritev2": 287,
                "ftruncate": 46, "truncate": 45, "renameat": 38, "renameat2": 276, "unlinkat": 35, "connect": 203, "sendto": 206,
                "read": 63, "pread64": 67, "readv": 65, "preadv": 69, "preadv2": 286, "close": 57},
}[os.uname().machine]
NAMES = {number: name for name, number in NUMBERS.items()}


def syscall_stop(thread: int):
    """止まっている相手が、頼みごとに入る所なら ("entry", 番号, 引数)、出る所なら ("exit", 結果)。CPU の種類に依らない読み方。"""
    buffer = ctypes.create_string_buffer(88)
    libc.ptrace(PTRACE_GET_SYSCALL_INFO, thread, ctypes.c_void_p(88), buffer)
    if buffer.raw[0] == 1:
        number, *arguments = struct.unpack_from("7Q", buffer.raw, 24)
        return "entry", number, arguments
    if buffer.raw[0] == 2:
        return "exit", struct.unpack_from("q", buffer.raw, 24)[0], None
    return "other", None, None


def read_bytes(thread: int, address: int, size: int) -> bytes:
    with open(f"/proc/{thread}/mem", "rb") as memory:
        memory.seek(address)
        return memory.read(size)


def read_string(thread: int, address: int) -> str:
    # ページの境目を越えて読むと、次のページが無いときに失敗するので、ページごとに読む
    data = b""
    while b"\0" not in data and len(data) < 4096:
        data += read_bytes(thread, address + len(data), 4096 - (address + len(data)) % 4096)
    return data.split(b"\0")[0].decode(errors="replace")


def socket_address(thread: int, address: int, length: int) -> tuple[str, int] | None:
    """connect に渡された相手の住所（IPv4 か IPv6 の、住所と番号）。それ以外（UNIX のソケットなど）は None。"""
    data = read_bytes(thread, address, min(length, 128))
    family = struct.unpack_from("H", data)[0] if len(data) >= 2 else None
    if family == socket.AF_INET and len(data) >= 8:
        return socket.inet_ntop(socket.AF_INET, data[4:8]), struct.unpack_from(">H", data, 2)[0]
    if family == socket.AF_INET6 and len(data) >= 24:
        return socket.inet_ntop(socket.AF_INET6, data[8:24]), struct.unpack_from(">H", data, 2)[0]
    return None


def matches(path: str, watched: tuple[str, ...]) -> bool:
    """見るファイルか、見るフォルダの下のファイルか。"""
    return any(path == entry or path.startswith(entry + os.sep) for entry in watched)


def link(path: str) -> str:
    try:
        return os.readlink(path)
    except OSError:
        return ""


def path_from(thread: int, directory: int | None, address: int) -> str:
    """頼みごとに渡されたパスを、絶対パスにする。directory は、起点のファイル記述子（None は、今の場所）。"""
    path = read_string(thread, address)
    if not path.startswith("/"):
        # 今の場所を指す値は、-100
        current = directory is None or ctypes.c_int32(directory & 0xFFFFFFFF).value == -100
        path = os.path.join(link(f"/proc/{thread}/cwd") if current else link(f"/proc/{thread}/fd/{directory}"), path)
    return os.path.realpath(path)


def python_stack(thread: int) -> list[dict]:
    """止まっているスレッドの、Python の呼び出しの並び（内側から）。読めなければ、空。"""
    process = re.search(r"^Tgid:\s+(\d+)", Path(f"/proc/{thread}/status").read_text(), re.M).group(1)
    spy = Path(sys.executable).parent / "py-spy"
    dumped = subprocess.run([str(spy) if spy.exists() else shutil.which("py-spy"), "dump", "--pid", process, "--nonblocking", "--full-filenames"],
                            capture_output=True, text=True).stdout
    stacks, current = {}, None
    for line in dumped.splitlines():
        if header := re.match(r"^Thread (\d+)", line):
            current = stacks.setdefault(int(header[1]), [])
        elif current is not None and (frame := re.match(r"^    (\S+) \((.+):(\d+)\)$", line)):
            current.append({"function": frame[1], "file": frame[2], "line": int(frame[3])})
    return stacks.get(thread) or (next(iter(stacks.values())) if len(stacks) == 1 else [])


def trace(command: list[str], environment: dict, watched: set[str], code_paths: list[str], process_id_file: Path,
          watched_reads: set[str] = frozenset()) -> dict:
    root = os.fork()
    if root == 0:
        libc.prctl(PR_SET_PTRACER, ANY_PROCESS, 0, 0, 0)  # メモリを読む道具（兄弟のプロセス）に、読むことを許す
        libc.ptrace(PTRACE_TRACEME, 0, None, None)
        os.execvpe(command[0], command, environment)
    process_id_file.write_text(str(root))
    os.waitpid(root, 0)
    libc.ptrace(PTRACE_SETOPTIONS, root, None, ctypes.c_void_p(OPTIONS))
    libc.ptrace(PTRACE_SYSCALL, root, None, None)
    start = link(f"/proc/{root}/cwd")
    seen, pending, events, result = {root}, {}, [], {}
    watched, watched_reads = tuple(watched), tuple(watched_reads)
    # 読むために開いたファイル: (プロセス, ファイル記述子) → 場所、開いたスレッド、呼び出しの並び、読んだバイト数。読み込みの途中のスレッド → (プロセス, 記述子)
    reading, in_read, processes = {}, {}, {}

    def process_of(thread: int) -> int:
        if thread not in processes:
            processes[thread] = int(re.search(r"^Tgid:\s+(\d+)", Path(f"/proc/{thread}/status").read_text(), re.M).group(1))
        return processes[thread]

    def record(operation: str, path: str | None, thread: int, stack: list[dict] | None = None, **extra) -> None:
        stack = python_stack(thread) if stack is None else stack
        # 書いた（開いた、読んだ、接続した）関数は、実験コードの中の、一番内側の呼び出し
        own = [frame for frame in stack if os.path.realpath(os.path.join(start, frame["file"])).startswith(tuple(code_paths))]
        writer = f"{Path(own[0]['file']).stem}.{own[0]['function']}" if own else None
        events.append({"operation": operation, "path": None if path is None else os.path.relpath(path, start), "process": process_of(thread),
                       "thread": thread, "writer": writer, "stack": stack[:12]} | extra)

    def finish_read(key: tuple[int, int], size: int) -> None:
        opened = reading.pop(key)
        record("read", opened["path"], opened["thread"], opened["stack"], bytesRead=opened["bytes"], size=size)

    while True:
        try:
            thread, status, usage = os.wait4(-1, WAIT_ALL)
        except ChildProcessError:
            break
        if os.WIFEXITED(status) or os.WIFSIGNALED(status):
            if thread == root:
                result = {"exitStatus": os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status), "maxMemoryKibibytes": usage.ru_maxrss}
                break
            continue
        stop, deliver = os.WSTOPSIG(status), 0
        if stop == (signal.SIGTRAP | 0x80):
            kind, value, arguments = syscall_stop(thread)
            name = NAMES.get(value) if kind == "entry" else None
            if name in ("open", "creat", "openat"):
                directory, address, flags = (arguments[0], arguments[1], arguments[2]) if name == "openat" else (None, arguments[0], arguments[1])
                writing = name == "creat" or flags & WRITE_FLAGS
                if writing or watched_reads:
                    path = path_from(thread, directory, address)
                    # フォルダを開く（中のファイルの名前を読む）ことは、読み込みに数えない
                    if matches(path, watched if writing else watched_reads) and (writing or not os.path.isdir(path)):
                        pending[thread] = ("open" if writing else "read", path, python_stack(thread))
            elif name in ("write", "pwrite64", "writev", "pwritev", "pwritev2", "ftruncate"):
                path = link(f"/proc/{thread}/fd/{arguments[0]}")
                if matches(path, watched):
                    record("truncate" if name == "ftruncate" else "write", path, thread)
            elif name in ("rename", "renameat", "renameat2"):
                pairs = [(None, arguments[0]), (None, arguments[1])] if name == "rename" else [(arguments[0], arguments[1]), (arguments[2], arguments[3])]
                for path in [path_from(thread, directory, address) for directory, address in pairs]:
                    if matches(path, watched):
                        record("rename", path, thread)
            elif name in ("unlink", "unlinkat", "truncate"):
                path = path_from(thread, *((arguments[0], arguments[1]) if name == "unlinkat" else (None, arguments[0])))
                if matches(path, watched):
                    record("truncate" if name == "truncate" else "unlink", path, thread)
            elif name in ("read", "pread64", "readv", "preadv", "preadv2"):
                key = (process_of(thread), arguments[0])
                if key in reading:
                    in_read[thread] = key
            elif name == "close":
                key = (process_of(thread), arguments[0])
                if key in reading:
                    # 閉じる前（記述子が、まだ有効な間）に、ファイルの大きさを測る
                    finish_read(key, os.stat(f"/proc/{thread}/fd/{arguments[0]}").st_size)
            elif name in ("connect", "sendto"):
                # sendto は、相手の住所を付けて送るときだけ（付けないときは、connect で決めた相手に送る）
                address, length = (arguments[1], arguments[2]) if name == "connect" else (arguments[4], arguments[5])
                peer = socket_address(thread, address, length) if address else None
                if peer is not None:
                    record("connect", None, thread, address=peer[0], port=peer[1])
            elif kind == "exit" and thread in in_read:
                key = in_read.pop(thread)
                if value > 0 and key in reading:
                    reading[key]["bytes"] += value
            elif kind == "exit" and thread in pending:
                operation, path, stack = pending.pop(thread)
                if value >= 0 and operation == "read":
                    reading[(process_of(thread), value)] = {"path": path, "thread": thread, "stack": stack, "bytes": 0}
                elif value >= 0:
                    record(operation, path, thread, stack)
        elif stop == signal.SIGTRAP and status >> 16:
            pass  # スレッドや子プロセスを作った、プログラムを入れ替えた、という知らせ
        elif stop == signal.SIGSTOP and thread not in seen:
            pass  # 新しいスレッドや子プロセスの、最初の停止
        else:
            deliver = stop
        seen.add(thread)
        libc.ptrace(PTRACE_SYSCALL, thread, None, ctypes.c_void_p(deliver))
    # 閉じずに終わったファイル（プロセスの終了で閉じたもの）は、終わった時点の大きさで記録する
    for key in list(reading):
        finish_read(key, os.stat(reading[key]["path"]).st_size if os.path.exists(reading[key]["path"]) else 0)
    return result | {"events": events}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--process-id-file", type=Path, required=True)
    parser.add_argument("--environment-file", type=Path, help="実験のプロセスに渡す環境変数（JSON）。無ければ、見張り役と同じ")
    parser.add_argument("--watch", action="append", required=True)
    parser.add_argument("--watch-read", action="append", default=[])
    parser.add_argument("--code", action="append", required=True)
    parser.add_argument("command", nargs="+")
    arguments = parser.parse_args()
    environment = json.loads(arguments.environment_file.read_text()) if arguments.environment_file else dict(os.environ)
    traced = trace(arguments.command, environment, {os.path.realpath(path) for path in arguments.watch},
                   [os.path.realpath(path) + os.sep for path in arguments.code], arguments.process_id_file,
                   {os.path.realpath(path) for path in arguments.watch_read})
    arguments.output.write_text(json.dumps(traced, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sys.exit(traced["exitStatus"])
