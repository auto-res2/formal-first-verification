"""実験の環境の Python で動かす。入出力の検証のために、実験コードの関数を、決めた入力で呼び、出力を並べる。

使い方: <実験の Python> mapping_driver.py '<確かめの宣言と、入力の並びの JSON>'
"""
import importlib
import json
import sys

import numpy

check = json.loads(sys.argv[1])
module, name = check["function"].rsplit(".", 1)
function = getattr(importlib.import_module(module), name)
outputs = []
for inputs in check["cases"]:
    arguments = [numpy.array(values, dtype=argument["numpy_type"]) for values, argument in zip(inputs, check["arguments"])]
    # 小数は、桁を落とさない書き方（repr）で残す
    outputs.append(repr(float(function(*arguments))))
print(json.dumps(outputs))
