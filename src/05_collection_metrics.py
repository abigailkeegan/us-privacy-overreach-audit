"""Stage 5: how much data each company says it collects — measured, not judged.

For every company's privacy policy + state notice, counts what the company says it collects, using a
published lexicon (data/data_items.csv: 133 specific data items, each mapped to one of the 21 CCPA
categories or "Other"). An item or category counts only in a *collection context*:

* a sentence where the company collects it ("we collect / obtain / receive / gather ..."): spaCy
  confirms a collection verb that isn't negated and whose subject isn't the reader or a third party;
* a line under a collection heading ("Information we collect", "What data do we gather?") — bullet
  lists there often have no verb;
* a row of a CCPA disclosure table, unless its "collected?" column says No.

Rights descriptions ("you can ask which categories we collected") and negations ("we do not collect")
don't count.

Measures per company (kept separate, never combined into a weighted score):
* breadth             — CCPA categories collected (0-21)
* sensitive_breadth   — of the 10 sensitive (CPRA) categories
* items               — distinct specific data items named (granularity)
* sensitive_items     — distinct items in sensitive categories
* other_items         — items outside the CCPA categories (vehicle telemetry, appliance usage, ...)
* sources             — whether data comes directly from you / automatically / from third parties /
                        from data brokers or enrichment
plus words, reading_minutes and fk_grade as controls (longer policies mention more things).

Outputs:
  data/collection_metrics.csv  one row per company (no policy text; in git)
  data/collection_items.csv    one row per company x item with the sentence it came from (not in git)

Measurement error is estimated by a spot-check:
  python src/05_collection_metrics.py --sample 50      writes data/spotcheck_collection.csv to mark
  python src/05_collection_metrics.py --score-sample   precision with a 95% Wilson interval
"""

import argparse
import importlib.util
import math
import re
from pathlib import Path

import pandas as pd
import textstat

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_CSV = ROOT / "data" / "scrape_manifest.csv"
ITEMS_CSV = ROOT / "data" / "data_items.csv"
METRICS_CSV = ROOT / "data" / "collection_metrics.csv"
HITS_CSV = ROOT / "data" / "collection_items.csv"
SPOTCHECK_CSV = ROOT / "data" / "spotcheck_collection.csv"
SEED = 20261201


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rules = _load("rules", "04_extract_rules.py")
nlpx = _load("nlpx", "04_extract_nlp.py")
CATEGORIES, SENSITIVE = rules.CATEGORIES, rules.SENSITIVE

COLLECT_RE = re.compile(r"\b(collect|obtain|receiv|gather|record|captur|acquir)\w*", re.I)
COLLECTION_HEADING = re.compile(
    r"(information|data)\b.{0,25}\b(we|that we|you|is) (collect|gather|receive|obtain|provide|give)"
    r"|what (personal )?(information|data)\b.{0,20}\b(collect|gather)|categories of (personal )?(information|data)\b.{0,20}collect"
    r"|\bcollection of (personal )?(information|data)|\bautomatically collect|\b(information|data) (collected|gathered)\b"
    r"|^\W*(personal )?(information|data) (collection|collected)\W*$"
    r"|\bwe (collect|gather|obtain|receive|process|hold)\b|(information|data)\b.{0,25}\b(we|that we) (process|hold)\b", re.I)
HEADING = re.compile(r"^(\d+\.\s*)?(#{1,6}\s|\*\*[^*]{2,120}\*\*:?$|__[^_]+__$)")
BULLET = re.compile(r"^\s*([-*•▪◦·]|\d+[.)]\s|\(?[a-z]\)\s)")
# Information the reader gives the company is collection too ("you may provide your name ...").
YOU_PROVIDE = re.compile(r"\byou (may |can |might |choose to |will |also )?(provide|give|submit|enter|upload)\b|\byou (may |can )?share\b[^.]{0,60}\bwith us\b", re.I)
TO_OTHERS = re.compile(r"\b(third[- ]part|advertis|other users|friends|the public|publicly|partners)", re.I)


def is_heading(line: str) -> bool:
    """Markdown/bold headings, and plain-text headings (PDFs): a short line that isn't a bullet or a
    sentence and reads like a title (ends with ':' or '?', all caps, or mostly capitalized words)."""
    if HEADING.match(line):
        return True
    words = line.split()
    if not words or len(words) > 12 or BULLET.match(line) or line.rstrip().endswith((".", ",", ";")):
        return False
    caps = sum(w[:1].isupper() for w in words if w[:1].isalpha()) / max(1, sum(w[:1].isalpha() for w in words))
    return line.rstrip().endswith((":", "?")) or line.isupper() or caps >= 0.6 or bool(COLLECTION_HEADING.search(line))


