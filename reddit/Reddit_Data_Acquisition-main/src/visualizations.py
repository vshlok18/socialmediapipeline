import os
import json
import matplotlib.pyplot as plt
from typing import Dict, Any
from src.analysis import generate_summary_stats
from src.logger import get_logger

logger = get_logger(__name__)


def generate_visualizations(
    stats_json_path: str = "summary_stats.json",
    output_dir: str = "visualizations"
) -> Dict[str, str]:
    """
    Generates PNG data visualization charts based on the summary_stats.json aggregated data.
    """
    # Always re-compute fresh summary statistics from SQLite database to guarantee charts are up-to-date
    logger.info(f"Updating summary statistics in {stats_json_path} from SQLite...")
    generate_summary_stats(stats_json_path)

    with open(stats_json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    os.makedirs(output_dir, exist_ok=True)
    generated_files = {}

    plt.style.use('ggplot')
    colors_sentiment = {'positive': '#2ecc71', 'neutral': '#f1c40f', 'negative': '#e74c3c'}
    colors_qa = {'direct_reply': '#3498db', 'thread_sibling': '#9b59b6', 'fallback_top_score': '#e67e22'}

    sub_analytics = data.get("subreddit_analytics", {})
    subreddits = list(sub_analytics.keys())

    # --- 1. Sentiment Distribution per Subreddit ---
    if subreddits:
        fig, ax = plt.subplots(figsize=(9, 5))
        pos_counts = [sub_analytics[s]["comment_sentiment"].get("positive", 0) for s in subreddits]
        neu_counts = [sub_analytics[s]["comment_sentiment"].get("neutral", 0) for s in subreddits]
        neg_counts = [sub_analytics[s]["comment_sentiment"].get("negative", 0) for s in subreddits]

        bar_width = 0.5
        p1 = ax.bar(subreddits, pos_counts, bar_width, label='Positive', color=colors_sentiment['positive'])
        p2 = ax.bar(subreddits, neu_counts, bar_width, bottom=pos_counts, label='Neutral', color=colors_sentiment['neutral'])
        bottom_neg = [pos_counts[i] + neu_counts[i] for i in range(len(subreddits))]
        p3 = ax.bar(subreddits, neg_counts, bar_width, bottom=bottom_neg, label='Negative', color=colors_sentiment['negative'])

        ax.set_ylabel('Comment Count')
        ax.set_title('Comment Sentiment Distribution per Subreddit', fontsize=14, fontweight='bold')
        ax.legend(title='Sentiment')
        plt.tight_layout()
        chart_path1 = os.path.join(output_dir, "sentiment_distribution.png")
        plt.savefig(chart_path1, dpi=300)
        plt.close()
        generated_files["sentiment_distribution"] = chart_path1

    # --- 2. Top Keywords Frequency ---
    top_kw_data = data.get("top_keywords", [])[:15]
    if top_kw_data:
        fig, ax = plt.subplots(figsize=(9, 6))
        keywords = [item["keyword"] for item in reversed(top_kw_data)]
        counts = [item["count"] for item in reversed(top_kw_data)]

        ax.barh(keywords, counts, color='#1abc9c')
        ax.set_xlabel('Frequency Count')
        ax.set_title('Top 15 Extracted Keywords across Reddit Data', fontsize=14, fontweight='bold')
        plt.tight_layout()
        chart_path2 = os.path.join(output_dir, "top_keywords.png")
        plt.savefig(chart_path2, dpi=300)
        plt.close()
        generated_files["top_keywords"] = chart_path2

    # --- 3. Q&A Match Type Breakdown ---
    qa_data = data.get("qa_pipeline_breakdown", {}).get("match_types", {})
    if qa_data:
        fig, ax = plt.subplots(figsize=(8, 8))
        total_qa = sum(vals["count"] for vals in qa_data.values())
        labels = [f"{m.replace('_', ' ').title()}\n({vals['count']} pairs)" for m, vals in qa_data.items()]
        counts = [vals["count"] for vals in qa_data.values()]
        colors = [colors_qa.get(m, '#95a5a6') for m in qa_data.keys()]

        wedges, texts, autotexts = ax.pie(
            counts,
            labels=labels,
            autopct='%1.1f%%',
            pctdistance=0.75,
            labeldistance=1.12,
            startangle=140,
            colors=colors,
            wedgeprops=dict(width=0.45, edgecolor='w', linewidth=2),
            textprops=dict(fontsize=11)
        )
        for autotext in autotexts:
            autotext.set_color('white')
            autotext.set_weight('bold')
            autotext.set_fontsize(11)

        ax.set_title('Q&A Candidate Match Type Breakdown', fontsize=14, fontweight='bold', pad=20)
        plt.tight_layout()
        chart_path3 = os.path.join(output_dir, "qa_match_types.png")
        plt.savefig(chart_path3, dpi=300)
        plt.close()
        generated_files["qa_match_types"] = chart_path3

    # --- 4. Post Score Distribution (Simple Upvote Range Bar Chart) ---
    post_scores_data = data.get("post_scores_distribution", {})
    if post_scores_data:
        import numpy as np
        fig, ax = plt.subplots(figsize=(9, 5))
        tiers = ['< 1K', '1K - 5K', '5K - 10K', '> 10K']

        # Bin scores into ranges for each subreddit
        sub_tier_counts = {}
        for sub, scores in post_scores_data.items():
            counts = [0, 0, 0, 0]
            for s in scores:
                if s < 1000:
                    counts[0] += 1
                elif 1000 <= s < 5000:
                    counts[1] += 1
                elif 5000 <= s < 10000:
                    counts[2] += 1
                else:
                    counts[3] += 1
            sub_tier_counts[sub] = counts

        subs = list(sub_tier_counts.keys())
        x = np.arange(len(tiers))
        width = 0.35 if len(subs) > 1 else 0.5
        colors_sub = ['#34495e', '#e74c3c', '#2ecc71', '#9b59b6']

        for i, sub in enumerate(subs):
            offset = (i - (len(subs) - 1) / 2) * width
            bars = ax.bar(x + offset, sub_tier_counts[sub], width, label=f'r/{sub}', color=colors_sub[i % len(colors_sub)])
            for bar in bars:
                h = bar.get_height()
                if h > 0:
                    ax.annotate(str(h), xy=(bar.get_x() + bar.get_width() / 2, h),
                                xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontweight='bold')

        ax.set_xticks(x)
        ax.set_xticklabels(tiers, fontsize=11)
        ax.set_xlabel('Upvote Range', fontsize=11)
        ax.set_ylabel('Number of Posts', fontsize=11)
        ax.set_title('Post Distribution by Upvote Range', fontsize=14, fontweight='bold', pad=15)
        ax.legend(title='Subreddit')
        plt.tight_layout()
        chart_path4 = os.path.join(output_dir, "post_score_distribution.png")
        plt.savefig(chart_path4, dpi=300)
        plt.close()
        generated_files["post_score_distribution"] = chart_path4

    # --- 5. Q&A Confidence Breakdown by Match Type ---
    if qa_data:
        fig, ax = plt.subplots(figsize=(8, 5))
        m_labels = [m.replace("_", " ").title() for m in qa_data.keys()]
        conf_scores = [vals.get("avg_confidence_score", 0.0) for vals in qa_data.values()]
        colors = [colors_qa.get(m, '#95a5a6') for m in qa_data.keys()]

        bars = ax.bar(m_labels, conf_scores, color=colors, width=0.45)
        ax.set_ylim(0, 1.15)
        ax.set_ylabel('Average Confidence Score')
        ax.set_title('Q&A Confidence Score Breakdown by Match Type', fontsize=14, fontweight='bold')

        for bar in bars:
            height = bar.get_height()
            ax.annotate(f'{height:.2f}',
                        xy=(bar.get_x() + bar.get_width() / 2, height),
                        xytext=(0, 3),
                        textcoords="offset points",
                        ha='center', va='bottom', fontweight='bold', fontsize=11)

        plt.tight_layout()
        chart_path5 = os.path.join(output_dir, "qa_confidence_breakdown.png")
        plt.savefig(chart_path5, dpi=300)
        plt.close()
        generated_files["qa_confidence_breakdown"] = chart_path5

    # --- 6. Subreddit Average Scores (Side-by-Side Subplots for Scale Clarity) ---
    if subreddits:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
        avg_post_scores = [sub_analytics[s].get("avg_post_score", 0) for s in subreddits]
        avg_comment_scores = [sub_analytics[s].get("avg_comment_score", 0) for s in subreddits]

        # Subplot 1: Post Scores
        bars1 = ax1.bar(subreddits, avg_post_scores, color='#34495e', width=0.45)
        ax1.set_ylabel('Avg Post Score (Upvotes)', fontsize=11)
        ax1.set_title('Average Post Score by Subreddit', fontsize=12, fontweight='bold')
        ax1.set_ylim(0, max(avg_post_scores) * 1.18 if avg_post_scores else 10)
        for bar in bars1:
            h = bar.get_height()
            ax1.annotate(f'{h:,.1f}', xy=(bar.get_x() + bar.get_width() / 2, h),
                         xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontweight='bold', fontsize=10)

        # Subplot 2: Comment Scores
        bars2 = ax2.bar(subreddits, avg_comment_scores, color='#e74c3c', width=0.45)
        ax2.set_ylabel('Avg Comment Score (Upvotes)', fontsize=11)
        ax2.set_title('Average Comment Score by Subreddit', fontsize=12, fontweight='bold')
        ax2.set_ylim(0, max(avg_comment_scores) * 1.18 if avg_comment_scores else 10)
        for bar in bars2:
            h = bar.get_height()
            ax2.annotate(f'{h:,.1f}', xy=(bar.get_x() + bar.get_width() / 2, h),
                         xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontweight='bold', fontsize=10)

        fig.suptitle('Subreddit Score Metrics Comparison', fontsize=14, fontweight='bold')
        plt.tight_layout()
        chart_path6 = os.path.join(output_dir, "score_distribution.png")
        plt.savefig(chart_path6, dpi=300)
        plt.close()
        generated_files["score_distribution"] = chart_path6

    logger.info(f"Visualizations successfully generated in folder '{output_dir}': {list(generated_files.values())}")
    return generated_files


if __name__ == "__main__":
    files = generate_visualizations()
    print("Generated Visualization Charts:")
    for key, path in files.items():
        print(f"  {key}: {path}")
