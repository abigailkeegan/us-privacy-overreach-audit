"""Offline tests for URL scoring in src/02_discover_urls.py (no network needed)."""

import importlib.util
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

spec = importlib.util.spec_from_file_location("discover", SRC / "02_discover_urls.py")
discover = importlib.util.module_from_spec(spec)
spec.loader.exec_module(discover)

from common import name_variants  # noqa: E402


def best(company, urls, state=False, official=""):
    scored = [(discover.score_candidate(u, company, state, official)[0], u) for u in urls]
    return max(scored)[1]


# --- name variants ---------------------------------------------------------

def test_name_variants():
    assert name_variants("Domino's Pizza") == ("dominospizza", ["dominos"], [])
    assert name_variants("Ford Motor Company") == ("fordmotor", ["ford"], [])
    assert name_variants("Meta (Facebook/Instagram)") == ("meta", ["meta"], ["facebook", "instagram"])
    assert name_variants("Chick-fil-A")[0] == "chickfila"


# --- domain matching -------------------------------------------------------

@pytest.mark.parametrize("url, company, expected", [
    ("https://www.dominos.com/en/pages/content/customer-service/privacy", "Domino's Pizza", "strong"),
    ("https://www.dominospizzaenterprises.com/privacy-policy", "Domino's Pizza", "weak"),
    ("https://www.keurig.com/content/privacy-policy", "Keurig Dr Pepper", "strong"),
    ("https://www.keurigdrpepper.com/privacy", "Keurig Dr Pepper", "strong"),
    ("https://www.chick-fil-a.com/legal", "Chick-fil-A", "strong"),
    ("https://www.facebook.com/privacy/policy", "Meta (Facebook/Instagram)", "strong"),
    ("https://www.ford.com/help/privacy/", "Ford Motor Company", "strong"),
    ("https://www.pizzahut.com/privacy", "Papa Johns", "none"),
])
def test_domain_match(url, company, expected):
    assert discover.domain_match(url, company) == expected


def test_official_domain_overrides_name_matching():
    assert discover.domain_match("https://www.aa.com/i18n/customer-service/support/privacy-policy.jsp",
                                 "American Airlines", "aa.com") == "strong"
    assert discover.domain_match("https://www.americanairlines.co.uk/privacy",
                                 "American Airlines", "aa.com") == "none"


# --- locale penalties ------------------------------------------------------

@pytest.mark.parametrize("url, penalized", [
    ("https://www.ford.com/help/privacy/", False),
    ("https://es.ford.com/support/privacy/", True),          # Spanish subdomain
    ("https://www.dominos.com.au/privacy", True),             # country TLD
    ("https://www.ikea.com/gb/en/customer-service/privacy-policy/", True),  # locale path
    ("https://www.ikea.com/us/en/customer-service/privacy-policy/", False),
    ("https://my.chase.com/privacy", False),                  # "my" is not a locale
])
def test_locale_penalty(url, penalized):
    assert (discover.locale_penalty(url) < 0) == penalized


# --- picking the best candidate (regressions from the first test run) ------

def test_dominos_prefers_us_site_over_australian_company():
    urls = [
        "https://www.dominospizzaenterprises.com/privacy-policy",
        "https://www.dominos.com/en/pages/content/customer-service/privacy",
    ]
    assert best("Domino's Pizza", urls) == urls[1]


def test_ford_prefers_us_site_over_spanish_subdomain():
    urls = [
        "https://es.ford.com/support/how-tos/owner-resources/company-information/what-is-fords-privacy-policy/",
        "https://www.ford.com/help/privacy/",
    ]
    assert best("Ford Motor Company", urls) == urls[1]


def test_third_party_sites_rejected_unless_they_are_the_company():
    score, _ = discover.score_candidate("https://www.reddit.com/r/privacy/comments/abc/keurig_privacy_policy/",
                                        "Keurig Dr Pepper")
    assert score == -100
    score, match = discover.score_candidate("https://www.reddit.com/policies/privacy-policy", "Reddit")
    assert match == "strong" and score > discover.MANUAL_REVIEW_THRESHOLD


