"""
Real data run for "K12 B2B Sales".

posts   : data/real_posts.json (5 posts picked manually from LinkedIn search)
comments: Apify actor harvestapi/linkedin-post-comments (no login / cookies)
ranking : Groq LLM, people sent in batches, scored with a fixed rubric
output  : output/real_results.csv, output/real_results.json, output/real_summary.md

run:
  python real_run.py            -> use saved comments if present, else fetch from Apify, then rank
  python real_run.py --refresh  -> always fetch fresh comments from Apify
  python real_run.py --cached   -> only use data/real/raw_comments.json (no Apify call)
only standard library is used, so no pip install needed.
"""
import os, sys, json, csv, re, time, urllib.request, urllib.error
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
POSTS_FILE = os.path.join(HERE, "data", "real_posts.json")
RAW_FILE = os.path.join(HERE, "data", "real", "raw_comments.json")
OUT_DIR = os.path.join(HERE, "output")
ACTOR = "harvestapi~linkedin-post-comments"
BATCH = 12

LOW_SIGNAL = {"cfbr", "interested", "intrested", "intersted", "congrats", "congratulations", "great",
              "nice", "thanks", "thank you", "following", "commenting for better reach", "done", "applied"}


def load_env():
    env = {}
    p = os.path.join(HERE, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8-sig"):
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def http_json(url, data=None, headers=None, timeout=300):
    body = json.dumps(data).encode() if data is not None else None
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=h, method="POST" if body else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


# ---------- step 3: comments ----------

def fetch_comments(post_urls, token):
    url = f"https://api.apify.com/v2/acts/{ACTOR}/run-sync-get-dataset-items?token={token}"
    inp = {"posts": post_urls, "maxItems": 0, "scrapeReplies": True, "profileScraperMode": "short"}
    print(f"Apify se {len(post_urls)} posts ke comments la rahe hain (1-3 minute)...")
    items = http_json(url, inp, timeout=600)
    os.makedirs(os.path.dirname(RAW_FILE), exist_ok=True)
    with open(RAW_FILE, "w", encoding="utf-8") as f:
        json.dump({"fetched_at": datetime.now().isoformat(timespec="seconds"), "actor": ACTOR, "with_replies": True,
                   "items": items}, f, indent=1, ensure_ascii=False)
    print(f"  {len(items)} comments mile, save: {RAW_FILE}")
    return items


def extract_commenter(item):
    """only place that knows the actor's field names. new provider = change this one function."""
    a = item.get("actor") or item.get("author") or {}
    return {
        "name": a.get("name") or item.get("authorName"),
        "profile_url": a.get("linkedinUrl") or a.get("profileUrl") or item.get("authorProfileUrl"),
        "headline": a.get("position") or a.get("headline") or item.get("authorHeadline") or "",
        "comment": item.get("commentary") or item.get("text") or "",
        "post_id": str(item.get("postId") or ""),
        "comment_url": item.get("linkedinUrl") or "",
        "source_post": ((item.get("query") or {}).get("post") or "") if isinstance(item.get("query"), dict) else "",
    }


def norm_url(u):
    if not u:
        return None
    u = u.split("?")[0].split("#")[0].rstrip("/").lower()
    return u.replace("://in.linkedin.com", "://www.linkedin.com").replace("://linkedin.com", "://www.linkedin.com")


def post_for(c, posts):
    # best: the actor echoes back which input post this comment came from
    if c.get("source_post"):
        for p in posts:
            if norm_url(p["post_url"]) == norm_url(c["source_post"]):
                return p["post_url"]
    for p in posts:
        pid = re.search(r"(\d{19})", p["post_url"]).group(1)
        if c["post_id"] and pid in c["post_id"]:
            return p["post_url"]
        if pid in c["comment_url"]:
            return p["post_url"]
    return None


def is_low_signal(text):
    t = re.sub(r"[^a-z ]", " ", (text or "").lower()).strip()
    t = re.sub(r"\s+", " ", t)
    return (not t) or t in LOW_SIGNAL or len(t.split()) <= 2


def build_people(items, posts):
    people = {}
    skipped = 0
    for it in items:
        if not (it.get("actor") or it.get("author")):
            continue   # not a comment or reply record
        c = extract_commenter(it)
        key = norm_url(c["profile_url"])
        if not key:
            skipped += 1
            continue
        p = people.setdefault(key, {"name": c["name"], "profile_url": c["profile_url"].split("?")[0], "headline": c["headline"],
                                    "comments": [], "commented_on": []})
        if c["comment"]:
            p["comments"].append(c["comment"].strip())
        purl = post_for(c, posts)
        if purl and purl not in p["commented_on"]:
            p["commented_on"].append(purl)
    for p in people.values():
        p["low_signal_comment"] = all(is_low_signal(x) for x in p["comments"]) if p["comments"] else True
    if skipped:
        print(f"  {skipped} comments mein profile link nahi tha, chhod diye")
    return list(people.values())


# ---------- step 4-5: AI analysis + ranking ----------

RUBRIC = """You score LinkedIn commenters for EDXSO, a company that sells to schools (K12) through school-network outreach.
Target people: school/education consultants or advisors; former principals, school directors, owners, trustees;
education entrepreneurs and school network professionals; people working with multiple schools;
people with relationships with school decision-makers.
Not targets (score low): job seekers only asking for a job, recruiters with no school link, people outside education.

For EACH person return:
- id (same as input)
- role, organisation, location: from the headline only, null if not there
- indicators: list from [consultant, advisor, former principal, principal, director, owner, trustee, edu-entrepreneur, multiple schools, school decision-maker network, school sales, edtech] that the headline/comment actually supports
- score: 0-100 likely relevance for EDXSO outreach
- explanation: one short sentence why
- evidence: an EXACT phrase copied from that person's headline or comment that supports the score, or null
Rules: judge professional context and meaning, not just keywords. If low_signal_comment is true, do not raise the score because of the comment text.
Return only JSON: {"people": [ ... ]}"""


def llm_batch(batch, env):
    model = env.get("GROQ_MODEL") or "openai/gpt-oss-120b"
    data = [{"id": i, "headline": p["headline"], "comments": p["comments"][:3], "low_signal_comment": p["low_signal_comment"],
             "posts_commented": len(p["commented_on"])} for i, p in batch]
    body = {"model": model, "temperature": 0, "seed": 42, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": RUBRIC}, {"role": "user", "content": json.dumps(data, ensure_ascii=False)}]}
    for attempt in range(4):
        try:
            r = http_json("https://api.groq.com/openai/v1/chat/completions", body,
                          {"Authorization": "Bearer " + env["GROQ_API_KEY"], "User-Agent": "k12-influencer-finder"}, timeout=120)
            txt = r["choices"][0]["message"]["content"]
            txt = txt[txt.find("{"): txt.rfind("}") + 1]
            return {int(x["id"]): x for x in json.loads(txt).get("people", [])}
        except urllib.error.HTTPError as e:
            wait = 20 * (attempt + 1) if e.code == 429 else 5
            print(f"  Groq error {e.code}, {wait}s baad dobara...")
            time.sleep(wait)
        except Exception as e:
            print(f"  Groq response theek nahi aaya ({type(e).__name__}), dobara...")
            time.sleep(5)
    return {}


def rank(people, env):
    results = []
    idx = list(enumerate(people))
    for s in range(0, len(idx), BATCH):
        batch = idx[s:s + BATCH]
        print(f"  AI ranking: {s + 1}-{s + len(batch)} / {len(people)}")
        out = llm_batch(batch, env)
        for i, p in batch:
            a = out.get(i, {})
            score = a.get("score")
            try:
                score = float(score)
            except (TypeError, ValueError):
                score = None
            if score is not None and len(p["commented_on"]) > 1:
                score = min(score + 5, 100)          # small boost: engaged on more than one post
            ev = a.get("evidence")
            text = (p["headline"] + " " + " ".join(p["comments"])).lower()
            if ev and ev.lower() not in text:        # quote must really exist, else drop it
                ev = None
            results.append({**p, "role": a.get("role"), "organisation": a.get("organisation"), "location": a.get("location"),
                            "indicators": a.get("indicators") or [], "relevance_score": round(score, 1) if score is not None else None,
                            "explanation": a.get("explanation") or "AI did not return an explanation for this person",
                            "evidence": ev})
    results.sort(key=lambda r: (r["relevance_score"] is None, -(r["relevance_score"] or 0)))
    return results


# ---------- step 6: results ----------

def scrub(text, words):
    # remove person name / organisation from llm text before it goes in the public file
    if not text:
        return text
    for w in words:
        if w and len(w) > 2:
            text = re.sub(re.escape(w), "[hidden]", text, flags=re.I)
    return text


def make_public(posts_doc, results):
    # public version for the repo / live app: no names, no profile links, no headline, no comment text
    people = []
    for n, p in enumerate(results, 1):
        words = (p.get("name") or "").split() + [p.get("name"), p.get("organisation")]
        people.append({"name": "Commenter " + str(n), "role": scrub(p.get("role"), words),
                       "indicators": [scrub(i, words) for i in p["indicators"]], "relevance_score": p["relevance_score"],
                       "explanation": scrub(p["explanation"], words), "low_signal_comment": p["low_signal_comment"],
                       "commented_on": p["commented_on"]})
    pp = os.path.join(HERE, "data", "real_results_public.json")
    with open(pp, "w", encoding="utf-8") as f:
        json.dump({"phrase": posts_doc["phrase"], "data_source": "real LinkedIn data (names and profile links hidden)",
                   "posts": posts_doc["posts"], "people": people}, f, indent=2, ensure_ascii=False)
    print("  (public, naam hidden) " + pp)


def save(posts_doc, results):
    os.makedirs(OUT_DIR, exist_ok=True)
    jp = os.path.join(OUT_DIR, "real_results.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump({"phrase": posts_doc["phrase"], "data_source": "real LinkedIn data: posts picked manually, comments via Apify actor " + ACTOR,
                   "posts": posts_doc["posts"], "people": results}, f, indent=2, ensure_ascii=False)
    cp = os.path.join(OUT_DIR, "real_results.csv")
    with open(cp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["rank", "name", "profile_url", "role", "organisation", "location", "indicators", "relevance_score",
                    "explanation", "evidence", "low_signal_comment", "commented_on_posts"])
        for r, p in enumerate(results, 1):
            w.writerow([r, p["name"], p["profile_url"], p["role"], p["organisation"], p["location"], "; ".join(p["indicators"]),
                        p["relevance_score"], p["explanation"], p["evidence"], p["low_signal_comment"], " | ".join(p["commented_on"])])
    print("  (website ke liye) " + jp)
    mp = os.path.join(OUT_DIR, "real_summary.md")
    with open(mp, "w", encoding="utf-8") as f:
        f.write(f"# K12 Influencer Finder - {posts_doc['phrase']}\n\n")
        f.write(f"Run: {datetime.now():%Y-%m-%d %H:%M} | Posts: {len(posts_doc['posts'])} | Unique commenters: {len(results)}\n\n")
        f.write("## Posts\n\n| # | Author | Date | Snippet | Link |\n|---|---|---|---|---|\n")
        for i, p in enumerate(posts_doc["posts"], 1):
            f.write(f"| {i} | {p['author']} | {p['date']} | {p['snippet'][:80]} | [post]({p['post_url']}) |\n")
        f.write("\n## Top 10 people\n\n| Rank | Name | Role | Score | Why | Evidence |\n|---|---|---|---|---|---|\n")
        for r, p in enumerate(results[:10], 1):
            f.write(f"| {r} | [{p['name']}]({p['profile_url']}) | {p['role'] or ''} | {p['relevance_score']} | {p['explanation']} | {p['evidence'] or ''} |\n")
    make_public(posts_doc, results)
    print("\nSave ho gaya:\n  " + cp + "\n  " + jp + "\n  " + mp)


def main():
    env = load_env()
    posts_doc = json.load(open(POSTS_FILE, encoding="utf-8"))
    posts = posts_doc["posts"]
    cache = json.load(open(RAW_FILE, encoding="utf-8")) if os.path.exists(RAW_FILE) else None
    use_cache = cache is not None and "--refresh" not in sys.argv and ((cache.get("with_replies") or cache.get("scrape_replies")) or "--cached" in sys.argv)
    if use_cache:
        items = cache["items"]
        print(f"Saved data use kar rahe hain ({cache.get('fetched_at')}): {len(items)} comments + replies")
    else:
        if not env.get("APIFY_TOKEN"):
            sys.exit(".env mein APIFY_TOKEN nahi mila")
        items = fetch_comments([p["post_url"] for p in posts], env["APIFY_TOKEN"])
    people = build_people(items, posts)
    print(f"{len(people)} alag log mile (duplicate hata ke)")
    for p in posts:
        n = sum(1 for x in people if p["post_url"] in x["commented_on"])
        print(f"  {n:3d} commenters <- {p['author']}: {p['snippet'][:50]}")
    if not env.get("GROQ_API_KEY"):
        sys.exit(".env mein GROQ_API_KEY nahi mila")
    results = rank(people, env)
    save(posts_doc, results)
    print("\nTop 5:")
    for r, p in enumerate(results[:5], 1):
        print(f"  {r}. {p['name']} ({p['relevance_score']}) - {p['explanation']}")


if __name__ == "__main__":
    main()
