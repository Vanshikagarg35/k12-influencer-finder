import streamlit as st
import pandas as pd
import json
from utils import *

st.title("School Influencer Finder")
st.write("enter a phrase to find people commenting on linkedin posts")

phrase = st.text_input("Enter phrase", "K12 B2B Sales")
mode = st.radio("Data source", ["Real data: K12 B2B Sales (LinkedIn)", "Test dataset", "Upload my own CSVs"])


def load_real_results():
    # real run is not in the public repo (personal data). on streamlit cloud it comes from secrets,
    # locally from output/real_results.json made by real_run.py
    try:
        if "REAL_RESULTS_B64" in st.secrets:
            import base64
            return json.loads(base64.b64decode(st.secrets["REAL_RESULTS_B64"]).decode("utf-8"))
    except Exception:
        pass
    for f in ("output/real_results.json", "data/real_results_public.json"):
        try:
            return json.load(open(f, encoding="utf-8"))
        except FileNotFoundError:
            pass
    return None


if mode.startswith("Real data"):
    st.success("Real LinkedIn data. Posts were picked manually from LinkedIn search for \"K12 B2B Sales\", "
               "comments and replies were fetched with an Apify actor (no LinkedIn login or cookies). "
               "Ranking: LLM (Groq) with a fixed rubric, each match has a quote from the person's headline/comment as evidence.")
    data = load_real_results()
    if data is None:
        st.error("Real results not found. Run real_run.py first (or add REAL_RESULTS_B64 in Streamlit secrets).")
        st.stop()
    rposts = data["posts"]
    hidden = "profile_url" not in data["people"][0]
    if hidden:
        st.info("Commenter names and profile links are hidden in this public version. The post links are real, so the comments can be checked on LinkedIn.")
    rpeople = data["people"]
    st.subheader("1. Posts (" + str(len(rposts)) + ")")
    st.dataframe(pd.DataFrame(rposts), column_config={"post_url": st.column_config.LinkColumn("post_url")})
    st.subheader("2. Commenters (" + str(len(rpeople)) + " unique)")
    st.dataframe(pd.DataFrame([{"name": p["name"], "profile_url": p.get("profile_url", "hidden"), "commented_on": " | ".join(p["commented_on"])} for p in rpeople]),
                 column_config={} if hidden else {"profile_url": st.column_config.LinkColumn("profile_url")})
    st.subheader("3. Ranked results")
    for n, p in enumerate(rpeople, 1):
        with st.expander(str(n) + ". " + str(p["name"]) + "  -  " + str(p["relevance_score"])):
            if not hidden:
                st.write("**Profile:**", p["profile_url"])
                st.write("**Headline:**", p.get("headline") or "-")
            st.write("**Role:**", p.get("role") or "-")
            if not hidden:
                st.write("**Organisation:**", p.get("organisation") or "-")
                st.write("**Location:**", p.get("location") or "-")
            st.write("**Indicators:**", ", ".join(p["indicators"]) if p["indicators"] else "none")
            st.write("**Why:**", p["explanation"])
            if not hidden:
                st.write("**Evidence:**", ("\"" + p["evidence"] + "\"") if p.get("evidence") else "-")
            if p.get("low_signal_comment"):
                st.caption("Comment was low signal (eg 'Interested', 'CFBR'), so the score is based on the headline only.")
            st.write("**Commented on:**", p["commented_on"])
    rows = [{"rank": n, "name": p["name"], "profile_url": p.get("profile_url"), "role": p.get("role"), "organisation": p.get("organisation"),
             "location": p.get("location"), "indicators": "; ".join(p["indicators"]), "relevance_score": p["relevance_score"],
             "explanation": p["explanation"], "evidence": p.get("evidence"), "commented_on_posts": " | ".join(p["commented_on"])}
            for n, p in enumerate(rpeople, 1)]
    st.download_button("Download JSON", json.dumps(data, indent=2, ensure_ascii=False), file_name="real_results.json")
    st.download_button("Download CSV", pd.DataFrame(rows).to_csv(index=False), file_name="real_results.csv")
    st.stop()


posts_file = None
comments_file = None
if mode == "Upload my own CSVs":
    st.info("Upload posts csv and comments csv (see templates in data folder)")
    posts_file = st.file_uploader("Posts CSV", type="csv")
    comments_file = st.file_uploader("Comments CSV", type="csv")
else:
    st.warning("Test dataset - all profiles are made up, only for testing!")

if st.button("Run"):
    if mode == "Test dataset":
        all_posts, all_comments = load_test_data()
    else:
        if posts_file is None or comments_file is None:
            st.error("please upload both files")
            st.stop()
        all_posts = pd.read_csv(posts_file).fillna("").to_dict("records")
        all_comments = pd.read_csv(comments_file).fillna("").to_dict("records")

    posts = find_posts(all_posts, phrase)
    st.subheader("1. Posts (" + str(len(posts)) + ")")
    if len(posts) == 0:
        st.write("no posts found with this phrase")
        st.stop()
    st.dataframe(pd.DataFrame(posts))

    people = get_commenters(posts, all_comments)
    st.subheader("2. Commenters (" + str(len(people)) + " unique)")
    temp = []  # for table
    for p in people:
        temp.append({"name": p["name"], "profile_url": p["profile_url"], "commented_on": ", ".join(p["commented_on"])})
    st.dataframe(pd.DataFrame(temp))

    with st.spinner("analysing..."):
        ranked = analyse_and_rank(people)
    # st.write(ranked)

    st.subheader("3. Ranked results")
    if not use_embeddings:
        st.caption("(running with tfidf because sentence-transformers not installed)")
    n = 1
    for p in ranked:
        with st.expander(str(n) + ". " + p["name"] + "  -  " + str(p["relevance_score"])):
            st.write("**Profile:**", p["profile_url"])
            st.write("**Role:**", p["role"])
            st.write("**Organisation:**", p["organisation"] if p["organisation"] else "-")
            st.write("**Location:**", p["location"])
            st.write("**Indicators:**", ", ".join(p["indicators"]) if p["indicators"] else "none")
            st.write("**Why:**", p["explanation"])
            st.write("**Commented on:**", p["commented_on"])
        n += 1

    j, c = save_results(phrase, posts, ranked)
    st.download_button("Download JSON", open(j).read(), file_name="results.json")
    st.download_button("Download CSV", open(c).read(), file_name="results.csv")
