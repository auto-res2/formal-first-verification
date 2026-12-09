"""論文 6（SciGym の手法提案）の仕様 S。build_claims_scigym_v3.py が読む。

引用する研究（論文 5 ver2）の仕様 S と、プロンプトのひな形だけが違う。ほかは、そのまま使う。
"""
from scigym_specifications_v2 import (CODE_PATH, INVALID_SUBMISSION_ERROR, MAX_TOKENS, MODEL_NAME, SAMPLING, SEED,  # noqa: F401
                                      SPECIFICATION_LEAN, SPECIFICATION_PREAMBLE)
from scigym_specifications_v2 import PROMPT_TEMPLATE as CITED_PROMPT_TEMPLATE

PLACEHOLDER = "{partial_model}"
# 引用する研究のひな形の、答えの形の指示の後ろに、足す文（反応の要素に要る属性と子の要素、答えの形の例）
ANSWER_INSTRUCTION = "Answer with one SBML <listOfReactions> element, in the same SBML level and version as the model, inside a single ```xml code block.\n"
ADDED_TEXT = """Every reaction needs the attributes id, reversible and fast, a <listOfReactants> and/or a <listOfProducts>
whose <speciesReference> elements name species of the model, and a <kineticLaw> with a MathML <math> element.
Example of the answer format, for another model with species A and B and parameter k0:

```xml
<listOfReactions>
<reaction id="r0" reversible="false" fast="false"><listOfReactants><speciesReference species="A" stoichiometry="1" constant="true"/></listOfReactants><listOfProducts><speciesReference species="B" stoichiometry="1" constant="true"/></listOfProducts><kineticLaw><math xmlns="http://www.w3.org/1998/Math/MathML"><apply><times/><ci>k0</ci><ci>A</ci></apply></math></kineticLaw></reaction>
</listOfReactions>
```
"""
assert CITED_PROMPT_TEMPLATE.count(ANSWER_INSTRUCTION) == 1
PROMPT_TEMPLATE = CITED_PROMPT_TEMPLATE.replace(ANSWER_INSTRUCTION, ANSWER_INSTRUCTION + ADDED_TEXT)
