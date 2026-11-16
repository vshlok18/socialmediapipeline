from pathlib import Path
import pandas as pd

original = Path("event_grouping/data/pairs/post_pairs_weak_v1.csv")
rebuilt = Path("event_grouping/data/pairs/local_rebuild_check/post_pairs_weak_v1.csv")

def inspect_file(path):
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n")
    lf_only = raw.count(b"\n") - crlf

    print(f"\n{path}")
    print("Size:", len(raw))
    print("CRLF lines:", crlf)
    print("LF-only lines:", lf_only)

inspect_file(original)
inspect_file(rebuilt)

df_original = pd.read_csv(
    original, dtype=str, keep_default_na=False, encoding="utf-8-sig"
)
df_rebuilt = pd.read_csv(
    rebuilt, dtype=str, keep_default_na=False, encoding="utf-8-sig"
)

print("\n--- CSV STRUCTURE ---")
print("Original shape:", df_original.shape)
print("Rebuilt shape:", df_rebuilt.shape)
print("Same columns:", set(df_original.columns) == set(df_rebuilt.columns))

if set(df_original.columns) != set(df_rebuilt.columns):
    print("Original-only columns:", set(df_original.columns) - set(df_rebuilt.columns))
    print("Rebuilt-only columns:", set(df_rebuilt.columns) - set(df_original.columns))
    raise SystemExit("FAIL: Column structures differ.")

if df_original["pair_id"].duplicated().any() or df_rebuilt["pair_id"].duplicated().any():
    raise SystemExit("FAIL: Duplicate pair IDs found.")

original_ids = set(df_original["pair_id"])
rebuilt_ids = set(df_rebuilt["pair_id"])

print("\n--- PAIR ID COMPARISON ---")
print("Same pair IDs:", original_ids == rebuilt_ids)
print("Original-only pairs:", len(original_ids - rebuilt_ids))
print("Rebuilt-only pairs:", len(rebuilt_ids - original_ids))

if original_ids != rebuilt_ids:
    print("Examples missing from rebuilt:", list(original_ids - rebuilt_ids)[:5])
    print("Examples extra in rebuilt:", list(rebuilt_ids - original_ids)[:5])
    raise SystemExit("FAIL: Pair ID sets differ.")

columns = sorted(df_original.columns - {"pair_id"}) if False else sorted(
    col for col in df_original.columns if col != "pair_id"
)

a = df_original.set_index("pair_id").sort_index()[columns]
b = df_rebuilt.set_index("pair_id").sort_index()[columns]

differences = a.ne(b)
mismatch_count = int(differences.to_numpy().sum())

print("\n--- CELL-BY-CELL COMPARISON ---")
print("Mismatched cells:", mismatch_count)

if mismatch_count:
    locations = differences.stack()
    locations = locations[locations].index[:10]

    print("\nFirst differences:")
    for pair_id, column in locations:
        print(
            f"Pair: {pair_id} | Column: {column}\n"
            f"Original: {a.loc[pair_id, column]!r}\n"
            f"Rebuilt:  {b.loc[pair_id, column]!r}\n"
        )
    raise SystemExit("FAIL: CSV contents differ.")

print("\nSUCCESS: Both CSVs contain exactly the same pair records and values.")
print("The SHA-256 difference is due to file-level formatting or serialization.")
