import urllib.request, json, time, re
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

CATS = {
 "official": (20, "OpenAI AnthropicAI GoogleDeepMind xai nvidia Microsoft Google Apple Tesla SpaceX NASA github vercel huggingface PerplexityAI MistralAI deepseek_ai GroqInc ElevenLabs runwayml MetaAI OpenRouterAI Replit cursor_ai WindsurfAI".split()),
 "founder": (20, "sama karpathy ylecun AndrewYNg demishassabis elonmusk satyanadella sundarpichai BillGates naval paulg GarryTan AravSrinivas AmjadMasad GuillermoRauch dhh ClementDelangue miramurati gdb fchollet hardmaru drfeifei JeffDean IlyaSutskever".split()),
 "indie": (20, "levelsio marckohlbrugge dannypostmaa tibo_maker coreyhaines mckaywrigley swyx simonw arvidkahl DagobertRenouf yongfook jonbuda michaelaubry dvassallo DanielPriestley AlexHormozi Codie_Sanchez gregisenberg SahilBloom JustinWelsh".split()),
 "deals": (15, "Wario64 Slickdeals CheapAssGamer dealnews BradDeals ThePointsGuy DoctorofCredit FrequentMiler OneMileataTime dansdeals bensbargains DealMoonOfficial couponfollow RetailMeNot KrazyCouponLady ClarkHoward".split()),
 "tech": (25, "newsycombinator TechCrunch TheVerge WIRED arstechnica ProductHunt ycombinator a16z Sequoia benthompson MIT_CSAIL StanfordHAI paperswithcode TheRundownAI rowancheung lexfridman hubermanlab rasbt svpino BinduReddy BinduReddyAI bindureddy erolwinther bindureddy2bindu bindureddyAI".split()),
}
# fix tech list duplicates/typos: replace tail with known tech accounts
CATS["tech"] = (25, "newsycombinator TechCrunch TheVerge WIRED arstechnica ProductHunt ycombinator a16z Sequoia benthompson MIT_CSAIL StanfordHAI paperswithcode TheRundownAI rowancheung lexfridman hubermanlab rasbt svpino BinduReddy dotey op7418 virattt ai_for_success TheAIEdge".split())

UA={"User-Agent":"x-radar/1.0 (personal research)"}
NOW=int(time.time()); SINCE=NOW-24*3600

def get(url, timeout=25):
    req=urllib.request.Request(url,headers=UA)
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return r.status, r.read()

def fetch_account(handle):
    out={"handle":handle,"profile_ok":False,"followers":None,"name":None,"source":None,"posts":[],"error":None}
    # profile verify with retry
    for a in range(3):
        try:
            s,b=get(f"https://api.fxtwitter.com/2/profile/{handle}")
            u=json.loads(b).get("user") or {}
            out["profile_ok"]=True; out["followers"]=u.get("followers"); out["name"]=u.get("name")
            break
        except Exception as e:
            out["error"]=f"profile {e}"; time.sleep(1.5*(a+1))
    # statuses retry
    posts=None
    for a in range(3):
        try:
            s,b=get(f"https://api.fxtwitter.com/2/profile/{handle}/statuses?count=20")
            if s==204: posts=[]; break
            posts=json.loads(b).get("results") or []
            out["source"]="statuses"; break
        except Exception as e:
            out["error"]=f"statuses {e}"; time.sleep(2*(a+1))
    if posts is None:
        # media fallback
        for a in range(2):
            try:
                s,b=get(f"https://api.fxtwitter.com/2/profile/{handle}/media?count=20")
                posts=json.loads(b).get("results") or []
                out["source"]="media"; break
            except Exception as e:
                out["error"]=f"media {e}"; time.sleep(2)
    if posts is None:
        # RSS fallback (no metrics)
        for feed in ("feed.xml","media.xml"):
            try:
                s,b=get(f"https://fxtwitter.com/{handle}/{feed}?count=20")
                root=ET.fromstring(b); items=[]
                for it in root.iter("item"):
                    link=it.findtext("link") or ""
                    m=re.search(r"/status/(\d+)",link)
                    pub=it.findtext("pubDate") or ""
                    try: ts=int(parsedate_to_datetime(pub).timestamp())
                    except Exception: ts=0
                    desc=re.sub(r"<[^>]+>","",it.findtext("description") or "")
                    items.append({"id":m.group(1) if m else link,"url":f"https://x.com/{handle}/status/{m.group(1)}" if m else link,
                                  "text":desc.strip(),"created_timestamp":ts,"views":None,"bookmarks":None,"likes":None,"replying_to":None})
                posts=items; out["source"]=f"rss:{feed}"; break
            except Exception as e:
                out["error"]=f"rss {e}"
    if posts is None:
        posts=[]
    seen=set()
    for p in posts:
        if p.get("replying_to"): continue
        if p.get("reposted_by"): continue
        ts=p.get("created_timestamp") or 0
        if ts < SINCE: continue
        pid=str(p.get("id"))
        if pid in seen: continue
        seen.add(pid)
        text=(p.get("text") or "").strip()
        if not text: continue
        out["posts"].append({
            "id":pid,"url":p.get("url") or f"https://x.com/{handle}/status/{pid}",
            "text":text[:500],"ts":ts,"views":p.get("views"),"bookmarks":p.get("bookmarks"),
            "likes":p.get("likes"),"replies":p.get("replies"),"reposts":p.get("reposts"),
            "author":handle,"followers":out["followers"]})
    return out

