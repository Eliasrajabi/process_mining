#!/usr/bin/env python3
"""
Clean Danish educational CSV data and export:
  - one cleaned CSV of everything
  - per-level CSVs (master / bachelor / diplom)
  - per-level XES event logs

Usage:
    python src/analysis/clean_and_export.py

Notes:
  - The script auto-detects the project root by walking upwards from its
    own location until it finds a `data/` folder or `.git` directory.
  - The CSV encoding is auto-detected (tries utf-8-sig, utf-8, cp1252,
    latin-1 in order). Your file uses cp1252 (Windows-1252 / Danish
    Excel default), which contains single-byte characters like 0xf8 = 'ø'.
"""

import sys
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime
import xml.etree.ElementTree as ET
from xml.dom import minidom


# ============================================================
# 1. PATHS – resolved relative to this script, not the CWD
# ============================================================
def find_project_root(start: Path, markers=("data", ".git", "pyproject.toml")) -> Path:
    """Walk upwards from `start` until a marker folder/file is found."""
    for parent in [start, *start.parents]:
        for m in markers:
            if (parent / m).exists():
                return parent
    return start  # fallback

SCRIPT_DIR   = Path(__file__).resolve().parent
PROJECT_ROOT = find_project_root(SCRIPT_DIR)

RAW_PATH     = PROJECT_ROOT / "data" / "data.csv"
OUTPUT_DIR   = PROJECT_ROOT / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# --- CSV outputs ---
CLEANED_CSV  = OUTPUT_DIR / "cleaned_data.csv"
MASTER_CSV   = OUTPUT_DIR / "master.csv"
BACHELOR_CSV = OUTPUT_DIR / "bachelor.csv"
DIPLOM_CSV   = OUTPUT_DIR / "diplom.csv"

# --- XES outputs ---
MASTER_XES   = OUTPUT_DIR / "master.xes"
BACHELOR_XES = OUTPUT_DIR / "bachelor.xes"
DIPLOM_XES   = OUTPUT_DIR / "diplom.xes"

# --- Diagnostics ---
print("=" * 60)
print("PATHS")
print("=" * 60)
print(f"  Script dir   : {SCRIPT_DIR}")
print(f"  Project root : {PROJECT_ROOT}")
print(f"  Raw data     : {RAW_PATH}")
print(f"  Output dir   : {OUTPUT_DIR}")
print("=" * 60)

if not RAW_PATH.is_file():
    print(f"\nERROR: raw data file not found at:\n  {RAW_PATH}\n")
    print("Fix one of these:")
    print(f"  1. Move your CSV to  {RAW_PATH}")
    print(f"  2. Or edit RAW_PATH at the top of this script.")
    sys.exit(1)


# ============================================================
# 2. LOAD – with encoding auto-detection
# ============================================================
print(f"\n[1/8] Loading {RAW_PATH.name} ...")

ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
df = None
last_err = None

for enc in ENCODINGS:
    try:
        df = pd.read_csv(
            RAW_PATH,
            sep=";",
            encoding=enc,
            dtype=str,
            keep_default_na=False,
        )
        print(f"      Successfully decoded with encoding: {enc}")
        break
    except UnicodeDecodeError as e:
        last_err = e
        print(f"      Encoding '{enc}' failed: {e}")
        continue

if df is None:
    print("\nERROR: could not decode the file with any known encoding.")
    print(f"Last error: {last_err}")
    sys.exit(1)

print(f"      Loaded {len(df)} rows, {len(df.columns)} columns")
print(f"      Columns: {list(df.columns)}")


# ============================================================
# 3. BASIC CLEANING
# ============================================================
print("\n[2/8] Cleaning whitespace and empty values ...")
for col in df.columns:
    df[col] = df[col].astype(str).str.strip()
df = df.replace("", np.nan)

essential = ["STUDIENR", "KURSKODE", "BEDOMMELSESDATO"]
before = len(df)
df = df.dropna(subset=essential)
print(f"      Dropped {before - len(df)} rows missing essential fields")

df["UDPROVNING"] = df["UDPROVNING"].fillna("Unknown")
df["CENSUR"]     = df["CENSUR"].fillna("Unknown")
df["KURSTXT"]    = df["KURSTXT"].fillna(df["KURSKODE"])
df["SKALA"]      = df["SKALA"].fillna("Unknown")


# ============================================================
# 4. PARSE DATES
# ============================================================
print("[3/8] Parsing dates ...")

def parse_date(d):
    if pd.isna(d):
        return pd.NaT
    d = str(d).strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(d, fmt)
        except ValueError:
            continue
    return pd.NaT

