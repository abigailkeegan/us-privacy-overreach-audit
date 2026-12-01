"""Offline tests for src/03_scrape_policies.py text extraction (no network)."""

import importlib.util
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
spec = importlib.util.spec_from_file_location("scraper", SRC / "03_scrape_policies.py")
scraper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scraper)

FILLER = " ".join(["We collect information to provide our services."] * 40)

POLICY = f"""
<html><head><title>Privacy Policy</title></head><body>
<nav><a href="/">Home</a><a href="/shop">Shop</a></nav>
<main>
  <h1>Privacy Policy</h1>
  <p>{FILLER}</p>
  <h2 id="info-we-collect">Information We Collect</h2>
  <p>Identifiers such as name and email. Precise geolocation from your device.</p>
  <h2 id="statePrivacyNotice">U.S. State Privacy Notice</h2>
  <p>This section applies to residents of California and other states.</p>
  <h3>Categories We Collect</h3>
  <table>
    <tr><th>Category</th><th>Sold or Shared</th></tr>
    <tr><td>Identifiers</td><td>Shared</td></tr>
    <tr><td>Biometric information</td><td>Not sold</td></tr>
  </table>
  <h2 id="contact">Contact Us</h2>
  <p>Email privacy@example.com.</p>
</main>
<footer>Copyright 2026</footer>
</body></html>
"""


def test_page_key_ignores_fragment():
    assert scraper.page_key("https://x.com/privacy#california") == scraper.page_key("https://x.com/privacy")
    assert scraper.page_key("https://x.com/privacy") != scraper.page_key("https://x.com/terms")


def test_extract_section_by_heading_id_stops_at_next_same_level_heading():
    text = scraper.extract_section(POLICY, "statePrivacyNotice")
    assert "U.S. State Privacy Notice" in text
    assert "Biometric information" in text        # includes the nested h3 and table
    assert "Contact Us" not in text                # stops at the next h2
    assert "Information We Collect" not in text    # doesn't include earlier sections


def test_extract_section_from_empty_anchor():
    html = '<div><a id="california"></a><h2>California Residents</h2><p>Your rights under the CCPA.</p><h2>Other</h2><p>x</p></div>'
    text = scraper.extract_section(html, "california")
    assert "California Residents" in text and "CCPA" in text and "Other" not in text


def test_extract_section_container_id():
    html = '<section id="ca-rights"><h3>California</h3><p>We do not sell personal information.</p></section><p>Unrelated</p>'
    text = scraper.extract_section(html, "ca-rights")
    assert "We do not sell" in text and "Unrelated" not in text


def test_extract_section_missing_fragment():
    assert scraper.extract_section(POLICY, "no-such-section") == ""


def test_table_to_markdown():
    from bs4 import BeautifulSoup
    table = BeautifulSoup(POLICY, "lxml").find("table")
    md = scraper.table_to_markdown(table)
    assert md.splitlines()[0] == "| Category | Sold or Shared |"
    assert "| Identifiers | Shared |" in md


def test_extract_markdown_keeps_content_drops_nav():
    text = scraper.extract_markdown(POLICY, "https://example.com/privacy")
    assert "Information We Collect" in text
    assert "Biometric information" in text
    assert scraper.word_count(text) >= scraper.MIN_WORDS


def test_document_text_uses_section_for_state_fragment(tmp_path, monkeypatch):
    monkeypatch.setattr(scraper, "ROOT", tmp_path)
    monkeypatch.setattr(scraper, "TEXT_DIR", tmp_path / "policies")
    (tmp_path / "policies").mkdir()
    page = {"html": POLICY}
    path, found = scraper.document_text("https://x.com/privacy#statePrivacyNotice", "state_notice", "abc", page)
    assert found and path.endswith("abc__stateprivacynotice.md")
    assert "Biometric" in (tmp_path / path).read_text()
    path, found = scraper.document_text("https://x.com/privacy", "policy", "abc", page)
    assert found and path.endswith("abc.md")


def test_documents_one_row_per_doc(tmp_path):
    import pandas as pd
    csv = tmp_path / "urls.csv"
    pd.DataFrame([
        {"company": "Oral-B", "utility_tier": "Tier 1a", "privacy_policy_url": "https://p.com/en-US/",
         "state_notice_url": "https://p.com/en-US/#statePrivacyNotice"},
        {"company": "Acme", "utility_tier": "Tier 2", "privacy_policy_url": "https://acme.com/privacy",
         "state_notice_url": ""},
    ]).to_csv(csv, index=False)
    docs = scraper.documents(csv)
    assert len(docs) == 3
    assert docs["url"].map(scraper.page_key).nunique() == 2  # Oral-B's two docs share one page


def test_extract_section_duplicate_ids_keeps_real_section():
    # P&G repeats id="statePrivacyNotice" (an empty tab label first, the real section later).
    html = ('<a id="statePrivacyNotice" href="#statePrivacyNotice">State notice</a>'
            '<h2 id="statePrivacyNotice">U.S. State Privacy Notice</h2>'
            '<p>Residents of California have the right to know what we collect and whether it is sold or shared '
            'for targeted advertising.</p><h2>Contact</h2>')
    text = scraper.extract_section(html, "statePrivacyNotice")
    assert "right to know" in text


def test_wayback_raw_url_form():
    snap = "http://web.archive.org/web/20260711011824/https://www.kroger.com/x/notice.pdf"
    assert scraper.WAYBACK_TS.sub(r"\1id_\2", snap, count=1) == \
        "http://web.archive.org/web/20260711011824id_/https://www.kroger.com/x/notice.pdf"