def test_job_applicant_notice_loses_to_consumer_notice():
    urls = ["https://jobs.dominos.com/us/domino-s-job-applicant-privacy-policy/",
            "https://www.dominos.com/data-privacy-rights"]
    assert best("Domino's Pizza", urls, state=True) == urls[1]


def test_state_notice_requires_state_keyword():
    score, _ = discover.score_candidate("https://jobs.dominos.com/us/domino-s-job-applicant-privacy-policy/",
                                        "Domino's Pizza", is_state_notice=True)
    assert score == -100


def test_forum_thread_on_company_domain_loses():
    urls = ["https://www.reddit.com/r/privacy/comments/ej10ob/the_ccpa_is_now_in_place/",
            "https://www.redditinc.com/policies/california-privacy-notice"]
    assert best("Reddit", urls, state=True) == urls[1]


def test_press_subdomain_loses_to_main_site():
    urls = ["https://press.hulu.com/privacy-policy/", "https://www.hulu.com/privacy-policy"]
    assert best("Hulu", urls) == urls[1]


def test_state_notice_bonus():
    urls = ["https://www.keurig.com/content/privacy-policy",
            "https://www.keurig.com/california-privacy-rights"]
    assert best("Keurig Dr Pepper", urls, state=True) == urls[1]


# --- discovery passes (network replaced by fakes) ---------------------------

class FakeDDGS:
    """Stand-in for ddgs.DDGS: companies in `failing` raise, others return one policy URL."""
    failing: set = set()
    attempted: set = set()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def text(self, query, **kwargs):
        company = query.split(" official")[0].split(" California")[0]
        FakeDDGS.attempted.add(company)
        if company in self.failing:
            raise RuntimeError("No results found.")
        slug = company.lower().replace(" ", "")
        return [{"href": f"https://www.{slug}.com/california-privacy-policy"}]


def run_discovery(tmp_path, monkeypatch, companies, failing, website_finds=()):
    """Run stage 2 with Wikidata, websites and search all faked. Companies in
    `website_finds` get a policy from pass 1; the rest go to the (fake) search pass."""
    import types
    import pandas as pd

    monkeypatch.delenv("BRAVE_API_KEY", raising=False)  # use the fake free-search path
    monkeypatch.setitem(sys.modules, "ddgs", types.SimpleNamespace(DDGS=FakeDDGS))
    monkeypatch.setattr(discover.time, "sleep", lambda s: None)
    monkeypatch.setattr(discover, "wikidata_websites", lambda names: {n: [] for n in names})

    def fake_site(company, home):
        slug = company.lower().replace(" ", "")
        found = company in website_finds
        return {**home, "homepage_status": "200",
                "privacy_policy_url": f"https://www.{slug}.com/privacy" if found else "",
                "state_notice_url": "", "discovery_method": "website" if found else ""}
    monkeypatch.setattr(discover, "discover_from_website", fake_site)
    monkeypatch.setattr(discover, "retry_pass", lambda *a: None)
    FakeDDGS.failing, FakeDDGS.attempted = set(failing), set()

    seed, out = tmp_path / "seed.csv", tmp_path / "out.csv"
    pd.DataFrame({"company": companies, "sub_sector": "x", "utility_tier": "Tier 1a"}).to_csv(seed, index=False)
    monkeypatch.setattr(discover, "ROOT", tmp_path)
    discover.discover_all_urls(seed, out)
    return pd.read_csv(out, keep_default_na=False).set_index("company")


def test_search_only_runs_for_companies_websites_missed(tmp_path, monkeypatch):
    df = run_discovery(tmp_path, monkeypatch, ["Acme", "Globex"], failing=set(), website_finds={"Acme"})
    assert FakeDDGS.attempted == {"Globex"}
    assert df.loc["Acme", "discovery_method"] == "website"
    assert df.loc["Globex", "discovery_method"] == "search"


