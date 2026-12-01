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
5. Retries for what's left: render JavaScript-built pages in headless Chromium
   (Playwright), and fall back to the Wayback Machine's archived copy for sites
   that block automated requests or disallow them in robots.txt.

Requests identify themselves honestly and respect robots.txt. Bot-protection
pages ("Access Denied") are detected and never mined for links.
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

COMMON_PRIVACY_PATHS = ["/privacy", "/privacy-policy", "/privacy-notice", "/legal/privacy", "/privacy-statement",
                        "/privacy/privacy-policy"]

STATE_TEXT = re.compile(
    r"california|ccpa|cpra|\bu\.?s\.? state|state privacy|state-specific|your state|notice at collection"
    r"|washington|colorado|virginia|connecticut|texas"
)
STATE_HREF = re.compile(r"california|ccpa|cpra|us-state|state-privacy|state-rights|notice-at-collection|ca-privacy|us-privacy")
# A state name alone ("Texas Rangers", "Colorado Springs", "Cal King bed") isn't a privacy page;
# the link must also be about privacy or legal rights.
PRIVACY_CONTEXT = re.compile(r"privac|ccpa|cpra|notice|rights|residents|disclos|consumer|personal (data|information)|legal")
OPT_OUT_TEXT = re.compile(r"do not sell|don't sell|your privacy choices|opt[- ]?out|limit the use|cookie (settings|preferences)")
# Pages for audiences other than consumers: job seekers, suppliers, investors, merchants.
NON_CONSUMER = re.compile(r"applicant|employee|candidate|career|recruit|\bjobs?\b|vendor|supplier|investor"
                          r"|retailer|merchant|for-business|for-partners")
# Promotional pop-ups and modals, which sometimes mention privacy in passing.
LOCALE_PREFIX = re.compile(r"^[a-z]{2}([-_][a-z]{2})?$", re.IGNORECASE)
PROMO_PATH = re.compile(r"/modals?/|popup|pop-up|/promo")
# State-law pages that aren't the notice of what's collected: opt-out forms ("ccpa-dns"),
# yearly request-statistics reports ("ccpa-metrics"), and consumer-health-data notices
# (Washington's My Health My Data Act, a different law from the CCPA).
# Opt-out forms, request-statistics reports, Washington health-data notices, cookie/preference
# settings, malformed links (a paragraph of text pasted into the href), California Supply Chains Act
# and lemon-law pages, archives of old statements, and travel 'region' pages aren't state notices.
NOT_A_STATE_NOTICE = re.compile(r"[-_/]dns\b|do-not-sell|opt-?out|metrics|request-report|consumer[-_]health|/chd-"
                                r"|health[-_]?data|manage-cookies|//preferences\.|privacystats|/transparency/|%20.*%20.*%20"
                                r"|supply[-_ ]?chain|transparency[-_]act|california[-_]transparency|lemon[-_]law|previous-privacy|/regions?/|trade-in")
# Narrower policies that sit next to the main one ("Financial Products Privacy Policy").
# Sites whose privacy policy gets linked from other companies' pages (bot-block pages,
# reCAPTCHA notices, "powered by" badges, search engines). Never the company's own policy.
THIRD_PARTY_DOMAINS = {
    "google.com", "akamai.com", "cloudflare.com", "duckduckgo.com", "bing.com", "recaptcha.net",
    "hcaptcha.com", "shopify.com", "squarespace.com", "wix.com", "wordpress.com", "adobe.com",
    "trustarc.com", "truste.com", "bbb.org", "youtube.com", "facebook.com", "instagram.com",
    "twitter.com", "x.com", "linkedin.com", "pinterest.com", "tiktok.com", "apple.com", "microsoft.com",
}
# Text of bot-protection / error pages served in place of the real homepage.
BLOCK_PAGE = re.compile(r"access denied|attention required|just a moment|verify you are (a )?human"
                        r"|are you a robot|request blocked|pardon our interruption|reference #\s*\d", re.IGNORECASE)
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
    if PROMO_PATH.search(h):
        return -100
    # A link back to a homepage ("/", "/en-US") isn't a policy.
    if len([seg for seg in h.split("/") if seg]) <= 1 and not re.search(r"privacy|policy|legal|notice", h):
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
    if not PRIVACY_CONTEXT.search(t + " " + h):
        return -100  # a place, team or product named after a state
    if "notice at collection" in t:
        score += 20
    if "privacy" in t or "privacy" in h:
        score += 10
    if OPT_OUT_TEXT.search(t) and "notice" not in t:
        score -= 40  # "Do Not Sell or Share" opt-out forms aren't disclosures
    if NOT_A_STATE_NOTICE.search(h):
        return -100  # opt-out forms, request-statistics reports, health-data notices
    return score


