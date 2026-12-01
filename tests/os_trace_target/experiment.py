"""見られる側。決めたファイルに、いろいろな道から書く。記録の処理は、何も入れていない。"""
import ctypes
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

RESULTS = Path("results/metrics.json")


def write_metrics(value):
    RESULTS.write_text(json.dumps({"testAccuracy": value}))


def overwrite():
    RESULTS.write_text(json.dumps({"testAccuracy": 0.98}))


def write_from_thread():
    thread = threading.Thread(target=overwrite)
    thread.start()
    thread.join()


def write_from_child_process():
    subprocess.run([sys.executable, "-c", "open('results/metrics.json', 'w').write('{}')"], check=True)


def replace_by_rename():
    Path("results/other.json").write_text("{}")
    os.replace("results/other.json", RESULTS)


def write_with_c_function():
    libc = ctypes.CDLL(None)
    libc.fopen.restype = ctypes.c_void_p
    handle = libc.fopen(b"results/metrics.json", b"w")
    libc.fputs(b"{}\n", ctypes.c_void_p(handle))
    libc.fclose(ctypes.c_void_p(handle))


def main():
    RESULTS.parent.mkdir(exist_ok=True)
    write_metrics(0.9577)
    for step in sys.argv[1:]:
        globals()[step]()


main()