def test_failed_search_is_retried_on_next_run(tmp_path, monkeypatch):
    df = run_discovery(tmp_path, monkeypatch, ["Acme", "Globex", "Initech"], failing={"Globex"})
    assert df.loc["Globex", "privacy_policy_url"] == ""
    assert df.loc["Acme", "privacy_policy_url"] != ""

    df = run_discovery(tmp_path, monkeypatch, ["Acme", "Globex", "Initech"], failing=set())
    assert FakeDDGS.attempted == {"Globex"}  # only the missing one is searched again
    assert df.loc["Globex", "discovery_method"] == "search"


def test_search_pass_stops_after_repeated_failures(tmp_path, monkeypatch):
    companies = ["A1", "B2", "C3", "D4", "E5"]
    df = run_discovery(tmp_path, monkeypatch, companies, failing=set(companies))
    assert len(FakeDDGS.attempted) == discover.MAX_CONSECUTIVE_FAILURES
    assert len(df) == 5  # website-pass rows are kept even though search failed


# --- Brave Search API path -------------------------------------------------------

class FakeResponse:
    def __init__(self, status, payload=None):
        self.status_code, self._payload, self.text = status, payload or {}, str(payload)
        self.ok = 200 <= status < 300

    def json(self):
        return self._payload


def test_brave_results_converted_to_ddgs_shape(monkeypatch):
    import requests
    calls = []

    def fake_get(url, params, headers, timeout):
        calls.append((params["q"], headers["X-Subscription-Token"], params["country"]))
        return FakeResponse(200, {"web": {"results": [{"url": "https://www.levi.com/US/en_US/privacy"}]}})
    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(discover.time, "sleep", lambda s: None)

    client = discover.BraveSearch("test-key")
    assert discover.search(client, "Levi's official privacy policy") == [{"href": "https://www.levi.com/US/en_US/privacy"}]
    assert calls == [("Levi's official privacy policy", "test-key", "us")]


def test_brave_bad_key_raises_config_error(monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResponse(401, {"error": "invalid token"}))
    with pytest.raises(discover.SearchConfigError):
        discover.BraveSearch("bad").search("anything")


def test_brave_rate_limit_retries_then_fails(monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResponse(429))
    monkeypatch.setattr(discover.time, "sleep", lambda s: None)
    with pytest.raises(discover.SearchFailed):
        discover.BraveSearch("k").search("anything")


def test_search_client_uses_brave_when_key_set(monkeypatch):
    monkeypatch.setenv("BRAVE_API_KEY", "test-key")
    client, name = discover.search_client()
    assert isinstance(client, discover.BraveSearch) and "Brave" in name


