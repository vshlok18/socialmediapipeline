import json
import sqlite3
from datetime import datetime
from typing import Dict, Any, List
from src.database import DatabaseManager
from src.config import DB_PATH
from src.logger import get_logger

logger = get_logger(__name__)


def export_comments_to_json(output_path: str = "comments.json") -> str:
    """
    Fetches comments from SQLite database, constructs parent, child, and sibling 
    relationships for each comment, and exports the structured data to a JSON file.
    """
    logger.info(f"Starting export of comments with relationships to {output_path}...")
    db = DatabaseManager()
    conn = db.conn
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM posts")
    total_posts = cur.fetchone()[0]

    cur.execute("SELECT * FROM comments ORDER BY post_id, depth, created_utc")
    rows = cur.fetchall()

    comments_list = [dict(row) for row in rows]
    logger.info(f"Fetched {len(comments_list)} comments from database.")

    # Index by comment_id
    comments_by_id = {c['comment_id']: c for c in comments_list}

    # Map parent_id -> list of child comments
    children_map = {}
    for c in comments_list:
        parent_id = c.get('parent_id')
        if parent_id:
            children_map.setdefault(parent_id, []).append(c)

    # Map (post_id, parent_id) -> list of sibling comments
    siblings_map = {}
    for c in comments_list:
        post_id = c.get('post_id')
        parent_id = c.get('parent_id')
        if post_id and parent_id:
            siblings_map.setdefault((post_id, parent_id), []).append(c)

    enriched_comments = []
    for c in comments_list:
        cid = c['comment_id']
        pid = c['post_id']
        parent_id = c['parent_id']

        # Parent details
        parent_info = None
        if parent_id in comments_by_id:
            p_comment = comments_by_id[parent_id]
            parent_info = {
                "comment_id": p_comment['comment_id'],
                "author": p_comment.get('author', ''),
                "body": p_comment.get('body', ''),
                "score": p_comment.get('score', 0),
                "depth": p_comment.get('depth', 0)
            }
        elif parent_id and parent_id.startswith('t3_'):
            parent_info = {
                "post_id": parent_id,
                "type": "top_level_post"
            }

        # Direct child replies
        children = children_map.get(cid, [])
        child_info = [
            {
                "comment_id": child['comment_id'],
                "author": child.get('author', ''),
                "body": child.get('body', ''),
                "score": child.get('score', 0),
                "depth": child.get('depth', 0)
            }
            for child in children
        ]

        # Thread siblings (sharing same parent_id, excluding self)
        all_siblings = siblings_map.get((pid, parent_id), [])
        sibling_info = [
            {
                "comment_id": sib['comment_id'],
                "author": sib.get('author', ''),
                "body": sib.get('body', ''),
                "score": sib.get('score', 0),
                "depth": sib.get('depth', 0)
            }
            for sib in all_siblings if sib['comment_id'] != cid
        ]

        comment_data = {
            "comment_id": c.get('comment_id'),
            "post_id": c.get('post_id'),
            "parent_id": c.get('parent_id'),
            "author": c.get('author'),
            "body": c.get('body'),
            "score": c.get('score'),
            "depth": c.get('depth'),
            "created_utc": c.get('created_utc'),
            "sentiment_score": c.get('sentiment_score', 0.0),
            "sentiment_label": c.get('sentiment_label', 'neutral'),
            "keywords": c.get('keywords', ''),
            "parent_comment": parent_info,
            "child_comments": child_info,
            "sibling_comments": sibling_info
        }
        enriched_comments.append(comment_data)

    export_data = {
        "metadata": {
            "total_posts": total_posts,
            "total_comments": len(enriched_comments),
            "exported_at": datetime.now().isoformat()
        },
        "comments": enriched_comments
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(export_data, f, indent=2, ensure_ascii=False)

    logger.info(f"Successfully exported {len(enriched_comments)} comments to {output_path}")
    db.close()
    return output_path


if __name__ == "__main__":
    out_file = export_comments_to_json()
    print(f"Exported comments with parent/child/sibling relationships to {out_file}")
