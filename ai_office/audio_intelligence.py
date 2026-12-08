"""Local audio energy measurements and explicitly imported timestamped transcripts."""
import argparse
from array import array
from contextlib import closing, nullcontext
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import tempfile
import time

from .skills import canonical,digest,text_ok
from .video_understanding import VideoUnderstanding,_snapshot,_probe,_run,INPUT,PROTOCOL

RATE=16000
WINDOW=RATE//10
MAX_BYTES=RATE*60*2
QUIET_DB=-40
RISE_DB=12
VERSION="ordo.audio.energy.v1"


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS audio_measurements(
            source_id TEXT NOT NULL,item_key TEXT NOT NULL,
            media_sha256 TEXT NOT NULL,measurement_sha256 TEXT NOT NULL,
            report TEXT NOT NULL,report_sha256 TEXT NOT NULL,created_at INTEGER NOT NULL,
            PRIMARY KEY(source_id,item_key),
            FOREIGN KEY(source_id,item_key) REFERENCES video_measurements(source_id,item_key) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS speech_transcripts(
            source_id TEXT NOT NULL,item_key TEXT NOT NULL,
            media_sha256 TEXT NOT NULL,measurement_sha256 TEXT NOT NULL,
            report TEXT NOT NULL,report_sha256 TEXT NOT NULL,created_at INTEGER NOT NULL,
            PRIMARY KEY(source_id,item_key),
            FOREIGN KEY(source_id,item_key) REFERENCES video_measurements(source_id,item_key) ON DELETE CASCADE);
    """)


def energy(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_BYTES or len(raw)%2:
        raise ValueError("Bounded nonempty mono PCM required")
    vals=array("h")
    vals.frombytes(raw)
    if sys.byteorder!="little":
        vals.byteswap()
    windows=[]
    for i in range(0,len(vals),WINDOW):
        chunk=vals[i:i+WINDOW]
        rms=math.sqrt(sum(x*x for x in chunk)/len(chunk))/32768
        peak=max(abs(x) for x in chunk)/32768
        windows.append({"start_ms":i*1000//RATE,"end_ms":(i+len(chunk))*1000//RATE,
                        "rms_dbfs":round(20*math.log10(rms),2) if rms else None,
                        "peak_dbfs":round(20*math.log10(peak),2) if peak else None})
    # Quiet runs of >=300 ms, not speech/silence detection. Zero digital amplitude uses null.
    quiet=[]
    begin=None
    for w in windows:
        is_quiet=w["rms_dbfs"] is None or w["rms_dbfs"]<=QUIET_DB
        if is_quiet and begin is None:
            begin=w["start_ms"]
        if not is_quiet and begin is not None:
            if w["start_ms"]-begin>=300:
                quiet.append([begin,w["start_ms"]])
            begin=None
    if begin is not None and windows[-1]["end_ms"]-begin>=300:
        quiet.append([begin,windows[-1]["end_ms"]])
    rises=[]
    for a,b in zip(windows,windows[1:]):
        # Floor used for differences only. Ignore low-energy rises.
        x=a["rms_dbfs"] if a["rms_dbfs"] is not None else -96
        y=b["rms_dbfs"] if b["rms_dbfs"] is not None else -96
        if y>=-30 and y-max(-96,x)>=RISE_DB:
            rises.append(b["start_ms"])
    return {"protocol":VERSION,"sample_rate":RATE,"window_ms":100,"audio_duration_ms":len(vals)*1000//RATE,
            "pcm_sha256":hashlib.sha256(raw).hexdigest(),"windows":windows,
            "quiet_threshold_dbfs":QUIET_DB,"quiet_intervals_ms":quiet,
            "rise_threshold_db":RISE_DB,"energy_rise_candidates_ms":rises,
            "speech_detected":None,"bpm":None,"origin":"decoded_audio_origin"}


def measure_file(path,media_sha256,duration_ms,*,ffmpeg="ffmpeg",ffprobe="ffprobe"):
    with tempfile.TemporaryDirectory(prefix="ordo-audio-") as tmp:
        local=Path(tmp)/"input.mp4"
        sha,_=_snapshot(path,local)
        if sha!=media_sha256:
            raise ValueError("Media bytes differ from measurement")
        meta=_probe(local,ffprobe)
        if meta["duration_ms"]!=duration_ms or not meta["audio_present"]:
            raise ValueError("Matching clip with audio required")
        raw=_run(ffmpeg,["-hide_banner","-nostdin","-v","error","-xerror","-threads","1",
                         *INPUT,"-i",str(local),"-map","0:a:0","-vn","-sn","-dn","-t","60",
                         "-ac","1","-ar",str(RATE),"-c:a","pcm_s16le","-f","s16le","-"],90)
        return energy(raw)


def transcript(data,media_sha256,duration_ms):
    if not isinstance(data,dict) or set(data)!={"media_sha256","language","origin","segments"}:
        raise ValueError("Exact transcript fields required")
    if data["media_sha256"]!=media_sha256:
        raise ValueError("Transcript media binding mismatch")
    if data["origin"] not in ("operator_transcript","local_asr_export"):
        raise ValueError("Explicit imported transcript origin required")
    if not isinstance(data["language"],str) or not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8}){0,3}|und",data["language"]):
        raise ValueError("Language tag required")
    rows=data["segments"]
    if not isinstance(rows,list) or not 1<=len(rows)<=120:
        raise ValueError("Supply 1–120 timestamped segments")
    end=0
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"start_ms","end_ms","text"}:
            raise ValueError("Exact segment fields required")
        a,b=row["start_ms"],row["end_ms"]
        if type(a) is not int or type(b) is not int or not end<=a<b<=duration_ms or not text_ok(row["text"],600):
            raise ValueError("Ordered, nonoverlapping, in-range segments required")
        end=b
    if len(canonical(data).encode())>24000:
        raise ValueError("Transcript exceeds 24 KB")
    return data


class AudioIntelligence:
    def __init__(self,company):
        self.company,self.db=company,company.db

    def _context(self,project,source,item):
        VideoUnderstanding(self.company)._allowed(project,source,item)
        m=self.db.execute("SELECT * FROM video_measurements WHERE source_id=? AND item_key=?",(source,item)).fetchone()
        if not m:
            raise ValueError("Measured video required")
        report=json.loads(m["report"])
        if digest(report)!=m["report_sha256"] or report["protocol"]!=PROTOCOL:
            raise ValueError("Measurement evidence changed")
        meta=report["metadata"]
        if meta.get("audio_present") is not True:
            raise ValueError("Video has no recorded audio stream")
        return m,meta["duration_ms"]

    def _insert(self,table,m,report):
        # Table is selected by trusted code, never supplied by user.
        if self.db.execute(f"SELECT 1 FROM {table} WHERE source_id=? AND item_key=?",(m["source_id"],m["item_key"])).fetchone():
            raise ValueError("Existing report; explicit removal required")
        self.db.execute(f"INSERT INTO {table} VALUES(?,?,?,?,?,?,?)",
                        (m["source_id"],m["item_key"],m["media_sha256"],m["report_sha256"],
                         canonical(report),digest(report),int(time.time())))
        return {"report":report,"report_sha256":digest(report)}

    def measure(self,actor,project,source,item,path,*,allow_local_analysis=False,ffmpeg="ffmpeg",ffprobe="ffprobe"):
        if actor!="owner" or allow_local_analysis is not True:
            raise PermissionError("Explicit owner local analysis permission required")
        with self.company._transaction():
            m,duration=self._context(project,source,item)
            if self.db.execute("SELECT 1 FROM audio_measurements WHERE source_id=? AND item_key=?",(source,item)).fetchone():
                raise ValueError("Existing audio report")
        report=measure_file(path,m["media_sha256"],duration,ffmpeg=ffmpeg,ffprobe=ffprobe)
        with self.company._transaction():
            current,_=self._context(project,source,item)
            if dict(current)!=dict(m):
                raise ValueError("Measurement changed")
            return self._insert("audio_measurements",m,report)

    def import_transcript(self,actor,project,source,item,data,*,authorization_note,allow_transcript_storage=False):
        if actor!="owner" or allow_transcript_storage is not True:
            raise PermissionError("Explicit owner transcript storage permission required")
        if not text_ok(authorization_note,1000):
            raise ValueError("Separate transcript permission reference required")
        with self.company._transaction():
            m,duration=self._context(project,source,item)
            payload={"transcript":transcript(data,m["media_sha256"],duration),
                     "authorization_note":authorization_note.strip(),"verification":"operator_supplied_unverified"}
            return self._insert("speech_transcripts",m,payload)

    def remove(self,actor,project,source,item,kind):
        if actor!="owner":
            raise PermissionError("Owner required")
        table={"audio":"audio_measurements","transcript":"speech_transcripts"}.get(kind)
        if not table:
            raise ValueError("Select audio or transcript")
        with self.company._transaction():
            self._context(project,source,item)
            if not self.db.execute(f"DELETE FROM {table} WHERE source_id=? AND item_key=?",(source,item)).rowcount:
                raise KeyError(item)

    def overview(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            output={}
            for key,table in (("audio","audio_measurements"),("transcripts","speech_transcripts")):
                rows=[]
                for r in self.db.execute(f"""
                    SELECT a.* FROM {table} a JOIN social_sources s ON s.id=a.source_id
                    WHERE s.project_id=? AND s.state='active' AND s.expires>?
                    ORDER BY a.created_at DESC,a.source_id,a.item_key LIMIT 100
                """,(project,int(time.time()))):
                    entry={k:r[k] for k in ("source_id","item_key","report_sha256","created_at")}
                    try:
                        m,duration=self._context(project,r["source_id"],r["item_key"])
                        report=json.loads(r["report"])
                        if (r["media_sha256"],r["measurement_sha256"])!=(m["media_sha256"],m["report_sha256"]) or digest(report)!=r["report_sha256"]:
                            raise ValueError("Evidence changed")
                        if key=="transcripts":
                            transcript(report["transcript"],m["media_sha256"],duration)
                            # Permission notes stay in the registry, not the dashboard.
                            report={"transcript":report["transcript"],"verification":"operator_supplied_unverified"}
                        elif report["protocol"]!=VERSION:
                            raise ValueError("Unexpected audio protocol")
                        entry.update(state="measured" if key=="audio" else "imported_unverified",report=report)
                    except (ValueError,KeyError,TypeError):
                        entry.update(state="invalid_evidence",report=None)
                    rows.append(entry)
                output[key]=rows
            return {"project":project,**output,"limit":100}


def main():
    from .core import CompanyOS
    from .social_intelligence import read_rows
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True)
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("measure","import-transcript","remove","status"):
        q=sub.add_parser(name)
        q.add_argument("--project",required=True)
        if name!="status":
            q.add_argument("--source",required=True)
            q.add_argument("--item",required=True)
        if name in ("measure","import-transcript"):
            q.add_argument("--file",required=True)
        if name=="measure":
            q.add_argument("--allow-local-analysis",action="store_true",required=True)
        elif name=="import-transcript":
            q.add_argument("--authorization-note",required=True)
            q.add_argument("--allow-transcript-storage",action="store_true",required=True)
        elif name=="remove":
            q.add_argument("--kind",choices=("audio","transcript"),required=True)
    a=p.parse_args()
    with closing(CompanyOS(a.db)) as company:
        engine=AudioIntelligence(company)
        if a.command=="measure":
            result=engine.measure("owner",a.project,a.source,a.item,a.file,allow_local_analysis=a.allow_local_analysis)
        elif a.command=="import-transcript":
            result=engine.import_transcript("owner",a.project,a.source,a.item,read_rows(a.file),
                    authorization_note=a.authorization_note,allow_transcript_storage=a.allow_transcript_storage)
        elif a.command=="remove":
            engine.remove("owner",a.project,a.source,a.item,a.kind)
            result={"removed":a.kind}
        else:
            result=engine.overview("owner",a.project)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
