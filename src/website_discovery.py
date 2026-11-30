"""Find privacy policy and state notice URLs from each company's own website.

1. Look up official websites (Wikidata property P856) for all companies in a
   few batched SPARQL queries, and pick the one whose domain matches the
   company name (or `official_domain`, when set). If none matches, try
   www.<name>.com.
2. Fetch the homepage and score its links ("Privacy Policy", "California
   Privacy Notice", "Your US State Privacy Rights", ...).
3. If no state notice is linked from the homepage, follow the privacy policy
   one hop and look for it there, including in-page sections (#california).
4. If the homepage links nothing, try a few common paths (/privacy, ...).

Requests identify themselves honestly and respect robots.txt.
"""

import re
import time
from functools import lru_cache
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
import tldextract
from bs4 import BeautifulSoup

from common import domain_match, is_us_site, name_variants

USER_AGENT = "Mozilla/5.0 (compatible; PrivacyPolicyResearch/0.1; academic research)"
HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}
TIMEOUT = 20

COMMON_PRIVACY_PATHS = ["/privacy", "/privacy-policy", "/privacy-notice", "/legal/privacy", "/privacy-statement"]

STATE_TEXT = re.compile(
    r"california|ccpa|cpra|\bu\.?s\.? state|state privacy|state-specific|your state|notice at collection"
    r"|consumer health data|washington|colorado|virginia|connecticut|texas"
)
STATE_HREF = re.compile(r"california|ccpa|cpra|us-state|state-privacy|state-rights|notice-at-collection|ca-privacy|us-privacy")
OPT_OUT_TEXT = re.compile(r"do not sell|don't sell|your privacy choices|opt[- ]?out|limit the use|cookie (settings|preferences)")
NON_CONSUMER = re.compile(r"applicant|employee|candidate|career|recruit|\bjobs?\b|vendor|supplier|investor")
# Narrower policies that sit next to the main one ("Financial Products Privacy Policy").
SUB_POLICY = re.compile(r"financial|pharmacy|health|credit card|\bsms\b|text messag|biometric|children|kids|recall")


# --- Wikidata ---------------------------------------------------------------

SPARQL_URL = "https://query.wikidata.org/sparql"
SPARQL_NAMES_PER_QUERY = 180  # name variants per SPARQL request
LOW_NOTABILITY = 3  # Wikidata items linked from fewer Wikipedias than this get a manual check

_SPARQL = """SELECT ?name ?item ?site ?links WHERE {{
  VALUES ?name {{ {values} }}
  ?item rdfs:label|skos:altLabel ?name .
  ?item wdt:P856 ?site .
  ?item wikibase:sitelinks ?links .
}}"""


def registered_domain(url: str) -> str:
    ext = tldextract.extract(url)
    return f"{ext.domain}.{ext.suffix}".lower() if ext.domain else ""


def name_queries(company: str) -> list[str]:
    """Names to look up, most specific first: "Hershey Company (The)" -> ["Hershey Company (The)",
    "The Hershey Company", "Hershey Company"]; "TJ Maxx (TJX)" -> [..., "TJ Maxx", "TJX"]."""
    base = re.sub(r"\s*\(.*?\)", "", company).strip()
    out = [company]
    if re.search(r"\(the\)", company, re.IGNORECASE):
        out.append(f"The {base}")
    out.append(base)
    out.append(re.sub(r"\s+(USA|US|of America|America|North America)$", "", base).strip())
    for inner in re.findall(r"\((.*?)\)", company):
        out.extend(part.strip() for part in inner.split("/") if part.strip().lower() != "the")
    return list(dict.fromkeys(n for n in out if n))


