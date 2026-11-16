import sys
import sqlite3
import requests
from src.database import DatabaseManager
from src.view_data import view_stored_data
from src.apify_pipeline import ApifyIngestionPipeline
from src.qa_generator import QAGenerator
from src.excel_exporter import export_to_excel
from src.logger import get_logger

logger = get_logger(__name__)

from src.processors.nlp_enrichment import NLPEnricher
from src.json_exporter import export_comments_to_json
from src.analysis import generate_summary_stats
from src.visualizations import generate_visualizations

def main():
    db = DatabaseManager()
    apify_pipeline = ApifyIngestionPipeline()
    qa_generator = QAGenerator()
    nlp_enricher = NLPEnricher()
    
    while True:
        print("\n====== Reddit Data Acquisition ======")
        print("1. Apify Ingestion (Fresh)")
        print("2. Apify Ingestion (Update)")
        print("3. Generate Q&A Pairs (from raw data)")
        print("4. Run NLP Enrichment (Sentiment & Keywords)")
        print("5. Generate Aggregated Summary Stats (JSON)")
        print("6. Generate Data Visualizations (PNG Charts)")
        print("7. View Stored Data")
        print("8. Export to Excel")
        print("9. Generate comments.json (Parent / Child / Sibling Data)")
        print("10. Force Re-Clean Data (HTML & Boilerplate)")
        print("11. Delete Database")
        print("12. Exit")
        
        try:
            choice = input("Enter your choice (1-12): ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting...")
            break
            
        if choice == "1":
            print("\nApify Ingestion (Fresh - clearing database first)...")
            db.clear_database()
            try:
                subreddit = input("Enter subreddit (default: news): ").strip() or "news"
                try:
                    limit = int(input("Enter post limit (default: 10): ").strip() or "10")
                except ValueError:
                    limit = 10
                apify_pipeline.run_full_ingestion(subreddit=subreddit, limit=limit)
            except (requests.RequestException, sqlite3.Error, KeyError, TypeError, ValueError) as e:
                logger.error(f"Apify ingestion failed: {e}", exc_info=True)
                
        elif choice == "2":
            print("\nApify Ingestion (Update - adding new data)...")
            try:
                subreddit = input("Enter subreddit (default: news): ").strip() or "news"
                try:
                    limit = int(input("Enter post limit (default: 10): ").strip() or "10")
                except ValueError:
                    limit = 10
                apify_pipeline.run_full_ingestion(subreddit=subreddit, limit=limit)
            except (requests.RequestException, sqlite3.Error, KeyError, TypeError, ValueError) as e:
                logger.error(f"Apify ingestion failed: {e}", exc_info=True)
                
        elif choice == "3":
            print("\nGenerating Q&A Pairs from raw data...")
            try:
                result = qa_generator.run_for_all_posts()
                print(f"\nQ&A Generation Results:")
                print(f"  Posts processed: {result['posts_processed']}")
                print(f"  Q&A pairs generated: {result['qa_pairs_generated']}")
            except (sqlite3.Error, KeyError, TypeError, ValueError) as e:
                logger.error(f"Q&A generation failed: {e}", exc_info=True)

        elif choice == "4":
            print("\nRunning NLP Enrichment (Sentiment Analysis & Keyword/Entity Extraction)...")
            try:
                result = nlp_enricher.enrich_database(db)
                print(f"\nNLP Enrichment Results:")
                print(f"  Posts enriched:    {result['posts_enriched']}")
                print(f"  Comments enriched: {result['comments_enriched']}")
            except Exception as e:
                logger.error(f"NLP enrichment failed: {e}", exc_info=True)

        elif choice == "5":
            print("\nGenerating Aggregated Summary Statistics...")
            try:
                stats = generate_summary_stats()
                print(f"\nSummary stats generated in 'summary_stats.json'. Total Posts: {stats['metadata']['total_posts']}, Total Comments: {stats['metadata']['total_comments']}")
            except Exception as e:
                logger.error(f"Failed to generate summary stats: {e}", exc_info=True)

        elif choice == "6":
            print("\nGenerating Data Visualization PNG Charts...")
            try:
                charts = generate_visualizations()
                print(f"\nVisualizations successfully saved to 'visualizations/' directory:")
                for k, p in charts.items():
                    print(f"  - {k}: {p}")
            except Exception as e:
                logger.error(f"Failed to generate visualizations: {e}", exc_info=True)
                
        elif choice == "7":
            print("\nViewing Stored Data...")
            try:
                view_stored_data()
            except (sqlite3.Error, UnicodeError) as e:
                logger.error(f"Failed to view stored data: {e}", exc_info=True)
                
        elif choice == "8":
            print("\nExporting Database to Excel...")
            try:
                filename = input("Enter output filename (default: reddit_data_export.xlsx): ").strip() or "reddit_data_export.xlsx"
                export_to_excel(filename)
            except (sqlite3.Error, OSError) as e:
                logger.error(f"Failed to export to Excel: {e}", exc_info=True)

        elif choice == "9":
            print("\nGenerating comments.json with Parent-Child-Sibling relationships...")
            try:
                filename = input("Enter output filename (default: comments.json): ").strip() or "comments.json"
                out_path = export_comments_to_json(filename)
                print(f"\nSuccessfully generated {out_path} with parent, child, and sibling comment data!")
            except Exception as e:
                logger.error(f"Failed to generate comments.json: {e}", exc_info=True)

        elif choice == "10":
            print("\nForce Re-cleaning Data (HTML entities & submission boilerplate)...")
            try:
                db.force_clean_existing_data()
                print("Data cleaning completed successfully.")
            except sqlite3.Error as e:
                logger.error(f"Data re-cleaning failed: {e}", exc_info=True)
                
        elif choice == "11":
            confirm = input("Are you sure you want to delete all database tables? (y/N): ").strip().lower()
            if confirm in ("y", "yes"):
                print("\nDeleting Database...")
                db.clear_database()
                print("Database deleted successfully.")
            else:
                print("Deletion cancelled.")
                
        elif choice == "12":
            print("Exiting application. Goodbye!")
            break
            
        else:
            print("Invalid choice. Please enter a number between 1 and 12.")

if __name__ == "__main__":
    logger.info("Initializing Application...")
    try:
        main()
    except Exception as e:
        logger.critical(f"Application crashed: {e}", exc_info=True)
        sys.exit(1)