def test_load_dotenv(tmp_path, monkeypatch):
    from common import load_dotenv
    monkeypatch.delenv("BRAVE_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text('# comment\nBRAVE_API_KEY="abc123"\n')
    load_dotenv(env)
    import os
    assert os.environ["BRAVE_API_KEY"] == "abc123"


# --- regressions from the first Brave Search run ------------------------------------

@pytest.mark.parametrize("bad, good, company", [
    ("https://www.uber.com/global/en/privacy-notice-drivers-delivery-people/", "https://www.uber.com/legal/en/document/?name=privacy-notice", "Uber"),
    ("https://shoppers.instacart.com/privacy-policy", "https://www.instacart.com/privacy", "Instacart"),
    ("https://www.vitaminshoppe.com/u/privacyshield", "https://www.vitaminshoppe.com/u/privacy-policy", "The Vitamin Shoppe"),
    ("https://www.uniqlo.com/utgp/2024/app-assets/hk_en_privacy_policy.pdf", "https://www.uniqlo.com/us/en/privacy", "Uniqlo"),
    ("https://www.yelp.com/tos/privacy_en_us_20190329", "https://www.yelp.com/tos/privacy_policy", "Yelp"),
    ("https://www.usa.philips.com/a-w/mobile-privacy-notice/sonicare-connected-app-gdpr.html", "https://www.usa.philips.com/a-w/privacy-notice.html", "Philips Sonicare"),
])
def test_wrong_kind_of_policy_loses(bad, good, company):
    assert best(company, [bad, good]) == good


class FakeClient(discover.BraveSearch):
    """Returns canned results per query; records the queries asked."""
    def __init__(self, answers):
        self.answers, self.queries = answers, []

    def search(self, query):
        self.queries.append(query)
        for key, urls in self.answers.items():
            if key in query:
                return [{"href": u} for u in urls]
        return []


def test_site_search_beats_lookalike_domain():
    client = FakeClient({"site:cava.com": ["https://cava.com/privacy-policy"],
                         "Cava official privacy policy": ["https://www.cava.wine/en/regulatory-board/privacy-policy/"]})
    found = discover.discover_one(client, "Cava", site_domain="cava.com")
    assert found["privacy_policy_url"] == "https://cava.com/privacy-policy"
    assert not any("official privacy policy" in q for q in client.queries)  # no open search needed


def test_open_search_used_when_site_search_finds_nothing():
    client = FakeClient({"Menards official privacy policy": ["https://www.menards.com/main/privacy-policy.html"]})
    found = discover.discover_one(client, "Menards", site_domain="menards.com")
    assert found["privacy_policy_url"] == "https://www.menards.com/main/privacy-policy.html"
    assert client.queries[0].endswith("site:menards.com")


def test_trusted_domain_ignores_guessed_homepages():
    assert discover.trusted_domain({"homepage_url": "https://www.menards.com/", "homepage_source": "wikidata"}) == "menards.com"
    assert discover.trusted_domain({"homepage_url": "https://www.cava.com/", "homepage_source": "guessed"}) == ""


@pytest.mark.parametrize("bad, good, company", [
    ("https://www.wayfair.com/privacyrights/dns", "https://www.wayfair.com/customerservice/general_info#privacy", "Wayfair"),
    ("https://www.uber.com/us/en/legal/consumer-health-data-privacy-policy-and-notice/", "https://www.uber.com/legal/en/document/?name=privacy-notice", "Uber"),
    ("https://biz.yelp.com/support-center/Legal_Privacy/Your-Privacy-Choices/", "https://www.yelp.com/tos/privacy_policy", "Yelp"),
    ("https://external-midwest.menards.com/MidwestWebsite/privacyPolicy.do", "https://www.menards.com/main/privacy-policy.html", "Menards"),
])
def test_second_brave_run_regressions(bad, good, company):
    assert best(company, [bad, good]) == good


def test_parent_policy_via_official_domain():
    urls = ["https://oralb.com/en-us/contact-us/", "https://privacypolicy.pg.com/en-US/"]
    assert best("Oral-B", urls, official="pg.com") == urls[1]


def test_compound_country_ending_is_foreign():
    assert discover.locale_penalty("https://meta.gov.co/transparencia") < 0
    assert discover.locale_penalty("https://www.hinge.co/privacy") == 0


def test_open_fallback_held_to_known_domain():
    client = FakeClient({"Hilton official privacy policy": ["https://www.hiltonny.org/html/refuse.html"]})
    found = discover.discover_one(client, "Hilton", site_domain="hilton.com")
    assert found["privacy_policy_url"] == ""  # left for manual review, not a lookalike


@pytest.mark.parametrize("bad, good, company", [
    ("https://www.uber.com/global/en/privacy/uber-for-teens-privacy-notice/", "https://www.uber.com/legal/en/document/?name=privacy-notice", "Uber"),
    ("https://www.united.com/en/us/fly/travel/inflight/wifi-privacy-policy.html", "https://www.united.com/en/us/fly/privacy-policy.html", "United Airlines"),
    ("https://developer.macys.com/privacy-policy", "https://www.macys.com/p/privacy-policy", "Macy's"),
    ("https://home.admanager.hulu.com/privacy-policy", "https://www.hulu.com/privacy-policy", "Hulu"),
])
def test_third_brave_run_regressions(bad, good, company):
    assert best(company, [bad, good]) == good


# --- manual review file --------------------------------------------------------------

def test_apply_review(tmp_path):
    import pandas as pd
    results = {
        "Quora": {"company": "Quora", "official_domain": "", "homepage_url": "https://www.quora.com/",
                  "privacy_policy_url": "https://www.quora.com/Does-my-website-need-a-privacy-policy",
                  "state_notice_url": "", "discovery_method": "search", "needs_manual_review": True},
        "Yelp": {"company": "Yelp", "official_domain": "", "homepage_url": "https://www.yelp.com/",
                 "privacy_policy_url": "https://www.yelp.com/tos/privacy_en_us_20190329",
                 "state_notice_url": "", "discovery_method": "search", "needs_manual_review": True},
        "Zara": {"company": "Zara", "official_domain": "", "homepage_url": "https://www.zara.com/",
                 "privacy_policy_url": "https://www.zara.com/us/privacy.html",
                 "state_notice_url": "", "discovery_method": "search", "needs_manual_review": True},
    }
    review = tmp_path / "review.csv"
    pd.DataFrame([
        {"company": "Quora", "corrected_privacy_policy_url": "https://www.quora.com/about/privacy",
         "corrected_state_notice_url": "", "reviewed": "yes"},
        {"company": "Zara", "corrected_privacy_policy_url": "", "corrected_state_notice_url": "", "reviewed": "yes"},
        {"company": "Yelp", "corrected_privacy_policy_url": "https://www.yelp.com/tos/privacy_policy",
         "corrected_state_notice_url": "", "reviewed": "no"},  # not reviewed yet: ignored
    ]).to_csv(review, index=False)

    assert discover.apply_review(results, review) == ["Quora", "Zara"]
    assert results["Quora"]["privacy_policy_url"] == "https://www.quora.com/about/privacy"
    assert results["Quora"]["discovery_method"] == "manual"
    assert results["Quora"]["needs_manual_review"] is False
    assert results["Zara"]["privacy_policy_url"] == "https://www.zara.com/us/privacy.html"  # confirmed as-is
    assert results["Zara"]["needs_manual_review"] is False
    assert results["Yelp"]["discovery_method"] == "search"  # untouched


def test_manual_state_notice_lookup(monkeypatch):
    class NoBrowser:
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(discover, "Renderer", NoBrowser)
    monkeypatch.setattr(discover, "state_from_policy",
                        lambda url, home, render: url + "#california" if "chime" in url else "")
    results = {
        "Chime": {"discovery_method": "manual", "privacy_policy_url": "https://www.chime.com/policies/privacy-policy/",
                  "state_notice_url": "", "homepage_url": "https://www.chime.com/"},
        "Zara": {"discovery_method": "search", "privacy_policy_url": "https://www.zara.com/us/privacy.html",
                 "state_notice_url": "", "homepage_url": ""},
    }
    assert discover.find_manual_state_notices(results, ["Chime", "Zara"]) == 1
    assert results["Chime"]["state_notice_url"].endswith("#california")
    assert results["Chime"]["manual_state_checked"] is True
    assert "manual_state_checked" not in results["Zara"]  # only manual corrections are looked up
    assert discover.find_manual_state_notices(results, ["Chime"]) == 0  # not repeated


def test_load_dotenv_fills_empty_variables(tmp_path, monkeypatch):
    import os
    from common import load_dotenv
    env = tmp_path / ".env"
    env.write_text("EMPTY_ONE=fromfile\nSET_ONE=fromfile\n")
    monkeypatch.setenv("EMPTY_ONE", "")
    monkeypatch.setenv("SET_ONE", "already")
    load_dotenv(env)
    assert os.environ["EMPTY_ONE"] == "fromfile" and os.environ["SET_ONE"] == "already"