def main():
    results={}
    for cat,(target,handles) in CATS.items():
        chosen=[]; tried=[]
        idx=0
        while len(chosen)<target and idx<len(handles):
            batch=handles[idx:idx+(target-len(chosen))+2]; idx+=len(batch)
            with ThreadPoolExecutor(max_workers=4) as ex:
                for h,res in zip(batch,ex.map(fetch_account,batch)):
                    tried.append(res)
                    if res["profile_ok"] and len(chosen)<target:
                        res["cat"]=cat; chosen.append(res)
                    print(cat,h,"profile",res["profile_ok"],"src",res["source"],"posts24h",len(res["posts"]),flush=True)
        results[cat]={"target":target,"chosen":chosen,"tried":len(tried),
                      "failed_handles":[t["handle"] for t in tried if not t["profile_ok"]]}
        print(cat,"chosen",len(chosen),"/",target,flush=True)
    allposts=[]
    for cat,v in results.items():
        for acc in v["chosen"]:
            for p in acc["posts"]:
                p["cat"]=cat
                if p["views"] and p["followers"]:
                    p["ratio"]=round(p["views"]/p["followers"],3)
                allposts.append(p)
    # dedupe by id and normalized text
    seen=set(); ded=[]
    for p in sorted(allposts,key=lambda x:-(x["views"] or 0)):
        k=p["id"]; t=re.sub(r"\W+","",p["text"].lower())[:120]
        if k in seen or t in seen: continue
        seen.add(k); seen.add(t); ded.append(p)
    summary={"fetched_at":datetime.now(timezone.utc).isoformat(),"since":SINCE,"now":NOW,
             "cats":{c:{"target":v["target"],"chosen":len(v["chosen"]),"tried":v["tried"],"failed":v["failed_handles"],
                        "sources":{s:sum(1 for a in v["chosen"] if a["source"]==s) for s in set(a["source"] for a in v["chosen"])},
                        "accounts":[{"handle":a["handle"],"followers":a["followers"],"source":a["source"],"posts":len(a["posts"])} for a in v["chosen"]]}
                     for c,v in results.items()},
             "total_posts_raw":len(allposts),"total_posts_dedup":len(ded),"posts":ded}
    with open("/home/hatch/workspace/x-radar/data.json","w") as f:
        json.dump(summary,f,ensure_ascii=False,indent=1)
    print("TOTAL",len(allposts),len(ded))
    for p in ded[:15]:
        print(p["views"],p["bookmarks"],p.get("ratio"),p["author"],p["text"][:90].replace("\n"," "))

if __name__=="__main__":
    main()