df["TIMESTAMP"] = df["BEDOMMELSESDATO"].apply(parse_date)
before = len(df)
df = df.dropna(subset=["TIMESTAMP"])
print(f"      Dropped {before - len(df)} rows with unparseable dates")
print(f"      Date range: {df['TIMESTAMP'].min().date()} -> {df['TIMESTAMP'].max().date()}")

df = df.sort_values(["STUDIENR", "TIMESTAMP"]).reset_index(drop=True)


# ============================================================
# 5. NORMALISE GRADES
# ============================================================
print("[4/8] Normalising grades ...")

GRADE_MAP = {
    "BE": "PASS",
    "IB": "FAIL",
    "IG": "INCOMPLETE",
    "EM": "ABSENT",
    "S":  "WITHDRAWN",
}

def normalise_grade(g):
    if pd.isna(g):
        return "UNKNOWN"
    g = str(g).strip().upper()
    if g in GRADE_MAP:
        return GRADE_MAP[g]
    try:
        return str(float(g.replace(",", ".")))
    except ValueError:
        return "UNKNOWN"

df["GRADE"] = df["BEDOMMELSE"].apply(normalise_grade)


# ============================================================
# 6. NORMALISE ECTS
# ============================================================
df["ECTS_NUM"] = pd.to_numeric(
    df["ECTS"].astype(str).str.replace(",", "."),
    errors="coerce",
)


# ============================================================
# 7. CLASSIFY PROGRAMME LEVEL
# ============================================================
print("[5/8] Classifying programme levels ...")

def classify_level(prog):
    if pd.isna(prog):
        return "UNKNOWN"
    p = str(prog).lower()
    if "ing.prof.bach" in p or "ing. prof. bach" in p:
        return "DIPLOM"
    if "cand.polyt" in p or "cand.tech" in p or "cand.merc" in p:
        return "MASTER"
    if "ing.bach" in p or "ingeniør bach" in p or "ingeniřr bach" in p:
        return "BACHELOR"
    return "UNKNOWN"

df["LEVEL"] = df["UDDANNELSE"].apply(classify_level)


# ============================================================
# 8. DEDUPLICATE
# ============================================================
print("[6/8] Removing duplicates ...")
dupe_cols = ["STUDIENR", "KURSKODE", "TIMESTAMP", "GRADE"]
before = len(df)
df = df.drop_duplicates(subset=dupe_cols, keep="first")
print(f"      Removed {before - len(df)} duplicate rows")


# ============================================================
# 9. SPLIT BY LEVEL (used by both CSV and XES exporters)
# ============================================================
master_df   = df[df["LEVEL"] == "MASTER"].copy()
bachelor_df = df[df["LEVEL"] == "BACHELOR"].copy()
diplom_df   = df[df["LEVEL"] == "DIPLOM"].copy()

print(f"\n[7/8] Split by level:")
print(f"      MASTER   : {len(master_df):>5} rows   "
      f"({master_df['STUDIENR'].nunique()} students)")
print(f"      BACHELOR : {len(bachelor_df):>5} rows   "
      f"({bachelor_df['STUDIENR'].nunique()} students)")
print(f"      DIPLOM   : {len(diplom_df):>5} rows   "
      f"({diplom_df['STUDIENR'].nunique()} students)")


# ============================================================
# 10. SAVE ALL CSVs
# ============================================================
print(f"\n[8/8] Saving CSVs ...")

def save_csv(subset: pd.DataFrame, path: Path) -> None:
    subset.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"      Wrote {path.name:<18}  rows={len(subset):>5}")

# Full cleaned dataset
df.to_csv(CLEANED_CSV, index=False, encoding="utf-8-sig")
print(f"      Wrote {CLEANED_CSV.name:<18}  rows={len(df):>5}")

# Per-level CSVs
save_csv(master_df,   MASTER_CSV)
save_csv(bachelor_df, BACHELOR_CSV)
save_csv(diplom_df,   DIPLOM_CSV)


# ============================================================
# 11. SUMMARY
# ============================================================
print("\n" + "=" * 60)
print("CLEANED DATA SUMMARY")
print("=" * 60)
print(f"Total rows          : {len(df)}")
print(f"Unique students     : {df['STUDIENR'].nunique()}")
print(f"Unique courses      : {df['KURSKODE'].nunique()}")
print(f"Date range          : {df['TIMESTAMP'].min().date()} -> {df['TIMESTAMP'].max().date()}")
print(f"\nRows per level:")
print(df["LEVEL"].value_counts().to_string())
print(f"\nTop 10 grades:")
print(df["GRADE"].value_counts().head(10).to_string())
print(f"\nTop 10 exam types:")
print(df["UDPROVNING"].value_counts().head(10).to_string())
print("=" * 60 + "\n")


