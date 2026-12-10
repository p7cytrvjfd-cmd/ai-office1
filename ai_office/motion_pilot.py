"""Compile original motion pilots; register text DAGs and preview video API requests."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

BASE="https://openrouter.ai/api/v1"
MODEL="alibaba/happywan"


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
        separators=(",",":"),allow_nan=False).encode()).hexdigest()


def validate(plan):
    if (plan["protocol"],plan["model"],plan["resolution"],plan["aspect_ratio"],plan["fps"],
            plan["generate_audio"])!=("ordo.motion.pilot.v1",MODEL,"480p","16:9",24,False):
        raise ValueError("Unexpected pilot settings")
    if len(plan["films"])!=2:
        raise ValueError("Two films required")
    ids=set()
    for f in plan["films"]:
        fid=f["id"]
        if not re.fullmatch(r"[a-z0-9-]{1,48}",fid) or fid in ids or len(f["shots"])!=5:
            raise ValueError("Invalid film structure")
        ids.add(fid)
        for i,s in enumerate(f["shots"]):
            if (s["id"],s["start_s"],s["duration"],s["first_frame"],s["last_frame"],s["depends_on"],
                    s["method"],s["text_layer"])!=(f"{fid}-{i+1}",6*i,6,f"{fid}/K{i}.png",
                    f"{fid}/K{i+1}.png",f"{fid}-{i}" if i else None,
                    "image_to_video_both_frames","deterministic_compositor"):
                raise ValueError("Broken timeline or boundary chain")
            if i and s["start_pose"]!=f["shots"][i-1]["end_pose"]:
                raise ValueError("Boundary pose mismatch")
            for key in ("start_pose","end_pose","motion"):
                if not isinstance(s[key],str) or not 1<=len(s[key].strip())<=1000:
                    raise ValueError("Invalid shot description")
        for key in ("title","identity","purpose"):
            if not isinstance(f[key],str) or not 1<=len(f[key].strip())<=500:
                raise ValueError("Invalid film brief")
    return plan


def load(path):
    with Path(path).open("rb") as stream:
        raw=stream.read(65537)
    if len(raw)>65536:
        raise ValueError("Manifest exceeds limit")
    return validate(json.loads(raw))


def register(company,project,plan):
    from .batch import BatchProduction
    validate(plan)
    batches=BatchProduction(company)
    result=[]
    for f in plan["films"]:
        brief=(f["title"]+": "+f["purpose"]+"\nIdentity: "+f["identity"]+
               "\n30s, 5 contiguous 6s shots; persistent shared boundaries, original geometry. "
               "Deterministic titles, no generated text, no fake metrics. "
               "Prepare exact camera and keyframe storyboard, silent animatic before paid calls. "
               "Use motion pilot manifest as editorial contract. ")
        brief+="\n".join(s["id"]+": "+s["motion"] for s in f["shots"])
        ident=batches.create("owner",project,"motion-pilot:"+digest(plan)+":"+f["id"],brief,1)
        result.append(batches.status("owner",ident))
    return result


def approved_url(value):
    parts=urlsplit(value)
    if (parts.scheme!="https" or not parts.hostname or parts.username or parts.password
            or parts.fragment or len(value)>2048):
        raise ValueError("Use an approved directly accessible HTTPS image URL")
    return value


def request(plan,shot_id,first,last):
    validate(plan)
    for f in plan["films"]:
        for s in f["shots"]:
            if s["id"]==shot_id:
                first,last=approved_url(first),approved_url(last)
                if first==last:
                    raise ValueError("Distinct first and last frame URLs required for these shots")
                body={"model":plan["model"],"duration":s["duration"],"resolution":plan["resolution"],
                      "aspect_ratio":plan["aspect_ratio"],"generate_audio":False,
                      "prompt":("Original ORDO film. "+f["identity"]+" Start: "+s["start_pose"]+
                                ". End: "+s["end_pose"]+". Motion: "+s["motion"]+
                                " Maintain the same identity and camera continuity. No text, logos, "
                                "abrupt cuts, arbitrary particles or unrelated objects."),
                      "frame_images":[{"type":"image_url","image_url":{"url":url},"frame_type":role}
                                      for url,role in ((first,"first_frame"),(last,"last_frame"))]}
                return {"shot":shot_id,"manifest_sha256":digest(plan),"request_sha256":digest(body),
                        "request":body,"state":"preview_only_not_submitted"}
    raise KeyError(shot_id)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("Unexpected catalog redirect")


def catalog():
    key=os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise ValueError("Set OPENROUTER_API_KEY locally; do not paste into chat")
    req=Request(BASE+"/videos/models",headers={"Authorization":"Bearer "+key})
    with build_opener(NoRedirect()).open(req,timeout=30) as res:
        raw=res.read(4000001)
    if len(raw)>4000000:
        raise ValueError("Catalog response exceeds limit")
    data=json.loads(raw)
    matches=[m for m in data["data"] if m.get("id")==MODEL]
    if not matches:
        raise ValueError("Exact model not present in live catalog; no substitution")
    return matches


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    for name in ("plan","register","request","catalog"):
        q=sub.add_parser(name)
        if name!="catalog":
            q.add_argument("--manifest",required=True)
        if name=="register":
            q.add_argument("--db",required=True)
            q.add_argument("--project",required=True)
        elif name=="request":
            for k in ("shot","first","last"):
                q.add_argument("--"+k,required=True)
    a=p.parse_args()
    if a.cmd=="catalog":
        result=catalog()
    else:
        plan=load(a.manifest)
        if a.cmd=="plan":
            result={"manifest_sha256":digest(plan),"plan":plan}
        elif a.cmd=="request":
            result=request(plan,a.shot,a.first,a.last)
        else:
            from .core import CompanyOS
            with closing(CompanyOS(a.db)) as c:
                result=register(c,a.project,plan)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
