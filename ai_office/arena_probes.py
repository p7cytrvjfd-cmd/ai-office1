"""Local checks of exported traces. Never execute submissions or infer aesthetic quality."""
import argparse
import json
from math import hypot, isfinite
from pathlib import Path

from .skills import digest


def number(value):
    return type(value) in (int, float) and -1e8 <= value <= 1e8 and isfinite(value)


def motion(data):
    """30 s / 24 fps. Track one visible landmark in output pixels across five shots."""
    if not isinstance(data, list) or len(data) != 720:
        raise ValueError("Expected 720 measured samples in presentation order")
    failures = []
    for i, row in enumerate(data):
        if (not isinstance(row, dict) or set(row) != {"i","shot","id","x","y"}
                or type(row["i"]) is not int or type(row["shot"]) is not int
                or not all(number(row[k]) for k in ("x","y"))
                or not isinstance(row["id"], str) or not row["id"].strip()):
            raise ValueError("Malformed track sample")
        if (row["i"],row["shot"]) != (i,i//144):
            failures.append([i,"timeline"])
        if row["id"] != data[0]["id"]:
            failures.append([i,"identity"])
        if not (0 <= row["x"] < 1920 and 0 <= row["y"] < 1080):
            failures.append([i,"offscreen"])
    def velocity(i):
        return tuple(data[i][k]-data[i-1][k] for k in ("x","y"))
    if max(hypot(r["x"]-data[0]["x"],r["y"]-data[0]["y"]) for r in data) < 240:
        failures.append([0,"insufficient_travel"])
    for i in range(144,720,144):
        for j in (i,i+1):
            ax,ay=velocity(j-1)
            bx,by=velocity(j)
            if hypot(bx-ax,by-ay)>2:
                failures.append([j,"velocity_step"])
    return failures


def atlas(data):
    """A fixed, controlled desktop replay with an open 180-neighbour inspector."""
    if not isinstance(data, list) or len(data)!=4:
        raise ValueError("Expected four ordered map snapshots")
    failures=[]
    expected=("overview","selected","refresh","back")
    for i,r in enumerate(data):
        if (not isinstance(r,dict) or set(r)!={"stage","nodes","edges","selected","camera","neighbors"}
                or not isinstance(r["camera"],list) or len(r["camera"])!=3
                or not all(number(n) for n in r["camera"]) or r["camera"][2]<=0
                or type(r["nodes"]) is not int or type(r["edges"]) is not int
                or not isinstance(r["neighbors"],list) or len(r["neighbors"])>3000
                or any(type(n) is not int for n in r["neighbors"])):
            raise ValueError("Malformed map snapshot")
        focused=i in (1,2)
        if r["stage"]!=expected[i] or r["nodes"]!=3000 or r["edges"]!=(11985 if i<2 else 12000):
            failures.append([i,"snapshot"])
        if (focused and (type(r["selected"]) is not int or r["selected"]!=2307)) or (
                not focused and r["selected"] is not None):
            failures.append([i,"selection"])
        if sorted(r["neighbors"]) != (list(range(1,181)) if focused else []):
            failures.append([i,"neighbors"])
    for a,b in ((1,2),(0,3)):
        if any(abs(x-y)>epsilon for x,y,epsilon in zip(
                data[a]["camera"],data[b]["camera"],(1,1,0.001))):
            failures.append([b,"camera_drift"])
    if data[0]["camera"][2] >= data[1]["camera"][2]:
        failures.append([1,"zoom"])
    return failures


def verify(kind,data):
    failures={"motion":motion,"atlas":atlas}[kind](data)
    return {"protocol":"ordo.trace."+kind+".v1","source":"operator supplied",
            "trace_hash":digest(data),"passed":not failures,"failures":failures}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=("motion","atlas"))
    parser.add_argument("file",type=Path)
    args=parser.parse_args()
    if args.file.stat().st_size>1_000_000:
        parser.error("Trace larger than 1 MB")
    result=verify(args.kind,json.loads(args.file.read_text(encoding="utf8")))
    print(json.dumps(result))
    if not result["passed"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