# ============================================================
# 12. XES BUILDER
# ============================================================
def build_xes(df_subset: pd.DataFrame, output_path: Path, level_name: str) -> None:
    """Build an XES 1.0 file from a dataframe subset."""
    if len(df_subset) == 0:
        print(f"  WARNING: {level_name} is empty, skipping {output_path.name}")
        return

    root = ET.Element("log", {
        "xes.version":      "1.0",
        "xes.features":     "nested-attributes",
        "openXES.version":  "1.0",
        "openXES.features": "nested-attributes",
        "xmlns":            "http://www.xes-standard.org/",
    })

    # Extensions
    ET.SubElement(root, "extension", {
        "name": "Concept", "prefix": "concept",
        "uri": "http://www.xes-standard.org/concept.xesext",
    })
    ET.SubElement(root, "extension", {
        "name": "Time", "prefix": "time",
        "uri": "http://www.xes-standard.org/time.xesext",
    })
    ET.SubElement(root, "extension", {
        "name": "Lifecycle", "prefix": "lifecycle",
        "uri": "http://www.xes-standard.org/lifecycle.xesext",
    })

    # Global trace attributes
    gt = ET.SubElement(root, "global", {"scope": "trace"})
    ET.SubElement(gt, "string", {"key": "concept:name", "value": "Case ID"})
    ET.SubElement(gt, "string", {"key": "level",        "value": level_name})

    # Global event attributes
    ge = ET.SubElement(root, "global", {"scope": "event"})
    ET.SubElement(ge, "string", {"key": "concept:name", "value": "Activity"})
    ET.SubElement(ge, "date",   {"key": "time:timestamp",
                                 "value": "1970-01-01T00:00:00.000+00:00"})
    ET.SubElement(ge, "string", {"key": "lifecycle:transition",
                                 "value": "complete"})

    # One trace per student
    for student, group in df_subset.groupby("STUDIENR", sort=True):
        trace = ET.SubElement(root, "trace")

        ET.SubElement(trace, "string", {
            "key": "concept:name", "value": str(student)
        })
        ET.SubElement(trace, "string", {
            "key": "level", "value": level_name
        })

        modes = group["UDDANNELSE"].mode()
        prog = modes.iloc[0] if not modes.empty else "Unknown"
        ET.SubElement(trace, "string", {
            "key": "programme", "value": str(prog)
        })
        ET.SubElement(trace, "int", {
            "key": "num_events", "value": str(len(group))
        })

        for _, row in group.iterrows():
            event = ET.SubElement(trace, "event")

            activity = row["KURSTXT"] if pd.notna(row["KURSTXT"]) else row["KURSKODE"]
            ET.SubElement(event, "string", {
                "key": "concept:name", "value": str(activity)
            })

            ts = row["TIMESTAMP"]
            ts_str = ts.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "+00:00"
            ET.SubElement(event, "date", {
                "key": "time:timestamp", "value": ts_str
            })

            ET.SubElement(event, "string", {
                "key": "lifecycle:transition", "value": "complete"
            })

            def add_str(key, val):
                ET.SubElement(event, "string", {"key": key, "value": str(val)})

            def add_float(key, val):
                if pd.notna(val):
                    ET.SubElement(event, "float", {"key": key, "value": str(val)})

            add_str("course_code",   row["KURSKODE"])
            add_str("course_title",  row["KURSTXT"])
            add_str("grade",         row["GRADE"])
            add_str("grading_scale", row["SKALA"])
            add_str("exam_type",     row["UDPROVNING"])
            add_str("censorship",    row["CENSUR"])
            add_str("programme",     row["UDDANNELSE"] if pd.notna(row["UDDANNELSE"]) else "")
            add_float("ects",        row["ECTS_NUM"])

    # Pretty-print
    xml_str = ET.tostring(root, encoding="utf-8")
    pretty = minidom.parseString(xml_str).toprettyxml(indent="  ")
    pretty = "\n".join(line for line in pretty.split("\n") if line.strip())

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(pretty)

    print(f"      Wrote {output_path.name:<18}  "
          f"traces={df_subset['STUDIENR'].nunique():>4}  "
          f"events={len(df_subset):>5}")


# ============================================================
# 13. EXPORT XES FILES
# ============================================================
print("Exporting XES files ...")
build_xes(master_df,   MASTER_XES,   "Master")
build_xes(bachelor_df, BACHELOR_XES, "Bachelor")
build_xes(diplom_df,   DIPLOM_XES,   "Diplom")

print("\nDone.")