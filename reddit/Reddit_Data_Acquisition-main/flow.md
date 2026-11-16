# Reddit Content Acquisition & NLP Enrichment Pipeline - Project Flow

This document provides a comprehensive end-to-end overview of the **Reddit Content Acquisition, Q&A Extraction, NLP Enrichment, Data Aggregation, Visualization, and Reporting** system architecture, data lifecycle, and internal execution flow.

---

## High-Level Architecture Flowchart

```mermaid
flowchart TD
    subgraph Execution ["1. Application Entry & CLI Menu"]
        A["main.py Entry Point"] --> B["Initialize DatabaseManager"]
        B --> C{"Check Migration Flag\n(db_metadata)"}
        C -- "Not Executed" --> D["Run One-Time Migration\n(clean_existing_data)"]
        D --> E["Insert Flag 'html_cleaned_v1'"]
        C -- "Already Executed" --> F["Skip Per-Run Scan"]
        E --> F
        F --> G["Display Interactive CLI Menu (1-11)"]
    end

    subgraph Ingestion ["2. Data Ingestion (Apify Scraper)"]
        G -- "Choice 1 or 2" --> H["ApifyIngestionPipeline"]
        H --> I["ApifyExtractor (harshmaur/reddit-scraper)"]
        I --> J["Enforce IPv4 Socket Override\n(socket.AF_INET / allowed_gai_family)"]
        J --> K["Execute Apify Actor Run\n(startUrls / subredditUrls)"]
        K --> L["Fetch Raw Dataset Items (JSON)"]
    end

    subgraph Ingestion_Process ["3. Data Cleaning & SQLite Ingestion"]
        L --> M["Normalize Post & Comment Records"]
        M --> N["Strip HTML Entities & Submission Boilerplate"]
        N --> O["Insert into SQLite (posts, comments)"]
        O --> P["Enforce Primary Keys & IGNORE Duplicates"]
    end

    subgraph QA_Engine ["4. Priority-Based Q&A Generation"]
        G -- "Choice 3" --> Q["QAGenerator / QADetector"]
        Q --> R["Identify Question Comments (?)"]
        R --> S{"Find Candidate Answer (Relevance Scored)"}
        S -- "Direct Reply & Relevant" --> T["Priority 1: direct_reply\n(verified, 0.95 confidence)"]
        S -- "Thread Sibling & Relevant (>=0.25)" --> U["Priority 2: thread_sibling\n(unverified, 0.70 confidence)"]
        S -- "Top Non-Sibling & Relevant (>=0.35)" --> V["Priority 3: fallback_top_score\n(unverified, 0.40 confidence)"]
        S -- "No Candidate Passes Threshold" --> W["Priority 4: No Pair Created"]
        T --> X["Save QAPair into SQLite (qa_pairs)"]
        U --> X
        V --> X
    end

    subgraph NLP_Engine ["5. NLP Enrichment Layer"]
        G -- "Choice 4" --> Y["NLPEnricher"]
        Y --> Z["Calculate VADER Polarity Scores\n(compound score)"]
        Z --> AA["Assign Sentiment Label\n(positive / neutral / negative)"]
        Y --> AB["Extract Keyphrases & Capitalized Entities\n(Case-Normalized & Title-Case Protected)"]
        AA --> AC["Update posts & comments in SQLite"]
        AB --> AC
    end

    subgraph Analytics ["6. Aggregation & Visualization Engine"]
        G -- "Choice 5" --> AD["analysis.py (generate_summary_stats)"]
        AD --> AE["Export summary_stats.json"]
        G -- "Choice 6" --> AF["visualizations.py (generate_visualizations)"]
        AF --> AG["Auto-Run generate_summary_stats"]
        AG --> AH["Generate 6 PNG Charts in visualizations/"]
    end

    subgraph Export ["7. Reporting & Data Exporters"]
        G -- "Choice 7" --> AI["View Stored Data Summary"]
        G -- "Choice 8" --> AJ["Export to Excel (openpyxl)"]
        G -- "Choice 9" --> AK["Export comments.json (json_exporter.py)"]
        AJ --> AL["reddit_data_export.xlsx\n(Posts, Comments, Q&A Pairs)"]
        AK --> AM["comments.json\n(Parent / Child / Sibling Hierarchy)"]
    end

    subgraph Utilities ["8. Database Maintenance & Cleanup"]
        G -- "Choice 10" --> AN["Force Re-Clean Data\n(HTML Entity & Boilerplate Re-Scan)"]
        AN --> AO["Update Cleaned Text in SQLite"]
        G -- "Choice 11" --> AP["Delete Database\n(Remove data/reddit_news.db File)"]
        AP --> AQ["Auto-Recreated on Next App Launch"]
    end
```

