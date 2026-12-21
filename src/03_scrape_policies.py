"""Stage 3: scrape each company's privacy policy and state notice into clean text.

For every unique page in data/companies_urls_500.csv:

1. Render it in headless Chromium (Playwright) and open collapsed sections
   (accordions, <details>, "Read more" toggles) before reading the page, since
   California notices are often hidden in them (see the Keurig example).
2. If rendering fails, is blocked, or returns too little text, try a plain
   request, then the Wayback Machine's latest copy.
3. PDFs are downloaded and converted to text.
4. Main text is extracted as Markdown, keeping headings and tables
   (trafilatura); navigation, footers and cookie banners are dropped.
5. A state notice that is a section of a page (#california-rights) is cut down
   to just that section.
6. Pages a site won't serve to automated browsers (CAPTCHAs, "Access Denied",
   robots.txt) can be saved by hand from a normal browser into data/manual_pages/
   and are loaded from there instead (method "manual"). Run with --list-manual
   to see which pages are missing and the file name to save each one as.
   Pages fetched with PoliPy (https://github.com/blues-lab/polipy), a privacy-policy
   scraper from UC Berkeley's BLUES lab, go in data/manual_pages/polipy/ under the
   same names and are logged as method "polipy".

Every document is logged in data/scrape_manifest.csv with its source URL, the
final URL after redirects, UTC fetch time, SHA-256 of the raw bytes, method,
and word count, so the dataset can be audited and re-scraped.

Raw pages (data/raw/) and extracted text (data/policies/) stay out of git:
they're the companies' own copyrighted text. Re-run this script to rebuild them.

Pages already scraped successfully are skipped on reruns (--refresh to redo).
"""

import argparse
import asyncio
import hashlib
import io
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import requests
import trafilatura
from bs4 import BeautifulSoup, NavigableString, Tag
from tqdm import tqdm

from website_discovery import HEADERS, NON_CONSUMER, USER_AGENT, allowed, is_block_page

ROOT = Path(__file__).resolve().parent.parent
URLS_CSV = ROOT / "data" / "companies_urls_500.csv"
MANIFEST_CSV = ROOT / "data" / "scrape_manifest.csv"
RAW_DIR = ROOT / "data" / "raw"
TEXT_DIR = ROOT / "data" / "policies"
MANUAL_DIR = ROOT / "data" / "manual_pages"
MANUAL_EXTS = (".html", ".htm", ".pdf")
# Pages fetched with PoliPy, named like hand-saved ones. A file saved by hand wins over one here.
POLIPY_DIR = MANUAL_DIR / "polipy"
LOADED_FROM_FILE = ("manual", "polipy")
# Documents given up on after trying by hand, with the reason: logged as method "unavailable",
# never fetched again, and left off --list-manual.
UNAVAILABLE_CSV = ROOT / "data" / "unavailable_documents.csv"

CONCURRENCY = 4
CHECKPOINT_EVERY = 25    # pages between manifest saves
STATE_SECTION_MIN_WORDS = 200
STATE_TERMS = re.compile(r"californ|ccpa|cpra|\bstates?\b|residents", re.I)
MIN_WORDS = 150            # less than this is a stub, an error page, or a cookie wall
RENDER_TIMEOUT_MS = 45000
RENDER_HARD_LIMIT_S = 120  # whole render, incl. page scripts that never finish (a hung tab froze a full run)
PAGE_HARD_LIMIT_S = 600    # every method for one page together
TIMEOUT = 30

# Open everything collapsible without following links away from the page.
EXPAND_JS = """
() => {
  document.querySelectorAll('details').forEach(d => d.open = true);
  let clicks = 0;
  document.querySelectorAll('[aria-expanded="false"], summary, .accordion-button.collapsed').forEach(el => {
    if (clicks >= 400) return;
    const href = el.getAttribute && el.getAttribute('href');
    if (el.tagName === 'A' && href && !href.startsWith('#')) return;   // never navigate away
    if (el.closest('nav, header')) return;                              // skip menus
    try { el.click(); clicks++; } catch (e) {}
  });
  document.querySelectorAll('.collapse, .accordion-collapse, .accordion-content, [hidden]').forEach(el => {
    el.classList.add('show'); el.removeAttribute('hidden'); el.style.display = 'block';
  });
  return clicks;
}
"""


# --- small helpers ------------------------------------------------------------------

def page_key(url: str) -> str:
    """Stable file name for a page: short hash of the URL without its #fragment."""
    return hashlib.sha256(url.split("#")[0].encode()).hexdigest()[:16]


def fragment(url: str) -> str:
    return urlparse(url).fragment


def word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text))


def is_pdf_url(url: str) -> bool:
    return urlparse(url.lower()).path.endswith(".pdf")


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- text extraction ----------------------------------------------------------------

# Cookie-consent pop-ups (Cookiebot, OneTrust, TrustArc, Didomi, Usercentrics) hold thousands of
# words of cookie tables that aren't the policy.
CONSENT_POPUP = re.compile(r"^(CybotCookiebot|onetrust-consent-sdk|onetrust-banner|truste-consent|didomi-host|usercentrics)", re.I)
PRIVACY_TERMS = re.compile(r"personal (information|data)|privacy|\bcollect", re.I)
PANEL = re.compile(r"tab-?pane|tabpanel|\btab\b|\bpanel\b|panel[-:_]?\d", re.I)


def _density(el) -> tuple[int, float]:
    text = el.get_text(" ")
    words = word_count(text)
    return words, (len(PRIVACY_TERMS.findall(text)) / words if words else 0.0)


