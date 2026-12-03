"""Stage 4c: extraction with classic NLP and small local models, no LLM (METHODOLOGY.md §4).

Runs entirely on this machine, free, deterministic. For each company's policy + state notice:

1. **Disclosure tables** — CCPA tables are read column by column (the same reader as the rule-based
   extractor, src/04_extract_rules.py).
2. **Retrieval** — every prose sentence is embedded with a small sentence-embedding model
   (BAAI/bge-small-en-v1.5) and compared with example statements of each practice ("We sell your
   personal information to third parties"). The most similar sentences become candidates.
3. **Zero-shot inference** — a small natural-language-inference model
   (MoritzLaurer/deberta-v3-base-zeroshot-v2.0) judges each candidate against a plain claim, e.g.
   "The company sells personal information." A claim counts only above ENTAILMENT_THRESHOLD.
4. **Grammar checks (spaCy)** — a candidate is rejected if the practice verb is negated
   ("we do not sell") or its subject is the reader or a third party ("you may share...", "advertisers
   collect...") rather than the company, and rights/opt-out language is not read as a practice.
5. **Categories** come from the same keyword dictionaries as the rule-based extractor; a sentence that
   states a practice for "personal information" in general applies to every collected category.
6. **Collected** uses keywords plus spaCy: a non-negated collection verb (collect, obtain, receive,
   gather) in a sentence naming the category, or a disclosure-table row.
7. **Purposes** — purpose phrases ("to process your orders", "for advertising") are cut from the
   sentences with spaCy and classified by data/purpose_map.csv, as with the other extractors.
8. **Practice flags** — keyword candidates confirmed by the inference model.

Both models are pinned to exact revisions so results are reproducible. Outputs have the same columns as
the other extractors, so src/evaluate_extraction.py --prefix extracted_nlp scores this one too:
data/extracted_nlp_categories.csv, data/extracted_nlp_companies.csv (not in git: they quote policy text).
"""

import argparse
import importlib.util
import re
import sys
from pathlib import Path

import pandas as pd

from purpose_map import classify

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_CSV = ROOT / "data" / "scrape_manifest.csv"
CATEGORIES_CSV = ROOT / "data" / "extracted_nlp_categories.csv"
COMPANIES_CSV = ROOT / "data" / "extracted_nlp_companies.csv"

EMBED_MODEL = ("BAAI/bge-small-en-v1.5", "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a")
NLI_MODEL = ("MoritzLaurer/deberta-v3-base-zeroshot-v2.0", "8e7e5af5983a0ddb1a5b45a38b129ab69e2258e8")
ENTAILMENT_THRESHOLD = 0.80
CANDIDATES_PER_PRACTICE = 25     # most similar sentences sent to the inference model, per practice
MIN_SIMILARITY = 0.45            # below this a sentence isn't about the practice at all

_spec = importlib.util.spec_from_file_location("rules", Path(__file__).with_name("04_extract_rules.py"))
rules = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rules)
CATEGORIES, SENSITIVE = rules.CATEGORIES, rules.SENSITIVE
_CAT_RE = rules._CAT_RE

# Example statements for retrieval, and the claim the inference model checks, per practice.
PRACTICES = {
    "sold": {
        "examples": ["We sell your personal information to third parties.",
                     "We may sell identifiers and commercial information to data brokers.",
                     "Personal information is sold to our marketing partners for monetary or other valuable consideration."],
        "claim": "The company sells personal information.",
    },
    "shared": {
        "examples": ["We share your personal information with advertising partners for targeted advertising.",
                     "We share data for cross-context behavioral advertising.",
                     "Advertising cookies allow our partners to show you interest-based ads based on your browsing."],
        "claim": "The company shares personal information for targeted advertising.",
    },
    "disclosed_business_purpose": {
        "examples": ["We disclose personal information to service providers who perform services on our behalf.",
                     "We share your information with vendors that help us process payments and ship orders.",
                     "Contractors and processors receive personal information to provide services to us."],
        "claim": "The company discloses personal information to its service providers.",
    },
}
FLAG_CLAIMS = {
    "session_replay": "The company records how users move the mouse, click, or type on its website.",
    "data_broker_enrichment": "The company obtains information about people from data brokers or other third-party data sources.",
    "ai_training": "The company uses personal information to train artificial intelligence or machine learning models.",
    "device_sensors": "The product uses a camera, microphone, or other sensors to collect information.",
    "rights_all_us": "Privacy rights such as deletion are offered to all United States residents.",
    "honors_gpc": "The company honors Global Privacy Control signals.",
    "arbitration": "Disputes must be resolved by arbitration or class actions are waived.",
}
COLLECT_LEMMAS = {"collect", "obtain", "receive", "gather", "record", "capture", "acquire"}
PRACTICE_LEMMAS = {"sold": {"sell", "sale"}, "shared": {"share"}, "disclosed_business_purpose": {"disclose", "share", "provide", "transfer"}}
NOT_THE_COMPANY = {"you", "user", "users", "advertiser", "advertisers", "partner", "partners", "they", "third", "parties",
                   "someone", "anyone", "anybody", "somebody", "person", "persons", "people", "hacker", "hackers"}


