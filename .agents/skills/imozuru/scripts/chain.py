#!/usr/bin/env python3
"""論文の引用を前へ・後ろへたどる（OpenAlex）。

Bates 1989 の footnote chasing（後ろへ）と citation searching（前へ）を道具でやる。
引用をたどると、その分野の言葉を知らなくても次の論文に行ける（Bates 1989 L301-302）。

OpenAlex は1日 1,000 回まで無料の枠（x-ratelimit-limit-usd 0.1）。プリペイドの残高が
0 なら枠を超えても止まるだけで課金されない。API キーや支払いの登録はしない。
contexts だけは Semantic Scholar も引く。キーなしでも使えるが、全員で共有の枠なので
混んでいると 429 が返る。そのときは少し待って引き直す。

使い方:
    chain.py find  <DOI か題名>          … 論文を特定して ID を出す（題名なら候補5件）
    chain.py refs  <ID か DOI> [-n 20]    … 後ろへ: その論文が引いている文献
    chain.py cites <ID か DOI> [-n 20]    … 前へ: その論文を引いている文献（被引用の多い順）
    chain.py contexts <ID か DOI> [-n 20] … 前へ・文脈つき: 引いている論文と、引いている文そのもの
                                            （Semantic Scholar。支持か反論かは、文を読んで決める）
    chain.py related <ID か DOI> [-n 20]  … 近くを眺める: OpenAlex が主題の近さで選んだ論文（10本前後）
    chain.py author <著者名か著者ID> [-n 20] … 著者で追う: その人の論文（被引用の多い順）
                                            名前なら「# 別の候補」の行に同名の別人の ID も出す
出力: 1行1本、タブ区切り（年 被引用数 ID 題名 DOI 無料PDF）
contexts の出力: 1行1本（年 被引用数 DOI 題名 影響大 意図）、その下に「タブ > 引いている文」。
    DOI はそのまま refs・cites・contexts に渡せる。DOI が空なら題名を find に渡す。
    並びは、影響の大きい引用（isInfluential）が先で、その中で被引用の多い順。
    Semantic Scholar は1回で先頭の1000本しか返さない。この並びはその中での順で、
    それより古い引用は見ていない（見出しに断りが出る）
"""

import http.client
import json
import re
import sys
import urllib.parse
import urllib.request

API = "https://api.openalex.org"
S2 = "https://api.semanticscholar.org/graph/v1"
# OpenAlex の work ID（W と数字だけ）。「Weak …」のような題名と取り違えないよう、形で見分ける
WORK_ID = re.compile(r"W\d+")
AUTHOR_ID = re.compile(r"A\d+")
FIELDS = "id,display_name,publication_year,cited_by_count,doi,best_oa_location"
# contexts で Semantic Scholar に頼む欄。引いている論文の題名などと、引いている文・意図・影響の大きさ
S2_FIELDS = "title,year,externalIds,citationCount,contexts,intents,isInfluential"
# contexts で1回に見る本数（Semantic Scholar の limit の上限）。試した範囲では新しい論文から並んでいた。
# 1000本で応答は 600 KB ほど
S2_LIMIT = 1000
# 1本の論文から出す、引いている文の数の上限。同じ論文を何度も引く文で出力が埋まらないように
MAX_CTX = 3
# API の応答の大きさの上限。200本の一覧でも数百 KB に収まる。
MAX_BYTES = 20_000_000
# 1回に出す本数の上限。OpenAlex の per-page の上限と同じ。
MAX_N = 200


