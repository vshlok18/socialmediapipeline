# Reddit Content Acquisition & NLP Enrichment Pipeline

A modular, self-contained ETL & NLP pipeline that collects Reddit discussions using the top-rated **Apify Reddit Scraper** (`harshmaur/reddit-scraper`), stores normalized data in a local **SQLite** database, generates tiered Question-Answer (Q&A) pairs with reliability tagging, enriches content with VADER sentiment analysis & normalized keyword/entity extraction, computes automated analytical metrics (`summary_stats.json`), generates visual data charts (`matplotlib`), and exports processed datasets into formatted Excel workbooks and hierarchical JSON files.

---

## Key Features

- **Apify-Powered Scraping (`harshmaur/reddit-scraper`)**: Highly reliable scraping supporting full subreddit crawling, keyword search, date range filtering, and deep nested comment reply threads with automatic DNS fallback for Windows socket resilience.
- **Relational SQLite Database Engine**: Stores posts, comments, Q&A pairs, and system migration metadata using primary keys, foreign key constraints, indexes, and single-pass migration flags (`db_metadata`).
- **Single-Pass Cleaning Migration**: Performs HTML entity unescaping and submission boilerplate cleaning once during migration setup (`html_cleaned_v1`), avoiding expensive per-startup full table scans.
- **Tiered Q&A Detection with Reliability Metadata**:
  - Matches questions to answers using a 4-level priority hierarchy: **Direct Replies** (`verified_direct_reply`, 0.95 confidence), **Thread Siblings** (`unverified_thread_sibling`, 0.70 confidence), and **Fallback Top-Score** (`unverified_fallback`, 0.40 confidence).
  - Calculates contextual text relevance (`_calculate_text_relevance()`), enforces candidate validity rules, prevents comment reuse across multiple questions, and excludes sub-questions from answer selection.
- **NLP Enrichment Layer**:
  - **VADER Sentiment Analysis**: Computes compound sentiment scores (-1.0 to +1.0) and assigns `positive`, `neutral`, or `negative` labels to post and comment bodies.
  - **Case-Normalized Keyword & Entity Extraction**: Automatically extracts top meaningful terms and capitalized proper noun entities, normalizing token casing so case-differing variants (e.g. `"just"` vs `"Just"`, `"yeah"` vs `"Yeah"`) are combined into single unified counts.
  - **Title Case Protection**: Detects Title-Cased post titles (`is_title_case`) and caps multi-word phrase matching to at most 2 words to prevent full-sentence concatenation.
- **Automated SQLite Aggregation Engine (`src/analysis.py`)**:
  - Computes summary statistics from SQLite into `summary_stats.json`.
  - Aggregates subreddit sentiment distribution, average scores, post score distributions, top 20 normalized keywords, and Q&A match type & confidence breakdowns.
- **Data Visualization Generator (`src/visualizations.py`)**:
  - Automatically renders 6 visually rich PNG charts into the `visualizations/` folder:
    1. `sentiment_distribution.png`: Comment Sentiment Distribution per Subreddit.
    2. `top_keywords.png`: Top 15 Extracted Keywords.
    3. `post_score_distribution.png`: Post Count by Upvote Score Range (`<1K`, `1K-5K`, `5K-10K`, `>10K`).
    4. `qa_confidence_breakdown.png`: Average Q&A Confidence Score by Match Type (`0.95`, `0.70`, `0.40`).
    5. `score_distribution.png`: Side-by-Side Subplot Comparison for Avg Post Score vs Avg Comment Score.
    6. `qa_match_types.png`: Q&A Candidate Match Type Breakdown Donut Chart (with centered percentages).
- **Hierarchical JSON & Excel Exporters**:
  - **Excel Exporter (`src/excel_exporter.py`)**: Generates structured `.xlsx` workbooks with separate worksheets (*Reddit Posts*, *Reddit Comments*, *Q&A Pairs*).
  - **Hierarchical Comments Exporter (`src/json_exporter.py`)**: Generates `comments.json` showcasing parent, child, and thread sibling comment relationships fetched directly from SQLite.
- **Interactive CLI (12 Menu Options)**: Comprehensive CLI interface supporting fresh ingestion, incremental update, Q&A generation, NLP enrichment, summary stats aggregation, visualization rendering, database viewing, Excel export, `comments.json` export, force re-cleaning, and database reset.

---

# Architecture & Detailed Pipeline Flow

> For a complete visual flowchart, sequence diagrams, and stage-by-stage data lifecycle documentation, see **[flow.md](flow.md)**.

