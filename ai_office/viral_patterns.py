"""Descriptive within-source comparisons; never a causal or virality prediction."""
import argparse
from collections import Counter,defaultdict
from contextlib import closing,nullcontext
from fractions import Fraction
import json
import math
from statistics import median
import time

from .skills import digest
from .social_intelligence import SocialIntelligence,DAY,MAX_ITEMS
from .video_understanding import PROTOCOL
from .audio_intelligence import VERSION as AUDIO_PROTOCOL

PROTOCOL_ID="ordo.media.patterns.v1"
MIN_GROUP=5
MIN_COHORT=12
FEATURES={
    "short_duration":{"label":"Duration <= 15 s","test":"Compare original <=15 s and >15 s edits."},
    "opening_transitions":{"label":"At least 2 transition candidates in first 3 s","test":"Compare original openings with 0–1 versus at least 2 candidate transitions."},
    "quiet_audio":{"label":"At least 20% of decoded audio in quiet intervals","test":"Compare original audio designs with and without extended low-energy intervals."},
    "energy_rises":{"label":"At least 12 energy-rise candidates per minute","test":"Compare original audio designs with lower and higher measured energy-rise density."},
}


def _int(v,low,high):
    if type(v) is not int or not low<=v<=high:
        raise ValueError("Invalid integer")
    return v


def _bucket(value,bounds):
    for a,b in zip(bounds,bounds[1:]):
        if a<=value<b:
            return f"{a}-{b}"
    return f"{bounds[-1]}+"


def _video(row):
    report=json.loads(row["report"])
    if digest(report)!=row["report_sha256"] or report["protocol"]!=PROTOCOL:
        raise ValueError("Invalid video evidence")
    duration=_int(report["metadata"]["duration_ms"],500,60000)
    cuts=report["transition_candidates_ms"]
    if not isinstance(cuts,list) or len(cuts)>240 or any(type(t) is not int or not 0<=t<duration or t%250 for t in cuts) or cuts!=sorted(set(cuts)):
        raise ValueError("Invalid transitions")
    opening=sum(t<min(duration,3000) for t in cuts)
    if report["opening"]!={"window_ms":min(duration,3000),"transition_candidates":opening}:
        raise ValueError("Opening mismatch")
    return duration,{"short_duration":duration<=15000,"opening_transitions":opening>=2}


def _audio(row,video):
    report=json.loads(row["report"])
    if (row["media_sha256"],row["measurement_sha256"])!=(video["media_sha256"],video["report_sha256"]) or digest(report)!=row["report_sha256"] or report["protocol"]!=AUDIO_PROTOCOL:
        raise ValueError("Invalid audio evidence")
    duration=_int(report["audio_duration_ms"],1,60000)
    quiet=report["quiet_intervals_ms"]
    rises=report["energy_rise_candidates_ms"]
    if not isinstance(quiet,list) or not isinstance(rises,list) or len(quiet)>600 or len(rises)>600:
        raise ValueError("Invalid audio intervals")
    end=total=0
    for pair in quiet:
        if not isinstance(pair,list) or len(pair)!=2:
            raise ValueError("Invalid quiet interval")
        a,b=pair
        if type(a) is not int or type(b) is not int or not end<=a<b<=duration or b-a<300:
            raise ValueError("Invalid quiet interval")
        total+=b-a
        end=b
    if any(type(t) is not int or not 0<t<duration or t%100 for t in rises) or rises!=sorted(set(rises)):
        raise ValueError("Invalid energy rises")
    return {"quiet_audio":total*5>=duration,"energy_rises":len(rises)*60000>=12*duration}


def _growth(row):
    return Fraction(row["delta_views"]*3600,row["interval_seconds"])


def compare(rows,feature):
    yes=[r for r in rows if r["features"].get(feature) is True]
    no=[r for r in rows if r["features"].get(feature) is False]
    result={"feature":feature,"label":FEATURES[feature]["label"],"yes_count":len(yes),"no_count":len(no),
            "unknown_count":len(rows)-len(yes)-len(no),"yes_median":None,"no_median":None,
            "difference":None,"state":"insufficient_evidence","hypothesis":None}
    if len(yes)<MIN_GROUP or len(no)<MIN_GROUP or len(yes)+len(no)<MIN_COHORT:
        return result
    a,b=median([_growth(r) for r in yes]),median([_growth(r) for r in no])
    result.update(yes_median=round(float(a),3),no_median=round(float(b),3),
                  difference=round(float(a-b),3),state="descriptive_comparison")
    if a!=b:
        result["hypothesis"]={"direction":"with_feature" if a>b else "without_feature",
                              "test":FEATURES[feature]["test"],
                              "status":"unvalidated_experiment_proposal"}
    return result