def test_extract_section_accordion_button_uses_controlled_panel():
    html = ('<button id="statePrivacyNotice" aria-controls="panel-3" aria-expanded="false">'
            'U.S. State Privacy Disclosure and Consumer Rights</button>'
            '<div id="panel-3"><p>We may sell or share identifiers and internet activity with advertising partners. '
            'California residents may opt out of the sale or sharing of personal information.</p></div>'
            '<button id="other" aria-controls="panel-4">Brasil Privacy</button><div id="panel-4"><p>Outro texto.</p></div>')
    text = scraper.extract_section(html, "statePrivacyNotice")
    assert "advertising partners" in text and "Outro" not in text


def test_extract_section_accordion_button_without_controls_climbs_to_container():
    body = " ".join(["Residents of California may opt out of the sale or sharing of personal information."] * 10)
    html = (f'<div class="item"><div class="head"><button id="statePrivacyNotice" type="button">U.S. State Privacy Notice'
            f'</button></div><div class="hidden"><p>{body}</p></div></div>'
            f'<div class="item"><div class="head"><button id="br" type="button">Brasil</button></div>'
            f'<div class="hidden"><p>{" ".join(["Texto em portugues sobre privacidade."] * 30)}</p></div></div>')
    text = scraper.extract_section(html, "statePrivacyNotice")
    assert "opt out of the sale" in text and "portugues" not in text


def test_extract_section_same_id_on_every_country_button_picks_matching_label():
    def block(label, body):
        return (f'<div class="item"><div class="head"><button id="statePrivacyNotice" type="button">{label}</button></div>'
                f'<div class="hidden"><p>{" ".join([body] * 12)}</p></div></div>')
    html = ("<div>" + block("Malaysia Privacy", "Notis privasi untuk Malaysia.")
            + block("U.S. State Privacy Disclosure and Consumer Rights (U.S. State Privacy Notice)",
                    "California residents may opt out of the sale or sharing of personal information.")
            + block("Brasil Privacy", "Texto em portugues sobre privacidade.") + "</div>")
    text = scraper.extract_section(html, "statePrivacyNotice")
    assert "opt out of the sale" in text and "Malaysia" not in text and "portugues" not in text


# --- checkpointing and manifest merging (browser and network faked) -----------------

class _FakeBrowser:
    async def new_context(self, **kw):
        return object()

    async def close(self):
        pass


class _FakePlaywright:
    class chromium:
        @staticmethod
        async def launch():
            return _FakeBrowser()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _fake_env(tmp_path, monkeypatch, companies):
    import types
    import pandas as pd
    monkeypatch.setitem(sys.modules, "playwright.async_api",
                        types.SimpleNamespace(async_playwright=lambda: _FakePlaywright()))
    for name, val in (("ROOT", tmp_path), ("TEXT_DIR", tmp_path / "policies"), ("RAW_DIR", tmp_path / "raw"),
                      ("MANIFEST_CSV", tmp_path / "manifest.csv"), ("URLS_CSV", tmp_path / "urls.csv")):
        monkeypatch.setattr(scraper, name, val)
    monkeypatch.setattr(scraper, "CHECKPOINT_EVERY", 2)
    pd.DataFrame([{"company": c, "utility_tier": "Tier 2", "privacy_policy_url": f"https://{c.lower()}.com/privacy",
                   "state_notice_url": ""} for c in companies]).to_csv(tmp_path / "urls.csv", index=False)

    async def fake_page(context, url):
        return {"method": "direct", "status": "200", "final_url": url, "raw": b"<html>x</html>", "raw_ext": "html",
                "html": "<html>x</html>", "text": "word " * 200, "fetched_at": "2026-12-01T00:00:00Z",
                "wayback_snapshot": "", "error": ""}
    monkeypatch.setattr(scraper, "scrape_page", fake_page)


def test_manifest_saved_at_checkpoints(tmp_path, monkeypatch):
    import pandas as pd
    _fake_env(tmp_path, monkeypatch, ["Acme", "Globex", "Initech", "Umbrella", "Hooli"])
    sizes = []
    original = scraper.write_manifest

    def spy(*a, **k):
        m = original(*a, **k)
        sizes.append(len(m))
        return m
    monkeypatch.setattr(scraper, "write_manifest", spy)
    scraper.main()
    assert sizes[:2] == [2, 4]          # saved after every 2 pages, before the run ended
    assert len(pd.read_csv(tmp_path / "manifest.csv")) == 5


def test_limited_refresh_keeps_other_companies(tmp_path, monkeypatch):
    import pandas as pd
    _fake_env(tmp_path, monkeypatch, ["Acme", "Globex", "Initech"])
    scraper.main()
    scraper.main(refresh=True, limit=["Globex"])   # regression: used to wipe Acme and Initech
    assert sorted(pd.read_csv(tmp_path / "manifest.csv").company) == ["Acme", "Globex", "Initech"]


def test_render_that_never_finishes_times_out(monkeypatch):
    # Regression: a page script spinning at 100% CPU froze the full run for hours.
    import asyncio

    class HungPage:
        closed = False

        async def goto(self, *a, **k):
            await asyncio.sleep(3600)

        async def close(self):
            HungPage.closed = True

    class Ctx:
        async def new_page(self):
            return HungPage()

    monkeypatch.setattr(scraper, "allowed", lambda url: True)
    monkeypatch.setattr(scraper, "RENDER_HARD_LIMIT_S", 0.1)
    res = asyncio.run(scraper.fetch_rendered(Ctx(), "https://slow.example.com/privacy"))
    assert res["status"] == "error: render_hard_timeout" and res["content"] == b""
    assert HungPage.closed