```text
               Apify Reddit Scraper
             (harshmaur/reddit-scraper)
                         │
                         ▼
              Fetch Posts & Nested Comments
                         │
                         ▼
              Normalize Raw Data & Hierarchy
                         │
                         ▼
                  SQLite Database
               (data/reddit_news.db)
       ┌───────────┼───────────┼───────────┐
       │           │           │           │
     posts     comments     qa_pairs   db_metadata
       │           │           │           │
       └─────┬─────┘           │           │
             ▼                 │           │
     Q&A Generator             │           │
  (4-Priority Reliability)     │           │
             │                 │           │
             └────────┬────────┘           │
                      ▼                    │
            NLP Enrichment Layer           │
        (VADER & Case Normalization)       │
                      │                    │
        ┌─────────────┼──────────────┐     │
        ▼             ▼              ▼     ▼
 SQLite Analytics  Visualization  Excel / JSON Exporters
 (analysis.py)   (visualizations) (.xlsx / comments.json)
```

---

# Database Schema

```text
data/reddit_news.db
│
├── posts
│   ├── post_id         (TEXT, PRIMARY KEY)
│   ├── subreddit       (TEXT)
│   ├── title           (TEXT)
│   ├── body            (TEXT)
│   ├── author          (TEXT)
│   ├── score           (INTEGER)  -- Net Upvotes (Upvotes - Downvotes)
│   ├── url             (TEXT)
│   ├── created_utc     (TEXT)
│   ├── num_comments    (INTEGER)
│   ├── sentiment_score (REAL)     -- VADER Compound Score (-1.0 to 1.0)
│   ├── sentiment_label (TEXT)     -- positive / neutral / negative
│   └── keywords        (TEXT)     -- Comma-separated top keywords & entities (lowercased)
│
├── comments
│   ├── comment_id      (TEXT, PRIMARY KEY)
│   ├── post_id         (TEXT, NOT NULL, FOREIGN KEY -> posts.post_id)
│   ├── parent_id       (TEXT)     -- t3_... for post, t1_... for parent comment
│   ├── body            (TEXT)
│   ├── author          (TEXT)
│   ├── score           (INTEGER)  -- Net Upvotes
│   ├── depth           (INTEGER)  -- 0 (Top-Level), 1 (Direct Reply), 2+ (Sub-Reply)
│   ├── created_utc     (TEXT)
│   ├── sentiment_score (REAL)
│   ├── sentiment_label (TEXT)
│   └── keywords        (TEXT)
│
├── qa_pairs
│   ├── question_comment_id (TEXT, NOT NULL)
│   ├── answer_comment_id   (TEXT, NOT NULL)
│   ├── post_id             (TEXT, NOT NULL, FOREIGN KEY -> posts.post_id)
│   ├── question            (TEXT)
│   ├── answer              (TEXT)
│   ├── score_signal        (INTEGER, DEFAULT 0)
│   ├── match_type          (TEXT) -- direct_reply / thread_sibling / fallback_top_score
│   ├── verification_status (TEXT) -- verified_direct_reply / unverified_fallback
│   ├── confidence_score    (REAL) -- 0.40 to 0.95 confidence weight
│   └── PRIMARY KEY (question_comment_id, answer_comment_id)
│
├── db_metadata
│   ├── key        (TEXT, PRIMARY KEY) -- e.g. 'html_cleaned_v1'
│   ├── value      (TEXT)
│   └── updated_at (TEXT)
│
└── Indexes
    ├── idx_comments_post (comments.post_id)
    └── idx_qa_post       (qa_pairs.post_id)
```

---

# Data Field Explanations

### **`score` (Net Upvotes)**
* **Definition**: The net number of votes received by a post or comment (`score = Upvotes - Downvotes`).
* **Usage**: Indicates community agreement and relevance. High-scoring comments are prioritized by the Q&A Detector as candidate answers.

### **`depth` (Thread Nesting Level)**
* **Definition**: The position of a comment within the nested discussion tree:
  * **`depth = 0`**: **Top-Level Comment** (direct response to the post, `parent_id` starts with `t3_`).
  * **`depth = 1`**: **First-Level Reply** (direct response to a top-level comment, `parent_id` starts with `t1_`).
  * **`depth = 2, 3...`**: **Sub-Replies** (nested replies deeper in the thread chain).
* **Usage**: Used by `QADetector` to tag direct answer replies (`match_type: direct_reply`) with maximum confidence (0.95).

---

# Project Structure