def wikidata_websites(companies: list[str]) -> dict[str, list[dict]]:
    """Batch-look up official websites (P856) for many companies at once via SPARQL.

    Returns {company: [{"site", "qid", "sitelinks", "priority"}]}, where priority is the
    index of the name variant that matched (lower = more specific).
    """
    variants = {c: name_queries(c) for c in companies}
    by_name: dict[str, list[tuple[str, int]]] = {}
    for c, names in variants.items():
        for i, n in enumerate(names):
            by_name.setdefault(n, []).append((c, i))

    out: dict[str, list[dict]] = {c: [] for c in companies}
    names = list(by_name)
    for start in range(0, len(names), SPARQL_NAMES_PER_QUERY):
        chunk = names[start:start + SPARQL_NAMES_PER_QUERY]
        values = " ".join('"%s"@en' % n.replace("\\", "").replace('"', '\\"') for n in chunk)
        resp = requests.get(SPARQL_URL, params={"query": _SPARQL.format(values=values), "format": "json"},
                            headers={"User-Agent": "PrivacyPolicyResearch/0.1 (academic research)"}, timeout=90)
        resp.raise_for_status()
        for b in resp.json()["results"]["bindings"]:
            for company, priority in by_name.get(b["name"]["value"], []):
                out[company].append({"site": b["site"]["value"], "qid": b["item"]["value"].rsplit("/", 1)[-1],
                                     "sitelinks": int(b["links"]["value"]), "priority": priority})
        time.sleep(2)
    return out


def choose_homepage(company: str, candidates: list[dict], official_domain: str = "") -> dict:
    """Pick the homepage. Returns {"homepage_url", "wikidata_id", "homepage_source"}.

    Only U.S. sites count (no `.co.uk`, `walmart.ca`, `/gb/en/`). With `official_domain`
    set, the site must be on that domain. Otherwise its domain must match the company
    name: strong matches first, then weak ones (`onepeloton.com` for Peloton), which are
    flagged. Ties go to the most specific name variant, then the most notable item (most
    Wikipedia links), then the shortest URL, so a chain's main site beats its
    store-location pages.
    """
    def match(site):
        if not is_us_site(site):
            return None
        if official_domain:
            return "strong" if registered_domain(site) == official_domain.lower() else None
        m = domain_match(site, company)
        return m if m in ("strong", "weak") else None

    good = [(match(c["site"]), c) for c in candidates]
    good = sorted(((m, c) for m, c in good if m),
                  key=lambda mc: (mc[0] != "strong", mc[1]["priority"], -mc[1]["sitelinks"],
                                  len(urlparse(mc[1]["site"]).path)))
    if good:
        m, best = good[0]
        if m == "weak":
            source = "wikidata_weak_match"
        elif best["sitelinks"] < LOW_NOTABILITY:
            source = "wikidata_low_notability"
        else:
            source = "wikidata"
        return {"homepage_url": best["site"], "wikidata_id": best["qid"], "homepage_source": source}
    if official_domain:
        return {"homepage_url": f"https://www.{official_domain}", "wikidata_id": "", "homepage_source": "official_domain"}
    compact = name_variants(company)[0]
    if compact:
        return {"homepage_url": f"https://www.{compact}.com", "wikidata_id": "", "homepage_source": "guessed"}
    return {"homepage_url": "", "wikidata_id": "", "homepage_source": ""}


# --- Fetching ---------------------------------------------------------------

