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
  <p>{" ".join(["California residents may opt out of the sale or sharing of personal information."] * 15)}</p>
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


def test_short_or_off_topic_state_section_falls_back_to_whole_page(tmp_path, monkeypatch):
    monkeypatch.setattr(scraper, "ROOT", tmp_path)
    monkeypatch.setattr(scraper, "TEXT_DIR", tmp_path / "policies")
    (tmp_path / "policies").mkdir()
    page = {"html": POLICY}
    # #contact is a real section but tiny; #info-we-collect isn't about state rights.
    for frag in ("contact", "info-we-collect"):
        path, found = scraper.document_text(f"https://x.com/privacy#{frag}", "state_notice", "abc", page)
        assert path.endswith("abc.md") and not found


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
                      ("MANIFEST_CSV", tmp_path / "manifest.csv"), ("URLS_CSV", tmp_path / "urls.csv"),
                      ("MANUAL_DIR", tmp_path / "manual_pages")):
        monkeypatch.setattr(scraper, name, val)
    monkeypatch.setattr(scraper, "CHECKPOINT_EVERY", 2)
    pd.DataFrame([{"company": c, "utility_tier": "Tier 2", "privacy_policy_url": f"https://{c.lower()}.com/privacy",
                   "state_notice_url": ""} for c in companies]).to_csv(tmp_path / "urls.csv", index=False)

    async def fake_page(context, url):
        return {"method": "direct", "status": "200", "final_url": url, "raw": POLICY.encode(), "raw_ext": "html",
                "html": POLICY, "text": "word " * 200, "fetched_at": "2026-12-01T00:00:00Z",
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


def test_policy_fragment_cuts_section_only_if_full_policy(tmp_path, monkeypatch):
    monkeypatch.setattr(scraper, "ROOT", tmp_path)
    monkeypatch.setattr(scraper, "TEXT_DIR", tmp_path / "policies")
    (tmp_path / "policies").mkdir()
    legal = (f'<h2 id="terms">Terms of Use</h2><p>{"You agree to these terms. " * 300}</p>'
             f'<h2 id="privacy-policy">Privacy Policy</h2><p>{FILLER}</p><h2 id="top">Top</h2><p>Back.</p>')
    path, found = scraper.document_text("https://x.com/legal#privacy-policy", "policy", "k", {"html": legal})
    text = (tmp_path / path).read_text()
    assert found and "We collect information" in text and "You agree" not in text
    path, found = scraper.document_text("https://x.com/legal#top", "policy", "k", {"html": legal})
    assert path.endswith("k.md") and not found    # a stub section never replaces the policy


# --- pages saved by hand ----------------------------------------------------------------

def _manual_dir(tmp_path, monkeypatch):
    d = tmp_path / "manual_pages"
    d.mkdir(exist_ok=True)
    monkeypatch.setattr(scraper, "MANUAL_DIR", d)
    return d


def test_polipy_page_is_labeled_polipy_and_hand_save_wins(tmp_path, monkeypatch):
    d = _manual_dir(tmp_path, monkeypatch)
    monkeypatch.setattr(scraper, "ROOT", tmp_path)
    monkeypatch.setattr(scraper, "POLIPY_DIR", d / "polipy")
    (d / "polipy").mkdir()
    (d / "polipy" / "acme__policy.html").write_text(POLICY)
    path = scraper.manual_file("Acme", "policy")
    assert path.parent.name == "polipy"
    assert scraper.load_manual(path, "https://acme.com/privacy")["method"] == "polipy"
    (d / "acme__policy.html").write_text(POLICY)
    assert scraper.manual_file("Acme", "policy") == d / "acme__policy.html"


def test_manual_name():
    assert scraper.manual_name("Trader Joe's", "policy") == "trader-joe-s__policy"
    assert scraper.manual_name("Charter Spectrum", "state_notice") == "charter-spectrum__state_notice"


def test_manual_page_used_instead_of_fetching(tmp_path, monkeypatch):
    import pandas as pd
    _fake_env(tmp_path, monkeypatch, ["Acme", "Globex"])
    d = _manual_dir(tmp_path, monkeypatch)
    (d / "globex__policy.html").write_text(POLICY)
    fetched = []
    original = scraper.scrape_page

    async def spy(context, url):
        fetched.append(url)
        return await original(context, url)
    monkeypatch.setattr(scraper, "scrape_page", spy)
    scraper.main()
    m = pd.read_csv(tmp_path / "manifest.csv", keep_default_na=False).set_index("company")
    assert m.loc["Globex", "method"] == "manual" and m.loc["Acme", "method"] == "direct"
    assert fetched == ["https://acme.com/privacy"]              # Globex never touched the network
    assert "Biometric" in (tmp_path / m.loc["Globex", "text_path"]).read_text()

    fetched.clear()
    scraper.main()                                              # unchanged file: not reloaded
    assert fetched == [] and pd.read_csv(tmp_path / "manifest.csv").set_index("company").loc["Globex", "method"] == "manual"


def test_manual_page_too_short_is_failed(tmp_path, monkeypatch):
    d = _manual_dir(tmp_path, monkeypatch)
    monkeypatch.setattr(scraper, "ROOT", tmp_path)
    path = d / "acme__policy.html"
    path.write_text("<html><body><h1>Verify you are human</h1></body></html>")
    page = scraper.load_manual(path, "https://acme.com/privacy")
    assert page["method"] == "failed" and "under" in page["error"]


def test_list_manual(tmp_path, monkeypatch):
    import pandas as pd
    _manual_dir(tmp_path, monkeypatch)
    docs = pd.DataFrame([{"company": "Trader Joe's", "utility_tier": "Tier 2", "doc_type": "policy", "url": "https://t.com/p"},
                         {"company": "Acme", "utility_tier": "Tier 2", "doc_type": "policy", "url": "https://a.com/p"}])
    manifest = pd.DataFrame([{"company": "Trader Joe's", "doc_type": "policy", "method": "failed"},
                             {"company": "Acme", "doc_type": "policy", "method": "rendered"}])
    todo = scraper.list_manual(docs, manifest)
    assert list(todo["company"]) == ["Trader Joe's"]
    assert todo.iloc[0]["save_as"].startswith("data/manual_pages/trader-joe-s__policy.html")


def test_hidden_old_versions_dropped_and_heading_fallback():
    # Angi/Poshmark: every past version sits in the page as a hidden .version-container, and
    # the #fragment is resolved in JavaScript, so only a heading carries "Privacy Policy".
    cur = " ".join(["Current policy: we share identifiers with advertising partners."] * 30)
    old = " ".join(["Old policy text from 2019."] * 300)
    html = (f'<h2>Terms of Service</h2><h3 id="your-privacy">3. Your Privacy</h3><p>{"See our policy. " * 5}</p>'
            f'<h2>Privacy Policy</h2><div class="version-container" style="display: block;"><p>{cur}</p></div>'
            f'<div class="version-container" style="display: none;"><p>{old}</p></div>'
            f'<h2>Applicant Privacy Policy</h2><p>{"Job applicants. " * 200}</p>')
    text = scraper.extract_section(html, "privacy-policy", largest=True)
    assert "advertising partners" in text and "2019" not in text and "applicants" not in text.lower()
    assert "2019" not in scraper.extract_markdown(html, "https://x.com/legal")


def test_variant_id_never_matches_applicant_notice():
    html = (f'<div id="applicant-privacy-policy"><p>{"Job applicant data. " * 100}</p></div>'
            f'<h2>Whisker Privacy Notice</h2><p>{FILLER}</p>')
    text = scraper.extract_section(html, "privacy-policy", largest=True)
    assert "applicant" not in text.lower()


def test_reextract_rebuilds_text_without_fetching(tmp_path, monkeypatch):
    import pandas as pd
    _fake_env(tmp_path, monkeypatch, ["Acme"])
    scraper.main()
    m = pd.read_csv(tmp_path / "manifest.csv", keep_default_na=False)
    text = tmp_path / m.loc[0, "text_path"]
    text.write_text("stale")

    async def no_fetch(context, url):
        raise AssertionError("re-extraction must not fetch")
    monkeypatch.setattr(scraper, "scrape_page", no_fetch)
    scraper.main(reextract=True)
    m2 = pd.read_csv(tmp_path / "manifest.csv", keep_default_na=False)
    assert text.read_text() != "stale"
    assert m2.loc[0, "fetched_at_utc"] == m.loc[0, "fetched_at_utc"] and m2.loc[0, "sha256_raw"] == m.loc[0, "sha256_raw"]


def test_clean_html_drops_consent_popup_blob_and_offtopic_panel():
    terms = " ".join(["You agree to arbitrate disputes and waive class actions under these terms."] * 40)
    francais = " ".join(["Nous recueillons vos donnees pour fournir nos services."] * 40)
    html = (f'<div id="onetrust-consent-sdk"><p>{"Strictly necessary cookies. " * 100}</p></div>'
            f'<main><div class="tabs">'
            f'<div role="tabpanel"><h1>Privacy Policy</h1><p>{FILLER} {FILLER} We collect personal information.</p></div>'
            f'<div role="tabpanel"><h1>Terms of Use</h1><p>{terms}</p></div>'
            f'<div role="tabpanel"><h1>Politique</h1><p>{francais}</p></div></div>'
            f'<div>{"&lt;p&gt;dup&lt;/p&gt;" * 30}</div></main>')
    text = scraper.extract_markdown(html, "https://x.com/privacy")
    assert "We collect information" in text
    assert "cookies" not in text and "arbitrate" not in text and "Nous" not in text and "dup" not in text


def test_clean_html_keeps_panels_that_are_all_privacy_text():
    # P&G: one panel per country, every one a privacy text: nothing is dropped.
    us = " ".join(["We collect personal information for advertising and share it with partners."] * 30)
    br = " ".join(["Privacy rights in Brazil: we collect personal data under the LGPD."] * 30)
    html = f'<div><div class="panel">{us}</div><div class="panel">{br}</div></div>'
    text = scraper.extract_markdown(html, "https://x.com/privacy")
    assert "advertising" in text and "LGPD" in text


def test_text_quality():
    assert scraper.text_quality("We're working on it. System maintenance is in progress.", "policy") == "off_topic"
    assert scraper.text_quality("Your privacy matters. " * 50, "policy") == "short"
    assert scraper.text_quality("Your privacy matters. " * 50, "state_notice") == "ok"
    assert scraper.text_quality("We collect personal information. " * 300, "policy") == "ok"


def test_list_manual_includes_flagged_text(tmp_path, monkeypatch):
    import pandas as pd
    _manual_dir(tmp_path, monkeypatch)
    docs = pd.DataFrame([{"company": "Airbnb", "utility_tier": "Tier 3", "doc_type": "policy", "url": "https://a.com/p"}])
    manifest = pd.DataFrame([{"company": "Airbnb", "doc_type": "policy", "method": "rendered", "quality": "short"}])
    assert list(scraper.list_manual(docs, manifest)["company"]) == ["Airbnb"]


def test_manual_page_uses_saved_frame_when_page_is_a_shell(tmp_path, monkeypatch):
    # Cava: the policy is an embedded frame; "Webpage, Complete" saves it in <name>_files/.
    d = _manual_dir(tmp_path, monkeypatch)
    monkeypatch.setattr(scraper, "ROOT", tmp_path)
    page = d / "cava__policy.html"
    page.write_text('<html><body><h1>Privacy Policy | CAVA</h1><iframe src="https://notices.example/x"></iframe></body></html>')
    (d / "cava__policy_files").mkdir()
    (d / "cava__policy_files" / "tracker.html").write_text("<html><body>pixel</body></html>")
    (d / "cava__policy_files" / "notice-embed.html").write_text(POLICY)
    loaded = scraper.load_manual(page, "https://cava.com/privacy")
    assert loaded["method"] == "manual" and "Biometric" in loaded["text"]
    assert loaded["manual_file"].endswith("notice-embed.html")


def test_unavailable_documents_are_logged_not_fetched_or_listed(tmp_path, monkeypatch):
    import pandas as pd
    _fake_env(tmp_path, monkeypatch, ["Acme", "Globex"])
    _manual_dir(tmp_path, monkeypatch)
    monkeypatch.setattr(scraper, "UNAVAILABLE_CSV", tmp_path / "unavailable.csv")
    pd.DataFrame([{"company": "Globex", "doc_type": "policy", "reason": "page won't load", "checked_on": "2026-12-01"}]
                 ).to_csv(tmp_path / "unavailable.csv", index=False)
    fetched = []
    original = scraper.scrape_page

    async def spy(context, url):
        fetched.append(url)
        return await original(context, url)
    monkeypatch.setattr(scraper, "scrape_page", spy)
    scraper.main()
    m = pd.read_csv(tmp_path / "manifest.csv", keep_default_na=False).set_index("company")
    assert fetched == ["https://acme.com/privacy"]
    assert m.loc["Globex", "method"] == "unavailable" and m.loc["Globex", "error"] == "page won't load"
    assert "Globex" not in set(scraper.list_manual(scraper.documents(tmp_path / "urls.csv"), m.reset_index())["company"])


def test_saved_from_records_where_a_manual_page_really_came_from():
    html = "<!-- saved from url=(0046)https://www.rocketaccount.com/#/privacy-policy -->\n<html></html>"
    assert scraper.saved_from(html, "https://www.rocketmoney.com/privacy-notice") == "https://www.rocketaccount.com/#/privacy-policy"
    same = "<!-- saved from url=(0080)https://elvie.com/policies/privacy-policy?srsltid=AY6E962 -->"
    assert scraper.saved_from(same, "https://elvie.com/policies/privacy-policy") == "https://elvie.com/policies/privacy-policy"
    assert scraper.saved_from("<html></html>", "https://a.com/p") == "https://a.com/p"


def test_a_form_wrapping_the_whole_page_is_kept_but_sign_up_forms_are_not():
    policy = " ".join(f"We collect your email address and purchase history for reason {i}." for i in range(80))
    page = f"<html><body><form id='mainform'><h1>Privacy policy</h1><p>{policy}</p></form></body></html>"
    assert scraper.word_count(scraper.extract_markdown(page, "https://example.com/privacy.aspx")) > 500
    popup = "<form><h3>Sign up</h3>" + "<label>First name</label><input type='text'>" * 3 + "<input type='password'></form>"
    page = f"<html><body><main><h1>Privacy policy</h1><p>{policy}</p></main>{popup}</body></html>"
    assert "Sign up" not in scraper.extract_markdown(page, "https://example.com/privacy")


def test_policy_text_left_out_switches_to_the_page_body():
    """Trafilatura kept most of Cameo's policy but skipped "How We Share" (3,200 words): too little to
    trip the 1.5x rule, so the left-out check catches it."""
    kept = " ".join(f"We collect item number {i} from you when you use our services today." for i in range(60))
    left = " ".join(f"We share your personal information with partner number {i} for their own marketing." for i in range(20))
    body = kept + " " + left
    assert scraper.policy_text_left_out(kept, body)
    assert not scraper.policy_text_left_out(body, body)
    # Contract text left out on purpose (a terms of service page beside the policy) doesn't count.
    terms = " ".join(f"You agree that these terms govern dispute number {i} and we use arbitration for it." for i in range(20))
    assert not scraper.policy_text_left_out(kept, kept + " " + terms)


def test_body_markdown_keeps_bold_and_italic_headings():
    from bs4 import BeautifulSoup
    soup = BeautifulSoup("<div><p><strong>Information you provide</strong></p><p><em>CCTV</em></p>"
                         "<p>We collect <b>your name</b>.</p></div>", "lxml")
    md = scraper.html_to_markdown(soup, formatting=True)
    assert "**Information you provide**" in md and "*CCTV*" in md and "**your name**" in md
    assert "**" not in scraper.html_to_markdown(soup)


def test_restore_headings_puts_back_dropped_headings():
    from bs4 import BeautifulSoup
    html = ("<body><p>We may change this policy at any time and will post the new version here.</p>"
            "<h2>Collecting Personal Information</h2><h3>Categories of Personal Information We Collect</h3>"
            "<hx>We collect the following categories of personal information:</hx>"
            "<ul><li>Contact information: your first and last name, mailing address and phone number;</li></ul></body>")
    text = ("We may change this policy at any time and will post the new version here.\n\n"
            "- Contact information: your first and last name, mailing address and phone number;")
    out = scraper.restore_headings(BeautifulSoup(html, "lxml"), text)
    assert "## Collecting Personal Information\n\n### Categories of Personal Information We Collect\n\n" \
           "We collect the following categories of personal information:\n\n- Contact information" in out
    assert scraper.restore_headings(BeautifulSoup(html, "lxml"), out) == out


def test_restore_headings_ignores_a_table_of_contents():
    from bs4 import BeautifulSoup
    html = ("<body><ul><li>3. Personal Information We Collect</li></ul>"
            "<h2>3. Personal Information We Collect</h2><h3>3.1 Account information</h3>"
            "<p>We collect your name and email address when you sign up for an account.</p></body>")
    text = "- 3. Personal Information We Collect\n\nWe collect your name and email address when you sign up for an account."
    out = scraper.restore_headings(BeautifulSoup(html, "lxml"), text)
    assert "## 3. Personal Information We Collect\n\n### 3.1 Account information\n\nWe collect your name" in out


def test_restore_headings_finds_text_split_over_lines():
    from bs4 import BeautifulSoup
    html = ("<body><p>Signal provides private messaging and calling services to users worldwide.</p>"
            "<h3>Information you provide</h3><p><strong>Account Information.</strong> You register a phone number.</p></body>")
    text = ("Signal provides private messaging and calling services to users worldwide.\n\n"
            "**Account Information.**\nYou register a phone number.")
    out = scraper.restore_headings(BeautifulSoup(html, "lxml"), text)
    assert "### Information you provide\n\n**Account Information.**" in out


def test_restore_headings_ignores_a_bold_table_of_contents():
    from bs4 import BeautifulSoup
    html = ("<body><p><b>3. Personal Information We Collect</b></p><p>This policy explains what we do with your data and why.</p>"
            "<h2>3. Personal Information We Collect</h2><h3>3.1 Account information</h3>"
            "<p>We collect your name and email address when you sign up for an account.</p></body>")
    text = ("**3. Personal Information We Collect**\n\nThis policy explains what we do with your data and why.\n\n"
            "### 3.1 Account information\n\nWe collect your name and email address when you sign up for an account.")
    out = scraper.restore_headings(BeautifulSoup(html, "lxml"), text)
    assert "## 3. Personal Information We Collect\n\n### 3.1 Account information" in out
    assert out.count("Personal Information We Collect") == 2


def test_accordion_buttons_become_headings():
    from bs4 import BeautifulSoup
    soup = BeautifulSoup('<div><button aria-controls="a1" aria-expanded="true"><span>Children’s Privacy</span>'
                         '<svg></svg></button><div id="a1"><p>Text</p></div></div>', "lxml")
    scraper.accordion_headings(soup)
    assert soup.find("h2").get_text() == "Children’s Privacy"


def test_restore_headings_ignores_a_plain_table_of_contents():
    from bs4 import BeautifulSoup
    html = ("<body><p>What Personal Data Do We Receive?</p><p>Changes to This Statement</p>"
            "<h2>What Personal Data Do We Receive?</h2><p>Personal data is any information about an identified person.</p>"
            "<h2>Changes to This Statement</h2><p>We may update this statement from time to time as needed.</p></body>")
    text = ("What Personal Data Do We Receive?\n\nChanges to This Statement\n\n"
            "Personal data is any information about an identified person.\n\nWe may update this statement from time to time as needed.")
    out = scraper.restore_headings(BeautifulSoup(html, "lxml"), text)
    assert "## What Personal Data Do We Receive?\n\nPersonal data is any" in out
    assert scraper.restore_headings(BeautifulSoup(html, "lxml"), out) == out
