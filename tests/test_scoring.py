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
