"""Stage 4: how much data each company says it collects — measured, not judged.

For every company's privacy policy + state notice, counts what the company says it collects, using a
published lexicon (data/data_items.csv: 136 specific data items, each mapped to one of the 22 CCPA
categories or "Other"). An item or category counts only in a *collection context*:

* a sentence where the company collects it ("we collect / obtain / receive / gather ..."): spaCy
  confirms a collection verb that isn't negated and whose subject isn't the reader or a third party;
* a line under a collection heading ("Information we collect", "What data do we gather?") — bullet
  lists there often have no verb;
* a row of a CCPA disclosure table, unless its "collected?" column says No, or a company's own table row under a
  collection heading whose first cell names a kind of data;
* "we use cookies / pixel tags / web beacons ...", for the tracking items only.

Rights descriptions ("you can ask which categories we collected") and negations ("we do not collect")
don't count.

Measures per company (kept separate, never combined into a weighted score):
* breadth             — CCPA categories collected (0-22, with children's information)
* sensitive_breadth   — of the 11 sensitive categories (10 CPRA, and children's information)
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
  python src/04_collection_metrics.py --sample 50      writes data/spotcheck_<number>_<date>_collection_round1.xlsx to mark,
                                                       with the matched words in bold
  python src/04_collection_metrics.py --score-sample   precision with a 95% Wilson interval
  add --round 2 (3, ...) for a fresh sample after fixes, in its own file
  add --kind sensitive for counted sensitive-category hits only, --kind left_out for items left out as
  legal definition lists (to check that the rule leaves out boilerplate, not real claims)
"""

import argparse
import importlib.util
import math
import re
from datetime import date
from pathlib import Path

import pandas as pd
import textstat
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_CSV = ROOT / "data" / "scrape_manifest.csv"
ITEMS_CSV = ROOT / "data" / "data_items.csv"
METRICS_CSV = ROOT / "data" / "collection_metrics.csv"
HITS_CSV = ROOT / "data" / "collection_items.csv"
MISSED_CSV = ROOT / "data" / "collection_missed.csv"     # items named in a policy but not counted (for recall)
PRECISION = 0.86                                         # spot-check round 6, used in the recall estimate
SPOTCHECK_DIR = ROOT / "data"
SPOTCHECK_NAME = re.compile(r"spotcheck_(?P<number>\d{2,})_\d{4}-\d{2}-\d{2}_(?P<label>\w+)\.(csv|xlsx)")


KINDS = {"all": "collection", "sensitive": "sensitive", "left_out": "left_out", "lead_in": "lead_in",
         "recall_fixes": "recall_fixes", "missed": "missed", "missed_fixes": "missed_fixes",
         "sample_fixes": "sample_fixes", "changes": "changes", "rule_fixes": "rule_fixes", "by_tier": "by_tier"}
# recall_fixes, missed_fixes and sample_fixes are scoring only: each was drawn once from a before/after comparison, of
# the hits the low-outlier fixes (2026-12-04) and the recall-sample fixes (2026-12-13) added, and every hit the
# added-hits-sample fixes (2026-12-13) removed or added (`change`; Y on a removed hit means it was wrongly removed).
# changes is 30 added and 30 removed company-items, drawn once from the 405 that the sensitive-category fixes and the
# trafilatura fix (both 2026-12-19) changed; `round` says which. rule_fixes is 30 of the 63 company-items the
# changed-hits fixes (2026-12-20) added. by_tier is the same number of counted hits from each tier, in random order and
# without the tier, so the marks aren't swayed by it; scoring looks the tier up and reports precision per tier.


def spotcheck_path(round_: int, kind: str = "all") -> Path:
    """The sample's file, data/spotcheck_<number>_<date drawn>_<label>.xlsx (.csv up to 18): numbered in the order the samples were drawn
    (spotcheck_04_2026-12-02_sensitive.csv). The label is the kind, plus the round for a kind drawn more than once.
    A sample that doesn't exist yet gets the next number and today's date."""
    label = KINDS[kind] + (f"_round{round_}" if kind == "all" or round_ > 1 else "")
    numbered = {f: m for f in SPOTCHECK_DIR.glob("spotcheck_*") if (m := SPOTCHECK_NAME.fullmatch(f.name))}
    drawn = [f for f, m in numbered.items() if m["label"] == label]
    if len(drawn) > 1:
        raise SystemExit(f"More than one {label} sample: {', '.join(sorted(f.name for f in drawn))}")
    if drawn:
        return drawn[0]
    number = max((int(m["number"]) for m in numbered.values()), default=0) + 1
    return SPOTCHECK_DIR / f"spotcheck_{number:02d}_{date.today().isoformat()}_{label}.xlsx"


def sample_pool(hits: pd.DataFrame, kind: str = "all") -> pd.DataFrame:
    """all: every counted hit; sensitive: counted hits in the sensitive (CPRA) categories; left_out:
    items named only in a legal definition list, which are not counted."""
    counted = hits["counted"].astype(str) == "True" if "counted" in hits else pd.Series(True, index=hits.index)
    if kind == "left_out":
        return hits[~counted]
    if kind in ("recall_fixes", "missed_fixes", "sample_fixes", "changes", "rule_fixes"):
        raise SystemExit(f"The {kind} sample was drawn once from a before/after comparison; it can be scored, not redrawn.")
    if kind == "missed":
        return hits                     # the pool is data/collection_missed.csv itself
    if kind == "lead_in":
        return hits[counted & (hits["context"] == "lead_in")]
    pool = hits[counted]
    return pool[pool["category"].isin(SENSITIVE)] if kind == "sensitive" else pool
SEED = 20261201


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rules = _load("policy_text", "policy_text.py")
nlpx = rules      # the grammar check (verb_ok) lives in the same module
CATEGORIES, SENSITIVE = rules.CATEGORIES, rules.SENSITIVE

COLLECT_RE = re.compile(r"\b(collect|obtain|receiv|gather|record|captur|acquir)\w*", re.I)
COLLECTION_HEADING = re.compile(
    r"(information|data)\b.{0,25}\b(we|that we|you|is) (may |might |also )?(collect|gather|receive|obtain|provide|give)"
    r"|what (personal )?(information|data)\b.{0,20}\b(collect|gather)|categories of (personal )?(information|data)\b.{0,20}collect"
    r"|\bcollection of (personal )?(information|data)|\bautomatically collect|\b(information|data) (collected|gathered)\b"
    r"|^\W*(\d+\W*)?(personal )?(information|data) (collection|collected)( and (use|processing))?\W*$"   # Delta     # "**1. Personal Information Collection**"
    r"|\bwe (may |might |also )?(collect|gather|obtain|receive|process|hold)\b|(information|data)\b.{0,25}\b(we|that we) (process|hold)\b"
    r"|\bprocess(es)? the following\b[^.]{0,20}\b(information|data)\b(?![^.]{0,60}\bpurposes\b)"
    r"|\b(personal )?(information|data) [A-Z][\w&.'-]* (may |also )?collects\b"           # "Personal Data Apple Collects from You"
    r"|^\W*(personal )?(information|data) categories\W*$"
    r"|^\W*(<u>)?categor(y|ies) of (personal )?(information|data)( and (their )?sources?)?\W*(</u>)?\W*$"   # Raley's, Enterprise
    # the company as subject: "Cameo may collect personal information from you when you:", "How Marcus Collects Data"
    r"|^\W*(?!(partners|advertisers|they|third|others|vendors|cookies|these|such|providers)\b)[A-Z][\w&.'®-]* (may |also |will )?"
    r"collects? (your )?(personal )?(information|data)\b|\bhow [A-Z][\w&.'®-]* collects\b"
    r"|\b(personal )?(information|data) (that is |which is )?processed when you\b"   # Garmin
    r"|^\W*(\d+\.\s*)?what (personal )?(information|data) we use\W*$"
    r"|\bwhat (types|kinds|categories) of (personal )?(information|data)\b.{0,25}\bcollect", re.I)   # Ross      # Telegram: "3. What Personal Data We Use"   # "Categories of personal data and source"                           # "**Information Categories**" (Wyndham)
HEADING = re.compile(r"^(\d+\.\s*|[-*]\s+(?=#))?(#{1,6}(\s|$)|\*\*[^*]{2,120}\*\*:?$|__[^_]+__$)")   # a bare "#####" starts a new section too
# PDF bullets: "" (a Wingdings bullet) and "o " sub-bullets ("o Government IDs. Identifiers such as ...").
BULLET = re.compile(r"^\s*([-*•▪◦·]|o\s+(?=[A-Z])|\d+[.)]\s|\(?[a-z]\)\s)")
# Information the reader gives the company is collection too ("you may provide your name ...").
YOU_PROVIDE = re.compile(r"\byou (may |can |might |choose to |will |also |must |need to |will need to |are required to )?(provide|give|submit|enter|upload|register)\b|\byou (may |can )?(optionally )?add\b[^.]{0,60}\bto your (account|profile)\b|\byou (may |can )?share\b[^.]{0,60}\bwith us\b", re.I)
# What the company's own scan or device measures is collected ("This scan will measure your body's muscle mass ...").
MEASURES = re.compile(r"\b(this|the|our) (body )?(scan|scale|device|monitor|tracker|sensor|wearable)s? (will |may |can )?(also )?"
                      r"(measures?|tracks?)\b", re.I)