---

## Detailed Data Lifecycle & Processing Stages

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant CLI as main.py (CLI)
    participant DB as DatabaseManager (SQLite)
    participant Extractor as ApifyExtractor
    participant QA as QADetector
    participant NLP as NLPEnricher
    participant Analytics as Analysis Engine
    participant Viz as Visualizations Engine
    participant Exporter as Excel / JSON Exporters

    User->>CLI: Launch Application (python -m src.main)
    CLI->>DB: Instantiate DatabaseManager()
    DB->>DB: Query db_metadata for 'html_cleaned_v1'
    alt Migration Not Found
        DB->>DB: Run clean_existing_data() full scan
        DB->>DB: Set 'html_cleaned_v1' = 'true'
    else Migration Found
        DB->>DB: Skip table scan (Instant Startup)
    end
    DB-->>CLI: Schema & Migration Ready

    User->>CLI: Select Choice 1/2 (Apify Ingestion)
    CLI->>Extractor: fetch_subreddit_data(subreddit, limit)
    Extractor->>Extractor: Force IPv4 Socket (allowed_gai_family)
    Extractor->>Apify API: POST /v2/acts/harshmaur~reddit-scraper/runs
    Apify API-->>Extractor: Run ID & Dataset ID
    Extractor->>DB: Insert normalized Posts & Comments (INSERT OR IGNORE)
    DB-->>CLI: Ingestion Summary

    User->>CLI: Select Choice 3 (Generate Q&A Pairs)
    CLI->>QA: run_for_all_posts()
    QA->>DB: Fetch comments for post
    QA->>QA: Score text relevance & match candidates (Direct -> Sibling -> Fallback)
    QA->>DB: Insert QAPair with match_type, verification_status & confidence_score
    DB-->>CLI: Q&A Generation Summary

    User->>CLI: Select Choice 4 (Run NLP Enrichment)
    CLI->>NLP: enrich_database()
    NLP->>DB: Fetch posts & comments
    NLP->>NLP: VADER sentiment + Case-normalized entity & keyword extraction
    NLP->>DB: Update sentiment_score, sentiment_label, keywords (lowercased)
    DB-->>CLI: NLP Enrichment Summary

    User->>CLI: Select Choice 5 (Generate Summary Stats)
    CLI->>Analytics: generate_summary_stats()
    Analytics->>DB: Aggregate counts, sentiment, scores, keywords, Q&A metrics
    Analytics-->>CLI: Saved summary_stats.json

    User->>CLI: Select Choice 6 (Generate Visualizations)
    CLI->>Viz: generate_visualizations()
    Viz->>Analytics: generate_summary_stats() [Guarantees Fresh Data]
    Viz->>Viz: Render 6 PNG charts in visualizations/
    Viz-->>CLI: Generated 6 PNG Charts

    User->>CLI: Select Choice 8 (Export to Excel)
    CLI->>Exporter: export_to_excel("final.xlsx")
    Exporter->>DB: Fetch posts, comments & qa_pairs
    Exporter->>Exporter: Write formatted tabs (Posts, Comments, Q&A Pairs)
    Exporter-->>User: Saved final.xlsx

    User->>CLI: Select Choice 9 (Generate comments.json)
    CLI->>Exporter: export_comments_json("comments.json")
    Exporter->>DB: Query parent-child-sibling comment trees
    Exporter-->>User: Saved comments.json

    User->>CLI: Select Choice 10 (Force Re-Clean Data)
    CLI->>DB: clean_existing_data()
    DB->>DB: Re-scan & unescape HTML entities & boilerplate text
    DB-->>CLI: Force Re-Clean Complete

    User->>CLI: Select Choice 11 (Delete Database)
    CLI->>DB: Close connection & delete DB file
    CLI-->>User: Database Deleted (Auto-recreated on next run)
