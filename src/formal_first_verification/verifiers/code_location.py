"""コードの場所の検査。仕様 S の振る舞いが指すファイルと関数が、宣言した commit にあるかを見る。

ファイルは、宣言した commit のものを GitHub から読む。関数は、実行せずに、構文木で、ファイルの一番上の段から探す。
"""
import subprocess

from . import code_reading, specification, types


def code_location_check(repository: str, mode: str, variable: str, specification_name: str) -> bool:
    """仕様の振る舞いが指すファイルが、宣言した commit にあり、その一番上の段に、指した関数があるか。

    振る舞いを Lean で読めない、ファイルが無い、Python として読めない、関数が無いときは、無いとする。"""
    if "error" in specification.behaviors()[specification_name]:
        return False
    try:
        code, source = types.declared_code(repository, specification_name)
        return code_reading.read_code(source, code["path"], code["name"]) is not None
    except SyntaxError:
        return False
    except subprocess.CalledProcessError as error:
        # GitHub に届かないとき（通信、権限）は、無いとはせず、値を取れないままにする
        if "HTTP 404" not in error.stderr:
            raise
        return False


QUERIES = {"コードの場所の検査": {"code_location_check": code_location_check}}