def unwrap(text: str) -> str:
    """Join lines a PDF broke mid-sentence: a line not ending in punctuation followed by one
    starting in lower case."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if out and out[-1] and not out[-1].startswith("|") and s[:1].islower() \
                and not out[-1].rstrip().endswith((".", ":", ";", "!", "?")):
            out[-1] = out[-1].rstrip() + " " + s
        else:
            out.append(s)
    return "\n".join(out)
# Descriptions of the reader's rights mention what a company "collected" without stating that it does.
YOUR_RIGHTS = re.compile(r"\byou (may|can|might|have the right to|are entitled to|also have the right to)\b[^.]{0,30}"
                         r"\b(ask|request|know|access|obtain|receive a copy|find out)", re.I)
NEGATED_COLLECTION = re.compile(r"\b(do|does|will|did)\s+not\s+(knowingly\s+)?(collect|gather|obtain|receive)|\bnever (collect|gather)"
                                r"|\bnot collected\b|\bno (personal )?(information|data) is collected", re.I)
SOURCES = {
    "source_direct": re.compile(r"\b(information|data) (that )?you (provide|give|submit|enter)|\byou (provide|give) (it )?(to )?us\b"
                                r"|\bdirectly from you", re.I),
    "source_automatic": re.compile(r"\bautomatically (collect|gather|receive|log|record)|\bcollected automatically", re.I),
    "source_third_party": re.compile(r"\b(from|by) (third[- ]part(y|ies)|our (business |marketing )?partners|other sources"
                                     r"|other companies|social (media )?networks|service providers)", re.I),
    "source_data_broker": rules._FLAG_RE["data_broker_enrichment"],
}


def load_items(path: Path = ITEMS_CSV) -> list[tuple[str, str, re.Pattern]]:
    df = pd.read_csv(path)
    bad = set(df["category"]) - set(CATEGORIES) - {"Other"}
    if bad:
        raise ValueError(f"Unknown categories in {path.name}: {bad}")
    return [(r.item, r.category, re.compile(r.pattern, re.I)) for r in df.itertuples()]


def collection_lines(text: str, nlp) -> list[tuple[str, str]]:
    """(context, line) for every line that states collection."""
    out, in_section, header = [], False, []
    prose = []
    for raw in unwrap(text).splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("|"):
            cells = rules.table_cells(line)
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            has_cat = any(rules._CAT_RE[c].search(line) for c in CATEGORIES)
            if not has_cat and any(rules.column_kind(c) for c in cells):
                header = cells
                continue
            if has_cat:
                said_no = any(i < len(header) and "collected" in rules.column_kind(header[i]) and rules.NO_VALUE.match(cell)
                              for i, cell in enumerate(cells))
                if not said_no and not NEGATED_COLLECTION.search(line):
                    out.append(("table", line))
            continue
        header = []
        if is_heading(line):
            in_section = bool(COLLECTION_HEADING.search(line))
            if in_section and len(line.split()) > 15:      # heading and its section text on one line
                out.append(("section", line))
            continue
        if rules.RIGHTS_TALK.search(line) or YOUR_RIGHTS.search(line) or NEGATED_COLLECTION.search(line):
            continue
        if in_section:
            out.append(("section", line))
        else:
            prose.append(line)
    # Prose: sentences with a non-negated collection verb by the company (spaCy).
    sentences = [s for l in prose for s in rules.lines(l)]
    candidates = [s for s in sentences if COLLECT_RE.search(s)]
    for sent, doc in zip(candidates, nlp.pipe(candidates, batch_size=64)):
        if nlpx.verb_ok(doc, nlpx.COLLECT_LEMMAS):
            out.append(("sentence", sent))
    for sent in sentences:
        if YOU_PROVIDE.search(sent) and not COLLECT_RE.search(sent) and not TO_OTHERS.search(sent):
            out.append(("sentence", sent))
    return out


def measure(text: str, items, nlp) -> tuple[dict, list[dict]]:
    """Company-level measures and item-level hits for one company's text."""
    found_items: dict[str, tuple[str, str, str]] = {}      # item -> (category, context, evidence)
    found_cats: set[str] = set()
    for context, line in collection_lines(text, nlp):
        for item, cat, pattern in items:
            if item not in found_items and pattern.search(line):
                found_items[item] = (cat, context, line[:400])
        for cat in CATEGORIES:
            if rules._CAT_RE[cat].search(line):
                found_cats.add(cat)
    found_cats |= {cat for cat, _, _ in found_items.values() if cat != "Other"}
    words = len(text.split())
    row = {
        "breadth": len(found_cats),
        "sensitive_breadth": len(found_cats & SENSITIVE),
        "items": len(found_items),
        "sensitive_items": sum(1 for c, _, _ in found_items.values() if c in SENSITIVE),
        "other_items": sum(1 for c, _, _ in found_items.values() if c == "Other"),
        **{name: bool(rx.search(text)) for name, rx in SOURCES.items()},
        "words": words,
        "reading_minutes": round(words / 200, 1),
        "fk_grade": round(textstat.flesch_kincaid_grade(text[:200000]), 1),
        **{f"cat_{c}": c in found_cats for c in CATEGORIES},
    }
    hits = [{"item": i, "category": c, "context": ctx, "evidence": ev} for i, (c, ctx, ev) in found_items.items()]
    return row, hits


