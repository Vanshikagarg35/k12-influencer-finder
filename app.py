import streamlit as st
import pandas as pd
import json

st.title("School Influencer Finder")
st.write("people commenting on linkedin posts for a phrase, ranked by relevance")
phrase = st.text_input("Enter phrase", "K12 B2B Sales")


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


st.success("Real LinkedIn data. Posts were picked manually from LinkedIn search for \"K12 B2B Sales\", "
           "comments and replies were fetched with an Apify actor (no LinkedIn login or cookies). "
           "Ranking: LLM (Groq) with a fixed rubric, each match has a quote from the person's headline/comment as evidence.")
data = load_real_results()
if data is None:
    st.error("Real results not found. Run real_run.py first (or add REAL_RESULTS_B64 in Streamlit secrets).")
    st.stop()
if phrase.strip().lower() != data["phrase"].strip().lower():
    st.warning("Real run is ready for \"" + data["phrase"] + "\". For a new phrase: pick 5 posts for it in data/real_posts.json "
               "and run real_run.py, then the results show here.")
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