TO_OTHERS = re.compile(r"\b(third[- ]part|advertis|other users|friends|the public|publicly|partners)", re.I)
# Data about people other than customers: job applicants, employees, franchisees, contractors.
# A line is about them when it is about applying for a job with this company, when it starts with
# one of these groups ("| Job Applicants | ...", "From job applicants, we ..."), or when it names
# one and never the customer ("you", "customers", ...). Applying for credit, or for jobs on a jobs
# site (LinkedIn, Indeed), is customer activity.
APPLYING = re.compile(r"\b(if|when|where|once) you apply (to us )?for (a job|employment|a position|a role)( with us)?(?=[,.;:)]| we\b)"
                      r"|\bapply(ing)? for (a job|employment|a position|a role) (with|at) (us|our company)\b"
                      r"|\byour (job|employment) application (with|to) us\b"
                      r"|\b(if|when|where) you are (a|an|one of our) [^,.;]{0,40}\b(applicants?|employees?|team members?|candidates?"
                      r"|contractors?|franchisees?|staff)\b", re.I)
NON_CUSTOMER = re.compile(r"\b(job|employment) applicants?\b|\bapplicants? for (employment|a job|positions?)\b"
                          r"|\b(job|employment) candidates?\b|\bcandidates? for employment\b"
                          r"|\b(potential |prospective )?franchisees?\b|\b(our|current|former|prospective) (employees|staff|personnel|workers)\b"
                          r"|\bindependent contractors\b", re.I)
SOURCE_NON_CUSTOMER = re.compile(r"\bfrom\b[^|]{0,80}\b(prospective employees|job applicants|applicants|job candidates"
                                 r"|employees|personnel|independent contractors)\b", re.I)
LEAD = re.compile(r"^[\s|*#•▪◦·\-\d.)(]*((personal )?(information|data) (from|about|of|for|regarding) |from |for |about |our )?", re.I)
CUSTOMER = re.compile(r"\byou\b|\byour\b|\bcustomers?\b|\bconsumers?\b|\busers?\b|\bvisitors?\b|\bguests?\b"
                      r"|\bmembers?\b|\bpatients?\b|\bshoppers?\b", re.I)
# Lead-ins and headings about what data is used for ("We may use the information we collect for the
# purposes below:"), not what is collected: a use/purpose phrase that comes before any collection phrase.
PURPOSE_PHRASE = re.compile(r"\bpurposes?\b|\bwe (may )?(use|disclose|share)\b|\bhow (we|do we) (use|share|disclose)\b"
                            r"|\buses? of (your )?(personal )?(information|data)\b|\bwhy we\b", re.I)
# Sections on the reader's choices ("Your Choices", "Your Privacy Rights", "Opting out") describe
# settings and requests, not collection: their prose is skipped.
CHOICES_HEADING = re.compile(r"\byour (privacy )?(choices|rights|options)\b|\bopt(ing)?[- ]?out\b|\bunsubscrib"
                             r"|\bmanag\w* (your )?(preferences|communications|settings)", re.I)
# "**Contact Information** / - **Elements:** / - Sample data elements include ... / - **Purposes:** ..." (Wyndham): a purposes
# heading ends the section, and the next category's "Elements:" opens it again.
ELEMENTS = re.compile(r"^\W*(data )?elements\W*$", re.I)
PURPOSE_BULLET = re.compile(r"^\W*(\d+[.)]\s*)?to [a-z]+\b", re.I)


def about_non_customers(line: str, heading: bool = False) -> bool:
    """Table rows and headings count only when they start with the group ("| Job Applicants |",
    "## Information from job applicants"): rows that list customers and applicants together, or a
    stray "Affiliates / franchisees - No", stay."""
    lead = LEAD.match(line).end()
    m = NON_CUSTOMER.search(line)
    if line.startswith("|") and any(SOURCE_NON_CUSTOMER.search(c) and not CUSTOMER.search(c) for c in line.split("|")[2:]):
        return True                                     # "Yes, from California residents who are prospective employees"
    if heading or line.startswith("|"):
        first = line.split("|")[1] if line.startswith("|") else line
        return bool(APPLYING.search(first)) or bool((m := NON_CUSTOMER.search(first)) and m.start() <= LEAD.match(first).end())
    if APPLYING.search(line):
        return True
    return bool(m) and (m.start() <= lead or not CUSTOMER.search(line))


def heading_level(line: str) -> int:
    """1-6 for "#" headings, 7 for bold or italic lines, 8 for plain-text headings."""
    m = re.match(r"^\W{0,3}?(\d+\.\s*)?[-*]?\s*(#{1,6})\s", line)
    if m:
        return len(m.group(2))
    return 7 if re.match(r"^\W{0,3}(\*|_)", line) else 8


def numbering_depth(line: str) -> int:
    """1 for "2. ...", 2 for "A. ..." or "2.1 ...", 3 for "2.1.1 ...", 0 for none."""
    text = re.sub(r"^[\s#*_-]+", "", line)
    if m := re.match(r"(\d+(\.\d+)*)\.?\s", text):
        return m.group(1).count(".") + 1
    return 2 if re.match(r"[A-Z]\.\s", text) else 0


def off_topic_heading(line: str) -> bool:
    return bool(about_non_customers(line, heading=True) or APPLYING.search(line) or APPLY_ANY.search(line))


def purpose_heading(line: str) -> bool:
    p = PURPOSE_PHRASE.search(line)
    c = COLLECTION_HEADING.search(line)
    return bool(p) and (c is None or p.start() < c.start())


def is_heading(line: str) -> bool:
    """Markdown/bold headings, and plain-text headings (PDFs): a short line that isn't a bullet or a
    sentence and reads like a title (ends with ':' or '?', all caps, or mostly capitalized words)."""
    if HEADING.match(line):
        return True
    words = line.split()
    # A collection lead-in that introduces a list ("Personal information you may provide to us ... includes:").
    if line.rstrip().endswith(":") and len(words) <= 40 and COLLECTION_HEADING.search(line):
        return True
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
        if out and out[-1] and not out[-1].startswith("|") and s[:1].islower() and not BULLET.match(s) \
                and not out[-1].rstrip().endswith((".", ":", ";", "!", "?")):
            out[-1] = out[-1].rstrip() + " " + s
        else:
            out.append(s)
    return "\n".join(out)
# Descriptions of the reader's rights mention what a company "collected" without stating that it does.
YOUR_RIGHTS = re.compile(r"\byou (may|can|might|have (a|the) right to|are entitled to|also have (a|the) right to)\b[^.]{0,30}"
                         r"\b(ask|request|know|access|obtain|receive a copy|find out)"
                         r"|\byou (also )?have (a|the) right to (consent|limit|opt|delete|correct)\b", re.I)
# Denials that cover only part of a sentence: "we do not have access to the fingerprint or facial data", "we do not
# generate voiceprints", "the biometric template ... never leaves your device". The clause from "although"/"but" on is
# dropped ("... and your transaction history, although WHOOP does not have access to payment card ..."); a sentence
# that is the denial is dropped whole, and so is a table row that holds one.
PART_DENIAL = re.compile(r"\b(do|does|will) not (have access to|generate|create|derive)\b|\bnever leaves? (your|the) device", re.I)
CONJUNCTION = re.compile(r"\b(although|though|but|however|while|whereas)\b", re.I)


def drop_denials(line: str) -> str:
    keep = []
    for sent in rules.lines(line):
        if not (m := PART_DENIAL.search(sent)):
            keep.append(sent)
        elif conj := [c for c in CONJUNCTION.finditer(sent, 0, m.start())]:
            keep.append(sent[:conj[-1].start()].rstrip(" ,;(—-"))
    return " ".join(k for k in keep if k)
NEGATED_COLLECTION = re.compile(r"\b(do|does|will|did)\s+not\s+((knowingly|intentionally|purposely|deliberately|actively)\s+)?((solicit|request) (or|and) )?(collect|gather|obtain|receive)|\bnever (collect|gather)"
                                r"|\bnot collected\b|\bno (personal )?(information|data) is collected"

                                # refusals: "does not intend to collect", "we ask that you not send us sensitive data"
                                r"|\b(do|does|will) not (intend|seek|wish|want|aim) to (collect|gather|obtain|receive|process)"
                                r"|\b(ask|request|encourage|require) (that )?you (do )?(not|to not|refrain from)\b"
                                r"|\bplease (do not|don't|refrain from) (send|provid|submit|shar|disclos|post|includ)"
                                r"|\b(do not|don't|should not) (send|provide|submit|share|disclose|include|post) (to )?(us )?(any )?(sensitive|special)", re.I)
# Instructions for making a privacy request mention credentials and identity without describing collection.
REQUEST_TALK = re.compile(r"\bverify (your|the) request|\bsubmit (a|your) (verifiable )?request|\btoll[- ]free\b"
                          r"|\bto exercise (these|your|any of these|this) rights?\b|\bauthorized agent", re.I)
# Children's-privacy boilerplate ("If we learn that we have collected a child's personal information, we will delete it",
# "We require your verifiable consent before collecting any of your child's information") describes what happens if
# the company collects from a child, not that it does.
CHILD_BOILERPLATE = re.compile(r"\b(if|when|should|in the event)\b[^.]{0,60}\b(learns?|discovers?|become(s)? aware|receives? actual knowledge"
                               r"|believes?|finds? out|ha(ve|s) reason to believe|(are|is) notified)\b[^.]{0,80}\b(child|children|minors?|(under|younger than) (the age of |age )?1[3-8])\b"
                               r"|\b(before|prior to) collecting\b[^.]{0,40}\bchild", re.I)
