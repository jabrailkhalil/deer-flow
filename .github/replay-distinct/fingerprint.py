"""Deterministic screening based on code only. No Replay import. No notebook execution."""
import subprocess, hashlib, io, json, keyword, re, sys, time, tokenize
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError

HERE=Path(__file__).resolve().parent
def digest(b):return hashlib.sha256(b).hexdigest()
def fetch(r):
    # Source data only. Fixed CDN host, public immutable commit and Git blob.
    assert re.fullmatch(r"[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+",r["repo"])
    assert re.fullmatch(r"[0-9a-f]{40}",r["commit"]) and re.fullmatch(r"[0-9a-f]{40}",r["blob"])
    assert r["path"].lower().endswith(".ipynb") and ".." not in r["path"].split("/")
    url="https://raw.githubusercontent.com/"+r["repo"]+"/"+r["commit"]+"/"+quote(r["path"])
    for attempt in range(5):
        try:
            with urlopen(Request(url,headers={"User-Agent":"NotebookReplay-file-validation"}),timeout=15) as stream:
                assert stream.url.startswith("https://raw.githubusercontent.com/")
                b=stream.read(360001)
            break
        except OSError as exc:
            if isinstance(exc,HTTPError) and exc.code==404 and not attempt and "/" in r["path"]:
                # Some old commits also store the same blob at the repository root.
                # This remains subject to byte-for-byte Git object verification.
                url="https://raw.githubusercontent.com/"+r["repo"]+"/"+r["commit"]+"/"+quote(r["path"].split("/")[-1])
                continue
            if attempt==4 or (isinstance(exc,HTTPError) and exc.code<500):
                req=subprocess.run(["gh","api","repos/"+r["repo"]+"/git/blobs/"+r["blob"],
                                    "-H","Accept: application/vnd.github.raw+json"],
                                   stdout=subprocess.PIPE,timeout=40)
                if req.returncode:raise
                b=req.stdout
                break
            time.sleep(2**attempt)
    if len(b)>360000 or hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()!=r["blob"]:
        raise ValueError("blob verification failed")
    if "sha256" in r and digest(b)!=r["sha256"]:raise ValueError("SHA-256 differs")
    return b

def sig(obj):return digest(json.dumps(obj,separators=(',',':'),ensure_ascii=True).encode())
def code(c):return "".join(c.get('source',''))
def norm_tokens(src):
    # Ignore comments, formatting, variable spellings and literal values.
    output=[];line=[];prev=None
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        s,t=tok.string,tok.type
        if t in (tokenize.NL,tokenize.COMMENT,tokenize.ENCODING,tokenize.ENDMARKER):continue
        if t==tokenize.NEWLINE:
            if line:output.append(tuple(line));line=[]
            continue
        if t==tokenize.NAME and not keyword.iskeyword(s) and prev!="." and not re.fullmatch(
             r"(?:confusion_matrix|classification_report|[a-z_]+_score|print|display|metrics|sklearn|fit|predict|plt|pd|np|sns)",s):
            s="id"
        if t==tokenize.STRING:s="str"
        if t==tokenize.NUMBER:s="num"
        if t in (tokenize.INDENT,tokenize.DEDENT):s="indent" if t==tokenize.INDENT else "dedent"
        line.append(s);prev=s
    if line:output.append(tuple(line))
    return output
def normalize(src):
    try:return norm_tokens(src)
    except (SyntaxError,ValueError,tokenize.TokenError,RecursionError):
        return [("text",re.sub(r"\s+","",x))for x in src.splitlines() if x.strip() and not x.lstrip().startswith("#")]
def fingerprint(data):
    doc=json.loads(data.decode("utf-8-sig"))
    cells=doc.get("cells") or [c for w in doc.get("worksheets",[]) for c in w.get("cells",[])]
    statements=[]
    for c in cells:
        if c.get("cell_type")!="code":continue
        source=code(c) or "".join(c.get('input',''))
        statements.extend(normalize(source))
    if not statements:raise ValueError("no-code")
    length=min(3,len(statements))
    shingles=sorted(set(sig(statements[j:j+length])[:24] for j in range(len(statements)-length+1)))
    return dict(shape=sig(statements),grams=shingles)
def main(task):
    items=json.loads((HERE/"candidates"/(task+".json")).read_bytes())
    summary=[]
    for item in items:
        try:
            data=fetch(item)
            fp=fingerprint(data)
            row=dict(sha256=digest(data),**fp)
        except (ValueError,TypeError,AttributeError,RecursionError,OSError)as e:
            row=dict(error=str(e)[:45] if isinstance(e,(ValueError,HTTPError))else type(e).__name__)
        summary.append(dict(blob=item["blob"],**row))
    Path(task+".json").write_text(json.dumps(summary,separators=(",",":")))
    print(task,len(items),sum("error"in t for t in summary))
if __name__=="__main__":main(sys.argv[1])
