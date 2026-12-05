# k12-influencer-finder

EDXSO intern assignment - finds people from school ecosystem who comment on linkedin posts for a phrase (default "K12 B2B Sales") and ranks them.

live app: https://k12-influencer-finder-vanshika.streamlit.app

**Note on data:** linkedin dosent have public api for post search/comments and scraping is not allowed, so I havent scraped anything. There are 2 options -
- test dataset in `data/test_dataset.json` (fake people, all marked TEST, urls are test.linkedin.example)
- or put post urls + commenters yourself in the csv templates in data folder and use `--mode manual`

for real use it can be connected to official linkedin api or some licensed data provider, only the load function will change.

### setup
```
pip install -r requirements.txt
```
(make venv first if you want). sentence-transformers downloads a model first time (~90mb). if it dosent work it falls back to tfidf.

### run
```
python main.py --phrase "K12 B2B Sales"
python main.py --mode manual --posts data/my_posts.csv --comments data/my_comments.csv
streamlit run app.py
```
output goes in `output/` folder (json + csv). `commented_on` column tells which post the person commented on.

How ranking works etc is in TECH_NOTE.md

### todo / improvements
- LLM based explanations (tried openai but no credits lol)
- role/org parsing from headline is basic, breaks sometimes
- score weights are just trial and error
- maybe use a db instead of json