def run(companies: list[str] | None = None, nlp=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    if nlp is None:
        import spacy
        nlp = spacy.load("en_core_web_sm", disable=["ner"])
    manifest = pd.read_csv(MANIFEST_CSV, keep_default_na=False)
    pol = manifest[manifest["doc_type"] == "policy"]
    tiers = dict(zip(manifest["company"], manifest["utility_tier"]))
    has_state = set(manifest.loc[(manifest["doc_type"] == "state_notice") & (manifest["quality"] == "ok"), "company"])
    items = load_items()
    rows, hits = [], []
    texts = rules.company_texts(manifest, companies)
    for n, (company, text) in enumerate(texts.items(), 1):
        row, h = measure(text, items, nlp)
        rows.append({"company": company, "utility_tier": tiers.get(company, ""),
                     "has_state_notice": company in has_state, **row})
        hits += [{"company": company, **x} for x in h]
        if n % 50 == 0:
            print(f"  {n}/{len(texts)}", flush=True)
    metrics = pd.DataFrame(rows).sort_values(["utility_tier", "company"])
    missing = sorted(set(pol["company"]) - set(metrics["company"])) if companies is None else []
    if missing:
        print(f"No usable policy text (not measured): {len(missing)} companies")
    return metrics, pd.DataFrame(hits, columns=["company", "item", "category", "context", "evidence"])


# --- spot-check --------------------------------------------------------------------------

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def draw_sample(hits: pd.DataFrame, n: int, seed: int = SEED) -> pd.DataFrame:
    sample = hits.sample(n=min(n, len(hits)), random_state=seed).reset_index(drop=True)
    sample["correct"] = ""      # fill Y if the evidence says the company collects this item, else N
    sample["note"] = ""
    return sample[["company", "item", "category", "context", "evidence", "correct", "note"]]


def score_sample(sample: pd.DataFrame) -> dict:
    marked = sample["correct"].astype(str).str.strip().str.upper().isin(["Y", "N"])
    s = sample[marked]
    k, n = int((s["correct"].str.strip().str.upper() == "Y").sum()), len(s)
    lo, hi = wilson(k, n)
    return {"marked": n, "correct": k, "precision": k / n if n else float("nan"), "ci_low": lo, "ci_high": hi,
            "by_context": s.groupby("context")["correct"].apply(lambda x: f"{(x.str.upper() == 'Y').sum()}/{len(x)}").to_dict()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--companies", nargs="+")
    parser.add_argument("--sample", type=int, help="write a random spot-check sample of this many hits")
    parser.add_argument("--score-sample", action="store_true", help="score the marked spot-check sample")
    args = parser.parse_args()
    if args.score_sample:
        r = score_sample(pd.read_csv(SPOTCHECK_CSV, keep_default_na=False))
        print(f"Marked {r['marked']}: {r['correct']} correct -> precision {r['precision']:.0%} "
              f"(95% CI {r['ci_low']:.0%}-{r['ci_high']:.0%}); by context: {r['by_context']}")
        return
    if args.sample:
        hits = pd.read_csv(HITS_CSV, keep_default_na=False)
        if SPOTCHECK_CSV.exists() and (pd.read_csv(SPOTCHECK_CSV, keep_default_na=False)["correct"] != "").any():
            raise SystemExit(f"{SPOTCHECK_CSV.relative_to(ROOT)} already has marks; not overwriting.")
        draw_sample(hits, args.sample).to_csv(SPOTCHECK_CSV, index=False)
        print(f"Wrote {args.sample} random hits to {SPOTCHECK_CSV.relative_to(ROOT)}: mark 'correct' Y or N.")
        return
    metrics, hits = run(args.companies)
    metrics.to_csv(METRICS_CSV, index=False)
    hits.to_csv(HITS_CSV, index=False)
    print(f"Measured {len(metrics)} companies -> {METRICS_CSV.relative_to(ROOT)}; {len(hits)} item hits -> "
          f"{HITS_CSV.relative_to(ROOT)}")
    print(metrics.groupby("utility_tier")[["breadth", "sensitive_breadth", "items", "sensitive_items"]].median().to_string())


if __name__ == "__main__":
    main()
