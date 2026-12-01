from formal_first_verification.verifiers.specification import read_checks


def test_read_checks_reads_only_lines_with_the_password():
    output = """Specifications.lean:9:0: info: SPECIFICATION_CHECK abc Specifications.loadSpec built=true outside=[] library=[Specifications.Library.numpy.load]
info: SPECIFICATION_CHECK abc Specifications.brokenSpec built=false
info: SPECIFICATION_CHECK abc Specifications.ownSymbolSpec built=true outside=[Specifications.ownSymbol] library=[]
info: SPECIFICATION_CHECK other loadSpec built=true outside=[] library=[]"""
    assert read_checks(output, "abc") == {
        "loadSpec": {"built": True, "outside": [], "library": ["numpy.load"]},
        "brokenSpec": {"built": False, "outside": [], "library": []},
        "ownSymbolSpec": {"built": True, "outside": ["Specifications.ownSymbol"], "library": []},
    }