# "the Data Recipient may get access to the following personal data, such as:" lists what is shared, not collected:
# the labels and lists under it ("Automatically collected and generated data:") don't open a collection section.
SHARE_LEAD = re.compile(r"\b(may|will|can|could) (get|have|gain|be given) access to\b[^.]{0,80}\bfollowing\b"
                        r"|\b(shar|disclos|transfer)\w*\b[^.]{0,80}\b(with|to)\b[^.]{0,80}\bfollowing\b", re.I)
# A notice for business contacts embedded in a consumer policy (Harley-Davidson's "B2B Notice") runs until its end marker.
B2B_START = re.compile(r"\b(this|the) business[- ]to[- ]business (privacy )?notice\b|\(the [“\"]?(\*\*)?B2B (Privacy )?Notice", re.I)
B2B_END = re.compile(r"\b(return to top|end) of (the )?B2B\b", re.I)
# "We do not collect health information, however ... heart rate, pregnancy-related workouts": only the part
# after "however"/"but" counts.
DESPITE = re.compile(r"[,;]?\s*\b(however|but)\b[, ]", re.I)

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


LEAD_IN = re.compile(r"\b(we|has|have|may have|had)\b[^.]{0,40}\b(collect|obtain|gather|receiv)\w*\b[^.]{0,30}\bfollowing\b"
                     # "Oura processes the following personal data categories when you use our Services:"
                     r"|\bprocess(es)? the following (categories|types|kinds)?\b[^.]{0,20}\b(personal )?(information|data)\b(?![^.]{0,60}\bpurposes\b)"
                     r"|\bfollowing (categories|types|kinds) of (personal )?(information|data)\b[^.]{0,60}\b(collect|obtain|gather)"
                     r"|\b(we|that we)\b[^.]{0,20}\b(collect|obtain|gather|receiv)\w*\b[^.:]{0,60}\b(includes?|consists? of)\s*:\s*$"
                     r"|^\W*the (relevant |following )?(personal )?(information|data) (includes?|are)\s*:\s*$"
                     r"|\b(personal )?(information|data) (that )?you provide\b[^.:]{0,120}\b(are|is|includes?)\s*:\s*$"   # FedEx
                     r"|\bthe following (personal )?(information|data) (is|are) (transmitted|collected|processed|recorded)\b", re.I)
# A short line that only introduces a list ("Examples include:", "This includes:") continues what came before it:
# the collection section it sits in, or the collection sentence just before it.
LIST_INTRO = re.compile(r"^\W*((for )?examples?( of [^:]{0,40})?|this|these|they|it|such (information|data)|this (information|data))"
                        r"\b[^.:]{0,30}\b(includes?|including|may include|can include|are|is|consists? of)( the following)?\s*:\s*$", re.I)
WE_PROCESS = re.compile(r"\bwe (will |may |also |only )?process (your|the following)\b", re.I)   # "we will process your name, ..."
WE_COLLECT = re.compile(r"\bwe\b[^.]{0,30}\b(collect|obtain|gather|receive)\w*", re.I)
# A table cell that says what the company collects, not what it does with "information we collect from you".
CELL_COLLECTS = re.compile(r"(?<!\binformation )(?<!\bdata )(?<!\bthat )" + WE_COLLECT.pattern, re.I)
COLLECT_LABEL = re.compile(r"\W*(specific )?(personal )?(information|data) we collect\W*$", re.I)    # a row's label (Canon)
BUSINESS_OWNER = re.compile(r"^\W*if you (represent|own|are the owner of|are a representative of) a business\b", re.I)
# A sentence about companies the business deals with, not customers ("If you are a company or other organization that we
# engage with, ... we may collect ... government identifier", Shake Shack).
IF_A_COMPANY = re.compile(r"^\W*(\*\*[^*]+\*\*\W*)?if you (are|represent) an? (company|vendor|supplier|agency|business partner"
                          r"|business(?! (user|member|customer|account)))\b"
                          r"|^\W*we (may )?(also )?collect (personal )?information from (our )?suppliers\b", re.I)
# A list of uses inside a collection section ("We use your information to ... provide you with our Services, such as:",
# KinderCare): its bullets say what the data is for.
USE_LIST = re.compile(r"\bwe (may |also |may also )?(use|process) (your|the|this|such|personal)\b[^.:]{0,40}\b(information|data)\b[^:]*\b(to|for)\b[^:]*:\s*$", re.I)
SYMBOL_BULLET = re.compile(r"^\s*[-*•▪◦·](?!\*)\s*")
BELOW_LEAD = re.compile(r"\bwe\b[^.]{0,30}\b(collect|obtain|gather|receiv)\w*\b[^.]{0,60}\b(listed|described|set out|set forth|shown) below\b"
                        # "The information below describes the categories of ... information ... that Menards® collects about you"
                        r"|\b(information|data) below describes\b[^.]{0,160}\bcollects?\b", re.I)
HELP_US = re.compile(r"\bhelp us (to )?(collect|obtain|gather|receive)\b", re.I)
# "Our Site uses cookies to help keep track of items you put into your shopping cart", "We use cookies to remember your
# language": what the company's own cookies record counts for every item, not only the tracking items.
COOKIE_PURPOSE = re.compile(r"\b(we|our (site|sites|website|websites|app|apps|services?))\b,? (may |also |may also )?uses?\b[^.]{0,60}"
                            r"\b(cookies|pixels?|tracking technologies|similar technologies)\b[^.]{0,40}\bto (help )?(us )?"
                            r"(remember|keep track of|track|store|save|record|recognize|collect)\b", re.I)
# A short sub-heading inside a collection section that names a kind of data ("**Device Information**", "**Information
# Shared in Communication With Us**") keeps the section open and counts like the lines under it; one about sharing,
# selling, keeping, protecting or another topic ends it.
DATA_LABEL = re.compile(r"\b(information|data|details|identifiers?|content|records?|history|preferences)\b", re.I)
OTHER_TOPIC = re.compile(r"\b(shar\w*|disclos\w*|sell|sale|sold|retain|retention|keep|secur\w*|protect\w*|transfer\w*|children|"
                         r"minors|contact us|changes?|updates?|cookies?|how we|why we|sources?|third[- ]part\w*|rights?|choices?|"
                         r"purposes?|use of|uses|request|deletion|access|international|storage|store|"
                         # uses and processing ("How do we use personal information?"), data that isn't about you, and
                         # policy sections that aren't about kinds of data ("Additional Information for California Residents")
                         r"use|used|using|process\w*|how|what|why|when|where|de-?identified|non-personal|aggregated?|anonymi[sz]ed|"
                         r"additional|other important|value|relationship|safeguards?|residents?|california|notice|policy|franchis\w*|others)\b", re.I)
# "We use cookies and pixel tags to ...": the company stating it uses tracking technologies collects through them. Counts
# for the tracking items only, with the company as subject.
USES_TRACKING = re.compile(r"\bwe( and our [^.]{0,40})?,? (may |also |may also )?use\b[^.]{0,40}"
                           r"\b(cookies|pixels?|pixel tags|web beacons|tracking technologies|clear gifs)\b", re.I)
TRACKING_ITEMS = {"cookies", "pixels and web beacons", "cookie identifier"}


# A line that starts a rights or choices item ("- **Right to Delete** ...", "Your Choices: ...").
RIGHTS_LABEL = re.compile(r"^[\s\-*•#\d.)]*(\*\*)?\s*(right to|your (privacy )?(rights|choices)|opt[- ]?out\b|how to (exercise|opt))", re.I)
FOLLOW_ON = re.compile(r"^\W*(this|these|such (information|data))\b[^.]{0,30}\b(includes?|may( also)? include|can include"
                       r"|consists? of)\b", re.I)
# "We collect and use the following categories of personal data for the following purposes:": the list is of categories,
# each with its purposes beside it, so it's still a list of what is collected (Expedia).
CATEGORIES_LEAD = re.compile(r"\bcollect\w*( and use)? the following (categories|types|kinds) of (personal )?(information|data)\b", re.I)
USED_FOR = re.compile(r"\b(used|use it|use them|process(ed)?) for (the following|these) purposes|\bfollowing purposes\b", re.I)
APPLY_ANY = re.compile(r"\bapply(ing)? for (employment|a job|a position|a role)\b|\bapplication process\b|\b(job )?applicants?\b"
                       r"|\b(job )?candidates?\b|\bemployees?\b|\bfor employment\b", re.I)


def units(text: str) -> list[str]:
    """Lines to check one at a time. A very long line (a whole section or policy run together) is split
    into sentences first, so a check that skips a line (a refusal, request instructions) skips only its
    sentence."""
    out = []
    for raw in unwrap(text.replace("\u2019", "'")).splitlines():     # "driver’s license" matches like "driver's license"
        line = raw.strip()
        if not line:
            continue
        out.extend(rules.lines(line) if len(line) > 800 and not line.startswith("|") else [line])
    return [u.strip() for u in out if u.strip()]