class _SameOrigin(urllib.request.HTTPRedirectHandler):
    """転送は、問い合わせた API と同じ場所（https で同じホスト）の中だけたどる。

    素の urlopen は転送の先をどこへでもたどるので、応答が 127.0.0.1 へ転送すると、
    手元のサービスの中身を読んでしまう（2026-10-20 の2回目のレビュー）。転送の本体は読まずに閉じる。
    OpenAlex から Semantic Scholar へのような、API どうしの転送もたどらない。
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        fp.close()
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if (new.scheme, new.netloc) != ("https", old.netloc):
            raise ValueError(f"API の外への転送はたどらない: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameOrigin)


def get(path: str, base: str = API, **params) -> dict:
    url = f"{base}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "imozuru (mailto omitted)"})
    with _OPENER.open(req, timeout=60) as res:
        body = res.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError(f"応答が {MAX_BYTES:,} バイトを超える")
    return json.loads(body)


def clean(s: object) -> str:
    """API の値を1行の出力に入れる形にする。タブ・改行の仲間・制御文字は空白にする。

    題名や著者名は論文の著者や登録者が書く。タブや改行が残ると列や行が増え、エージェントが表を読み違える。
    端末を操る ESC の並びも、ここで消す。
    文字の向きを変える制御文字（U+202E など）と幅の無い空白も消す。題名の一部を逆向きに見せたり、
    見た目が同じで中身の違う文字列を作ったりできる。ZWJ・ZWNJ は絵文字や一部の文字で要るので残す。
    値が無い（None）ときは空にする。「None」と出すと、エージェントがそれを ID や題名として次に打つ。
    """
    if s is None:
        return ""
    return re.sub(r"[\s\x00-\x1f\x7f-\x9f  \u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff]+", " ", str(s)).strip()


def author_line(a: dict, aid: str) -> str:
    """著者1人を「名前 ID 所属 論文数」の1行にする。"""
    inst = ", ".join(clean(i.get("display_name") or "") for i in a.get("last_known_institutions") or [])
    return f"{clean(a.get('display_name') or '')} {aid} {inst} 論文{clean(a.get('works_count'))}本"


def search_title(key: str, select: str = FIELDS) -> list[dict]:
    """題名だけを対象に探し、被引用の多い順に5件返す。

    全文検索（search=）は解説記事や重複の記録が上に来て、Kuhlthau 1991 の本体が
    5位以内に出なかった。題名に絞って被引用順に並べると本体が1位に来た。
    題名に著者名を混ぜると外れるので、題名の語だけを渡す。

    登録された題名が副題抜きのことがある（Marchionini 2006 は "Exploratory search"
    だけ）。全部の語では0件になるので、0件なら前半の3語で引き直す。
    """
    words = key.replace(",", " ").replace(":", " ").split()
    if not words:  # 空の条件で問い合わせると、題名を絞らない検索になる
        return []
    # 3語以下なら前半の3語は全部と同じ。同じ問い合わせを2回送って枠を使わない
    for terms in (words, words[:3]) if len(words) > 3 else (words,):
        hits = get("/works", filter="title.search:" + " ".join(terms),
                   sort="cited_by_count:desc", **{"per-page": 5}, select=select)["results"]
        if hits:
            return hits
    return []


def is_doi(key: str) -> bool:
    return key.startswith("10.") or "doi.org/" in key


def doi_path(raw: str) -> str:
    """DOI か doi.org の URL を、API の道筋に入れる形（符号化済み）にする。

    利用者の値も OpenAlex の応答の値も道筋に入る。「?」や「../」を含む値で問い合わせの形を変えられないよう、
    「10.」で始まるかと「.」「..」の区切りを確かめてから符号化する。
    doi.org の URL は % で符号化済みなので、一度戻してから符号化する（二重にすると %28 が %2528 になる）。
    """
    doi = urllib.parse.unquote(raw.split("doi.org/")[-1]) if "doi.org/" in raw else raw
    if not doi.startswith("10.") or any(part in {".", ".."} for part in doi.split("/")):
        raise SystemExit(f"DOI の形ではない（「10.」で始まらないか、「.」「..」の区切りがある）: {clean(raw) or 'なし'}")
    return urllib.parse.quote(doi, safe="/")


def resolve(key: str, select: str = FIELDS) -> dict:
    """DOI・OpenAlex ID・題名のどれからでも論文を1本引く。題名なら被引用の最も多い1本。

    ID は形を確かめてから道筋に入れる。DOI は doi_path() を通す。
    """
    if WORK_ID.fullmatch(key) or "openalex.org/" in key:
        wid = key.rstrip("/").rsplit("/", 1)[-1]
        if not WORK_ID.fullmatch(wid):
            raise SystemExit(f"OpenAlex の ID の形ではない: {clean(key)}")
        return get(f"/works/{wid}", select=select)
    if is_doi(key):
        return get(f"/works/doi:{doi_path(key)}", select=select)
    hits = search_title(key, select)
    if not hits:
        raise SystemExit(f"見つからない: {clean(key)}")
    return hits[0]


def work_id(w: dict) -> str:
    """OpenAlex の記録の work ID を返す。応答の ID も次の問い合わせに入るので、形を確かめてから使う。"""
    wid = (w.get("id") or "").rsplit("/", 1)[-1]
    if not WORK_ID.fullmatch(wid):
        raise SystemExit(f"応答の ID の形がおかしい: {clean(wid)}")
    return wid


def with_contexts(rows: list) -> list[dict]:
    """引いている文が取れた引用だけを残し、影響の大きい引用を先に、被引用の多い順に並べる。"""
    have = [r for r in rows if isinstance(r, dict) and isinstance(r.get("contexts"), list) and r["contexts"]]
    have.sort(key=lambda r: (not r.get("isInfluential"),
                             -((r.get("citingPaper") or {}).get("citationCount") or 0)))
    return have


def row(w: dict) -> str:
    """1本を1行に。どの値も clean() を通す。"""
    oa = (w.get("best_oa_location") or {}).get("pdf_url") or ""
    wid = (w.get("id") or "").rsplit("/", 1)[-1]
    return "\t".join(clean(x) for x in (
        w.get("publication_year"), w.get("cited_by_count"), wid,
        (w.get("display_name") or "")[:120], w.get("doi") or "", oa))


def main() -> int:
    args = sys.argv[1:]
    n = 20
    if "-n" in args:
        i = args.index("-n")
        value = args[i + 1] if i + 1 < len(args) else ""
        # isdigit() は「²」も数字と見なすので、ASCII の数字だけを通す
        if not re.fullmatch(r"[0-9]+", value) or not 1 <= int(value) <= MAX_N:
            print(f"-n には 1〜{MAX_N} の数を書く", file=sys.stderr)
            return 2
        n = int(value)
        del args[i:i + 2]
    if len(args) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    cmd, key = args[0], " ".join(args[1:])

    if cmd == "find":
        # 題名のときは候補を全部見せる。どれが本体かを読み手が確かめられるように。
        hits = [resolve(key)] if WORK_ID.fullmatch(key) or key.startswith("10.") or "/" in key else search_title(key)
        if not hits:
            print(f"候補なし: {clean(key)}（DOI で引き直すか、題名の語を減らす）")
        for w in hits:
            print(row(w))
    elif cmd in ("refs", "cites"):
        wid = work_id(resolve(key))
        flt = f"cited_by:{wid}" if cmd == "refs" else f"cites:{wid}"
        res = get("/works", filter=flt, sort="cited_by_count:desc",
                  **{"per-page": n}, select=FIELDS)
        print(f"# {cmd} {wid} 全{clean(res['meta']['count'])}本中 上位{len(res['results'])}本")
        for w in res["results"]:
            print(row(w))
    elif cmd == "contexts":
        # 支持か反論かの分類はしない。引いている文を原文のまま並べ、読む人が決める。
        # DOI を渡されたら OpenAlex を通さずに引く（OpenAlex の枠を使わず、別の DOI に取り違えない）
        if is_doi(key):
            doi = doi_path(key)
        else:
            d = resolve(key).get("doi")
            if not d:
                raise SystemExit("OpenAlex にこの論文の DOI が記録されていないので、contexts では引けない")
            doi = doi_path(d)
        res = get(f"/paper/DOI:{doi}/citations", base=S2, fields=S2_FIELDS, limit=S2_LIMIT)
        rows = res.get("data") or []
        have = with_contexts(rows)
        seen = (f"先頭の{len(rows)}本だけを調べた（全部ではない。試した範囲では新しい引用から並ぶ）"
                if res.get("next") is not None else f"全{len(rows)}本を調べた")
        print(f"# contexts {clean(urllib.parse.unquote(doi))} {seen}。引いている文が取れた{len(have)}本のうち、"
              f"上位{len(have[:n])}本（影響大が先、被引用の多い順）")
        for r in have[:n]:
            p = r.get("citingPaper") or {}
            print("\t".join(clean(x) for x in (
                p.get("year"), p.get("citationCount"), (p.get("externalIds") or {}).get("DOI"),
                (p.get("title") or "")[:120], "影響大" if r.get("isInfluential") else "",
                " ".join(clean(i) for i in r.get("intents") or []))))
            cs = r["contexts"]
            for c in cs[:MAX_CTX]:
                print("\t> " + clean(c)[:500])
            if len(cs) > MAX_CTX:
                print(f"\t> …ほか{len(cs) - MAX_CTX}文")
    elif cmd == "related":
        w = resolve(key, select="id,related_works")
        wid = work_id(w)
        ids = [u.rsplit("/", 1)[-1] for u in w.get("related_works") or [] if isinstance(u, str)]
        if not all(WORK_ID.fullmatch(i) for i in ids):
            raise SystemExit(f"応答の ID の形がおかしい: {clean(' '.join(ids))}")
        if not ids:
            print(f"# related {wid} 0本（OpenAlex に近い論文の記録が無い。検索役で同じ号・同じ一覧を眺める）")
            return 0
        # 「|」でつなげる ID は OpenAlex では 100 個まで。全部を引いてから被引用の多い順に n 本
        res = get("/works", filter="openalex:" + "|".join(ids[:100]), sort="cited_by_count:desc",
                  **{"per-page": n}, select=FIELDS)
        print(f"# related {wid} OpenAlex が主題の近さで選んだ{len(ids)}本中 上位{len(res['results'])}本（被引用の多い順）")
        for w in res["results"]:
            print(row(w))
    elif cmd == "author":
        # 著者 ID（A と数字）ならその人を直接引く。名前なら検索の1位を使い、ほかの候補も並べる。
        # 名前だけでは同姓同名を見分けられないので、別人だったら候補の ID で引き直せるようにする
        if AUTHOR_ID.fullmatch(key):
            hits = [get(f"/authors/{key}")]
        else:
            hits = get("/authors", search=key, **{"per-page": 5})["results"]
        if not hits:
            raise SystemExit(f"著者が見つからない: {clean(key)}")
        ids = [(a.get("id") or "").rsplit("/", 1)[-1] for a in hits]
        if not all(AUTHOR_ID.fullmatch(i) for i in ids):
            raise SystemExit(f"応答の著者 ID の形がおかしい: {clean(' '.join(ids))}")
        a, aid = hits[0], ids[0]
        print(f"# author {author_line(a, aid)}")
        for other, oid in zip(hits[1:], ids[1:]):
            print(f"# 別の候補 {author_line(other, oid)}（この人なら chain.py author {oid}）")
        res = get("/works", filter=f"author.id:{aid}", sort="cited_by_count:desc",
                  **{"per-page": n}, select=FIELDS)
        for w in res["results"]:
            print(row(w))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    # 接続の失敗・HTTP のエラー・途中で切れた応答・壊れた JSON を1行で返す
    except (OSError, ValueError, http.client.HTTPException) as e:
        print(f"取れなかった: {type(e).__name__}: {clean(e)}", file=sys.stderr)
        sys.exit(1)
