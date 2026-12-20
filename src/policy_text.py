"""Shared text helpers for stage 4: CCPA category patterns, table and sentence splitting, the company text
assembly, and the grammar check that a collection verb's subject is the company.

These were first written for earlier extraction approaches and moved here unchanged when those were removed (they're in
the git history). The cut of embedded employee/applicant notices (drop_staff_notices) was
added after the recall sample.
"""

import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

# The CCPA's personal-information categories (11) and sensitive categories (10), as regex patterns, plus children's
# information, which this project counts as sensitive. That one never matches a line by itself ("children's privacy" is
# in almost every policy); it counts only through the "children's information" item.
CATEGORY_PATTERNS = {
    "Identifiers": r"\bidentifiers?\b|\bemail address|\bphone number|\bpostal address|\bIP address|\bdevice (id|identifier)|\badvertising (id|identifier)",
    "Customer records": r"customer records|1798\.80|personal records|\bsignature\b|\b(credit|debit) card|\bbank account|\binsurance (policy|number|information)",
    "Protected classifications": r"protected classification|characteristics of protected|\bmarital status|\bveteran|\bdisabilit(y|ies)|\bgender\b|\bdate of birth|\bage\b",
    "Commercial information": r"commercial information|purchas(e|ing) histor|\bproducts? (or services )?(purchased|obtained|considered)|transaction (history|information)|records of (personal property|products)",
    "Biometric information": r"\bbiometric",
    "Internet / network activity": r"internet (or other )?(electronic )?(network )?activity|browsing histor|search histor|interactions? with (our|a|an) (website|app|advertisement)|\bcookies?\b|\bpixels?\b",
    "Geolocation": r"geolocation|location (data|information)|\blocation\b",
    "Sensory data": r"sensory (data|information)|audio, electronic, visual|\b(audio|video|call) recordings?|\bvoice recordings?|\bphotographs?\b|\bthermal\b",
    "Professional / employment": r"professional or employment|employment[- ]related|\bjob title|\bemployer\b|professional information",
    "Education information": r"education information|educational (information|records|background)|\bFERPA\b",
    "Inferences / profiles": r"\binferences?\b|\bprofiles?\b.{0,40}\b(preferences|characteristics|behavior)|consumer profile",
    "Government IDs": r"social security|\bSSN\b|driver'?s licen[cs]e|passport|government[- ]issued|state identification",
    "Account log-in and password": r"\b(log-?in|account) credentials|\bpasswords?\b|security (code|question)|account log-?in",
    "Precise geolocation": r"precise (geo)?location|\bGPS\b|exact location",
    "Race, religion, union, citizenship": r"racial|ethnic origin|\brace\b|religio|philosophical beliefs|union membership|citizenship|immigration status",
    "Contents of messages": r"contents? of (your |a consumer'?s )?(mail|email|e-mail|text|messages|communications)",
    "Genetic data": r"\bgenetic\b|\bDNA\b",
    "Biometrics to identify": r"biometric (information|data)? ?(processed |used )?(for the purpose of |to )?(uniquely )?identif|face ?(id|recognition|print)|fingerprint|voiceprint",
    "Health information": r"\bhealth\b|\bmedical\b|\bprescriptions?\b|\bpregnan|\bfitness (data|information)|\bheart rate",
    "Sex life or sexual orientation": r"sex life|sexual orientation",
    "Neural data": r"neural data",
    "Children's information": r"(?!)",
}
CATEGORIES = list(CATEGORY_PATTERNS)
SENSITIVE = set(CATEGORIES[11:])
_CAT_RE = {c: re.compile(p, re.IGNORECASE) for c, p in CATEGORY_PATTERNS.items()}

RIGHTS_TALK = re.compile(r"opt[- ]?out|right to (opt|limit|request|know|delete)|do not sell (or share )?my|your (privacy )?choices"
                         r"|\bplease (see|view|refer)|\b(see|view) (appendix|section|the table)"
                         # Right-to-know enumerations and conditionals describe what a request returns, not a
                         # practice: "the purposes for which we collected or sold...", "If we have sold ... we will explain".
                         r"|\bfor which (we|the business)\b[^.;]{0,30}\b(sold|shared)\b|\b(if|whether) (we|the business)\b[^.;]{0,40}\b(sold|sell|shared|share)\b"
                         r"|\bcategories of\b[^.;]{0,60}\b(that|to whom|which)\b[^.;]{0,20}\b(we|the business)\b[^.;]{0,20}\b(sold|shared)\b", re.I)

