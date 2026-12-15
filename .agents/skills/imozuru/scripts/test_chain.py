"""chain.py の、通信しない部分を確かめる。`python3 test_chain.py` で走り、通れば ok を出す。"""
import pathlib
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # python3 -I でも隣の chain.py を読む
import chain

if not __debug__:  # python3 -O では assert が消え、何も確かめずに ok を出してしまう
    raise SystemExit("-O を付けずに走らせる")


def raises(exc, f, *a) -> bool:
    try:
        f(*a)
    except exc:
        return True
    return False


# DOI は doi.org の URL からも取り出し、API の道筋に入る形にする
assert chain.doi_path("https://doi.org/10.1162/tacl_a_00638") == "10.1162/tacl_a_00638"
assert chain.doi_path("https://doi.org/10.1000/a%20b?x") == "10.1000/a%20b%3Fx"
assert chain.doi_path("10.1000/x?y") == "10.1000/x%3Fy"
# DOI が無い、「10.」で始まらない、「..」の区切りがあるものは引かない
assert raises(SystemExit, chain.doi_path, "")
assert raises(SystemExit, chain.doi_path, "https://doi.org/foo")
assert raises(SystemExit, chain.doi_path, "https://doi.org/10.1/../../x")

# 値が無いときは「None」と出さない
assert chain.clean(None) == "" and chain.clean(0) == "0"

# 引いている文が無い引用と、形の違う行は落とし、影響大を先に、そのあと被引用の多い順
rows = [
    {"contexts": [], "isInfluential": True, "citingPaper": {"paperId": "empty", "citationCount": 999}},
    {"contexts": ["a"], "isInfluential": False, "citingPaper": {"paperId": "many", "citationCount": 50}},
    {"contexts": ["b"], "isInfluential": True, "citingPaper": {"paperId": "infl", "citationCount": 1}},
    {"contexts": ["c"], "isInfluential": False, "citingPaper": {"paperId": "few", "citationCount": None}},
    {"contexts": "not a list", "citingPaper": {"paperId": "odd"}},
    None,
]
assert [r["citingPaper"]["paperId"] for r in chain.with_contexts(rows)] == ["infl", "many", "few"]


# 転送は、問い合わせた API と同じホストの https の中だけたどる
class Fp:
    def close(self):
        pass


def redirect(src: str, dst: str):
    return chain._SameOrigin().redirect_request(urllib.request.Request(src), Fp(), 302, "", {}, dst)


assert redirect(chain.S2 + "/paper/x", chain.S2 + "/paper/y") is not None
assert redirect(chain.API + "/works/W1", chain.API + "/works/W2") is not None
assert raises(ValueError, redirect, chain.S2 + "/paper/x", chain.API + "/works/W1")
assert raises(ValueError, redirect, chain.API + "/works/W1", chain.S2 + "/paper/x")
assert raises(ValueError, redirect, chain.API + "/works/W1", "http://api.openalex.org/works/W2")
assert raises(ValueError, redirect, chain.S2 + "/paper/x", "https://127.0.0.1/")
print("ok")