# What a third party collects under its own privacy policy isn't the company's collection: "Some external service
# providers may also collect Personal Data directly from you (for example, a payment processor may request your billing
# and financial information) as a Third-Party Service in accordance with their own privacy policy."
THIRD_PARTY_COLLECTS = re.compile(r"\b(service providers?|third[- ]part(y|ies)|payment processors?|processors?|vendors?|operators?)\b"
                                  r"[^.]{0,40}\b(collect|request|receiv)\w*[^.]{0,200}"
                                  r"\b((their|its) own privacy (policy|policies|notices?)|in accordance with (their|its) own)"
                                  r"|\b(third[- ]party|external)\b[^.]{0,40}\bdoes not share\b", re.I)


def is_rights_talk(text: str) -> bool:
    return bool(rules.RIGHTS_TALK.search(text) or YOUR_RIGHTS.search(text) or REQUEST_TALK.search(text))


def off_practice(line: str) -> bool:
    """Rights descriptions, request instructions and refusals ("we do not collect"): not a statement of collection.
    "Subject to your choices, we collect ..." is a practice, not a description of choices."""
    rights = rules.RIGHTS_TALK.search(re.sub(r"\bsubject to your (privacy )?choices\b", "", line, flags=re.I))
    return bool(rights or YOUR_RIGHTS.search(line) or NEGATED_COLLECTION.search(line) or REQUEST_TALK.search(line)
                or RIGHTS_LABEL.match(line))      # "- **Right to consent to our collection of ...**: ... genetic data ..."


def collection_lines(text: str, nlp) -> list[tuple[str, str]]:
    """(context, line) for every line that states collection."""
    out, in_section, skip_section, choices, b2b, header = [], False, False, False, False, []
    section_context = "section"                     # "lead_in" when the list was opened by a paragraph-final lead-in
    prose = []
    use_list = False                                # under "We use your information to ...:" (USE_LIST)
    section_number = 0                              # its numbering depth (numbering_depth)
    section_level = 8                               # heading level of the open collection section
    cat_level = None                                # heading level of a list of category headings (category_sub)
    table_collects = False                          # inside a table after a row saying what is collected (Hertz)
    elements_seen = False                           # a category's "Elements:" list has opened the section before (ELEMENTS)
    shared_list = False                             # under a lead-in to what is shared with someone else (SHARE_LEAD)
    for line in units(text):
        if b2b or B2B_START.search(line):
            b2b = not B2B_END.search(line)
            continue
        if CHILD_BOILERPLATE.search(line) or (THIRD_PARTY_COLLECTS.search(line) and not line.startswith("|")):
            line = " ".join(x for x in rules.lines(line)       # drop only those sentences, not the paragraph
                            if not CHILD_BOILERPLATE.search(x) and not THIRD_PARTY_COLLECTS.search(x))
            if not line:
                continue
        if not line.startswith("|") and any(IF_A_COMPANY.match(x) for x in rules.lines(line)):
            line = " ".join(x for x in rules.lines(line) if not IF_A_COMPANY.match(x))
            if not line:
                continue
        if use_list and SYMBOL_BULLET.match(line) and not COLLECT_RE.search(line) and not YOU_PROVIDE.search(line):
            continue
        use_list = False
        if not line.startswith("|") and USE_LIST.search(rules.lines(line)[-1]) and not LEAD_IN.search(line) \
                and not COLLECT_RE.search(rules.lines(line)[-1]):
            use_list = True
        if not line.startswith("|") and PART_DENIAL.search(line):
            line = drop_denials(line)
            if not line:
                continue
        if (neg := NEGATED_COLLECTION.search(line)) and (rest := DESPITE.search(line, neg.end())):
            line = line[rest.end():].strip()            # keep only what follows "however" / "but"
        if line.startswith("|"):
            cells = rules.table_cells(line)
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            has_cat = any(rules._CAT_RE[c].search(line) for c in CATEGORIES)
            # A data row ("| A consumer's account log-in ... | Yes, from ... | Yes, to our service providers ... |") isn't a
            # header, even when a cell mentions service providers: it would hide the real header's "Did we collect?" column.
            answers = any(c.strip() and (rules.NO_VALUE.match(c) or re.match(r"\s*yes\b", c, re.I)) for c in cells)
            # "| Rewards | We collect your ... |" (a sentence, not a header's "Have we collected this category?")
            says_collect = len(cells) > 1 and len(cells[1].split()) >= 8 and "?" not in cells[1] \
                and bool(CELL_COLLECTS.search(cells[1]) or COLLECT_LABEL.match(cells[0]))
            if not has_cat and not answers and not says_collect and any(rules.column_kind(c) for c in cells):
                header = cells
                continue
            rights_row = is_rights_talk(line)
            if rights_row and says_collect and not is_rights_talk(cells[0]):
                # "| Account Information | ... we collect ... Such information may include: ... gender ... you can request its
                # removal |" (Yelp): only the sentences about rights and requests are skipped, not the row. Later cells
                # are dropped: in these rows they say what the data is used for.
                cells = [" ".join(x for x in rules.lines(c) if not is_rights_talk(x)) for c in cells[:2]]
                says_collect = bool(CELL_COLLECTS.search(cells[1]))
                rights_row = not says_collect
                line = "| " + " | ".join(cells) + " |"
            # A company's own table under a collection heading ("| Preference data | ... your allergies ... |") names data
            # without a CCPA category name: it counts when its first cell is a kind of data.
            first = cells[0] if cells else ""
            own_row = in_section and len(first.split()) <= 6 and bool(DATA_LABEL.search(first)) and not OTHER_TOPIC.search(first) \
                and not PURPOSE_PHRASE.search(first)
            # A policy laid out as one table (Hertz): "| 1. | COLLECTION |", "| | We collect Personal Data that you provide ... |",
            # then rows of data. Those rows count until the next numbered section ("| 2. | PURPOSES ... |").
            numbered = bool(re.fullmatch(r"\(?[0-9a-z]{1,2}[.)]", first.strip(), re.I)) and len(cells) > 1
            if numbered:
                table_collects = bool(re.match(r"\W*collection\b", cells[1], re.I))
            elif any(CELL_COLLECTS.search(c) for c in cells):
                table_collects = True
            own_row = own_row or (table_collects and not numbered and not PURPOSE_PHRASE.search(line))
            # "| Best Western Rewards | ... We collect your contact information, ..., redemption details ... | We use ... |":
            # a row whose second cell says what the company collects, even under a heading about uses ("Use and processing
            # of the information we collect").
            said_no = any(i < len(header) and "collected" in rules.column_kind(header[i]) and rules.NO_VALUE.match(cell)
                          for i, cell in enumerate(cells))
            # Only the cells that say it count: the next one can be a purpose ("we use the information to allow you to earn
            # and redeem rewards"). Rows about franchisees are left out.
            if says_collect and not has_cat and not own_row:
                own_row = not NON_CUSTOMER.search(cells[1])
                cells = cells[:2] + [c if CELL_COLLECTS.search(c) else "" for c in cells[2:]]
                line = "| " + " | ".join(cells) + " |"
            owner_row = any(BUSINESS_OWNER.search(c) for c in cells)       # "If you represent a business, we may collect ..."
            if (has_cat or own_row) and not rights_row and not owner_row and not about_non_customers(line):
                if not said_no and not NEGATED_COLLECTION.search(line) and not PART_DENIAL.search(line):
                    out.append(("table", line))
            continue
        header = []
        table_collects = False
        if shared_list and not ((is_heading(line) and line.rstrip().endswith(":")) or BULLET.match(line)):
            shared_list = False                         # the shared list ends at a section heading or the next paragraph
        if shared_list:
            if WE_COLLECT.search(line) or HELP_US.search(line):     # "... if we use a service provider to help us gather crash reports"
                prose.append(line)
            continue
        if line.rstrip().endswith(":") and SHARE_LEAD.search(rules.lines(line)[-1]) and not is_heading(line):
            shared_list, in_section = True, False
            prose.append(line)
            continue
        if is_heading(line):
            # A heading about applicants/employees, or about uses and purposes, ends the collection section;
            # lines under a non-customer heading are skipped until the next heading.
            off_topic = (len(line.split()) <= 15 and about_non_customers(line, heading=True)) \
                or bool(APPLYING.search(line) or APPLY_ANY.search(line))     # "When you apply for employment, we may collect:"
            # A category heading keeps a collection section open, and reopens a list of categories that a "Source" or
            # "Purpose of Collection" subheading under the previous category closed (Sally Beauty: "## Characteristics" /
            # "- ### Source ..." / "## Commercial Information").
            category_sub = (in_section or cat_level is not None) and len(line.split()) <= 12 \
                and any(rules._CAT_RE[c].search(line) for c in CATEGORIES) \
                and not purpose_heading(line) and not CHOICES_HEADING.search(line) and not RIGHTS_LABEL.match(line) \
                and not off_topic_heading(line)
            if category_sub:
                in_section = True
                if cat_level is None:
                    cat_level = heading_level(line)
            elif cat_level is not None and heading_level(line) <= cat_level:
                cat_level = None
            topic = re.sub(r"\bshar\w*\b[^.]{0,30}\b(with|to) us\b", "", line, flags=re.I)   # "Information Shared in Communication With Us"
            data_sub = in_section and len(line.split()) <= 6 and "?" not in line and bool(DATA_LABEL.search(line)) and not OTHER_TOPIC.search(topic) \
                and not off_topic and not CHOICES_HEADING.search(line) and not RIGHTS_LABEL.match(line)
            if LIST_INTRO.match(line) and not off_topic and not COLLECTION_HEADING.search(line):
                # "Examples include:" keeps the section open, or opens a list after a collection sentence.
                if not in_section and prose and WE_COLLECT.search(rules.lines(prose[-1])[-1]) and not purpose_heading(prose[-1]):
                    in_section, section_context, section_level = True, "lead_in", 8
                continue
            if ELEMENTS.match(line) and (in_section or elements_seen):
                in_section, elements_seen, section_context = True, True, "section"
                continue
            if data_sub:            # "**Device Information**" under "Information we collect" names data and keeps it open
                out.append((section_context, line))
                continue
            # A smaller heading under a collection heading ("## What information does Adobe collect about me?" /
            # "**Adobe ID, registration, and customer support**"; "### 2. INFORMATION WE COLLECT" / "**SimpliSafe Customers:**")
            # is part of that section unless it turns to another topic.
            # "### 2. PERSONAL DATA WE COLLECT" / "### A. VEHICLES" (Rivian): numbering also shows a smaller heading.
            # Delta: "###### 2. Information Collection and Use" / "### 2.8. Required Information".
            deeper = heading_level(line) > section_level or 0 < section_number < numbering_depth(line)
            deeper_sub = in_section and deeper and len(line.split()) <= 15 \
                and not off_topic and not purpose_heading(line) and not CHOICES_HEADING.search(line) and not RIGHTS_LABEL.match(line) \
                and not OTHER_TOPIC.search(re.sub(r"\b(to|when you|you|we) use\b.*$", "", topic, flags=re.I)) \
                and not USED_FOR.search(line)       # "3.1 Personal Information Needed to Use the Airbnb Platform"
            if deeper_sub:
                continue
            if not category_sub:    # "Commercial information, including:" inside a collection section keeps it open
                was_open = in_section
                in_section = bool(COLLECTION_HEADING.search(line)) and not off_topic and not purpose_heading(line) \
                    and (not USED_FOR.search(line) or bool(CATEGORIES_LEAD.search(line)))
                section_context = "section"
                # A lead-in inside the section ("We may collect personal data about you ... including:") keeps the
                # level of the heading above it, so that heading's subsections ("### A. VEHICLES") stay inside.
                if not (was_open and in_section and heading_level(line) == 8):
                    section_level, section_number = heading_level(line), numbering_depth(line)
                if not in_section and line.rstrip().endswith(":") and LEAD_IN.search(line) and not off_topic \
                        and not USED_FOR.search(line):
                    in_section, section_context, section_level = True, "lead_in", 8   # "The relevant personal data include:" (Audi)
            skip_section = off_topic
            choices = not in_section and bool(CHOICES_HEADING.search(line))
            if in_section and len(line.split()) > 15:      # heading and its section text on one line
                out.append(("section", line))
            continue
        if section_context == "lead_in" and (YOUR_RIGHTS.search(line) or REQUEST_TALK.search(line)
                                             or RIGHTS_LABEL.match(line)):
            in_section = False                          # a lead-in's list ends where the policy turns to rights or choices
        if off_practice(line):
            # In a paragraph, only the sentences about rights, requests or refusals are skipped: "We use cookies and
            # pixel tags to ... You can opt out ..." still says the company uses cookies.
            # A kept sentence must state collection itself: the rest of a rights paragraph ("You can download the
            # AppChoices app ...", "we will verify ... the email address you provide") stays skipped.
            kept = [x for x in rules.lines(line) if not off_practice(x) and (WE_COLLECT.search(x) or USES_TRACKING.search(x))]
            if not kept or not any(off_practice(x) for x in rules.lines(line)):
                continue
            line = " ".join(kept)
        if skip_section or about_non_customers(line):
            continue
        # A line ending in a collection lead-in ("... In particular, Weber has collected the following categories of
        # personal information ...:") introduces the list below it; one about job applicants or employees skips it.
        last = rules.lines(line)[-1] if line.rstrip().endswith(":") else ""
        if not last:        # "We may collect or receive the categories of personal information listed below, which ..."
            last = next((x for x in rules.lines(line) if BELOW_LEAD.search(x)), "")
        if last and (LEAD_IN.search(last) or BELOW_LEAD.search(last)) and (not USED_FOR.search(last) or CATEGORIES_LEAD.search(last)):
            if APPLYING.search(last) or NON_CUSTOMER.search(last.replace("*", "")) or APPLY_ANY.search(last):
                skip_section, in_section = True, False  # "When you apply for employment with Whisker, we may collect ...:"
                continue
            if not in_section:
                prose.append(line)
                in_section, section_context, section_level = True, "lead_in", 8
                continue
        if in_section:
            # "- To communicate with you" is a purpose, unless the bullet also says what is collected.
            if not PURPOSE_BULLET.match(line) or COLLECT_RE.search(line) or YOU_PROVIDE.search(line):
                out.append((section_context, line))
        elif not choices:
            prose.append(line)
    # Prose: sentences with a non-negated collection verb by the company (spaCy).
    sentences = [s for l in prose for s in rules.lines(l) if not about_non_customers(s)]
    candidates = [s for s in sentences if COLLECT_RE.search(s) or WE_PROCESS.search(s)]
    accepted = set()
    for sent, doc in zip(candidates, nlp.pipe(candidates, batch_size=64)):
        if nlpx.verb_ok(doc, nlpx.COLLECT_LEMMAS | ({"process"} if WE_PROCESS.search(sent) else set())):
            out.append(("sentence", sent))
            accepted.add(sent)
    # "We collect device and connection-specific information ... This includes your hardware model, operating
    # system ...": a sentence that spells out the one before it counts with it.
    for prev, sent in zip(sentences, sentences[1:]):
        if prev in accepted and FOLLOW_ON.match(sent) and not NEGATED_COLLECTION.search(sent):
            out.append(("sentence", sent))
            accepted.add(sent)
    for sent in sentences:
        if (YOU_PROVIDE.search(sent) or MEASURES.search(sent)) and not COLLECT_RE.search(sent) \
                and not TO_OTHERS.search(sent):
            out.append(("sentence", sent))
        elif sent not in accepted and COOKIE_PURPOSE.search(sent) and not NEGATED_COLLECTION.search(sent) \
                and not re.search(r"\bdo(es)? not use\b", sent, re.I):
            out.append(("sentence", sent))
        elif sent not in accepted and USES_TRACKING.search(sent) and not NEGATED_COLLECTION.search(sent) \
                and not re.search(r"\bdo(es)? not use\b", sent, re.I):
            out.append(("tracking", sent))      # counts for the tracking items only (see measure)
    return out


