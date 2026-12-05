# Tech note

**Architecture** - plain python. utils.py has all functions, main.py is cli, app.py is streamlit ui. flow is:
phrase -> load data -> find_posts -> get_commenters -> analyse_and_rank -> save_results

**Data** - no scraping / no login bypass. Either the labelled test dataset or manual csv given by user. Posts are filtered by phrase (case insensitive), sorted by date and top 5 taken. Commenters de-duplicated by profile url, and if someone commented on 2 posts both are saved in commented_on.
For production - official linkedin api (needs approval from linkedin) or a licensed provider.

**AI part** - used sentence-transformers (all-MiniLM-L6-v2). headline + comment of each person -> embedding. I wrote 5 lines describing the type of people we want (consultant, ex principal/owner/trustee, edu entrepreneur, works with many schools, knows decision makers) and take cosine similarity with them, highest one is used. So "Mentor to school leaders" also matches even without word consultant. If model doesnt load it uses tfidf.
Keywords are also checked (trustee, director, founder etc) but mainly for showing tags.

**Score** (out of 100)
similarity*60 + 10 for each indicator (max 30) + 10 if commented on more than one post.
sorted by score. explanation is built from the tags + which target line matched + no of posts.

**Limitations**
- test data is small and fake
- headline parsing is rule based
- location only if present
- weights not tuned properly
- comments like "congrats" dont give much info

**Personal data** - only keeping name, url, headline, location and post. output folder is in gitignore. real data should follow DPDP act/GDPR and be deleted after use.