FLAG_PATTERNS = {
    "session_replay": r"session replay|keystroke|mouse movements?|record\w* (your )?(clicks|sessions|interactions)",
    "data_broker_enrichment": r"data brokers?|data (aggregators|resellers)|(public|commercial) databases|data append|enrich\w*",
    "ai_training": r"(train|training|develop|improve)\w*\b.{0,60}\b(artificial intelligence|\bAI\b|machine[- ]learning|models?)",
    "device_sensors": r"\b(camera|microphone|bluetooth|wi-?fi (network|scan)|accelerometer|gyroscope|sensors?)\b",
    "rights_all_us": r"(all|any) (u\.?s\.?|united states) (residents|consumers|users)|regardless of (where|your state|the state)|no matter where you live",
    "honors_gpc": r"global privacy control|\bGPC\b|opt-?out preference signal",
    "arbitration": r"\barbitration\b|class[- ]action waiver|waive\w* .{0,30}class action",
}
_FLAG_RE = {f: re.compile(p, re.IGNORECASE) for f, p in FLAG_PATTERNS.items()}
NO_VALUE = re.compile(r"^\s*(no|none|n/?a|-|—|–|not (sold|shared|disclosed|applicable)|we do not\b.*|x?\s*)\s*$", re.I)


# --- text helpers ---------------------------------------------------------------------------

def lines(text: str) -> list[str]:
    """Sentences and table rows: split prose at sentence ends, keep table rows whole."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("|"):
            out.append(line)
        else:
            out.extend(s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line) if s.strip())
    return out


def table_cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def column_kind(header: str) -> set[str]:
    # Only the header's main phrase: Nissan's "When and to Whom Nissan Discloses the Data *If the
    # disclosure is considered a 'sale' ... it appears in Bold" is a disclosure column, not a sale column.
    h = re.split(r"\\?\*|\(", re.sub(r"^[\s*_]+|[\s*_]+$", "", header))[0].lower()   # **Collected?** is bold, not a note
    kinds = set()
    if re.search(r"\bsold\b|\bsale\b|\bsell", h):
        kinds.add("sold")
    if re.search(r"\bshar", h) and not re.search(r"business purpose", h):
        kinds.add("shared")
    if re.search(r"business purpose|disclos|service provider|recipients", h):
        kinds.add("disclosed_business_purpose")
    if re.search(r"collect", h):
        kinds.add("collected")
    return kinds


# --- company text ---------------------------------------------------------------------------

def _shingles(text: str, k: int = 8) -> set[str]:
    words = re.sub(r"[^a-z0-9]+", " ", text.lower()).split()
    return {" ".join(words[i:i + k]) for i in range(max(0, len(words) - k + 1))}


def _mostly_inside(text: str, other: str, share: float = 0.8) -> bool:
    """True if at least `share` of text's 8-word sequences also occur in other (formatting ignored)."""
    a = _shingles(text)
    return bool(a) and len(a & _shingles(other)) >= share * len(a)


# A notice for the company's employees, contractors or job applicants embedded in a consumer page (KinderCare's legal page
# ends with its "Employee and Contractor Privacy Policy"; Driven Brands' privacy center holds a "Privacy Notice for U.S.
# Applicants and Employees") describes data about staff, not customers, and is cut from the company's text.
_WORKFORCE = r"\b(employees?|employment|(job )?applicants?|candidates?|contractors?|personnel|workforce|staff|workers?|human resources)\b"
STAFF_NOTICE = re.compile(_WORKFORCE + r"[^\n]{0,50}\b(privacy )?(notice|policy|addendum|statement)\b"
                          r"|\b(notice|policy|addendum|statement) for\b[^\n]{0,30}" + _WORKFORCE, re.I)
_STAFF_WORDS = re.compile(_WORKFORCE, re.I)
_CUSTOMERS = re.compile(r"\b(customers?|consumers?|users?|visitors?|guests?|members?|patients?|shoppers?)\b", re.I)
_DOC_TITLE = re.compile(r"\b(notice|policy|addendum|terms|statement)\b", re.I)     # not "Privacy Rights and Choices"


def _heading_level(line: str) -> int | None:
    """Markdown headings 1-6; a bold-only or all-caps title line is 7 (below every markdown level); None if not a heading."""
    if m := re.match(r"^(#{1,6})\s*\S", line):
        return len(m.group(1))
    words = line.split()
    if re.fullmatch(r"\*\*[^*]{2,150}\*\*:?", line) or (line.isupper() and 2 <= len(words) <= 15 and not line.startswith(("-", "*", "|"))):
        return 7
    return None