```text
.
├── data/                      # SQLite database storage (reddit_news.db)
├── logs/                      # Log file outputs
├── visualizations/            # Generated PNG visualization charts
├── src/
│   ├── extractors/
│   │   └── apify_extractor.py # Apify client (supports harshmaur & trudax actors, IPv4 DNS fallback)
│   ├── models/
│   │   ├── __init__.py
│   │   └── reddit.py          # Dataclasses (RedditPost, RedditComment, QAPair)
│   ├── processors/
│   │   ├── __init__.py
│   │   ├── nlp_enrichment.py  # VADER sentiment analysis & case-normalized entity extraction
│   │   └── qa_detector.py     # Priority-based heuristic Q&A pairing & reliability tagging
│   ├── analysis.py            # SQLite aggregation engine (outputs summary_stats.json)
│   ├── apify_pipeline.py      # Ingestion pipeline manager
│   ├── config.py              # Environment configuration loader
│   ├── database.py            # SQLite DatabaseManager with migration tracking
│   ├── excel_exporter.py      # Formatted Excel export utility (.xlsx)
│   ├── json_exporter.py       # Hierarchical comment structure exporter (comments.json)
│   ├── logger.py              # Application logging setup
│   ├── main.py                # Interactive CLI menu (Choices 1-12)
│   ├── qa_generator.py        # Q&A extraction runner
│   ├── view_data.py           # Database statistics inspector
│   └── visualizations.py     # Automated Matplotlib chart generator (6 PNG charts)
├── .env                       # Environment credentials and settings
├── requirements.txt           # Python dependencies
├── summary_stats.json         # Aggregated analytical metrics output
├── comments.json              # Exported parent/child/sibling comment structure
└── README.md
```

---

# Installation

## 1. Clone the Repository

```bash
git clone https://github.com/kphazarika176/Reddit_Data_Acquisition.git
cd Reddit_Data_Acquisition
```

## 2. Create & Activate Virtual Environment

```bash
python -m venv .venv
```

* **Windows PowerShell:** `.venv\Scripts\Activate.ps1`
* **Windows CMD:** `.venv\Scripts\activate.bat`
* **Linux / macOS:** `source .venv/bin/activate`

## 3. Install Dependencies

```bash
pip install -r requirements.txt
```

## 4. Configure Environment Variables

Create or update `.env` in the root directory:

```ini
APIFY_API_TOKEN=your_apify_token_here
APIFY_ACTOR_ID=harshmaur~reddit-scraper
SQLITE_DB_PATH=data/reddit_news.db
```

---

# Running the Application

Launch the interactive CLI menu:

```bash
python -m src.main
```

### CLI Menu Options

```text
====== Reddit Data Acquisition ======
1. Apify Ingestion (Fresh)                # Clears database & ingests fresh posts/comments
2. Apify Ingestion (Update)               # Appends new content; skips duplicates via primary keys
3. Generate Q&A Pairs (from raw data)     # Runs priority-based Q&A pairing with reliability tagging
4. Run NLP Enrichment (Sentiment & Words) # Executes VADER sentiment & case-normalized keyword extraction
5. Generate Aggregated Summary Stats (JSON) # Computes SQLite metrics into summary_stats.json
6. Generate Data Visualizations (PNG Charts)# Renders 6 PNG visualization charts into visualizations/
7. View Stored Data                       # Displays database counts, scores, sentiment & sample Q&As
8. Export to Excel                        # Generates formatted workbook (Reddit Posts, Comments, Q&As)
9. Generate comments.json                 # Exports parent, child, and sibling comment relationships
10. Force Re-Clean Data (HTML & Tags)     # Manually re-runs HTML unescaping & submission cleaning
11. Delete Database                       # Resets database tables to empty state
12. Exit
```

---

# Q&A Detection Strategy

The pipeline extracts Question-Answer pairs using a 4-priority relevance matching strategy:

1. **Question Extraction**: Filters all comments containing question marks (`?`).
2. **Priority 1 (Relevant Direct Reply)**: Matches a question comment directly to comments where `candidate.parent_id == question.comment_id` that achieve minimum text relevance score. Tagged as `match_type: direct_reply`, `status: verified_direct_reply`, `confidence: 0.95`.
3. **Priority 2 (Relevant Thread Sibling)**: Matches to valid sibling comments sharing the same parent (`candidate.parent_id == question.parent_id`) that pass `THRESHOLD_SIBLING (0.25)`. Tagged as `match_type: thread_sibling`, `status: unverified_thread_sibling`, `confidence: 0.70`.
4. **Priority 3 (Strongly Relevant Fallback)**: Matches to non-sibling comments achieving `THRESHOLD_FALLBACK (0.35)` relevance. Tagged as `match_type: fallback_top_score`, `status: unverified_fallback`, `confidence: 0.40`.
5. **Priority 4 (No Answer)**: If no candidate passes the relevance threshold, no pair is created.
6. **Deduplication**: Prevents answer reuse across multiple questions and excludes sub-questions from answer selection.

---

# Technologies Used

- **Language**: Python 3.10+
- **Database**: SQLite 3 (`sqlite3`)
- **Scraping Engine**: Apify API (`requests`) / `harshmaur/reddit-scraper` (with automatic IPv4 DNS fallback)
- **NLP Layer**: `vaderSentiment` (Sentiment Intensity Analyzer) + Regex Keyphrase/Entity Extractor (case-normalized)
- **Analytics & Visualizations**: `matplotlib`, `numpy`, SQLite Aggregation Engine
- **Data Exporters**: `openpyxl` (Excel `.xlsx`), `json` (Hierarchical `comments.json` & `summary_stats.json`)
- **Configuration**: `python-dotenv`