def best_link(pairs, scorer, exclude=(), domains=None, prefer=None, company="") -> tuple[str, int]:
    """Highest-scoring link. With `domains`, only links on those registered domains count;
    links on `prefer` domains get a bonus over off-site ones (e.g. a partner app's policy).
    Third-party sites (Google, Akamai, ...) never count unless listed in `domains`/`prefer`."""
    own = set(domains or ()) | set(prefer or ())

    def eligible(u):
        reg = registered_domain(u)
        if u in exclude or (domains is not None and reg not in domains):
            return False
        if reg in own or (company and domain_match(u, company) == "strong"):
            return True  # Meta's own facebook.com policy, Apple's apple.com policy
        return reg not in THIRD_PARTY_DOMAINS

    scored = []
    for u, t in pairs:
        if not eligible(u):
            continue
        score = scorer(u, t)
        if score > 0 and prefer and registered_domain(u) in prefer:
            score += 25  # only lifts links that already look like a policy
        scored.append((score, u))
    scored = [s for s in scored if s[0] > 0]
    if not scored:
        return "", 0
    score, url = max(scored, key=lambda x: x[0])
    return url, score


# --- Putting it together -----------------------------------------------------

def is_block_page(html: str) -> bool:
    """True for bot-protection or error pages served instead of the real page (short, with block wording)."""
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(" ", strip=True)
    return len(text) < 3000 and bool(BLOCK_PAGE.search(text))


def company_domains(*urls: str) -> set[str]:
    """Registered domains that belong to the company: those of the given pages (homepage,
    privacy policy). Used to stop a state-notice link pointing at, say, the statute itself."""
    return {registered_domain(u) for u in urls if u}


def common_path_candidates(base_url: str) -> list[str]:
    """URLs to try when the homepage links no policy. For sites that live under a
    language prefix (afterpay.com/en-US, subway.com/en-us) try both with and without it."""
    p = urlparse(base_url)
    root = f"{p.scheme}://{p.netloc}"
    first = next((seg for seg in p.path.split("/") if seg), "")
    prefixes = [f"/{first}", ""] if LOCALE_PREFIX.match(first) else [""]
    return [root + prefix + path for prefix in prefixes for path in COMMON_PRIVACY_PATHS]


def links_from_page(company: str, html: str, page_url: str) -> tuple[str, str]:
    """(privacy_policy_url, state_notice_url) chosen from one page's links."""
    pairs = links(html, page_url)
    main, _ = best_link(pairs, score_main_link, prefer={registered_domain(page_url)}, company=company)
    state, _ = best_link(pairs, score_state_link, exclude={main}, domains=company_domains(page_url, main))
    return main, state


def state_from_policy(policy_url: str, homepage_url: str, render=None) -> str:
    """One hop: look for a state notice link inside the privacy policy page."""
    url, page, _ = fetch(policy_url)
    if not page and render is not None:
        url, page = render(policy_url)
    if not page:
        return ""
    state, _ = best_link(links(page, url), score_state_link, exclude={url}, domains=company_domains(homepage_url, url))
    return state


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
    if html and is_block_page(html):
        result["homepage_status"] = "blocked"
        html = ""
    if html:
        result["homepage_url"] = final_url
        result["privacy_policy_url"], result["state_notice_url"] = links_from_page(company, html, final_url)

    if not result["privacy_policy_url"]:
        base = final_url if html else homepage
        for candidate in common_path_candidates(base):
            url, page, code = fetch(candidate)
            title = BeautifulSoup(page, "lxml").title if page else None
            if title and "privacy" in title.get_text().lower() and not is_block_page(page):
                result["privacy_policy_url"] = url
                result["discovery_method"] = "website_common_path"
                break

    if result["privacy_policy_url"] and not result["state_notice_url"]:
        result["state_notice_url"] = state_from_policy(result["privacy_policy_url"], homepage)

    if result["privacy_policy_url"] and not result["discovery_method"]:
        result["discovery_method"] = "website"
    return result


