import streamlit as st
import pandas as pd
import json
from utils import *

st.title("School Influencer Finder")
st.write("enter a phrase to find people commenting on linkedin posts")

phrase = st.text_input("Enter phrase", "K12 B2B Sales")
mode = st.radio("Data source", ["Test dataset", "Upload my own CSVs"])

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
