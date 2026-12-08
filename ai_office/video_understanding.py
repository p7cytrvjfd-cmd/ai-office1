"""Bounded local MP4 measurement and rights-scoped evidence storage."""
import argparse
from array import array
from contextlib import closing, nullcontext
import hashlib
import json
import math
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time

from .skills import canonical, digest, text_ok

MAX_BYTES=64*1024*1024
MAX_SECONDS=60
FPS=4
WIDTH,HEIGHT=64,36
PIXELS=WIDTH*HEIGHT
AUDIO_RATE=8000
WINDOW=AUDIO_RATE//2
CUT_THRESHOLD=.25
PROTOCOL="ordo.video.measurement.v1"
RIGHTS=("owned_media","licensed_media")
# Accept local MP4/MOV only, no playlist/URL demuxing or external references.
INPUT=("-protocol_whitelist","file","-f","mov","-enable_drefs","0","-use_absolute_path","0")


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS video_measurements(
            source_id TEXT NOT NULL, item_key TEXT NOT NULL,
            media_sha256 TEXT NOT NULL, media_bytes INTEGER NOT NULL,
            rights TEXT NOT NULL, authorization_note TEXT NOT NULL,
            report TEXT NOT NULL, report_sha256 TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            PRIMARY KEY(source_id,item_key),
            FOREIGN KEY(source_id,item_key) REFERENCES social_items(source_id,item_key) ON DELETE CASCADE);
    """)


def _run(exe,args,timeout):
    return subprocess.run([exe,*args],check=True,capture_output=True,timeout=timeout).stdout


def _snapshot(path,target):
    path=Path(path)
    if path.suffix.lower() not in (".mp4",".mov") or not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Local regular MP4/MOV file required")
    with path.open("rb") as src:
        data=src.read(MAX_BYTES+1)
    if not 0<len(data)<=MAX_BYTES:
        raise ValueError("Input must be within 64 MiB")
    target.write_bytes(data)
    return hashlib.sha256(data).hexdigest(),len(data)


def _probe(path,ffprobe):
    raw=_run(ffprobe,["-v","error",*INPUT,"-show_entries",
        "stream=codec_type,codec_name,width,height,avg_frame_rate,duration:stream_disposition=attached_pic:format=duration",
        "-of","json","-i",str(path)],20)
    data=json.loads(raw)
    streams=data["streams"]
    videos=[s for s in streams if s.get("codec_type")=="video" and not s.get("disposition",{}).get("attached_pic")]
    if len(videos)!=1:
        raise ValueError("Exactly one moving video stream required")
    v=videos[0]
    duration=float(v.get("duration") or data["format"]["duration"])
    container_duration=float(data["format"]["duration"])
    width,height=v["width"],v["height"]
    if (not math.isfinite(duration) or not .5<=duration<=MAX_SECONDS or
            not math.isfinite(container_duration) or not .5<=container_duration<=MAX_SECONDS or
            type(width) is not int or type(height) is not int or not 1<=width<=4096 or
            not 1<=height<=4096 or width*height>4096*2160):
        raise ValueError("Video duration or dimensions exceed pilot limits")
    audio=[s for s in streams if s.get("codec_type")=="audio"]
    return {"duration_ms":round(duration*1000),"width":width,"height":height,
            "codec":v["codec_name"],"frame_rate":v.get("avg_frame_rate"),
            "audio_present":bool(audio)}


def visual_timeline(raw):
    if not isinstance(raw,bytes) or not raw or len(raw)%PIXELS or len(raw)>FPS*MAX_SECONDS*PIXELS:
        raise ValueError("Invalid bounded frame sequence")
    samples=[]
    previous=None
    for i in range(0,len(raw),PIXELS):
        frame=raw[i:i+PIXELS]
        change=None if previous is None else sum(abs(a-b) for a,b in zip(previous,frame))/(PIXELS*255)
        samples.append({"ms":i//PIXELS*1000//FPS,
                        "mean_luma":round(sum(frame)/(PIXELS*255),4),
                        "change":None if change is None else round(change,4),
                        "transition_candidate":change is not None and change>=CUT_THRESHOLD})
        previous=frame
    return samples


def audio_timeline(raw):
    if len(raw)%2 or len(raw)>MAX_SECONDS*AUDIO_RATE*2:
        raise ValueError("Invalid bounded PCM sequence")
    values=array("h")
    values.frombytes(raw)
    if sys.byteorder!="little":
        values.byteswap()
    result=[]
    for start in range(0,len(values),WINDOW):
        chunk=values[start:start+WINDOW]
        rms=math.sqrt(sum(x*x for x in chunk)/len(chunk))/32768
        result.append({"ms":start*1000//AUDIO_RATE,"samples":len(chunk),
                       "rms_dbfs":round(20*math.log10(rms),2) if rms else None})
    return result


def analyze(path,*,ffmpeg="ffmpeg",ffprobe="ffprobe"):
    """No network or model calls. Raw video, sampled pixels and PCM are not retained."""
    with tempfile.TemporaryDirectory(prefix="ordo-video-") as tmp:
        target=Path(tmp)/"input.mp4"
        sha,size=_snapshot(path,target)
        meta=_probe(target,ffprobe)
        prefix=["-hide_banner","-nostdin","-v","error","-xerror","-threads","1",
                "-filter_threads","1",*INPUT,"-i",str(target)]
        raw=_run(ffmpeg,[*prefix,"-map","0:V:0","-an","-sn","-dn","-t",str(MAX_SECONDS),
                         "-vf",f"fps={FPS}:start_time=0,scale={WIDTH}:{HEIGHT},format=gray",
                         "-frames:v",str(FPS*MAX_SECONDS),"-threads","1","-c:v","rawvideo","-f","rawvideo","-"],90)
        visual=visual_timeline(raw)
        if abs(len(visual)/FPS-meta["duration_ms"]/1000)>.75:
            raise ValueError("Decoded frame coverage disagrees with probed duration")
        audio=[]
        if meta["audio_present"]:
            pcm=_run(ffmpeg,[*prefix,"-map","0:a:0","-vn","-sn","-dn","-t",str(MAX_SECONDS),
                             "-ac","1","-ar",str(AUDIO_RATE),"-c:a","pcm_s16le","-f","s16le","-"],90)
            if not pcm:
                raise ValueError("Audio stream could not be measured")
            audio=audio_timeline(pcm)
        cuts=[s["ms"] for s in visual if s["transition_candidate"]]
        report={"protocol":PROTOCOL,"metadata":meta,"sample_fps":FPS,
                "transition_threshold":CUT_THRESHOLD,"visual_samples":visual,"audio_windows":audio,
                "transition_candidates_ms":cuts,"opening":{"window_ms":min(3000,meta["duration_ms"]),
                    "transition_candidates":sum(t<min(3000,meta["duration_ms"]) for t in cuts)},
                "transitions_per_minute":round(len(cuts)*60000/meta["duration_ms"],2),
                "semantic_analysis":None,"transcript":None,"music_beats":None}
        return {"media_sha256":sha,"media_bytes":size,"report":report,"report_sha256":digest(report)}


class VideoUnderstanding:
    def __init__(self,company):
        self.company,self.db=company,company.db

    def _allowed(self,project,source,item):
        s=self.db.execute("SELECT project_id,state,expires FROM social_sources WHERE id=?",(source,)).fetchone()
        if not s or s["project_id"]!=project:
            raise KeyError(source)
        if s["state"]!="active" or s["expires"]<=int(time.time()):
            raise ValueError("Source inactive or expired")
        if not self.db.execute("SELECT 1 FROM social_items WHERE source_id=? AND item_key=?",(source,item)).fetchone():
            raise KeyError(item)

    def measure(self,actor,project,source,item,path,*,rights,authorization_note,allow_local_analysis=False,
                ffmpeg="ffmpeg",ffprobe="ffprobe"):
        if actor!="owner" or allow_local_analysis is not True:
            raise PermissionError("Explicit owner authorization for local analysis required")
        if rights not in RIGHTS or not text_ok(authorization_note,1000):
            raise ValueError("Separate permission for media analysis required")
        with self.company._transaction():
            self._allowed(project,source,item)
            if self.db.execute("SELECT 1 FROM video_measurements WHERE source_id=? AND item_key=?",(source,item)).fetchone():
                raise ValueError("Measurement already exists; no silent replacement")
            if self.db.execute("SELECT count(*) FROM video_measurements WHERE source_id=?",(source,)).fetchone()[0]>=100:
                raise ValueError("Source video measurement limit")
        result=analyze(path,ffmpeg=ffmpeg,ffprobe=ffprobe)
        with self.company._transaction():
            self._allowed(project,source,item)
            if self.db.execute("SELECT 1 FROM video_measurements WHERE source_id=? AND item_key=?",(source,item)).fetchone():
                raise ValueError("Concurrent measurement already exists")
            if self.db.execute("SELECT count(*) FROM video_measurements WHERE source_id=?",(source,)).fetchone()[0]>=100:
                raise ValueError("Source video measurement limit")
            self.db.execute("""
                INSERT INTO video_measurements VALUES(?,?,?,?,?,?,?,?,?)
            """,(source,item,result["media_sha256"],result["media_bytes"],rights,authorization_note.strip(),
                 canonical(result["report"]),result["report_sha256"],int(time.time())))
        return result

    def overview(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            entries=[]
            rows=self.db.execute("""
                SELECT v.*,s.name AS source_name,s.platform FROM video_measurements v JOIN social_sources s ON s.id=v.source_id
                WHERE s.project_id=? AND s.state='active' AND s.expires>? ORDER BY v.created_at DESC,v.source_id,v.item_key LIMIT 100
            """,(project,int(time.time())))
            for r in rows:
                entry={k:r[k] for k in ("source_id","source_name","platform","item_key","media_sha256","media_bytes",
                                        "rights","report_sha256","created_at")}
                try:
                    report=json.loads(r["report"])
                    if digest(report)!=r["report_sha256"] or report["protocol"]!=PROTOCOL:
                        raise ValueError("Invalid report")
                    entry.update(state="measured",report=report)
                except (ValueError,KeyError,TypeError):
                    entry.update(state="invalid_evidence",report=None)
                entries.append(entry)
            return {"project":project,"measurements":entries,"limit":100,"origin":"local_signal_measurements"}

    def remove(self,actor,project,source,item):
        if actor!="owner":
            raise PermissionError("Owner required")
        with self.company._transaction():
            s=self.db.execute("SELECT project_id FROM social_sources WHERE id=?",(source,)).fetchone()
            if not s or s["project_id"]!=project:
                raise KeyError(source)
            if not self.db.execute("DELETE FROM video_measurements WHERE source_id=? AND item_key=?",(source,item)).rowcount:
                raise KeyError(item)


def main():
    from .core import CompanyOS
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("measure","remove","status"):
        p=sub.add_parser(name)
        p.add_argument("--project",required=True)
        if name!="status":
            p.add_argument("--source",required=True)
            p.add_argument("--item",required=True)
        if name=="measure":
            p.add_argument("--file",required=True)
            p.add_argument("--rights",choices=RIGHTS,required=True)
            p.add_argument("--authorization-note",required=True)
            p.add_argument("--allow-local-analysis",action="store_true",required=True)
    args=parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        engine=VideoUnderstanding(company)
        if args.command=="measure":
            result=engine.measure("owner",args.project,args.source,args.item,args.file,rights=args.rights,
                                  authorization_note=args.authorization_note,allow_local_analysis=args.allow_local_analysis)
        elif args.command=="remove":
            engine.remove("owner",args.project,args.source,args.item)
            result={"removed":args.item}
        else:
            result=engine.overview("owner",args.project)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