```

---

## Detailed Step-by-Step Pipeline Description

### Phase 1: Application Entry & Migration Check
1. **Entry Point**: The user starts `python -m src.main`.
2. **`DatabaseManager` Setup**: Initializes the SQLite database file (`data/reddit_news.db`). Parent directory `data/` is created automatically if it does not yet exist.
3. **Migration Check**: Queries table `db_metadata` for key `'html_cleaned_v1'`:
   - If missing: Executes `clean_existing_data()` once, unescaping HTML entities and stripping Reddit RSS taglines across pre-existing data, then sets key `'html_cleaned_v1' = 'true'`.
   - If present: Skips the table scan instantly, ensuring zero performance overhead on application startup.

---

### Phase 2: Ingestion & Raw Data Extraction
1. **Actor Configuration**: Connects to Apify using `APIFY_API_TOKEN` and `APIFY_ACTOR_ID` (default: `harshmaur/reddit-scraper`).
2. **Windows Network Resilience**: Applies an automatic socket patch (`urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET`) to force IPv4 DNS resolution, eliminating Windows IPv6 `getaddrinfo` timeouts (`Errno 11002`).
3. **Payload Dispatch**: Submits run configurations (`startUrls`, `maxPostsCount`, `crawlCommentsPerPost: True`, `maxCommentsPerPost`).
4. **Dataset Retrieval**: Fetches JSON items output by the actor.

---

### Phase 3: Text Cleaning & Normalization
1. **Field Mapping**: Maps raw JSON fields (`id`, `parsedId`, `title`, `body`, `authorName`, `upVotes`, `commentsCount`, `postUrl`, `createdAt`) into structured dataclasses (`RedditPost`, `RedditComment`).
2. **Text Normalization**:
   - Decodes HTML entities (e.g. `&#39;` → `'`, `&quot;` → `"`).
   - Strips Reddit RSS submission taglines (e.g. `submitted by /u/user [link] [comments]`).

---

### Phase 4: SQLite Database Ingestion & Deduplication
1. **Post Ingestion**: Executes `INSERT OR IGNORE INTO posts` using `post_id` as Primary Key.
2. **Comment Ingestion**: Executes `INSERT OR IGNORE INTO comments` using `comment_id` as Primary Key. Preserves relational foreign key `post_id`, parent link `parent_id` (`t1_` for comments, `t3_` for posts), engagement `score` (net upvotes), and thread `depth`.

---

### Phase 5: Priority-Based Q&A Generation & Reliability Tagging
1. **Question Isolation**: Identifies all comments containing question marks (`?`).
2. **4-Priority Answer Matching**:
   - **Priority 1 (`direct_reply`)**: Candidate comment `parent_id` matches question `comment_id` and achieves text relevance. Assigned `verification_status: verified_direct_reply` and `confidence_score: 0.95`.
   - **Priority 2 (`thread_sibling`)**: Candidate comment shares `parent_id` within the discussion branch and passes `THRESHOLD_SIBLING (0.25)`. Assigned `verification_status: unverified_thread_sibling` and `confidence_score: 0.70`.
   - **Priority 3 (`fallback_top_score`)**: Non-sibling candidate achieving `THRESHOLD_FALLBACK (0.35)`. Assigned `verification_status: unverified_fallback` and `confidence_score: 0.40`.
   - **Priority 4 (No Answer)**: If no candidate passes thresholds, no pair is created.
3. **Deduplication & Sub-question Filter**: Ensures used answers are never assigned to multiple questions, and excludes sub-questions from answer selection.
4. **Storage**: Saves pairings into `qa_pairs` with composite primary key `(question_comment_id, answer_comment_id)`.

---

