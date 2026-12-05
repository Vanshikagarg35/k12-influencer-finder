import argparse
from utils import *

parser = argparse.ArgumentParser()
parser.add_argument("--phrase", default="K12 B2B Sales")
parser.add_argument("--mode", default="test", help="test or manual")
parser.add_argument("--posts", default="data/manual_posts_template.csv")
parser.add_argument("--comments", default="data/manual_comments_template.csv")
args = parser.parse_args()

print("Phrase:", args.phrase)

if args.mode == "manual":
    all_posts, all_comments = load_manual_data(args.posts, args.comments)
else:
    print("using test data")
    all_posts, all_comments = load_test_data()

posts = find_posts(all_posts, args.phrase)
print("\n--- Posts found:", len(posts), "---")
for p in posts:
    print(p["date"], "|", p["author"], "|", p["post_url"])
    print("   ", p["snippet"])

people = get_commenters(posts, all_comments)
print("\n--- Unique commenters:", len(people), "---")
for p in people:
    print(p["name"], "-", p["profile_url"])

ranked = analyse_and_rank(people)
print("\n--- Ranked ---")
#print(ranked[0])
i = 1
for p in ranked:
    print(str(i) + ".", p["name"], "| score:", p["relevance_score"])
    print("   ", p["role"], "@", p["organisation"], "|", p["location"])
    print("   ", p["explanation"])
    i += 1

j, c = save_results(args.phrase, posts, ranked)
print("\nsaved to", j, "and", c)
