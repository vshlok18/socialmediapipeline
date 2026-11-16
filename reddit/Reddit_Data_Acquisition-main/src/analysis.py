import json
import sqlite3
from collections import Counter
from datetime import datetime
from typing import Dict, Any, List
from src.database import DatabaseManager
from src.logger import get_logger

logger = get_logger(__name__)


def generate_summary_stats(output_path: str = "summary_stats.json") -> Dict[str, Any]:
    """
    Reads data from SQLite database, computes summary metrics and aggregations,
    and outputs them to a JSON file.
    """
    logger.info("Computing summary statistics from database...")
    db = DatabaseManager()
    conn = db.conn
    cur = conn.cursor()

    # 1. Total counts
    cur.execute("SELECT COUNT(*) FROM posts")
    total_posts = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM comments")
    total_comments = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM qa_pairs")
    total_qa_pairs = cur.fetchone()[0]

    # 2. Sentiment distribution per subreddit (Posts)
    cur.execute("""
        SELECT subreddit, sentiment_label, COUNT(*), AVG(sentiment_score), AVG(score)
        FROM posts
        GROUP BY subreddit, sentiment_label
    """)
    post_sentiment_rows = cur.fetchall()

    subreddit_stats = {}
    for row in post_sentiment_rows:
        sub, label, count, avg_sent, avg_score = row['subreddit'], row['sentiment_label'], row['COUNT(*)'], row['AVG(sentiment_score)'], row['AVG(score)']
        if sub not in subreddit_stats:
            subreddit_stats[sub] = {
                "total_posts": 0,
                "total_comments": 0,
                "avg_post_score": 0.0,
                "avg_comment_score": 0.0,
                "post_sentiment": {"positive": 0, "neutral": 0, "negative": 0},
                "comment_sentiment": {"positive": 0, "neutral": 0, "negative": 0}
            }
        subreddit_stats[sub]["post_sentiment"][label] = count

    # Subreddit post counts & avg post score
    cur.execute("""
        SELECT subreddit, COUNT(*), AVG(score)
        FROM posts
        GROUP BY subreddit
    """)
    for row in cur.fetchall():
        sub = row['subreddit']
        if sub in subreddit_stats:
            subreddit_stats[sub]["total_posts"] = row['COUNT(*)']
            subreddit_stats[sub]["avg_post_score"] = round(row['AVG(score)'] or 0.0, 2)

    # 3. Sentiment & scores per subreddit (Comments)
    cur.execute("""
        SELECT p.subreddit, c.sentiment_label, COUNT(*), AVG(c.score)
        FROM comments c
        JOIN posts p ON c.post_id = p.post_id
        GROUP BY p.subreddit, c.sentiment_label
    """)
    for row in cur.fetchall():
        sub, label, count = row['subreddit'], row['sentiment_label'], row['COUNT(*)']
        if sub in subreddit_stats:
            subreddit_stats[sub]["comment_sentiment"][label] = count

    cur.execute("""
        SELECT p.subreddit, COUNT(*), AVG(c.score)
        FROM comments c
        JOIN posts p ON c.post_id = p.post_id
        GROUP BY p.subreddit
    """)
    for row in cur.fetchall():
        sub = row['subreddit']
        if sub in subreddit_stats:
            subreddit_stats[sub]["total_comments"] = row['COUNT(*)']
            subreddit_stats[sub]["avg_comment_score"] = round(row['AVG(c.score)'] or 0.0, 2)

    # 4. Top keywords across posts and comments
    keyword_counter = Counter()

    cur.execute("SELECT keywords FROM posts WHERE keywords IS NOT NULL AND keywords != ''")
    for row in cur.fetchall():
        kw_list = [k.strip().lower() for k in row['keywords'].split(',') if k.strip()]
        keyword_counter.update(kw_list)

    cur.execute("SELECT keywords FROM comments WHERE keywords IS NOT NULL AND keywords != ''")
    for row in cur.fetchall():
        kw_list = [k.strip().lower() for k in row['keywords'].split(',') if k.strip()]
        keyword_counter.update(kw_list)

    top_keywords = [
        {"keyword": kw, "count": count}
        for kw, count in keyword_counter.most_common(20)
    ]

    # 5. Q&A Match Type & Confidence breakdown
    cur.execute("""
        SELECT match_type, COUNT(*), AVG(confidence_score), AVG(score_signal)
        FROM qa_pairs
        GROUP BY match_type
    """)
    qa_rows = cur.fetchall()

    qa_match_type_breakdown = {}
    for row in qa_rows:
        m_type = row['match_type']
        count = row['COUNT(*)']
        pct = round((count / total_qa_pairs * 100), 2) if total_qa_pairs > 0 else 0.0
        qa_match_type_breakdown[m_type] = {
            "count": count,
            "percentage": pct,
            "avg_confidence_score": round(row['AVG(confidence_score)'] or 0.0, 4),
            "avg_score_signal": round(row['AVG(score_signal)'] or 0.0, 2)
        }

    # 6. Post score distribution lists per subreddit
    cur.execute("SELECT subreddit, score FROM posts")
    post_scores_by_sub = {}
    for row in cur.fetchall():
        sub = row['subreddit']
        score = row['score'] or 0
        if sub not in post_scores_by_sub:
            post_scores_by_sub[sub] = []
        post_scores_by_sub[sub].append(score)

    summary_data = {
        "metadata": {
            "generated_at": datetime.now().isoformat(),
            "total_posts": total_posts,
            "total_comments": total_comments,
            "total_qa_pairs": total_qa_pairs
        },
        "subreddit_analytics": subreddit_stats,
        "post_scores_distribution": post_scores_by_sub,
        "top_keywords": top_keywords,
        "qa_pipeline_breakdown": {
            "total_qa_pairs": total_qa_pairs,
            "match_types": qa_match_type_breakdown
        }
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(summary_data, f, indent=2, ensure_ascii=False)

    logger.info(f"Summary statistics exported successfully to {output_path}")
    db.close()
    return summary_data


if __name__ == "__main__":
    data = generate_summary_stats()
    print("Summary Stats Generated Successfully:")
    print(f"Total Posts: {data['metadata']['total_posts']}")
    print(f"Total Comments: {data['metadata']['total_comments']}")
    print(f"Total Q&A Pairs: {data['metadata']['total_qa_pairs']}")