def evidence_window(line: str, m: re.Match, width: int = 400) -> str:
    """Up to `width` characters of the line, around the match: long lines (a whole section run
    together) would otherwise cut the matched words off."""
    if len(line) <= width:
        return line
    start = max(0, min(m.start() - width // 2, len(line) - width))
    return ("…" if start else "") + line[start:start + width] + ("…" if start + width < len(line) else "")


# --- legal lists and examples --------------------------------------------------------------------
# Policies often paste the law's own wording: California's list of protected classes, its definition of
# "sensitive personal information", or the GDPR's "special categories". Pasted text names no data the
# company chose to name, so it counts only toward its category ("protected classifications"), not toward
# the example items (religion, genetic data, ...). A list the company cut down or reworded (Allegiant's
# "Age, race, color, national origin, citizenship, marital status, gender, disability, veteran status")
# is the company's own and counts. The test (checked against 20 hand-marked rows, see SPOTCHECK_LOG.md):
#   * coverage: the text names at least 75% of one of the legal lists below, or
#   * explicit definition wording ("means", "the law defines ... to include", "may include ... etc.")
#     with at least five protected or sensitive terms, unless it's the company's own list ("we collect the
#     following ...").
LEGAL_LISTS = {
    "California protected classes": [r"\bage\b", r"\brace\b", r"\bcolou?r\b", r"\bancestry", r"national origin", r"citizenship",
                                     r"religio|creed", r"marital", r"medical condition", r"disabilit", r"\bsex\b|\bgender\b",
                                     r"sexual orientation", r"veteran|military", r"genetic"],
    "California sensitive personal information": [r"social security", r"driver'?s'? licen", r"state identification", r"passport",
                                                  r"log-?in", r"financial account", r"(debit|credit) card", r"precise geolocation",
                                                  r"racial|ethnic origin", r"religio|philosophical", r"union membership",
                                                  r"contents? of (your |a consumer'?s )?mail|e-?mail,? and text", r"genetic",
                                                  r"biometric", r"\bhealth\b", r"sex life", r"sexual orientation"],
    "GDPR special categories": [r"racial|ethnic origin", r"political", r"religio|philosophical", r"\bunion\b", r"genetic",
                                r"biometric", r"\bhealth\b", r"sex life|sexual life", r"sexual orientation"],
}
_LEGAL = {name: [re.compile(t, re.I) for t in terms] for name, terms in LEGAL_LISTS.items()}
LEGAL_COVERAGE = 0.75
DEFINITION_TERM = re.compile(r"\b(race|racial|ethnic\w*|colou?r|religio\w*|creed|sex|gender|national origin|ancestry|age"
                             r"|disabilit\w+|marital|veteran|military|genetic|medical condition|sexual orientation|sex life"
                             r"|citizenship|immigration|union membership|philosophical|political|health|biometric"
                             r"|precise geolocation|social security|driver'?s licen[cs]e|passport|pregnan\w*"
                             r"|fingerprints?|medical records?|criminal records?)\b", re.I)
EXPLICIT_DEFINITION = re.compile(r"\bmeans\b|\bdefinition of\b|\brefers to\b|\bas defined (by|in|under)\b|\b(law|laws|act|ccpa|cpra|statute|regulations?) (defines?|describes?)\b"
                                 r"|\b(is|are) defined (as|to include)\b|\bincludes? information that reveals"
                                 r"|\bsensitive personal information[”\"]? (under [^.]{0,40})?(includes|means)\b"
                                 r"|\bmay include\b[^|]{0,600}\betc\b", re.I)
# "We collect the following categories of sensitive personal information (as defined under California law): ..."
OWN_LIST = re.compile(r"\bwe (may )?(collect|have collected|process|obtain)\b[^.]{0,60}\bfollowing\b"
                      r"|\bwe (may )?(collect|have collected)\b[^.:]{0,80}:", re.I)
HEAD_END = re.compile(r"\bsuch as\b|\bincluding\b|\bincludes?\b|\be\.g\.|\bfor example\b|:|\bmeans\b|\brefers to\b|\bwhich (is|are)\b|\(", re.I)


def legal_coverage(text: str) -> float:
    """Largest share of one legal list's terms that the text names."""
    return max(sum(bool(t.search(text)) for t in terms) / len(terms) for terms in _LEGAL.values())


def legal_list(text: str) -> bool:
    if legal_coverage(text) >= LEGAL_COVERAGE:
        return True
    return bool(EXPLICIT_DEFINITION.search(text)) and len({t.lower() for t in DEFINITION_TERM.findall(text)}) >= 5 \
        and not OWN_LIST.search(text)


def head_phrase(line: str) -> str:
    """The category name a line or table row leads with (before "such as", "including", ":")."""
    first = line.split("|")[1] if line.startswith("|") else line
    first = first.lstrip(" -*•#\t")
    m = HEAD_END.search(first, 3)
    return first[:m.start()] if m else first


# Glossary entries ("**Profiling** means analysis of an individual's personality ...") and sentences about what
# cookies or trackers can do in general ("Tracking technologies allow a website to ... storing language preferences")
# describe terms and technology, not what this company collects.
GLOSSARY = re.compile(r"^[\s\-*•]*(\*\*|“|\")?[A-Z][\w’'/ -]{1,40}(\*\*|”|\")?,?\s+(means|refers to|is defined as|shall mean)\b")
GENERIC_TECH = re.compile(r"\b(cookies|tracking technologies|pixels?|web beacons|similar technologies)\b[^.]{0,40}"
                          r"\b(are small|allow (a|the) (website|site|browser)|enable (a|the) (website|site)|can serve|can be used to"
                          r"|are used by (many|most) websites|help (a )?websites?)\b", re.I)
OUR = re.compile(r"\b(we|our|us)\b", re.I)


# Nevada's 'The term "Covered Information" is defined to include ... (5) social security number' (DoorDash).
TERM_DEFINED = re.compile(r"\bterm\b[^.|]{0,60}\bis defined (to include|as)\b", re.I)


def drop_generic(line: str) -> str:
    """The line without definitions of terms and without sentences that describe tracking technology in general."""
    if not line.startswith("|") and TERM_DEFINED.search(line):
        line = " ".join(s for s in rules.lines(line) if not TERM_DEFINED.search(s))
    if GLOSSARY.match(line):
        return ""
    if not GENERIC_TECH.search(line):
        return line
    return " ".join(s for s in rules.lines(line) if not (GENERIC_TECH.search(s) and not OUR.search(s)))


# Words about the customer's pet ("information about your pet(s), including name, breed, ... weight", "pet's name, weight,
# age"): items matched there describe the animal, so only "pet information" counts from them.
PET_SCOPE = re.compile(r"\b(about|regarding|on|of) (your |their |the )?pets?(\(s\))?(?![-\w]|\s+owners?\b)[^.;]*"
                       r"|\bpet(s|\(s\))?['’]s?(?=\s)[^.;)]*|\bpet information\**,? (such as|including)[^|]*", re.I)


# The same for the customer's child: "your child's name, birthday, height" and "information about your child, including
# allergies" describe the child, so they count only as "children's information" (its own sensitive category). The words run
# on through a list but stop where the customer's own data starts again ("your baby's birth date, your return-to-work
# plan"). "Information about yourself or your baby" is about both and stays the customer's.
CHILD_ITEM = "children's information"
CHILD_MEDIA = {"photos", "video recordings"}      # a photo or video the company collects, whoever is in it
_CHILD = r"(child(ren)?|kid|bab(y|ies)|infant|toddler)"
_CHILD_END = r"(?:(?!\byours?\b|\bcredit\b|\bdebit\b|\bbilling\b|\bpayment\b|\bpregnan|\bveteran|\bor information\b)(?:e\.g\.|i\.e\.|[^.;|)]))*"
_NOT_CHILD_DATA = r"(?!\s*(rooms?|environment|parents?|guardians?|place|privacy|online privacy|use|request|behalf|registration|camps?|clubs?)\b)"
CHILD_SCOPE = re.compile(
    rf"\b{_CHILD}(['’]s|s['’])(?=\s){_NOT_CHILD_DATA}{_CHILD_END}"
    rf"|\b(?<!\bor )(?<!\band )(about|regarding|related to) (your |the |a |any )?(minor )?{_CHILD}\b(?!['’])"
    rf"(?! (and|or) (you|your|parents?)\b){_CHILD_END}"
    rf"|\b(baby|child) (name|profile|gender|date|birth ?date|age|photos?|picture|sleep|weight|height)\b[^.;,|)]*(\([^)]*\))?"
    rf"|\b(of|from) (your |the |a |any )?(minor )?{_CHILD}\b(?!['’])([^.;,|]*\b(such as|like|including)\b{_CHILD_END}|[^.;,|]*)"
    rf"|\bfor children attending\b[^.|]*"
    rf"|^\|[\s*_]*(your )?(baby|child(ren)?)(['’]s)?\b(?!-| (is|are)\b).*"          # a table row about the child
    rf"|^\|.*\bto (track|monitor) your (baby|child)\b.*", re.I)
# Statements that the site isn't for children, or what happens if it is, collect nothing from them.
NOT_FOR_CHILDREN = re.compile(r"\bknowingly\b|\b(do|does|did|will|is|are|must) not\b|n['’]t\b|\bnor\b|\bintended for adults\b"
                              r"|\bif\b[^.]{0,80}\b(collect(ed)?|received|processed|informed|aware)\b|\binadvertently\b|\bmay not (know|provide)\b", re.I)


# "Your interactions with the customer care team, including your comments, emails ...": messages to the company, not
# content the reader posts.
CARE_COMMENTS = re.compile(r"\bcustomer (care|service|support)\b[^.|]{0,20}\bincluding (your )?comments\b", re.I)
# "Your feedback provided through surveys" is a survey response, not also feedback.
SURVEY_FEEDBACK = re.compile(r"\b(surveys?|questionnaires?|polls?)\b[^.|]{0,120}\bfeedback\b"
                             r"|\bfeedback\b[^.|]{0,120}\b(surveys?|questionnaires?|polls?)\b", re.I)
# "Non-precise location", "not precise GPS"; but "precise or non-precise geolocation" says both.
NOT_PRECISE = re.compile(r"(?<!precise or )(?<!precise and )\b(non[- ]?precise|not (your |a |the )?(precise|exact)( (?=GPS))?(GPS)?)", re.I)
NOT_THIS_ITEM = {"user content": CARE_COMMENTS, "feedback": SURVEY_FEEDBACK, "precise location": NOT_PRECISE, "GPS": NOT_PRECISE,
                 "message contents": re.compile(r"\bpublicly posted\b[^.|]{0,60}", re.I)}   # public chat is user content


def item_match(pattern: re.Pattern, line: str, item: str, pet_spans: list[tuple[int, int]],
               child_spans: list[tuple[int, int]] = ()) -> re.Match | None:
    """The first match of an item's pattern that isn't about a pet, a child or another item's words (NOT_THIS_ITEM)."""
    for m in pattern.finditer(line):
        if item != "pet information" and any(a <= m.start() < b for a, b in pet_spans):
            continue
        if item != CHILD_ITEM and item not in CHILD_MEDIA and any(a <= m.start() < b for a, b in child_spans):
            continue
        if item in NOT_THIS_ITEM and any(c.start() <= m.start() < c.end() for c in NOT_THIS_ITEM[item].finditer(line)):
            continue
        return m
    return None


def child_data(line: str, items, child_spans: list[tuple[int, int]]) -> re.Match | None:
    """The first item named as the child's ("your child's name"), unless the line says the site isn't for children."""
    if not child_spans or NOT_FOR_CHILDREN.search(line):
        return None
    hits = [m for item, _, pattern in items if item != CHILD_ITEM for m in pattern.finditer(line)
            if any(a <= m.start() < b for a, b in child_spans)]
    return min(hits, key=lambda m: m.start(), default=None)


def measure(text: str, items, nlp) -> tuple[dict, list[dict]]:
    """Company-level measures and item-level hits for one company's text.

    Each hit has a `kind`:
      statement  the company names the item directly ("we collect your email address", a bullet under
                 "Information we collect", a table row about that data)
      example    the item is an example of a CCPA category the line leads with ("Identifiers, such as name,
                 email address ...", a table's Examples column), in the company's own words
      legal_list the item appears only in pasted legal text (not counted)
    `items` counts statements and examples; `items_strict` counts statements only."""
    found: dict[str, list] = {}                    # item -> [category, context, evidence, kind]
    left_out: dict[str, tuple[str, str, str]] = {}
    found_cats: set[str] = set()
    for context, whole in collection_lines(text, nlp):
        parts = rules.lines(whole) if len(whole) > 800 else [whole]   # a whole section run together
        for line in parts:
            line = drop_generic(line)
            if not line:
                continue
            head = head_phrase(line)
            category_led = any(rules._CAT_RE[c].search(head) for c in CATEGORIES)
            cells = rules.table_cells(line) if line.startswith("|") else [line]
            legal = [c for c in cells if legal_list(c)]
            pets = [m.span() for m in PET_SCOPE.finditer(line)]
            children = [m.span() for m in CHILD_SCOPE.finditer(line)]
            for item, cat, pattern in items:
                if context == "tracking" and item not in TRACKING_ITEMS:
                    continue
                m = item_match(pattern, line, item, pets, children)
                if item == CHILD_ITEM:
                    m = child_data(line, items, children) or (None if NOT_FOR_CHILDREN.search(line) else m)
                if not m or (item in found and found[item][3] == "statement"):
                    continue
                in_head = bool(pattern.search(head))
                cell = next((c for c in cells if pattern.search(c) or (item == CHILD_ITEM and m.group(0) in c)), line)
                if cell in legal and not in_head:
                    left_out.setdefault(item, (cat, "legal_list", evidence_window(line, m)))
                    continue
                kind = "example" if category_led and not in_head else "statement"
                if item not in found:
                    found[item] = [cat, context, evidence_window(line, m), kind]
                elif kind == "statement":               # upgrade an example to a statement
                    found[item] = [cat, context, evidence_window(line, m), kind]
            scope = " | ".join(head_phrase(c) if c in legal else c for c in cells)
            if context == "tracking":       # "we use cookies to remember your location" names no location data
                continue
            scope = NOT_PRECISE.sub(" ", scope)
            if children:                   # the child's details count through the item, not as the customer's categories
                scope = CHILD_SCOPE.sub(" ", scope)
            for cat in CATEGORIES:
                if rules._CAT_RE[cat].search(scope):
                    found_cats.add(cat)
    found_cats |= {v[0] for v in found.values() if v[0] != "Other"}
    strict = {i: v for i, v in found.items() if v[3] == "statement"}
    words = len(text.split())
    row = {
        "breadth": len(found_cats),
        "sensitive_breadth": len(found_cats & SENSITIVE),
        "items": len(found),
        "items_strict": len(strict),
        "sensitive_items": sum(1 for v in found.values() if v[0] in SENSITIVE),
        "sensitive_items_strict": sum(1 for v in strict.values() if v[0] in SENSITIVE),
        "other_items": sum(1 for v in found.values() if v[0] == "Other"),
        **{name: bool(rx.search(text)) for name, rx in SOURCES.items()},
        "words": words,
        "reading_minutes": round(words / 200, 1),
        "fk_grade": round(textstat.flesch_kincaid_grade(text[:200000]), 1),
        **{f"cat_{c}": c in found_cats for c in CATEGORIES},
    }
    hits = [{"item": i, "category": c, "context": ctx, "evidence": ev, "kind": k, "counted": True}
            for i, (c, ctx, ev, k) in found.items()]
    hits += [{"item": i, "category": c, "context": ctx, "evidence": ev, "kind": "legal_list", "counted": False}
             for i, (c, ctx, ev) in left_out.items() if i not in found]
    return row, hits


def shared_policies(manifest: pd.DataFrame) -> dict[str, list[str]]:
    """Policy URLs (after redirects) measured for more than one company: a brand covered by its parent's
    policy would count the same text twice."""
    ok = manifest[(manifest["doc_type"] == "policy") & (manifest["quality"] == "ok")]
    url = ok["final_url"].str.replace(r"^https?://(www\.)?", "", regex=True).str.split("#").str[0].str.rstrip("/").str.lower()
    groups = ok.groupby(url)["company"].apply(lambda c: sorted(set(c)))
    return {u: c for u, c in groups.items() if len(c) > 1}


def uncounted_mentions(text: str, items, hits: list[dict]) -> list[dict]:
    """Items whose words appear somewhere in the policy but which weren't counted for this company: the pool for
    measuring recall. Evidence is the first line where the words appear."""
    counted = {h["item"] for h in hits if h.get("counted", True)}
    lines = units(text)
    out = []
    for item, cat, pattern in items:
        if item in counted:
            continue
        found = [(line, m) for line in lines if (m := pattern.search(line))]
        if found:
            line, m = found[0]
            out.append({"item": item, "category": cat, "context": "missed", "evidence": evidence_window(line, m),
                        "kind": "missed", "counted": False, "mentions": len(found)})
    return out


def run(companies: list[str] | None = None, nlp=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    if nlp is None:
        import spacy
        nlp = spacy.load("en_core_web_sm", disable=["ner"])
    manifest = pd.read_csv(MANIFEST_CSV, keep_default_na=False)
    pol = manifest[manifest["doc_type"] == "policy"]
    tiers = dict(zip(manifest["company"], manifest["utility_tier"]))
    has_state = set(manifest.loc[(manifest["doc_type"] == "state_notice") & (manifest["quality"] == "ok"), "company"])
    items = load_items()
    rows, hits, missed = [], [], []
    texts = rules.company_texts(manifest, companies)
    for n, (company, text) in enumerate(texts.items(), 1):
        row, h = measure(text, items, nlp)
        rows.append({"company": company, "utility_tier": tiers.get(company, ""),
                     "has_state_notice": company in has_state, **row})
        hits += [{"company": company, **x} for x in h]
        missed += [{"company": company, **x} for x in uncounted_mentions(text, items, h)]
        if n % 50 == 0:
            print(f"  {n}/{len(texts)}", flush=True)
    metrics = pd.DataFrame(rows).sort_values(["utility_tier", "company"])
    for url, names in shared_policies(manifest).items():
        print(f"Warning: {', '.join(names)} share one policy ({url}); keep one and list the others in "
              f"data/shared_policies.csv and data/unavailable_documents.csv")
    missing = sorted(set(pol["company"]) - set(metrics["company"])) if companies is None else []
    if missing:
        print(f"No usable policy text (not measured): {len(missing)} companies")
    run.missed = pd.DataFrame(missed, columns=["company", "item", "category", "context", "evidence", "kind", "counted", "mentions"])
    return metrics, pd.DataFrame(hits, columns=["company", "item", "category", "context", "evidence", "kind", "counted"])


# --- spot-check --------------------------------------------------------------------------

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower())


WAYBACK = re.compile(r"^https?://web\.archive\.org/web/[^/]+/(.+)$")


def live_and_archived(url: str, requested: str = "") -> tuple[str, str]:
    """(live URL, Wayback URL) for a document: a Wayback copy is replaced by the live page it archived (the page as
    requested, with any #section, when known) and kept second, in case the live page has changed since."""
    m = WAYBACK.match(url or "")
    if not m:
        return url, ""
    live = requested or m.group(1)
    return (live if re.match(r"https?://", live) else "https://" + live), url


def source_links(sample: pd.DataFrame, manifest: pd.DataFrame) -> tuple[list[str], list[str], list[str]]:
    """For each hit, the document its evidence came from (policy or state_notice), that document's live URL, and
    the Wayback copy the text was taken from when the live page couldn't be fetched (else "")."""
    docs = manifest[(manifest["quality"] == "ok") & (manifest["text_path"] != "")]
    texts = {}
    kinds, urls, archived = [], [], []
    for company, evidence in zip(sample["company"], sample["evidence"]):
        words = _norm(evidence).split()
        snippet = " ".join(words[3:13] if len(words) >= 8 else words)   # short bullets: match them whole
        kind, url, arch = "", "", ""
        company_docs = docs[docs["company"] == company].to_dict("records")
        for d in company_docs:
            if d["text_path"] not in texts:
                path = ROOT / d["text_path"]
                raw = path.read_text(encoding="utf-8") if path.exists() else ""
                texts[d["text_path"]] = (_norm(raw), {_norm(x).strip() for x in raw.splitlines()})
        # A short bullet ("● Driver's license number*") is placed by a whole line, so the same words inside a sentence
        # of the other document don't claim it.
        whole = [d for d in company_docs if len(words) < 8 and " ".join(words) in texts[d["text_path"]][1]]
        for d in whole or company_docs:
            if snippet and snippet in texts[d["text_path"]][0]:
                kind = d["doc_type"]
                url, arch = live_and_archived(d["final_url"] or d["url"], d["url"] if WAYBACK.match(d["final_url"] or "") else "")
                break
        kinds.append(kind)
        urls.append(url)
        archived.append(arch)
    return kinds, urls, archived


def draw_sample(hits: pd.DataFrame, n: int, seed: int = SEED, manifest: pd.DataFrame | None = None) -> pd.DataFrame:
    """A random sample of hits to mark by hand. `matched` shows the exact words that triggered the item;
    `doc` and `url` say where the evidence came from, to read it in context (`archived_url`: the Wayback copy the text
    was taken from, when the live page couldn't be fetched)."""
    items = load_items()
    sample = hits.sample(n=min(n, len(hits)), random_state=seed).reset_index(drop=True)
    sample["matched"] = [matched_words(i, e, items) for i, e in zip(sample["item"], sample["evidence"])]
    sample["doc"], sample["url"], sample["archived_url"] = source_links(sample, manifest) if manifest is not None else ("", "", "")
    sample["correct"] = ""      # fill Y if the evidence says the company collects this item, else N
    sample["note"] = ""
    return sample[["company", "item", "matched", "category", "context", "evidence", "doc", "url", "archived_url", "correct", "note"]]


def draw_by_tier(hits: pd.DataFrame, n: int, manifest: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    """n counted hits from each tier, shuffled together, with no tier column."""
    tiers = pd.read_csv(METRICS_CSV, usecols=["company", "utility_tier"])
    pool = hits.merge(tiers, on="company")
    picked = pd.concat(g.sample(n=min(n, len(g)), random_state=seed) for _, g in pool.groupby("utility_tier"))
    return draw_sample(picked.drop(columns="utility_tier"), len(picked), seed=seed, manifest=manifest)


def precision_by_tier(sample: pd.DataFrame) -> pd.DataFrame:
    """Share marked Y in each tier, with Wilson intervals."""
    tiers = pd.read_csv(METRICS_CSV, usecols=["company", "utility_tier"])
    s = sample.merge(tiers, on="company")
    s = s[s["correct"].astype(str).str.strip().str.upper().isin(["Y", "N"])]
    rows = []
    for tier, g in s.groupby("utility_tier"):
        k, n = int((g["correct"].str.strip().str.upper() == "Y").sum()), len(g)
        lo, hi = wilson(k, n)
        rows.append({"tier": tier, "correct": k, "marked": n, "precision": f"{k / n:.0%}", "range": f"{lo:.0%}-{hi:.0%}"})
    return pd.DataFrame(rows)


def matched_words(item: str, evidence: str, items) -> str:
    """The words in the evidence that made the item count, skipping the ones item_match skips (a child's height isn't the
    customer's). A removed hit no longer counts, so it falls back to the first place the item's pattern matches."""
    child_spans = [m.span() for m in CHILD_SCOPE.finditer(evidence)]
    pattern = {name: p for name, _, p in items}.get(item)
    pet_spans = [m.span() for m in PET_SCOPE.finditer(evidence)]
    m = item_match(pattern, evidence, item, pet_spans, child_spans) if pattern else None
    if m is None and item == CHILD_ITEM:
        m = child_data(evidence, items, child_spans) or CHILD_SCOPE.search(evidence)
    if m is None and pattern:
        m = pattern.search(evidence)
    return m.group(0) if m else ""


def write_sample(sample: pd.DataFrame, path: Path) -> None:
    """The sample as a spreadsheet, with the matched words in bold in the evidence (a CSV can't hold bold)."""
    widths = {"evidence": 90, "url": 30, "archived_url": 30, "suggested_why": 35, "note": 30, "company": 20, "item": 22,
              "matched": 22, "category": 20}
    book = Workbook()
    sheet = book.active
    for c, name in enumerate(sample.columns, 1):
        sheet.cell(1, c, name).font = Font(name="Calibri", size=11, bold=True)
        sheet.column_dimensions[get_column_letter(c)].width = widths.get(name, 12)
    for i, row in enumerate(sample.to_dict("records"), 2):
        for c, name in enumerate(sample.columns, 1):
            text = ILLEGAL_CHARACTERS_RE.sub("", str(row[name]))
            cell = sheet.cell(i, c)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if not text:
                continue
            words = str(row.get("matched", ""))
            start = text.find(words) if name == "evidence" and words else -1
            if start >= 0:
                parts = [text[:start], TextBlock(InlineFont(rFont="Calibri", sz=11, b=True), words), text[start + len(words):]]
                cell.value = CellRichText([x for x in parts if x])
            else:
                cell.value = text
                cell.data_type = "s"        # policy text that starts with "=" is text, not a formula
    sheet.freeze_panes = "A2"
    book.save(path)


def read_sample(path: Path) -> pd.DataFrame:
    """A marked sample, from a spreadsheet or (up to sample 18) a CSV."""
    if path.suffix == ".xlsx":
        return pd.read_excel(path, dtype=str, keep_default_na=False).fillna("")
    return pd.read_csv(path, keep_default_na=False)


def recall_estimate(counted: int, pool: int, miss_rate: float, low: float, high: float,
                    precision: float = PRECISION) -> dict:
    """Recall = correctly counted / (correctly counted + real misses), with the misses estimated from a marked sample of
    uncounted mentions. The interval comes from the miss rate's interval (precision held fixed)."""
    tp = counted * precision
    r = lambda p: tp / (tp + pool * p)
    return {"recall": r(miss_rate), "low": r(high), "high": r(low), "missed": pool * miss_rate, "true_counted": tp}


def score_sample(sample: pd.DataFrame) -> dict:
    if "correct" not in sample and "policy_says_collected" in sample:   # the recall sample's clearer column name
        sample = sample.rename(columns={"policy_says_collected": "correct"})
    marked = sample["correct"].astype(str).str.strip().str.upper().isin(["Y", "N"])
    s = sample[marked]
    k, n = int((s["correct"].str.strip().str.upper() == "Y").sum()), len(s)
    lo, hi = wilson(k, n)
    return {"marked": n, "correct": k, "precision": k / n if n else float("nan"), "ci_low": lo, "ci_high": hi,
            "by_context": s.groupby("context")["correct"].apply(lambda x: f"{(x.str.upper() == 'Y').sum()}/{len(x)}").to_dict(),
            "by_change": (s.groupby("change")["correct"].apply(lambda x: f"{(x.str.strip().str.upper() == 'Y').sum()}/{len(x)}").to_dict()
                          if "change" in s else {})}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--companies", nargs="+")
    parser.add_argument("--sample", type=int, help="write a random spot-check sample of this many hits")
    parser.add_argument("--score-sample", action="store_true", help="score the marked spot-check sample")
    parser.add_argument("--round", type=int, default=1, help="spot-check round: a new sample after fixes (default 1)")
    parser.add_argument("--kind", choices=list(KINDS), default="all",
                        help="hits to sample: all counted (default), sensitive counted, left_out (legal lists), lead_in (lists after a "
                             "paragraph-final lead-in), or missed (items named in a policy but not counted, for recall)")
    args = parser.parse_args()
    if args.score_sample:
        r = score_sample(read_sample(spotcheck_path(args.round, args.kind)))
        if args.kind == "missed":
            hits = pd.read_csv(HITS_CSV, keep_default_na=False)
            counted = int((hits["counted"].astype(str) == "True").sum())
            pool = len(pd.read_csv(MISSED_CSV, keep_default_na=False))
            est = recall_estimate(counted, pool, r["precision"], r["ci_low"], r["ci_high"])
            print(f"Marked {r['marked']}: {r['correct']} were real misses -> miss rate {r['precision']:.0%} "
                  f"(95% CI {r['ci_low']:.0%}-{r['ci_high']:.0%}) among {pool} uncounted mentions")
            print(f"Recall estimate: {est['recall']:.0%} (95% CI {est['low']:.0%}-{est['high']:.0%}); "
                  f"about {est['missed']:.0f} real items missed vs {est['true_counted']:.0f} counted correctly")
            return
        print(f"Marked {r['marked']}: {r['correct']} correct -> precision {r['precision']:.0%} "
              f"(95% CI {r['ci_low']:.0%}-{r['ci_high']:.0%}); by context: {r['by_context']}")
        if args.kind == "by_tier":
            print(precision_by_tier(read_sample(spotcheck_path(args.round, args.kind))).to_string(index=False))
        if r["by_change"]:      # sample_fixes, changes: Y on a removed hit is a real statement the fixes dropped
            print(f"Y by change (added: correct; removed: wrongly removed): {r['by_change']}")
        return
    if args.sample:
        hits = pd.read_csv(MISSED_CSV if args.kind == "missed" else HITS_CSV, keep_default_na=False)
        out = spotcheck_path(args.round, args.kind)
        if out.exists() and (read_sample(out)["correct"] != "").any():
            raise SystemExit(f"{out.relative_to(ROOT)} already has marks; not overwriting.")
        manifest = pd.read_csv(MANIFEST_CSV, keep_default_na=False)
        if args.kind == "by_tier":
            write_sample(draw_by_tier(sample_pool(hits), args.sample, manifest), out)
            print(f"Wrote {args.sample} random hits from each tier to {out.relative_to(ROOT)}: mark 'correct' Y or N.")
            return
        write_sample(draw_sample(sample_pool(hits, args.kind), args.sample, seed=SEED + args.round - 1, manifest=manifest), out)
        print(f"Wrote {args.sample} random hits to {out.relative_to(ROOT)}: mark 'correct' Y or N.")
        return
    metrics, hits = run(args.companies)
    metrics.to_csv(METRICS_CSV, index=False)
    hits.to_csv(HITS_CSV, index=False)
    run.missed.to_csv(MISSED_CSV, index=False)
    print(f"Measured {len(metrics)} companies -> {METRICS_CSV.relative_to(ROOT)}; {len(hits)} item hits -> "
          f"{HITS_CSV.relative_to(ROOT)}")
    print(metrics.groupby("utility_tier")[["breadth", "sensitive_breadth", "items", "sensitive_items"]].median().to_string())


if __name__ == "__main__":
    main()