def clean_html(html: str) -> str:
    """Remove what isn't the policy before extraction:
    - hidden superseded versions (drop_old_versions);
    - cookie-consent pop-ups;
    - text nodes of escaped HTML (a page's data blob printed as text: Dollar Tree's policy twice);
    - sibling tab/language panels that aren't about privacy: the Terms of Use next to the policy
      (Wayfair, Ecobee), a cruise ticket contract (Carnival), other languages (Chamberlain). A
      panel is dropped only if its rate of privacy terms is under a third of the best panel's, so
      pages whose panels are all privacy text (P&G's country sections) keep everything.
    """
    html = drop_old_versions(html)
    soup = BeautifulSoup(html, "lxml")
    for el in soup.find_all(id=CONSENT_POPUP):
        el.decompose()
    for node in soup.find_all(string=lambda t: t.count("<\\/") > 20 or t.count("&lt;/") > 20):
        node.extract()
    groups: dict[int, list] = {}
    for el in soup.find_all(True):
        if el.get("role") == "tabpanel" or PANEL.search(" ".join([el.get("id") or ""] + (el.get("class") or []))):
            groups.setdefault(id(el.parent), []).append(el)
    for panels in groups.values():
        stats = [(el, *_density(el)) for el in panels]
        big = [t for t in stats if t[1] >= 300]
        if len(big) < 2:
            continue
        best = max(d for _, _, d in big)
        for el, words, dens in big:
            if dens < best / 3:
                el.decompose()
    return str(soup)


def drop_old_versions(html: str) -> str:
    """Remove superseded versions that some legal-page platforms keep in the page, hidden
    (Angi and Poshmark: every past version of every contract, as hidden .version-container
    divs). Only hidden containers marked as versions go; hidden accordions are kept."""
    if "version-container" not in html:
        return html
    soup = BeautifulSoup(html, "lxml")
    for el in soup.select(".version-container"):
        if re.search(r"display\s*:\s*none", el.get("style") or ""):
            el.decompose()
    return str(soup)


def extract_markdown(html: str, url: str) -> str:
    """Main text of a page as Markdown (headings, lists, tables), boilerplate removed."""
    html = clean_html(html)
    text = trafilatura.extract(html, url=url, output_format="markdown", include_tables=True,
                               include_links=False, include_comments=False, include_formatting=True,
                               favor_recall=True) or ""
    # trafilatura picks one "main" block, which on accordion-style policies can be a single
    # section (Keurig: 1,400 of ~10,000 words). If the page body holds far more text, use it.
    soup = BeautifulSoup(html, "lxml")
    accordion_headings(soup)
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "svg", "button"]):
        tag.decompose()
    # Forms are search boxes and sign-up popups, except on ASP.NET pages, where one <form> wraps the whole
    # page (Dyson): keep a form that holds at least half the page's text.
    total = len(soup.get_text(" ").split())
    for form in soup.find_all("form"):
        if len(form.get_text(" ").split()) < 0.5 * total:
            form.decompose()
    body = html_to_markdown(soup.body or soup, formatting=True)
    if word_count(body) > max(MIN_WORDS, 1.5 * word_count(text)) or policy_text_left_out(text, body):
        text = body
    else:
        text = restore_headings(soup, text)
    return text.strip()


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def accordion_headings(soup) -> None:
    """An accordion's toggle button is the heading of the panel it opens ("Children's Privacy" on Sleep
    Number). Buttons are removed before extraction, so make each toggle an <h2>: without it the panel's
    text reads as part of the section before it."""
    for b in soup.find_all("button"):
        label = " ".join(b.get_text(" ").split())
        if (b.get("aria-controls") or b.get("aria-expanded")) and 1 <= len(label.split()) <= 15 \
                and not b.find_parent(["nav", "header", "footer", "form"]):
            b.clear()
            b.string = label
            b.name = "h2"
            b.attrs = {}


LIST_LINE = re.compile(r"^\s*([-*+]\s|\|)")
HEADING_LINE = re.compile(r"^\s*(#{1,6}\s|\*\*[^*]+\*\*\s*$|__[^_]+__\s*$)")


def restore_headings(soup, text: str) -> str:
    """Put back headings trafilatura left out. It sometimes drops a page's <h2>/<h3> headings and
    the lead-in under them (The Container Store: "Categories and Types of Personal Information We
    Collect" / "We collect the following categories ...:"), which leaves stage 4 a list with nothing
    saying it is collected. Each missing heading goes back on its own line, before the line that
    holds the start of the text that follows it on the page. A lead-in in a non-standard tag
    (<hx>) goes back as a plain line."""
    lines = text.split("\n")
    keys = [_norm(l) for l in lines]
    inserts: dict[int, list[str]] = {}
    pos = 0
    tags = soup.find_all(re.compile(r"^(h[1-6]|hx)$"))
    # Lead-ins in <hx> go back as plain lines: a second run must see them as restored. Plain lines with an <h2>'s
    # words are a table of contents (Zoom), not the heading.
    labels = {_norm(h.get_text(" ")) for h in tags if h.name == "hx"}
    for h in tags:
        label = " ".join(h.get_text(" ").split())
        if not (1 <= len(label.split()) <= 30):
            continue
        after = ""
        for node in h.find_all_next(string=True):
            if any(re.fullmatch(r"h[1-6]|hx", p.name or "") for p in node.parents):
                continue                    # the text after it, not the next heading (also missing)
            after += " " + str(node)
            if len(_norm(after)) >= 40:
                break
        snippet = _norm(after)[:40]
        if len(snippet) < 20:
            continue
        # The text may run over a line break ("**Account Information.**" / "You register a phone number ...").
        at = next((i for i in range(pos, len(lines))
                   if 0 <= "".join(keys[i:i + 4]).find(snippet) < len(keys[i])), None)
        if at is None:
            continue
        # Already there: among the heading lines right above that text, not in a table of contents further up.
        key = _norm(label)
        present, found = keys[at].startswith(key), at
        j = at - 1
        while not present and j >= pos and not LIST_LINE.match(lines[j]) \
                and (not lines[j].strip() or HEADING_LINE.match(lines[j]) or keys[j] in labels):
            present, found = keys[j] == key, j
            j -= 1
        if present:
            pos = found
            continue
        line = ("#" * int(h.name[1]) + " " + label) if h.name != "hx" else label
        inserts.setdefault(at, []).append(line)
        pos = at
    if not inserts:
        return text
    out = []
    for i, l in enumerate(lines):
        for heading in inserts.get(i, []):
            out += [heading, ""]
        out.append(l)
    return "\n".join(out)