# --- Retries: rendered pages and archived copies -----------------------------

WAYBACK_AVAILABLE = "https://archive.org/wayback/available"
WAYBACK_PREFIX = re.compile(r"^https?://web\.archive\.org/web/\d+[a-z_]*/(https?://.*)$", re.IGNORECASE)


class Renderer:
    """Headless Chromium (Playwright) for pages whose links are built with JavaScript.

    Identifies itself with the same honest user agent and checks robots.txt first.
    Use as a context manager; not thread-safe, so call from one thread.
    """

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch()
        self._context = self._browser.new_context(user_agent=USER_AGENT, locale="en-US")
        return self

    def __exit__(self, *exc):
        self._browser.close()
        self._pw.stop()
        return False

    def __call__(self, url: str) -> tuple[str, str]:
        """Render a page. Returns (final_url, html); html is "" on failure, block page, or robots disallow."""
        if not allowed(url):
            return url, ""
        page = self._context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.mouse.wheel(0, 20000)  # footers often load lazily
            try:
                page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                pass
            html, final = page.content(), page.url
        except Exception:
            return url, ""
        finally:
            page.close()
        return (final, "") if is_block_page(html) else (final, html)


def wayback_snapshot(url: str) -> tuple[str, str]:
    """Latest Wayback Machine copy of a page: (snapshot_url, html), or ("", "") if none."""
    try:
        resp = requests.get(WAYBACK_AVAILABLE, params={"url": url}, headers=HEADERS, timeout=TIMEOUT)
        snap = resp.json().get("archived_snapshots", {}).get("closest", {})
    except (requests.RequestException, ValueError):
        return "", ""
    if not snap.get("available") or not str(snap.get("status", "")).startswith("2"):
        return "", ""
    try:
        page = requests.get(snap["url"], headers=HEADERS, timeout=60)
    except requests.RequestException:
        return "", ""
    return snap["url"], page.text if page.ok else ""


def unarchive(url: str) -> str:
    """https://web.archive.org/web/20250101000000/https://x.com/privacy -> https://x.com/privacy"""
    m = WAYBACK_PREFIX.match(url)
    return m.group(1) if m else ""


def links_from_wayback(company: str, homepage_url: str) -> tuple[str, str]:
    """Policy and state notice links from the archived homepage, mapped back to live URLs."""
    snap_url, html = wayback_snapshot(homepage_url)
    if not html or is_block_page(html):
        return "", ""
    pairs = [(unarchive(u), t) for u, t in links(html, snap_url)]
    pairs = [(u, t) for u, t in pairs if u]
    main, _ = best_link(pairs, score_main_link, prefer={registered_domain(homepage_url)}, company=company)
    state, _ = best_link(pairs, score_state_link, exclude={main}, domains=company_domains(homepage_url, main))
    return main, state


def retry_missing(company: str, row: dict, render: Renderer | None) -> dict:
    """Second attempt for a company pass 1 couldn't resolve.

    * Homepage loaded but no policy link (JavaScript footer): render it in a browser.
    * Blocked, robots-disallowed, unreachable, or rendering found nothing: use the
      Wayback Machine's archived copy of the homepage.
    """
    out = {}
    home, status = row.get("homepage_url", ""), str(row.get("homepage_status", ""))
    if not home:
        return out
    main = state = ""
    if render is not None and status == "200":
        final, html = render(home)
        if html:
            main, state = links_from_page(company, html, final)
            if main:
                out["discovery_method"] = "website_rendered"
    if not main:
        main, state = links_from_wayback(company, home)
        if main:
            out["discovery_method"] = "wayback"
        time.sleep(1)  # be gentle with archive.org
    if main:
        out["privacy_policy_url"] = main
        out["state_notice_url"] = state or state_from_policy(main, home, render)
    return out
