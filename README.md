# k12-influencer-finder

EDXSO intern assignment. Give a phrase (default "K12 B2B Sales"), the tool finds 5 recent LinkedIn posts on it,
takes everyone who commented, and ranks them by how useful they are for EDXSO's school-network outreach,
with a reason and an evidence quote for every person.

**Live app:** https://k12-influencer-finder-vanshika.streamlit.app (first load can take a minute, free plan sleeps)

## Real run: "K12 B2B Sales"

| | |
|---|---|
| Posts | 5 recent LinkedIn posts (30 Nov - 3 Dec 2026) |
| Commenters | 25 unique people (de-duplicated by profile URL), comments and replies checked |
| Strong matches (score 50+) | 3 |

Top 3 (names left out here, full list in the app):

| Rank | Role (from headline) | Score | Why |
|---|---|---|---|
| 1 | Education growth leader | 85 | Scales education franchise networks across India |
| 2 | Sales manager, K12 tech services company | 70 | Current role selling to K-12 schools |
| 3 | EdTech advisor & board member | 55 | Advisory role close to the school-tech ecosystem |

Most posts were hiring posts, so 19 of 25 comments were like "Interested" or "CFBR".
The tool keeps every commenter (brief asks for the complete list) but tags these as low signal,
so their score depends only on their headline. That is why most of them are ranked low.

## How data is collected

LinkedIn has no public API for phrase search or comments, so:

1. **Post discovery (manual):** LinkedIn search "K12 B2B Sales" > Posts > Latest. 5 relevant posts picked by hand.
   URL, author, date, snippet saved in `data/real_posts.json`.
2. **Comments and replies:** fetched with an Apify actor (`harvestapi/linkedin-post-comments`) that needs no LinkedIn login or cookies.
   Raw output is cached in `data/real/raw_comments.json` so the demo runs again with the same data.
   (No replies were found under these 5 posts.)
3. **Test mode (command line only, `main.py`):** `data/test_dataset.json` is a clearly labelled fake dataset (all marked TEST) to try the app without any keys.
4. **Manual mode (command line only):** CSV templates in `data/` for your own post/comment exports.

## How the ranking works

1. **De-duplicate:** profile URLs are normalised (lowercase, no query string), one row per person,
   with `commented_on` listing every post they commented on.
2. **Low-signal tag:** comments like "Interested", "CFBR", "Congrats" or 1-2 words are marked `low_signal_comment`.
3. **LLM classification (Groq):** people are sent in batches of 12 with a fixed rubric based on EDXSO's target list
   (consultants, former principals, owners, trustees, edu-entrepreneurs, people working with many schools,
   people close to school decision-makers). For each person the model returns role, organisation, location,
   indicators, score 0-100, a one-line explanation and an **evidence** quote. Temperature 0 so scores stay stable.
4. **Evidence check:** the evidence quote must exist word-for-word in the person's headline or comment,
   otherwise it is removed. This catches made-up reasons.
5. **Small boost:** +5 if someone commented on more than one post.

Test mode uses the older method: MiniLM sentence embeddings compared with 5 target descriptions + keyword tags.

## Output

`output/real_results.csv`, `output/real_results.json`, `output/real_summary.md`
Columns: rank, name, profile_url, role, organisation, location, indicators, relevance_score,
explanation, evidence, low_signal_comment, commented_on_posts.

## Setup

```
pip install -r requirements.txt
```

Create `.env`:

```
APIFY_TOKEN=your_apify_token
GROQ_API_KEY=your_groq_key
```

Run:

```
python real_run.py                        # real data (uses saved comments if present)
python real_run.py --refresh              # fetch comments again from Apify
python main.py --phrase "K12 B2B Sales"   # test dataset
streamlit run app.py                      # web app
```

## Personal data

Only name, profile URL, headline, comment and post are kept, which is what outreach needs.
Real results are not committed to this public repo (`data/real/` and `output/` stay local).
On the live app they are loaded from Streamlit secrets. Retention and consent follow applicable rules (DPDP Act / GDPR),
and data should be deleted after use.

## Limitations

- Post discovery is manual (no public LinkedIn search API).
- Location is mostly empty because headlines rarely have it.
- Scores come from an LLM. Temperature 0 and a fixed rubric keep them stable, but a different model can score a bit differently.
- Hiring posts bring many job-seeker comments, so few strong matches in this run.

## Path to production

Swap the data loader for LinkedIn's official API (if approved) or a licensed data provider.
Only `extract_commenter()` in `real_run.py` needs to change, the ranking and export stay the same.