def drop_staff_notices(text: str) -> str:
    """The text without notices for employees, contractors or applicants: each runs from its title heading to the next
    heading at the same or a higher level that titles another (non-staff) document, or to the end."""
    out, cut_level = [], None
    for line in text.splitlines():
        s = line.strip()
        level = _heading_level(s)
        if level is not None:
            title = s.strip("#* :")
            staff = bool(STAFF_NOTICE.search(title)) and not _CUSTOMERS.search(title)
            if cut_level is None and staff:
                cut_level = level
                continue
            if cut_level is not None and level <= cut_level and _DOC_TITLE.search(title) and not _STAFF_WORDS.search(title):
                cut_level = None
        if cut_level is None:
            out.append(line)
    return "\n".join(out)


def company_texts(manifest: pd.DataFrame, companies: list[str] | None = None) -> dict[str, str]:
    """Policy + state notice text per company (quality ok only)."""
    ok = manifest[(manifest["quality"] == "ok") & (manifest["text_path"] != "")]
    if companies:
        ok = ok[ok["company"].isin(companies)]
    texts = {}
    for company, docs in ok.groupby("company", sort=False):
        parts = []
        for path in dict.fromkeys(docs.sort_values("doc_type")["text_path"]):   # policy first; no duplicates
            text = drop_staff_notices((ROOT / path).read_text(errors="replace"))
            # A state notice that is the policy itself, or a section of it (a "#california" link whose section
            # wasn't extracted separately), would count the same words twice.
            if any(_mostly_inside(text, p) for p in parts):
                continue
            parts.append(text)
        texts[company] = "\n\n".join(parts)
    return texts


# --- grammar check: is the company the one collecting? ----------------------------------------

COLLECT_LEMMAS = {"collect", "obtain", "receive", "gather", "record", "capture", "acquire"}
NOT_THE_COMPANY = {"you", "user", "users", "advertiser", "advertisers", "partner", "partners", "they", "third", "parties",
                   "someone", "anyone", "anybody", "somebody", "person", "persons", "people", "hacker", "hackers"}


# Subjects that are tools or outside parties, not the company: "these entities may use cookies to collect",
# "third-party pixels may collect", "cookies collect information about your visit".
OUTSIDE_PARTY = {"entity", "company", "pixel", "cookie", "beacon", "tag", "sdk", "technology", "provider", "platform",
                 "network", "vendor", "processor", "site", "website", "operator", "affiliate", "sponsor", "merchant"}


OWN_TOOLS = {"cookie", "pixel", "beacon", "tag", "sdk", "technology", "technologie"}


def _not_the_company(tok) -> bool:
    forms = {tok.lemma_.lower(), tok.lower_, tok.lower_.removesuffix("s"), tok.lower_.removesuffix("ies") + "y"}
    words = {c.lower_ for c in tok.subtree}
    # "These cookies collect ... how you use our Services", "our pixels record ...": the company's own tools.
    if forms & OWN_TOOLS and words & {"our", "these", "such"} and not words & {"third", "third-party", "advertising", "partners"} \
            and any(t.lower_ in ("our", "we", "us") for t in tok.doc):
        return False
    if forms & NOT_THE_COMPANY or forms & OUTSIDE_PARTY:      # "Cookies" can be tagged a proper noun, unlemmatized
        return True
    return "third" in words or "third-party" in words


def verb_ok(doc, lemmas: set[str]) -> bool:
    """True if the sentence has a practice verb from `lemmas` that isn't negated and whose subject
    isn't the reader or a third party. Nouns ("sale of your data") count when not negated."""
    found = False
    for tok in doc:
        if tok.lemma_.lower() not in lemmas:
            continue
        head = tok if tok.pos_ in ("VERB", "AUX") else tok.head
        negated = any(c.dep_ == "neg" for c in head.children) or any(c.dep_ == "neg" for c in tok.children) \
            or any(c.lower_ in ("no", "never") for c in tok.children)
        subjects = [c for c in head.children if c.dep_ in ("nsubj", "nsubjpass")]
        # Active subjects; in "someone else that has obtained your password" the relative pronoun stands for "someone".
        active = [head.head if s.lower_ in ("that", "who", "which") and head.dep_ == "relcl" else s
                  for s in subjects if s.dep_ == "nsubj"]
        if not subjects and head.dep_ in ("xcomp", "ccomp", "advcl"):
            # "if you wish to receive notifications": the reader receives, so this verb doesn't count,
            # but it doesn't veto another verb in the sentence ("we collect your number when you choose to receive texts").
            inherited = [c for c in head.head.children if c.dep_ == "nsubj"]
            if any(_not_the_company(s) for s in inherited):
                continue
        other = any(_not_the_company(s) for s in active)
        if negated or other:
            return False
        found = True
    return found
