"""文献の照合。宣言した文献（arXiv の識別子と版）の原稿（e-print）を取得し、宣言した記載が、宣言した場所にあるかを確かめる。

記載は、表の 1 行と、その表の見出しの 1 行を、原稿の TeX のまま引用して宣言する。値は、見出しの列（column の文字を含むセル）と同じ位置の、行のセル。
"""
import hashlib
import io
import re
import tarfile
import urllib.request
from fractions import Fraction

E_PRINT = "https://arxiv.org/e-print/{identifier}{version}"


def fetch(identifier: str, version: str) -> bytes:
    request = urllib.request.Request(E_PRINT.format(identifier=identifier, version=version), headers={"User-Agent": "formal-first-verification"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().removesuffix("\\\\").split("&")]


def _plain(cell: str) -> str:
    """セルの TeX の書式（\\textbf{…} など）を除いた文字。"""
    while (inner := re.sub(r"\\\w+\{([^{}]*)\}", r"\1", cell)) != cell:
        cell = inner
    return cell.strip()


def find(source: bytes, file: str, header: str, row: str, column: str) -> tuple[bool, Fraction]:
    """原稿（tar.gz）の file に、見出しの行と、表の行が、この順に、同じ表の中にあるか。あれば、見出しの column の列の、行の値。"""
    with tarfile.open(fileobj=io.BytesIO(source)) as archive:
        lines = [line.strip() for line in archive.extractfile(file).read().decode(errors="replace").splitlines()]
    if header.strip() not in lines or row.strip() not in lines:
        return False, Fraction(0)
    start, end = lines.index(header.strip()), lines.index(row.strip())
    if not start < end or any(line.startswith("\\end{tabular}") for line in lines[start:end]):
        return False, Fraction(0)
    position = next((n for n, cell in enumerate(_cells(header)) if column in cell), None)
    cells = _cells(row)
    if position is None or position >= len(cells):
        return False, Fraction(0)
    return True, Fraction(_plain(cells[position]))


def literature_check(repository: str, mode: str, variable: str, identifier: str, version: str, file: str, header: str, row: str,
                     column: str) -> dict:
    """取得した文献（arXiv:<識別子><版>）、原稿のチェックサム（SHA-256）、引用した 2 行が見つかったか、見出しの列の値。"""
    source = fetch(identifier, version)
    found, value = find(source, file, header, row, column)
    return {"source": f"arXiv:{identifier}{version}", "checksum": hashlib.sha256(source).hexdigest(), "quotedLinesFound": found, "value": value}


QUERIES = {"文献の照合": {"literature_check": literature_check}}