# A sentence about the company's own practices, for checking what trafilatura left out.
OWN_PRACTICE = re.compile(r"\b(we|us|our)\b.*\b(collect|share|disclose|use|process|sell|receive|obtain)|personal (information|data)", re.I)
OTHER_CONTRACT = re.compile(r"terms of (use|service)|these terms|arbitration|you agree", re.I)


def _letters_only(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def policy_text_left_out(text: str, body: str, min_words: int = 150, min_share: float = 0.05) -> bool:
    """True if trafilatura's main block leaves out policy text the page body has. Trafilatura
    sometimes skips whole sections or lists (Cameo's "How We Share", 3,200 words; Orangetheory's
    categories of information; Hyundai's and Express's lists of what they collect) while keeping
    enough that the page isn't 1.5 times longer. Counts sentences and table cells of ten words
    or more about the company's practices that are in the body but not the extracted text."""
    kept = _letters_only(text)
    units = []
    for line in body.split("\n"):
        parts = line.split("|") if line.lstrip().startswith("|") else re.split(r"(?<=[.!?])\s+", line)
        units += [u for u in parts if len(u.split()) >= 10 and OWN_PRACTICE.search(u) and not OTHER_CONTRACT.search(u)]
    total = sum(len(u.split()) for u in units)
    # Match a stretch from the middle of each sentence: its start can differ between the two (a bold
    # label or table cell trafilatura puts on its own line: "*Special Categories* Depending on...").
    def left_out(u):
        letters = _letters_only(u)
        start = len(letters) // 3
        return letters[start:start + 40] not in kept
    missing = sum(len(u.split()) for u in units if left_out(u))
    return missing >= min_words and missing >= min_share * total


def html_to_markdown(node, formatting: bool = False) -> str:
    """Simple HTML -> Markdown for sections: headings, paragraphs, lists, tables. With formatting,
    bold and italic text is marked as trafilatura marks it (**bold**, *italic*): many policies use
    a bold or italic line as a heading ("**Information you provide**", "*CCTV*"), which stage 4
    reads as the start of a section."""
    out: list[str] = []

    def walk(el):
        if isinstance(el, NavigableString):
            s = " ".join(str(el).split())
            if s:
                out.append(s + " ")
            return
        if not isinstance(el, Tag) or el.name in ("script", "style", "noscript", "svg"):
            return
        name = el.name
        if re.fullmatch(r"h[1-6]", name):
            out.append("\n\n" + "#" * int(name[1]) + " " + el.get_text(" ", strip=True) + "\n\n")
        elif name == "table":
            out.append("\n\n" + table_to_markdown(el) + "\n\n")
        elif formatting and name in ("strong", "b", "em", "i") and el.get_text(strip=True) \
                and not el.find(["p", "div", "li", "table", "ul", "ol"]):
            mark = "**" if name in ("strong", "b") else "*"
            out.append(mark + " ".join(el.get_text(" ").split()) + mark + " ")
        elif name == "li":
            out.append("\n- ")
            for child in el.children:
                walk(child)
        elif name in ("p", "div", "section", "article", "ul", "ol", "br", "tr", "dd", "dt"):
            out.append("\n\n")
            for child in el.children:
                walk(child)
            out.append("\n\n")
        else:
            for child in el.children:
                walk(child)

    walk(node)
    text = "".join(out)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def table_to_markdown(table: Tag) -> str:
    rows = []
    for tr in table.find_all("tr"):
        cells = [" ".join(c.get_text(" ", strip=True).split()).replace("|", "/") for c in tr.find_all(["th", "td"])]
        if cells:
            rows.append(cells)
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


def _letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def extract_section(html: str, frag: str, largest: bool = False) -> str:
    """Text of the section a #fragment points to: the element with that id (or name),
    or, if it is a heading, everything after it up to the next heading of the same or
    higher level. Returns "" if the fragment can't be found.

    Matches, in order: the exact id or name; the same id ignoring punctuation
    ("privacypolicy"); an id containing the fragment ("section-california"); a heading
    whose text contains it ("Indeed's Privacy Policy" for #privacypolicy, when the site
    resolves fragments in JavaScript); the last two compete in one ranking. Ids and headings for job applicants, employees or
    vendors never match. `largest` breaks ties toward the biggest section (a whole policy
    on a shared legal page) instead of the smallest (a state notice inside a policy).
    """
    if not frag:
        return ""
    soup = BeautifulSoup(drop_old_versions(html), "lxml")
    key = _letters(frag)

    def consumer(text):
        return not NON_CONSUMER.search(text.lower())

    matches = soup.find_all(id=frag) or soup.find_all(attrs={"name": frag})
    if not matches and key:
        matches = [el for el in soup.find_all(id=True) if _letters(el["id"]) == key]
    if not matches and len(key) >= 5:
        # Some sites put a variant of the id on a wrapper ("section-california"); others resolve the
        # fragment in JavaScript, so only a heading carries the words. Both compete in the ranking below.
        matches = [el for el in soup.find_all(id=True) if key in _letters(el["id"]) and consumer(el["id"])]
        matches += [h for h in soup.find_all(re.compile(r"^h[1-6]$"))
                    if key in _letters(h.get_text()) and consumer(h.get_text())]
    # Pages sometimes repeat an id (empty tab labels, mobile/desktop copies, or P&G's one id on
    # every country's button). Rank by how well each match's own label matches the fragment's
    # words ("statePrivacyNotice" -> state, privacy, notice), then by section size, ignoring
    # sections too short to be real.
    frag_words = set(re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", frag).lower())) - {"us", "the"}

    def label_overlap(el):
        label = (el.get_text(" ", strip=True) + " " + str(el.get("arial-label") or el.get("aria-label") or "")).lower()
        return len(frag_words & set(re.findall(r"[a-z]+", label)))

    sections = [(label_overlap(el), _section_from(el)) for el in matches]
    real = [(ov, sec) for ov, sec in sections if word_count(sec) >= 15]
    if not real:
        return max((sec for _, sec in sections), key=word_count, default="")
    size = (lambda sec: -word_count(sec)) if largest else word_count
    return min(real, key=lambda t: (-t[0], size(t[1])))[1]


def _section_from(el: Tag) -> str:
    # Accordion toggle: the id is on the button, the text is in the panel it controls.
    controls = el.get("aria-controls")
    if el.name == "button" or el.get("role") == "button" or controls:
        soup = el.find_parent("html") or el
        panel = soup.find(id=controls) if controls else None
        if panel is None or word_count(panel.get_text(" ")) < 15:
            # No usable aria-controls (P&G misspells it): the panel shares a container with
            # the button, so climb to the first ancestor that holds real text.
            panel = next((a for a in list(el.parents)[:5] if word_count(a.get_text(" ")) >= 100), el.parent)
        return (el.get_text(" ", strip=True) + "\n\n" + html_to_markdown(panel)).strip()
    heading = el if re.fullmatch(r"h[1-6]", el.name or "") else None
    if heading is None and not el.get_text(strip=True):
        # Empty anchor (<a id="x"></a>) right before the heading.
        heading = el.find_next(re.compile(r"h[1-6]"))
    if heading is None:
        return html_to_markdown(el)
    level = int(heading.name[1])
    parts = [heading]
    for sib in heading.find_all_next():
        if re.fullmatch(r"h[1-6]", sib.name or "") and int(sib.name[1]) <= level:
            break
        if sib.parent in parts or any(p in sib.parents for p in parts if isinstance(p, Tag)):
            continue
        parts.append(sib)
    section = BeautifulSoup("".join(str(p) for p in parts), "lxml")
    return html_to_markdown(section.body or section)


def pdf_to_text(data: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return "\n\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()


# --- fetching -----------------------------------------------------------------------

def fetch_direct(url: str) -> dict:
    """Plain HTTP GET. Returns {"final_url", "status", "content", "is_pdf"} (content is bytes)."""
    if not allowed(url):
        return {"final_url": url, "status": "robots_disallowed", "content": b"", "is_pdf": False}
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
    except requests.RequestException as e:
        return {"final_url": url, "status": f"error: {type(e).__name__}", "content": b"", "is_pdf": False}
    is_pdf = "pdf" in resp.headers.get("Content-Type", "").lower() or resp.content[:5] == b"%PDF-"
    return {"final_url": resp.url, "status": str(resp.status_code), "content": resp.content if resp.ok else b"",
            "is_pdf": is_pdf}


WAYBACK_TS = re.compile(r"(/web/\d+)(/)")


def fetch_wayback(url: str) -> dict:
    """Latest Wayback Machine copy, as the original bytes (the "id_" form, without the
    archive's toolbar or rewritten links). Same shape as fetch_direct()."""
    try:
        avail = requests.get("https://archive.org/wayback/available", params={"url": url},
                             headers=HEADERS, timeout=TIMEOUT).json()
        snap = avail.get("archived_snapshots", {}).get("closest", {})
    except (requests.RequestException, ValueError):
        return {"final_url": url, "status": "unavailable", "content": b"", "is_pdf": False}
    if not snap.get("available") or not str(snap.get("status", "")).startswith("2"):
        return {"final_url": url, "status": "no_snapshot", "content": b"", "is_pdf": False}
    raw_url = WAYBACK_TS.sub(r"\1id_\2", snap["url"], count=1)
    res = fetch_direct_unchecked(raw_url)
    res["final_url"] = snap["url"]
    return res


def fetch_direct_unchecked(url: str) -> dict:
    """GET without the robots.txt check (for archive.org copies, which have their own rules)."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=60, allow_redirects=True)
    except requests.RequestException as e:
        return {"final_url": url, "status": f"error: {type(e).__name__}", "content": b"", "is_pdf": False}
    is_pdf = "pdf" in resp.headers.get("Content-Type", "").lower() or resp.content[:5] == b"%PDF-"
    return {"final_url": resp.url, "status": str(resp.status_code), "content": resp.content if resp.ok else b"",
            "is_pdf": is_pdf}


async def fetch_rendered(context, url: str) -> dict:
    """Render in headless Chromium with collapsible sections opened, never longer than RENDER_HARD_LIMIT_S."""
    if not await asyncio.to_thread(allowed, url):
        return {"final_url": url, "status": "robots_disallowed", "content": b"", "is_pdf": False}
    page = await context.new_page()
    try:
        return await asyncio.wait_for(_render(page, url), RENDER_HARD_LIMIT_S)
    except asyncio.TimeoutError:
        return {"final_url": url, "status": "error: render_hard_timeout", "content": b"", "is_pdf": False}
    finally:
        try:
            await asyncio.wait_for(page.close(), 15)
        except Exception:
            pass


async def _render(page, url: str) -> dict:
    try:
        resp = await page.goto(url.split("#")[0], wait_until="domcontentloaded", timeout=RENDER_TIMEOUT_MS)
        status = str(resp.status) if resp else "no_response"
        if resp and "pdf" in (resp.headers.get("content-type") or "").lower():
            return {"final_url": page.url, "status": "pdf", "content": b"", "is_pdf": True}
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        await page.mouse.wheel(0, 30000)
        await page.evaluate(EXPAND_JS)
        await page.wait_for_timeout(1500)
        html = await page.content()
        ok = resp is not None and resp.ok
        return {"final_url": page.url, "status": status, "content": html.encode() if ok else b"", "is_pdf": False}
    except Exception as e:
        return {"final_url": url, "status": f"error: {type(e).__name__}", "content": b"", "is_pdf": False}


def usable_html(result: dict, url: str) -> str:
    """HTML from a fetch result if it's a real page with enough text, else ""."""
    if not result["content"] or result["is_pdf"]:
        return ""
    html = result["content"].decode("utf-8", errors="replace")
    if is_block_page(html) or word_count(extract_markdown(html, url)) < MIN_WORDS:
        return ""
    return html


async def scrape_page(context, url: str) -> dict:
    """Fetch one page by the first method that yields real text.

    Returns {"method", "status", "final_url", "raw" (bytes), "raw_ext", "html" (str, "" for PDFs),
             "text", "fetched_at", "wayback_snapshot", "error"}.
    """
    base = url.split("#")[0]
    attempts = []

    def done(method, res, html="", text="", snapshot=""):
        raw = res["content"] if res["is_pdf"] else (html.encode() if html else b"")
        return {"method": method, "status": res["status"], "final_url": res["final_url"], "raw": raw,
                "raw_ext": "pdf" if res["is_pdf"] else "html", "html": html, "text": text,
                "fetched_at": now_utc(), "wayback_snapshot": snapshot, "error": ""}

    # PDFs: download directly.
    if is_pdf_url(base):
        res = await asyncio.to_thread(fetch_direct, base)
        attempts.append(f"pdf:{res['status']}")
        if res["content"] and res["is_pdf"]:
            text = await asyncio.to_thread(pdf_to_text, res["content"])
            if word_count(text) >= MIN_WORDS:
                return done("pdf", res, text=text)

    # 1. Rendered, with collapsed sections opened.
    res = await fetch_rendered(context, base)
    attempts.append(f"rendered:{res['status']}")
    if res["is_pdf"]:
        res = await asyncio.to_thread(fetch_direct, base)
        if res["content"] and res["is_pdf"]:
            text = await asyncio.to_thread(pdf_to_text, res["content"])
            if word_count(text) >= MIN_WORDS:
                return done("pdf", res, text=text)
    html = usable_html(res, base)
    if html:
        return done("rendered", res, html=html, text=extract_markdown(html, base))

    # 2. Plain request.
    res = await asyncio.to_thread(fetch_direct, base)
    attempts.append(f"direct:{res['status']}")
    if res["is_pdf"] and res["content"]:
        text = await asyncio.to_thread(pdf_to_text, res["content"])
        if word_count(text) >= MIN_WORDS:
            return done("pdf", res, text=text)
    html = usable_html(res, base)
    if html:
        return done("direct", res, html=html, text=extract_markdown(html, base))

    # 3. Wayback Machine's latest copy (original bytes, so archived PDFs work too).
    res = await asyncio.to_thread(fetch_wayback, base)
    attempts.append(f"wayback:{res['status']}")
    if res["content"] and res["is_pdf"]:
        text = await asyncio.to_thread(pdf_to_text, res["content"])
        if word_count(text) >= MIN_WORDS:
            return done("wayback", res, text=text, snapshot=res["final_url"])
    html = usable_html(res, base)
    if html:
        return done("wayback", res, html=html, text=extract_markdown(html, base), snapshot=res["final_url"])

    return {"method": "failed", "status": "", "final_url": base, "raw": b"", "raw_ext": "", "html": "", "text": "",
            "fetched_at": now_utc(), "wayback_snapshot": "", "error": "; ".join(attempts)}


# --- documents and manifest ------------------------------------------------------------

# --- pages saved by hand ----------------------------------------------------------------

def manual_name(company: str, doc_type: str) -> str:
    """File name (without extension) for a hand-saved page: 'trader-joe-s__policy'."""
    return re.sub(r"[^a-z0-9]+", "-", company.lower()).strip("-") + "__" + doc_type


def manual_file(company: str, doc_type: str) -> Path | None:
    for folder in (MANUAL_DIR, POLIPY_DIR):
        for ext in MANUAL_EXTS:
            path = folder / (manual_name(company, doc_type) + ext)
            if path.exists():
                return path
    return None


def manual_files(docs: pd.DataFrame) -> dict[str, Path]:
    """page_key -> hand-saved file, for documents that have one."""
    found = {}
    for d in docs.to_dict("records"):
        path = manual_file(d["company"], d["doc_type"])
        if path:
            found.setdefault(page_key(d["url"]), path)
    return found


def saved_frames(path: Path) -> list[Path]:
    """HTML files a browser saved next to a page ("Webpage, Complete" writes `<name>_files/`):
    the page's embedded frames, among other assets."""
    folders = [path.with_name(path.stem + "_files"), path.with_name(path.name.replace(".", "") + "_files")]
    return sorted({f for d in folders if d.is_dir() for f in d.glob("*.htm*")})


SAVED_FROM = re.compile(r"saved from url=\(\d+\)(\S+?)\s*-->")
TRACKING = re.compile(r"[?&](srsltid|utm_\w+|sc_id|gclid|fbclid)=[^&#]*")


def saved_from(html: str, url: str) -> str:
    """Where a browser-saved page actually came from (its "saved from url" comment), when that's a
    different page than `url` (a Rocket Money save that was really the Rocket family policy); otherwise
    `url`. Tracking parameters are dropped."""
    m = SAVED_FROM.search(html[:5000])
    if not m:
        return url
    src = TRACKING.sub("", m.group(1)).replace("?&", "?").rstrip("?")
    page = lambda u: re.sub(r"^https?://(www\.)?", "", u).split("?")[0].split("#")[0].rstrip("/").lower()
    return url if page(src) == page(url) else src


def load_manual(path: Path, url: str) -> dict:
    """A page record (same shape as scrape_page's) from a file saved in a browser.
    fetched_at is the file's modification time: when it was saved.

    Some sites embed the policy in a frame from a privacy-notice service (Cava's comes from
    Securiti). If the page itself holds too little text, the largest saved frame is used."""
    source = path
    raw = path.read_bytes()
    if raw[:5] == b"%PDF-":
        text, html, ext = pdf_to_text(raw), "", "pdf"
    else:
        html = raw.decode("utf-8", errors="replace")
        text, ext = extract_markdown(html, url), "html"
        if word_count(text) < MIN_WORDS:
            for frame in saved_frames(path):
                frame_html = frame.read_text(errors="replace")
                frame_text = extract_markdown(frame_html, url)
                if word_count(frame_text) > max(word_count(text), MIN_WORDS - 1):
                    source, raw, html, text = frame, frame.read_bytes(), frame_html, frame_text
    saved = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    page_html = path.read_text(errors="replace") if raw[:5] != b"%PDF-" else ""
    method = "polipy" if path.parent == POLIPY_DIR else "manual"
    base = {"method": method, "status": method, "final_url": saved_from(page_html, url), "raw": raw, "fetched_at": saved,
            "wayback_snapshot": "", "error": "", "manual_file": str(source.relative_to(ROOT))}
    if word_count(text) < MIN_WORDS:
        return {**base, "method": "failed", "raw": b"", "raw_ext": "", "html": "", "text": "",
                "error": f"manual file has under {MIN_WORDS} words: {path.relative_to(ROOT)}"}
    return {**base, "raw_ext": ext, "html": html, "text": text}


def list_manual(docs: pd.DataFrame, manifest: pd.DataFrame | None) -> pd.DataFrame:
    """Documents with no text yet or whose text is flagged (quality 'short'/'off_topic'), and the
    file name to save each one as."""
    failed, flags = set(), {}
    if manifest is not None and not manifest.empty:
        quality = manifest["quality"] if "quality" in manifest else ""
        bad = manifest[(manifest["method"] == "failed") | ((quality != "ok") & (quality != ""))]
        failed = set(zip(bad["company"], bad["doc_type"]))
        flags = dict(zip(zip(bad["company"], bad["doc_type"]), bad["quality"] if "quality" in bad else ""))
    gone = unavailable()
    todo = docs[[(c, t) in failed and (c, t) not in gone for c, t in zip(docs["company"], docs["doc_type"])]].copy()
    todo["save_as"] = [f"data/manual_pages/{manual_name(c, t)}.html (or .pdf)"
                       for c, t in zip(todo["company"], todo["doc_type"])]
    todo["already_saved"] = [bool(manual_file(c, t)) for c, t in zip(todo["company"], todo["doc_type"])]
    # A saved file that's still flagged (e.g. "short": collapsed sections weren't opened) needs saving again.
    todo["problem"] = [flags.get((c, t)) or "not fetched" for c, t in zip(todo["company"], todo["doc_type"])] if failed else []
    return todo[["company", "doc_type", "problem", "url", "save_as", "already_saved"]]


def unavailable() -> dict[tuple[str, str], str]:
    """(company, doc_type) -> reason, from data/unavailable_documents.csv."""
    if not UNAVAILABLE_CSV.exists():
        return {}
    df = pd.read_csv(UNAVAILABLE_CSV, keep_default_na=False)
    return {(r["company"], r["doc_type"]): r["reason"] for r in df.to_dict("records")}


def documents(urls_csv: Path) -> pd.DataFrame:
    """One row per (company, doc_type) with a URL to scrape."""
    df = pd.read_csv(urls_csv, keep_default_na=False)
    rows = []
    for r in df.to_dict("records"):
        for doc_type, col in (("policy", "privacy_policy_url"), ("state_notice", "state_notice_url")):
            if r.get(col):
                rows.append({"company": r["company"], "utility_tier": r["utility_tier"], "doc_type": doc_type,
                             "url": r[col]})
    return pd.DataFrame(rows)


def save_page(key: str, page: dict) -> tuple[str, str]:
    """Write raw bytes and full-page text; return (raw_path, text_path) relative to ROOT."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = RAW_DIR / f"{key}.{page['raw_ext']}"
    raw_path.write_bytes(page["raw"])
    return str(raw_path.relative_to(ROOT)), save_page_text(key, page["text"])


def save_page_text(key: str, text: str) -> str:
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    path = TEXT_DIR / f"{key}.md"
    path.write_text(text)
    return str(path.relative_to(ROOT))


def document_text(doc_url: str, doc_type: str, key: str, page: dict) -> tuple[str, bool]:
    """Text for one document: the whole page, or, when the URL has a #fragment, just that section
    (saved separately). Returns (text_path, section_found).

    State notices accept a section of STATE_SECTION_MIN_WORDS+ that mentions state rights. A policy's fragment marks it on a shared legal
    page (terms + privacy + more), so its section is used only if it's a full policy (MIN_WORDS+);
    otherwise the whole page is kept.
    """
    frag = fragment(doc_url)
    whole = str((TEXT_DIR / f"{key}.md").relative_to(ROOT))
    if not (frag and page["html"]):
        return whole, True
    section = extract_section(page["html"], frag, largest=doc_type == "policy")
    if doc_type == "state_notice":
        # A real state section is more than a heading and its first paragraph, and it's about state
        # rights; otherwise (cut short at a subheading, or an anchor on another section such as an EEA
        # addendum or a teen-users section) the whole policy, which contains the state rights, is used.
        ok = word_count(section) >= STATE_SECTION_MIN_WORDS and STATE_TERMS.search(section)
    else:
        ok = word_count(section) >= MIN_WORDS
    if ok:
        slug = re.sub(r"[^a-z0-9]+", "-", frag.lower()).strip("-")[:60] or "section"
        path = TEXT_DIR / f"{key}__{slug}.md"
        path.write_text(section)
        return str(path.relative_to(ROOT)), True
    return whole, False


async def scrape_all(docs: pd.DataFrame, done_keys: set[str], on_checkpoint=None,
                     manual: dict[str, Path] | None = None) -> dict[str, dict]:
    from playwright.async_api import async_playwright

    urls = {}
    for u in docs["url"]:
        urls.setdefault(page_key(u), u.split("#")[0])
    todo = {k: u for k, u in urls.items() if k not in done_keys}
    pages: dict[str, dict] = {}
    if not todo:
        return pages

    sem = asyncio.Semaphore(CONCURRENCY)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        context = await browser.new_context(user_agent=USER_AGENT, locale="en-US",
                                            viewport={"width": 1366, "height": 900})
        bar = tqdm(total=len(todo), desc="Scraping pages")

        async def fetch(url):
            async with sem:
                try:
                    return await asyncio.wait_for(scrape_page(context, url), PAGE_HARD_LIMIT_S)
                except asyncio.TimeoutError:
                    return {"method": "failed", "status": "", "final_url": url, "raw": b"", "raw_ext": "",
                            "html": "", "text": "", "fetched_at": now_utc(), "wayback_snapshot": "",
                            "error": "page_hard_timeout"}

        async def one(key, url):
            if manual and key in manual:
                page = await asyncio.to_thread(load_manual, manual[key], url)   # saved by hand: no network
            else:
                page = await fetch(url)
            if page["method"] != "failed":
                page["raw_path"], page["text_path"] = save_page(key, page)
                page["sha256"] = hashlib.sha256(page["raw"]).hexdigest()
            pages[key] = page
            bar.update(1)
            if on_checkpoint and len(pages) % CHECKPOINT_EVERY == 0:
                on_checkpoint(pages)

        await asyncio.gather(*(one(k, u) for k, u in todo.items()))
        bar.close()
        await browser.close()
    return pages


POLICY_MIN_WORDS = 1000   # a full consumer privacy policy is rarely shorter; below this it's usually a hub page
PRIVACY_WORDS = re.compile(r"privacy|personal|information we collect", re.I)


def text_quality(text: str, doc_type: str) -> str:
    """'ok', 'short' (a policy under POLICY_MIN_WORDS: often a hub or landing page, but some real
    policies are short), or 'off_topic' (no privacy language at all: an error or maintenance page,
    or a page that isn't a privacy document). Text is kept either way; filter on this column."""
    if not PRIVACY_WORDS.search(text):
        return "off_topic"
    if doc_type == "policy" and word_count(text) < POLICY_MIN_WORDS:
        return "short"
    return "ok"


def build_manifest(docs: pd.DataFrame, pages: dict[str, dict], previous: pd.DataFrame | None) -> pd.DataFrame:
    """One manifest row per document. Pages not scraped this run keep their previous rows."""
    prev = {}
    if previous is not None and not previous.empty:
        prev = {(r["company"], r["doc_type"], r["url"]): r for r in previous.to_dict("records")}
    rows = []
    gone = unavailable()
    for d in docs.to_dict("records"):
        key = page_key(d["url"])
        if (d["company"], d["doc_type"]) in gone:
            rows.append({**d, "page_key": key, "method": "unavailable", "http_status": "", "final_url": "",
                         "fetched_at_utc": "", "wayback_snapshot": "", "sha256_raw": "", "raw_path": "",
                         "text_path": "", "section_found": "", "words": 0, "quality": "",
                         "error": gone[(d["company"], d["doc_type"])]})
            continue
        if key not in pages:
            old = prev.get((d["company"], d["doc_type"], d["url"]))
            if old:
                rows.append(old)
                continue
        page = pages.get(key)
        if page is None:
            continue
        row = {**d, "page_key": key, "method": page["method"], "http_status": page["status"],
               "final_url": page["final_url"], "fetched_at_utc": page["fetched_at"],
               "wayback_snapshot": page["wayback_snapshot"], "sha256_raw": page.get("sha256", ""),
               "raw_path": page.get("raw_path", ""), "text_path": "", "section_found": "",
               "words": 0, "quality": "", "error": page["error"]}
        if page["method"] != "failed":
            text_path, section_found = document_text(d["url"], d["doc_type"], key, page)
            row["text_path"], row["section_found"] = text_path, section_found
            text = (ROOT / text_path).read_text()
            row["words"] = word_count(text)
            row["quality"] = text_quality(text, d["doc_type"])
        rows.append(row)
    return pd.DataFrame(rows)


def write_manifest(docs: pd.DataFrame, pages: dict[str, dict], previous: pd.DataFrame | None,
                   limit: list[str] | None) -> pd.DataFrame:
    """Merge this run's pages with the previous manifest and save it. Companies outside
    `limit` keep their previous rows untouched."""
    manifest = build_manifest(docs, pages, previous)
    if previous is not None and not previous.empty and limit:
        others = previous[~previous["company"].isin(limit)]
        manifest = pd.concat([others, manifest], ignore_index=True)
    manifest.to_csv(MANIFEST_CSV, index=False)
    return manifest


def pages_from_raw(previous: pd.DataFrame) -> dict[str, dict]:
    """Rebuild page records from the raw files already saved, without the network, so text
    extraction can be redone after the extraction code changes. Fetch provenance (method,
    status, URLs, time, hash) is carried over from the manifest unchanged."""
    pages = {}
    for r in previous[previous["method"] != "failed"].to_dict("records"):
        raw = ROOT / r["raw_path"] if r["raw_path"] else None
        if r["page_key"] in pages or raw is None or not raw.exists():
            continue
        data = raw.read_bytes()
        if raw.suffix == ".pdf":
            html, text = "", pdf_to_text(data)
        else:
            html = data.decode("utf-8", errors="replace")
            text = extract_markdown(html, r["final_url"] or r["url"])
        page = {"method": r["method"], "status": r["http_status"], "final_url": r["final_url"], "raw": data,
                "raw_ext": raw.suffix[1:], "html": html, "text": text, "fetched_at": r["fetched_at_utc"],
                "wayback_snapshot": r["wayback_snapshot"], "error": r["error"], "sha256": r["sha256_raw"],
                "raw_path": r["raw_path"]}
        page["text_path"] = save_page_text(r["page_key"], text)
        pages[r["page_key"]] = page
    return pages


def main(refresh: bool = False, limit: list[str] | None = None, reextract: bool = False) -> pd.DataFrame:
    docs = documents(URLS_CSV)
    if limit:
        docs = docs[docs["company"].isin(limit)]
    # Always merge with the existing manifest; --refresh only forces pages to be fetched again.
    previous = pd.read_csv(MANIFEST_CSV, keep_default_na=False) if MANIFEST_CSV.exists() else None
    done_keys = set()
    if previous is not None and not previous.empty and not refresh:
        ok = previous[(previous["method"] != "failed") & previous["text_path"].map(lambda p: bool(p) and (ROOT / p).exists())]
        done_keys = set(ok["page_key"])

    gone = unavailable()
    done_keys |= {page_key(u) for c, t, u in zip(docs["company"], docs["doc_type"], docs["url"]) if (c, t) in gone}

    # A hand-saved file wins over anything fetched, unless that exact file is already loaded.
    manual = manual_files(docs)
    if manual:
        loaded = {}
        if previous is not None and not previous.empty:
            m = previous[previous["method"].isin(LOADED_FROM_FILE)]
            loaded = dict(zip(m["page_key"], m["sha256_raw"]))
        for key, path in manual.items():
            if loaded.get(key) != hashlib.sha256(path.read_bytes()).hexdigest():
                done_keys.discard(key)

    def checkpoint(pages):
        write_manifest(docs, pages, previous, limit)

    pages = {}
    if reextract and previous is not None and not previous.empty:
        prev = previous[previous["company"].isin(limit)] if limit else previous
        pages = {k: p for k, p in pages_from_raw(prev).items() if k in done_keys}
        # Cleaner extraction can show a "page" was only a cookie banner or a hub: fetch those again.
        stubs = {k for k, p in pages.items() if word_count(p["text"]) < MIN_WORDS}
        for k in stubs:
            del pages[k]
        done_keys -= stubs
        print(f"Re-extracted text for {len(pages)} pages from saved raw files; "
              f"{len(stubs)} fell under {MIN_WORDS} words and will be fetched again.")
    pages.update(asyncio.run(scrape_all(docs, done_keys, on_checkpoint=checkpoint, manual=manual)))
    manifest = write_manifest(docs, pages, previous, limit)

    ok = manifest[~manifest["method"].isin(["failed", "unavailable"])]
    print(f"\nSaved {len(manifest)} documents to {MANIFEST_CSV.relative_to(ROOT)}")
    print(f"Scraped: {len(ok)}/{len(manifest)}  by method: {ok['method'].value_counts().to_dict()}")
    print(f"Failed:  {(manifest['method'] == 'failed').sum()}  Unavailable: {(manifest['method'] == 'unavailable').sum()}")
    states = manifest[manifest["doc_type"] == "state_notice"]
    sect = states[states["url"].str.contains("#")]
    if len(sect):
        print(f"State notices that are a #section: {len(sect)}, section found: "
              f"{(sect['section_found'].astype(str) == 'True').sum()}")
    if len(ok):
        def median_words(doc_type):
            w = ok.loc[ok.doc_type == doc_type, "words"]
            return int(w.median()) if len(w) else 0
        print(f"Median words: policy {median_words('policy')}, state notice {median_words('state_notice')}")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refresh", action="store_true", help="re-scrape pages already in the manifest")
    parser.add_argument("--companies", nargs="+", help="only scrape these companies (for testing)")
    parser.add_argument("--reextract", action="store_true",
                        help="redo text extraction from saved raw pages (no refetch) after changing the extractor")
    parser.add_argument("--list-manual", action="store_true",
                        help="list pages with no text yet and the file name to save each one as, then exit")
    args = parser.parse_args()
    if args.list_manual:
        prev = pd.read_csv(MANIFEST_CSV, keep_default_na=False) if MANIFEST_CSV.exists() else None
        todo = list_manual(documents(URLS_CSV), prev)
        pd.set_option("display.max_colwidth", 90, "display.width", 250)
        print(todo.to_string(index=False) if len(todo) else "Every document has text.")
        print(f"\n{len(todo)} documents missing; {int(todo['already_saved'].sum()) if len(todo) else 0} already saved.")
        sys.exit(0)
    sys.exit(0 if main(refresh=args.refresh, limit=args.companies, reextract=args.reextract) is not None else 1)
