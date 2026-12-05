import json, csv
import os
import re
from datetime import datetime

# keywords
indicator_words = {
    "consultant/advisor": ["consultant", "consulting", "advisor", "adviser", "mentor"],
    "former principal": ["former principal", "ex-principal", "ex principal", "retired principal"],
    "principal/head": ["principal", "headmaster", "head of school", "school leader"],
    "director": ["director"],
    "owner/founder": ["owner", "founder", "co-founder", "cofounder"],
    'trustee': ['trustee', 'board member', 'chairman'],
    "edu entrepreneur": ["edtech", "edu-entrepreneur", "education entrepreneur"],
    "multiple schools": ["schools", "group of schools", "school network", "school chain", "campuses"],
}

#target people types
targets = [
    "school education consultant or advisor who helps schools",
    "former principal, school director, school owner or trustee of a school",
    "education entrepreneur building products for K12 schools",
    "professional who works with many schools or a network or chain of schools",
    "person who has relationships with school principals and school management decision makers"
]

DEBUG = False


def load_test_data(path="data/test_dataset.json"):
    f = open(path, "r", encoding="utf-8")
    data = json.load(f)
    f.close()
    return data["posts"], data["comments"]


def load_manual_data(posts_file, comments_file):
    posts = []
    comments = []
    with open(posts_file, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            posts.append(row)
    with open(comments_file, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            comments.append(row)
    return posts, comments


def find_posts(posts, phrase, n=5):
    matched = []
    for p in posts:
        if phrase.lower() in p["text"].lower():
            matched.append(p)
    matched.sort(key=lambda x: datetime.strptime(x["date"], "%Y-%m-%d"), reverse=True)
    # print(matched)
    matched = matched[:n]

    result = []
    for p in matched:
        s = p["text"]
        if len(s) > 120:
            s = s[:120] + "..."
        result.append({"post_url": p["post_url"], "author": p["author"], "date": p["date"], "snippet": s})
    return result


def get_commenters(posts, comments):
    urls = [p["post_url"] for p in posts]

    people = {}
    for c in comments:
        if c["post_url"] not in urls:
            continue
        url = c["profile_url"].strip().rstrip("/")   # trailing slash se duplicate ban raha tha
        if url in people:
            if c["post_url"] not in people[url]["commented_on"]:
                people[url]["commented_on"].append(c["post_url"])
            people[url]["comments"].append(c.get("comment", ""))
        else:
            people[url] = {
                "name": c["name"],
                "profile_url": url,
                "headline": c.get("headline", ""),
                "location": c.get("location", ""),
                "commented_on": [c["post_url"]],
                "comments": [c.get("comment", "")]
            }
    if DEBUG: print(len(people), "people")
    return list(people.values())


def getRoleOrg(headline):
    first = headline.split("|")[0].strip()
    role = first
    org = ""
    if " at " in first:
        role = first.split(" at ")[0].strip()
        org = first.split(" at ")[1].strip()
    elif "," in first:
        role, org = first.split(",", 1)
        role = role.strip(); org = org.strip()
    # TODO handle "Founder - xyz" type headlines
    return role, org


def find_indicators(text):
    text = text.lower()
    found = []
    for k in indicator_words:
        for w in indicator_words[k]:
            if w in text:
                found.append(k)
                break
    if "former principal" in found and "principal/head" in found:
        found.remove("principal/head")
    return found


model = None
use_embeddings = False
try:
    from sentence_transformers import SentenceTransformer, util
    model = SentenceTransformer("all-MiniLM-L6-v2")
    use_embeddings = True
except:
    print("sentence-transformers not working, using tfidf")


def get_sim(texts):
    if use_embeddings:
        a = model.encode(texts, convert_to_tensor=True)
        b = model.encode(targets, convert_to_tensor=True)
        sims = util.cos_sim(a, b).cpu().numpy()
    else:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
        vec = TfidfVectorizer(stop_words="english")
        vec.fit(texts + targets)
        sims = cosine_similarity(vec.transform(texts), vec.transform(targets))

    out = []
    for row in sims:
        best = 0
        best_i = 0
        for i in range(len(row)):
            if row[i] > best:
                best = row[i]
                best_i = i
        out.append((float(best), targets[best_i]))
    return out


def analyse_and_rank(people):
    if len(people) == 0:
        return []

    texts = []
    for p in people:
        texts.append(p["headline"] + ". " + " ".join(p["comments"]))

    sims = get_sim(texts)

    results = []
    for i in range(len(people)):
        p = people[i]
        role, org = getRoleOrg(p["headline"])
        inds = find_indicators(p["headline"] + " " + " ".join(p["comments"]))
        sim, matched = sims[i]

        if use_embeddings:
            s1 = sim * 60
        else:
            s1 = min(sim * 2, 1) * 60   # tfidf ki values bohot kam aa rahi thi
        s2 = min(len(inds), 3) * 10
        s3 = 10 if len(p["commented_on"]) > 1 else 0
        score = round(min(s1 + s2 + s3, 100), 1)
        #score = round(s1+s2, 1)

        if inds:
            reason = "Profile shows: " + ", ".join(inds) + ". "
        else:
            reason = "No clear school related signal in headline. "
        if sim >= 0.3:
            reason += "Closest match: '" + matched + "'. "
        if s3:
            reason += "Commented on " + str(len(p["commented_on"])) + " posts."

        results.append({
            "name": p["name"],
            "profile_url": p["profile_url"],
            "role": role,
            "organisation": org,
            "location": p["location"] or "not available",
            "indicators": inds,
            "relevance_score": score,
            "explanation": reason.strip(),
            "commented_on": p["commented_on"],
        })

    results = sorted(results, key=lambda x: x["relevance_score"], reverse=True)
    return results


def save_results(phrase, posts, ranked, folder="output"):
    if not os.path.exists(folder):
        os.mkdir(folder)
    name = phrase.lower().replace(" ", "_")
    jpath = folder + "/results_" + name + ".json"
    cpath = folder + "/results_" + name + ".csv"

    with open(jpath, "w", encoding="utf-8") as f:
        json.dump({"phrase": phrase, "posts": posts, "commenters": ranked}, f, indent=2)

    with open(cpath, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank", "name", "profile_url", "role", "organisation", "location", "indicators", "relevance_score", "explanation", "commented_on_posts"])
        r = 1
        for p in ranked:
            w.writerow([r, p["name"], p["profile_url"], p["role"], p["organisation"], p["location"], "; ".join(p["indicators"]), p["relevance_score"], p["explanation"], "; ".join(p["commented_on"])])
            r += 1
    return jpath, cpath