class ViralPatterns:
    def __init__(self,company):
        self.company,self.db=company,company.db

    def _source(self,source,now):
        db=self.db
        social=SocialIntelligence(self.company)._measure(source,now,limit=MAX_ITEMS)
        measured=social["ranking"]
        exclusions=Counter()
        # Count identical bytes even when one of the registered copies lacks valid analytics.
        videos={r["item_key"]:r for r in db.execute("SELECT * FROM video_measurements WHERE source_id=?",(source["id"],))}
        duplicates=Counter(v["media_sha256"] for v in videos.values())
        audios={r["item_key"]:r for r in db.execute("SELECT * FROM audio_measurements WHERE source_id=?",(source["id"],))}
        cohorts=defaultdict(list)
        for row in measured:
            if now-row["observed"]>DAY:
                exclusions["latest_older_than_24h"]+=1
                continue
            video=videos.get(row["item_key"])
            if not video:
                exclusions["no_video_measurement"]+=1
                continue
            if duplicates[video["media_sha256"]]>1:
                exclusions["duplicate_media"]+=1
                continue
            try:
                duration,features=_video(video)
            except (ValueError,TypeError,KeyError):
                exclusions["invalid_video"]+=1
                continue
            audio=audios.get(row["item_key"])
            audio_digest=None
            if audio:
                try:
                    features.update(_audio(audio,video))
                    audio_digest=audio["report_sha256"]
                except (ValueError,TypeError,KeyError):
                    pass
            # Age at start of growth interval; compare broad age and interval bands.
            age=row["observed"]-row["interval_seconds"]-row["published"]
            group=(_bucket(age,[0,DAY,3*DAY,7*DAY]),_bucket(row["interval_seconds"],[3600,21600,DAY]))
            cohorts[group].append({"item_key":row["item_key"],"media_sha256":video["media_sha256"],
                "delta_views":row["delta_views"],"interval_seconds":row["interval_seconds"],
                "growth_per_hour":row["growth_per_hour"],"observed":row["observed"],"age_at_start_seconds":age,
                "features":features,"evidence":{"observations":row["evidence"],"video":video["report_sha256"],
                "audio":audio_digest}})
        groups=[]
        for (age,interval),rows in sorted(cohorts.items()):
            rows.sort(key=lambda r:r["item_key"])
            groups.append({"age_band_seconds":age,"interval_band_seconds":interval,"count":len(rows),
                           "evidence_sha256":digest(rows),"rows":rows,
                           "comparisons":[compare(rows,f) for f in FEATURES]})
        return {"source_id":source["id"],"name":source["name"],"platform":source["platform"],
                "niche":source["niche"],"view_definition":source["view_definition"],
                "items":social["items"],"growth_measured":social["measured"],
                "included":sum(len(r) for r in cohorts.values()),"exclusions":dict(exclusions),
                "cohorts":groups}

    def overview(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            now=int(time.time())
            sources=[self._source(r,now) for r in self.db.execute("""
                SELECT * FROM social_sources WHERE project_id=? AND state='active' AND expires>?
                ORDER BY id
            """,(project,now))]
            return {"project":project,"protocol":PROTOCOL_ID,"as_of":now,"sources":sources,
                    "minimum_per_group":MIN_GROUP,"minimum_known_per_cohort":MIN_COHORT,
                    "origin":"descriptive_observational_comparison",
                    "limitations":["No causal or virality prediction","No exposure normalization",
                    "Source-local broad age and interval bands only","No statistical significance claim",
                    "Selection and platform confounding remain","Unreviewed semantic and transcript text excluded"]}


def main():
    from .core import CompanyOS
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True)
    p.add_argument("--project",required=True)
    a=p.parse_args()
    with closing(CompanyOS(a.db)) as c:
        print(json.dumps(ViralPatterns(c).overview("owner",a.project),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