@lru_cache(maxsize=2048)
def _robots(origin: str) -> RobotFileParser | None:
    rp = RobotFileParser()
    try:
        resp = requests.get(f"{origin}/robots.txt", headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException:
        return None
    if resp.status_code >= 400:
        return None  # no robots.txt: everything allowed
    rp.parse(resp.text.splitlines())
    return rp


def allowed(url: str) -> bool:
    p = urlparse(url)
    rp = _robots(f"{p.scheme}://{p.netloc}")
    return rp is None or rp.can_fetch(USER_AGENT, url)


def fetch(url: str) -> tuple[str, str, int]:
    """GET a page. Returns (final_url, html, status); html is "" on failure or when robots.txt disallows."""
    if not allowed(url):
        return url, "", -1
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
    except requests.RequestException:
        return url, "", 0
    html = resp.text if resp.ok and "html" in resp.headers.get("Content-Type", "") else ""
    return resp.url, html, resp.status_code


# --- Link scoring ------------------------------------------------------------

def links(html: str, base_url: str) -> list[tuple[str, str]]:
    """All (absolute_url, anchor_text) pairs on the page."""
    soup = BeautifulSoup(html, "lxml")
    out = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        text = " ".join(a.get_text(" ", strip=True).split()) or a.get("aria-label", "") or a.get("title", "")
        out.append((urljoin(base_url, href), text))
    return out


def score_main_link(url: str, text: str) -> int:
    t, h = text.lower(), urlparse(url.lower()).path
    if NON_CONSUMER.search(t) or NON_CONSUMER.search(h):
        return -100
    score = 0
    if "privacy" in t:
        score += 50
        if re.search(r"privacy (policy|notice|statement)", t):
            score += 30
    if "privacy" in h:
        score += 20
    if "cookie" in t and "privacy" not in t:
        score -= 40
    if OPT_OUT_TEXT.search(t):
        score -= 40  # an opt-out form, not the policy
    if STATE_TEXT.search(t):
        score -= 30  # a state notice, scored separately
    if SUB_POLICY.search(t) or SUB_POLICY.search(h):
        score -= 30
    return score


def score_state_link(url: str, text: str) -> int:
    t, h = text.lower(), url.lower()
    if NON_CONSUMER.search(t) or NON_CONSUMER.search(urlparse(h).path):
        return -100
    score = 0
    if STATE_TEXT.search(t):
        score += 50
    if STATE_HREF.search(h):
        score += 30
    if score == 0:
        return -100  # must say it's a state notice
    if "notice at collection" in t:
        score += 20
    if "privacy" in t or "privacy" in h:
        score += 10
    if OPT_OUT_TEXT.search(t) and "notice" not in t:
        score -= 40  # "Do Not Sell or Share" opt-out forms aren't disclosures
    return score


def best_link(pairs, scorer, exclude=(), domains=None) -> tuple[str, int]:
    """Highest-scoring link; with `domains`, only links on those registered domains count."""
    scored = [(scorer(u, t), u) for u, t in pairs
              if u not in exclude and (domains is None or registered_domain(u) in domains)]
    scored = [s for s in scored if s[0] > 0]
    if not scored:
        return "", 0
    score, url = max(scored, key=lambda x: x[0])
    return url, score


# --- Putting it together -----------------------------------------------------

def company_domains(*urls: str) -> set[str]:
    """Registered domains that belong to the company: those of the given pages (homepage,
    privacy policy). Used to stop a state-notice link pointing at, say, the statute itself."""
    return {registered_domain(u) for u in urls if u}


def discover_from_website(company: str, homepage: dict) -> dict:
    """Return policy and state notice URLs found on the company's own site.

    `homepage` is the dict from choose_homepage().
    """
    result = {**homepage, "homepage_status": "", "privacy_policy_url": "", "state_notice_url": "",
              "discovery_method": ""}
    if not homepage["homepage_url"]:
        result["homepage_status"] = "no_homepage"
        return result
    homepage = homepage["homepage_url"]

    final_url, html, status = fetch(homepage)
    result["homepage_status"] = {-1: "robots_disallowed", 0: "unreachable"}.get(status, str(status))
    if html:
        result["homepage_url"] = final_url
        pairs = links(html, final_url)
        result["privacy_policy_url"], _ = best_link(pairs, score_main_link)
        result["state_notice_url"], _ = best_link(pairs, score_state_link, exclude={result["privacy_policy_url"]},
                                                  domains=company_domains(final_url, result["privacy_policy_url"]))

    if not result["privacy_policy_url"]:
        base = final_url if html else homepage
        for path in COMMON_PRIVACY_PATHS:
            url, page, code = fetch(urljoin(base, path))
            title = BeautifulSoup(page, "lxml").title if page else None
            if title and "privacy" in title.get_text().lower():
                result["privacy_policy_url"] = url
                result["discovery_method"] = "website_common_path"
                break

    # One hop: look for the state notice inside the privacy policy.
    if result["privacy_policy_url"] and not result["state_notice_url"]:
        url, page, _ = fetch(result["privacy_policy_url"])
        if page:
            result["state_notice_url"], _ = best_link(links(page, url), score_state_link, exclude={url},
                                                      domains=company_domains(homepage, url))

    if result["privacy_policy_url"] and not result["discovery_method"]:
        result["discovery_method"] = "website"
    return result