# --- models (loaded once; injectable for tests) -----------------------------------------------

class Models:
    """The three local models. Pass fakes in tests."""

    def __init__(self, nlp=None, embed=None, nli=None):
        self._nlp, self._embed, self._nli = nlp, embed, nli

    @property
    def nlp(self):
        if self._nlp is None:
            import spacy
            self._nlp = spacy.load("en_core_web_sm", disable=["ner"])
        return self._nlp

    def embed(self, texts: list[str]):
        if self._embed is None:
            from sentence_transformers import SentenceTransformer
            name, rev = EMBED_MODEL
            model = SentenceTransformer(name, revision=rev, device="cpu")
            self._embed = lambda t: model.encode(t, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
        return self._embed(texts)

    def entailment(self, premises: list[str], claim: str) -> list[float]:
        """P(entailment) of `claim` given each premise."""
        if self._nli is None:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            name, rev = NLI_MODEL
            tok = AutoTokenizer.from_pretrained(name, revision=rev)
            model = AutoModelForSequenceClassification.from_pretrained(name, revision=rev).eval()
            ent = next(i for i, l in model.config.id2label.items() if l.lower().startswith("entail"))

            def nli(premises, claim):
                out = []
                for i in range(0, len(premises), 16):
                    batch = tok(premises[i:i + 16], [claim] * len(premises[i:i + 16]), truncation=True,
                                max_length=256, padding=True, return_tensors="pt")
                    with torch.no_grad():
                        probs = model(**batch).logits.softmax(-1)[:, ent]
                    out += probs.tolist()
                return out
            self._nli = nli
        return self._nli(premises, claim) if premises else []


# --- grammar checks -------------------------------------------------------------------------

# Subjects that are tools or outside parties, not the company: "these entities may use cookies to collect",
# "third-party pixels may collect", "cookies collect information about your visit".
OUTSIDE_PARTY = {"entity", "company", "pixel", "cookie", "beacon", "tag", "sdk", "technology", "provider", "platform",
                 "network", "vendor", "processor", "site", "website", "operator", "affiliate", "sponsor", "merchant"}


def _not_the_company(tok) -> bool:
    forms = {tok.lemma_.lower(), tok.lower_, tok.lower_.removesuffix("s"), tok.lower_.removesuffix("ies") + "y"}
    if forms & NOT_THE_COMPANY or forms & OUTSIDE_PARTY:      # "Cookies" can be tagged a proper noun, unlemmatized
        return True
    words = {c.lower_ for c in tok.subtree}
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


def _own_span(doc, head):
    """head's subtree, stopping before coordinated items ("... and for advertising"): each
    coordinated purpose is cut out on its own."""
    end = head.i
    for child in head.children:
        if child.dep_ in ("cc", "conj"):
            continue
        end = max(end, child.right_edge.i)
    return end


def purpose_phrases(doc) -> list[str]:
    """Purpose clauses: 'to <verb> ...' and 'for <noun> (purposes)', each coordinated one separately."""
    out = []
    for tok in doc:
        if tok.lower_ == "to" and tok.dep_ == "aux" and tok.head.pos_ == "VERB" \
                and tok.head.dep_ in ("advcl", "xcomp", "acl", "relcl", "conj"):
            out.append(doc[tok.i: _own_span(doc, tok.head) + 1].text)
        elif tok.lower_ == "for" and tok.dep_ in ("prep", "conj"):
            span = doc[tok.i: _own_span(doc, tok) + 1]
            if len(span) > 1:
                out.append(span.text)
    return out


# --- blanket purposes ------------------------------------------------------------------------

# Most policies list purposes once, for all data ("How we use your information"), not per category.
USE_HEADING = re.compile(r"how we use|use of (your )?(personal )?(information|data)|why we (collect|use|process)"
                         r"|purposes? (for|of) (which|processing|collect|using|use)|business (or commercial )?purposes"
                         r"|how (we|do we) (use|process)", re.I)
BLANKET_USE = re.compile(r"\bwe\b[^.]{0,30}\b(use|process)\b[^.]{0,60}\b(personal (information|data)|information (we|that we) "
                         r"collect|your (information|data))\b", re.I)
HEADING = re.compile(r"^(#{1,6}\s|\*\*[^*]+\*\*:?$|__[^_]+__$)")


def blanket_purposes(text: str, nlp) -> tuple[set[str], str]:
    """Purpose buckets stated for all personal information: items under a "How we use your
    information"-type heading, and "we use your personal information to ..." sentences."""
    found, evidence, in_section, items = set(), "", False, 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("|"):
            continue
        if HEADING.match(line) or (len(line.split()) <= 10 and line.endswith(":")):
            in_section, items = bool(USE_HEADING.search(line)), 0
            continue
        if in_section and items < 40:
            items += 1
            b = classify(line) - {"unmapped", "review"}
            if b:
                found |= b
                evidence = evidence or line
    for line in rules.lines(text):
        if BLANKET_USE.search(line) and not categories_in(line):
            phrases = purpose_phrases(nlp(line))
            b = set().union(*(classify(p) for p in phrases)) - {"unmapped", "review"} if phrases else set()
            if b:
                found |= b
                evidence = evidence or line
    return found, evidence[:300]


# --- extraction -------------------------------------------------------------------------------

def categories_in(sentence: str) -> list[str]:
    return [c for c in CATEGORIES if _CAT_RE[c].search(sentence)]


def extract_company(text: str, models: Models) -> tuple[dict, dict]:
    """Returns (cats, flags) in the same shape as rules.extract_company."""
    states = rules.STATES
    cats = {c: {s: ("N", "") for s in states} | {"purposes": set(), "purpose_evidence": ""} for c in CATEGORIES}

    def mark(cat, state, evidence):
        if cats[cat][state][0] != "Y":
            cats[cat][state] = ("Y", evidence[:300])

    # 1. Disclosure tables: the rule-based table reader on table rows only.
    table_text = "\n".join(l for l in text.splitlines() if l.strip().startswith("|"))
    if table_text:
        tcats, _ = rules.extract_company(table_text)
        for cat in CATEGORIES:
            for s in states:
                if tcats[cat][s][0] in ("Y", "unclear"):   # unclear: a combined "Sold or Shared" column
                    cats[cat][s] = tcats[cat][s]

    prose = [l for l in rules.lines(text) if not l.startswith("|") and 5 <= len(l.split()) <= 120]
    if not prose:
        return cats, {f: ("N", "") for f in FLAG_CLAIMS}
    docs = list(models.nlp.pipe(prose, batch_size=64))

    # 6. Collected (+ purposes): keyword + non-negated collection verb by the company.
    for sent, doc in zip(prose, docs):
        in_cats = categories_in(sent)
        if not in_cats or not verb_ok(doc, COLLECT_LEMMAS | {"use", "process"}):
            continue
        phrases = purpose_phrases(doc)
        buckets = set().union(*(classify(p) for p in phrases)) - {"unmapped", "review"} if phrases else set()
        for cat in in_cats:
            if verb_ok(doc, COLLECT_LEMMAS):
                mark(cat, "collected", sent)
            if buckets:
                cats[cat]["purposes"] |= buckets
                cats[cat]["purpose_evidence"] = cats[cat]["purpose_evidence"] or sent[:300]

    # 2-4. Practices: retrieval -> grammar filter -> inference model.
    eligible = [i for i, s in enumerate(prose) if not rules.RIGHTS_TALK.search(s)
                and not rules.CORPORATE_TRANSACTION.search(s) and not s.rstrip(" *_").endswith("?")]
    if eligible:
        sent_vecs = models.embed([prose[i] for i in eligible])
        for practice, spec in PRACTICES.items():
            ex = models.embed(spec["examples"])
            sims = (sent_vecs @ ex.T).max(axis=1)
            ranked = sorted(range(len(eligible)), key=lambda k: -sims[k])[:CANDIDATES_PER_PRACTICE]
            cand = [eligible[k] for k in ranked if sims[k] >= MIN_SIMILARITY
                    and verb_ok(docs[eligible[k]], PRACTICE_LEMMAS[practice])]
            probs = models.entailment([prose[i] for i in cand], spec["claim"])
            blanket = ""
            for i, p in zip(cand, probs):
                if p < ENTAILMENT_THRESHOLD:
                    continue
                named = categories_in(prose[i])
                if named:
                    for cat in named:
                        mark(cat, practice, prose[i])
                elif rules.BLANKET_PI.search(prose[i]) and not blanket:
                    blanket = prose[i]
            if blanket:
                for cat in CATEGORIES:
                    if cats[cat]["collected"][0] == "Y":
                        mark(cat, practice, "[blanket] " + blanket)

    # 7b. Purposes stated for all personal information apply to every collected category.
    blanket, blanket_evidence = blanket_purposes(text, models.nlp)
    if blanket:
        for cat in CATEGORIES:
            cats[cat]["purposes"] |= blanket
            cats[cat]["purpose_evidence"] = cats[cat]["purpose_evidence"] or "[blanket] " + blanket_evidence

    # Sold, shared or disclosed data was collected.
    for cat in CATEGORIES:
        if cats[cat]["collected"][0] != "Y":
            for s in ("sold", "shared", "sold_or_shared", "disclosed_business_purpose"):
                if cats[cat][s][0] == "Y":
                    mark(cat, "collected", cats[cat][s][1])
                    break
    rules.finish_sold_or_shared(cats)

    # 8. Flags: keyword candidates, confirmed by the inference model.
    flags = {}
    for flag, claim in FLAG_CLAIMS.items():
        pattern = rules._FLAG_RE[flag]
        cand = [s for s in prose if pattern.search(s)][:15]
        probs = models.entailment(cand, claim)
        hit = next((s for s, p in zip(cand, probs) if p >= ENTAILMENT_THRESHOLD), "")
        flags[flag] = ("Y" if hit else "N", hit[:300])
    return cats, flags


def run(companies: list[str] | None, models: Models | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    models = models or Models()
    manifest = pd.read_csv(MANIFEST_CSV, keep_default_na=False)
    tiers = dict(zip(manifest["company"], manifest["utility_tier"]))
    texts = rules.company_texts(manifest, companies)
    cat_rows, comp_rows = [], []
    for n, (company, text) in enumerate(texts.items(), 1):
        cats, flags = extract_company(text, models)
        words = len(text.split())
        comp_rows.append({"company": company, "utility_tier": tiers.get(company, ""), "words": words,
                          "reading_minutes": round(words / 200, 1),
                          **{f: v for f, (v, _) in flags.items()}, **{f"{f}_evidence": e for f, (_, e) in flags.items()},
                          "embed_model": "@".join(EMBED_MODEL), "nli_model": "@".join(NLI_MODEL)})
        for cat in CATEGORIES:
            c = cats[cat]
            row = {"company": company, "kind": "sensitive" if cat in SENSITIVE else "personal", "category": cat}
            for s in rules.STATES:
                row[s], row[f"{s}_evidence"] = c[s]
            for b in ("deliver", "improve", "monetize"):
                row[f"purpose_{b}"] = "Y" if b in c["purposes"] and row["collected"] == "Y" else "N"
            row["purpose_evidence"] = c["purpose_evidence"]
            cat_rows.append(row)
        print(f"  [{n}/{len(texts)}] {company}", flush=True)
    return pd.DataFrame(cat_rows), pd.DataFrame(comp_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--companies", nargs="+")
    parser.add_argument("--pilot", action="store_true", help="only the 10 pilot companies")
    args = parser.parse_args()
    companies = args.companies
    if args.pilot:
        sample = pd.read_csv(ROOT / "data" / "validation_sample.csv")
        companies = list(sample.loc[sample["pilot"], "company"])
    cats, comps = run(companies)
    if companies and CATEGORIES_CSV.exists():   # a partial run replaces only its companies' rows
        old_c = pd.read_csv(CATEGORIES_CSV, keep_default_na=False)
        old_k = pd.read_csv(COMPANIES_CSV, keep_default_na=False)
        cats = pd.concat([old_c[~old_c["company"].isin(companies)], cats])
        comps = pd.concat([old_k[~old_k["company"].isin(companies)], comps])
    cats.to_csv(CATEGORIES_CSV, index=False)
    comps.to_csv(COMPANIES_CSV, index=False)
    print(f"Saved {comps['company'].nunique()} companies -> {CATEGORIES_CSV.relative_to(ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