### Phase 6: Natural Language Processing (NLP Enrichment)
1. **VADER Sentiment Analysis**: Computes compound polarity score `[-1.0 to +1.0]` using `vaderSentiment`:
   - `compound >= 0.05`: `"positive"`
   - `compound <= -0.05`: `"negative"`
   - Otherwise: `"neutral"`
2. **Case-Normalized Keyword & Entity Extraction**:
   - Title Case Detection (`is_title_case`): Detects post titles (>50% capitalized starting words) and restricts entity extraction to single-word capitalized tokens (while capping normal text entity phrases to at most 2 words) to prevent full-sentence gluing on post titles.
   - Casing Normalization (`e.lower()`, `w.lower()`): Converts all keyword tokens to lowercase, combining case-differing variants (e.g. `"just"` vs `"Just"`, `"yeah"` vs `"Yeah"`) into single counts.
3. **Database Update**: Stores `sentiment_score`, `sentiment_label`, and lowercased `keywords` into `posts` and `comments` tables.

---

### Phase 7: SQLite Aggregation Engine (`src/analysis.py`)
1. **Metric Aggregation**: Queries SQLite to calculate summary statistics:
   - Subreddit sentiment breakdown (positive, neutral, negative counts/percentages).
   - Average post & comment scores per subreddit.
   - Post score distribution arrays.
   - Top 20 normalized keywords by frequency.
   - Q&A match type breakdown, percentages, and average confidence scores.
2. **Export**: Writes metrics to `summary_stats.json`.

---

### Phase 8: Data Visualization Generator (`src/visualizations.py`)
1. **Automatic Aggregation Sync**: Always calls `generate_summary_stats()` first to ensure charts reflect current SQLite data.
2. **Chart Generation**: Uses `matplotlib` to output 6 PNG charts in `visualizations/`:
   - `sentiment_distribution.png`: Comment Sentiment Distribution per Subreddit.
   - `top_keywords.png`: Top 15 Extracted Keywords (normalized casing).
   - `post_score_distribution.png`: Post Distribution Bar Chart by Upvote Score Ranges (`<1K`, `1K-5K`, `5K-10K`, `>10K`).
   - `qa_confidence_breakdown.png`: Average Q&A Confidence Score by Match Type (`0.95`, `0.70`, `0.40`).
   - `score_distribution.png`: Side-by-Side Subplot Comparison for Avg Post Score vs Avg Comment Score.
   - `qa_match_types.png`: Q&A Candidate Match Type Breakdown Donut Chart (with centered percentages).

---

### Phase 9: Reporting & Multi-Format Exporters
1. **Console Data Inspector (Option 7)**: Displays total counts, sample posts/comments with scores and sentiment labels, and sample Q&A pairs with match tiers and confidence ratings.
2. **Formatted Excel Export (Option 8)**: Builds `.xlsx` workbooks using `openpyxl` with formatted tabs (*Reddit Posts*, *Reddit Comments*, *Q&A Pairs*).
3. **Hierarchical Comments JSON Export (Option 9)**: Builds `comments.json` using `src/json_exporter.py` showcasing parent, child, and sibling comment trees.

---

### Phase 10: Force Re-Clean Data
1. **Manual Operation**: Triggered on demand by selecting Option 10 in the CLI menu.
2. **Data Cleaning Processing**: Executes `clean_existing_data()` across all post titles, post bodies, and comment bodies in SQLite, decoding unescaped HTML entities and stripping Reddit boilerplate taglines.
3. **SQLite Text Update**: Updates and saves the cleaned post and comment text fields directly in SQLite.
4. **Migration Distinction**: Operates as a manual re-cleaning tool on existing database content, separate from the automatic one-time `html_cleaned_v1` migration check performed on startup.

---

### Phase 11: Delete Database
1. **Manual Trigger**: Initiated by selecting Option 11 in the CLI menu.
2. **Database Deletion**: Closes active SQLite database connections and deletes the local SQLite database file (`data/reddit_news.db`).
3. **Automatic Reconstruction**: The database file and its parent `data/` directory are recreated automatically via `DatabaseManager.__init__()` when the application is launched again.
