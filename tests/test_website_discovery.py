"""Offline tests for src/website_discovery.py, built from cases seen in live runs."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from website_discovery import (  # noqa: E402
    best_link, choose_homepage, links, name_queries, score_main_link, score_state_link,
)


def cand(site, qid="Q1", sitelinks=10, priority=0):
    return {"site": site, "qid": qid, "sitelinks": sitelinks, "priority": priority}


# --- name variants for Wikidata lookup ----------------------------------------

def test_name_queries():
    assert name_queries("Hershey Company (The)")[:3] == ["Hershey Company (The)", "The Hershey Company", "Hershey Company"]
    assert "TJX" in name_queries("TJ Maxx (TJX)")
    assert "Toyota" in name_queries("Toyota USA")


# --- choosing the homepage ------------------------------------------------------

def test_us_site_beats_canadian_site():
    home = choose_homepage("Walmart", [cand("https://www.walmart.ca/en"), cand("https://www.walmart.com/")])
    assert home["homepage_url"] == "https://www.walmart.com/"


def test_uk_site_rejected():
    home = choose_homepage("Express", [cand("https://www.express.co.uk/")])
    assert home["homepage_source"] == "guessed"


def test_official_domain_wins_over_name_match():
    home = choose_homepage("Express", [cand("https://expressjs.com/")], official_domain="express.com")
    assert home["homepage_url"] == "https://www.express.com"


def test_main_site_beats_store_location_page():
    home = choose_homepage("Taco Bell", [
        cand("https://locations.tacobell.com/la/natchitoches/127-south-dr.html", "Q2", sitelinks=1),
        cand("https://www.tacobell.com/", "Q752941", sitelinks=49),
    ])
    assert home["homepage_url"] == "https://www.tacobell.com/"


def test_short_name_needs_exact_domain():
    home = choose_homepage("Max", [cand("https://www.maxnd.com/")])
    assert home["homepage_url"] != "https://www.maxnd.com/"


def test_weak_match_accepted_but_flagged():
    home = choose_homepage("Peloton", [cand("https://www.onepeloton.com/")])
    assert home["homepage_url"] == "https://www.onepeloton.com/"
    assert home["homepage_source"] == "wikidata_weak_match"


def test_low_notability_flagged():
    home = choose_homepage("Calm", [cand("http://www.calm.com/", sitelinks=1)])
    assert home["homepage_source"] == "wikidata_low_notability"


# --- link scoring ----------------------------------------------------------------

FOOTER = """
<footer>
  <a href="/careers">Careers</a>
  <a href="/legal/applicant-privacy">Job Applicant Privacy Notice</a>
  <a href="/i/privacy-policy/financial-products">Financial Products Privacy Policy</a>
  <a href="/i/privacy-policy">Privacy Policy</a>
  <a href="/cookie-policy">Cookie Policy</a>
  <a href="https://optout.example-cmp.com/form">Your Privacy Choices</a>
  <a href="/legal/california-privacy-notice">California Notice at Collection</a>
  <a href="https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=CIV">California Consumer Privacy Act</a>
  <a href="mailto:privacy@example.com">Email privacy team</a>
</footer>
"""


def test_footer_main_policy():
    pairs = links(FOOTER, "https://www.kroger.com/")
    url, _ = best_link(pairs, score_main_link)
    assert url == "https://www.kroger.com/i/privacy-policy"


def test_footer_state_notice_stays_on_company_site():
    pairs = links(FOOTER, "https://www.kroger.com/")
    url, _ = best_link(pairs, score_state_link, domains={"kroger.com"})
    assert url == "https://www.kroger.com/legal/california-privacy-notice"


@pytest.mark.parametrize("url, text", [
    ("https://optout.example-cmp.com/form", "Your Privacy Choices"),
    ("https://www.example.com/do-not-sell", "Do Not Sell or Share My Personal Information"),
    ("https://www.example.com/privacy", "Privacy Policy"),  # not a state notice at all
])
def test_not_state_notices(url, text):
    assert score_state_link(url, text) <= 0


def test_in_page_state_section_counts():
    assert score_state_link("https://www.calm.com/privacy-policy#information-for-california-residents",
                            "Information for California Residents") > 0


# --- regressions from the first full run ------------------------------------------

from website_discovery import is_block_page, links_from_page, unarchive  # noqa: E402


def test_recaptcha_google_policy_rejected():
    html = '<a href="https://policies.google.com/privacy">Privacy Policy</a><a href="/privacy">Privacy</a>'
    main, _ = links_from_page("Hobby Lobby", html, "https://www.hobbylobby.com/")
    assert main == "https://www.hobbylobby.com/privacy"


def test_only_third_party_policy_gives_nothing():
    html = '<a href="https://www.akamai.com/privacy">Privacy</a>'
    main, _ = links_from_page("Levi's", html, "https://www.levi.com/")
    assert main == ""


def test_company_own_domain_allowed_even_if_listed_third_party():
    html = '<a href="https://www.facebook.com/privacy/policy/">Privacy Policy</a>'
    main, _ = links_from_page("Meta (Facebook/Instagram)", html, "https://www.meta.com/")
    assert main == "https://www.facebook.com/privacy/policy/"


def test_on_site_policy_beats_partner_app_policy():
    html = ('<a href="https://ingomoneyapp.com/sunrise-privacy-policy/">Privacy Policy</a>'
            '<a href="/online-privacy-notice/">Privacy Notice</a>')
    main, _ = links_from_page("H&R Block", html, "https://www.hrblock.com/")
    assert main == "https://www.hrblock.com/online-privacy-notice/"


def test_link_back_to_homepage_is_not_a_policy():
    html = '<a href="/en-US">Privacy</a>'
    main, _ = links_from_page("Afterpay", html, "https://www.afterpay.com/")
    assert main == ""


def test_parent_company_policy_still_allowed():
    html = '<a href="https://brinker.com/privacy">Privacy Policy</a>'
    main, _ = links_from_page("Chili's", html, "https://www.chilis.com/")
    assert main == "https://brinker.com/privacy"


def test_block_page_detected():
    akamai = "<html><body><h1>Access Denied</h1>You don't have permission. Reference #18.9c3e1102.1764522</body></html>"
    assert is_block_page(akamai)
    assert not is_block_page("<html><body><a href='/privacy'>Privacy Policy</a> " + "Shop now. " * 500 + "</body></html>")


def test_unarchive():
    assert unarchive("https://web.archive.org/web/20251101000000/https://www.levi.com/US/en_US/privacy") == \
        "https://www.levi.com/US/en_US/privacy"
    assert unarchive("https://web.archive.org/web/20251101000000id_/http://kay.com/privacy") == "http://kay.com/privacy"
    assert unarchive("https://web.archive.org/donate") == ""


# --- regressions from the second full run -----------------------------------------

from website_discovery import common_path_candidates  # noqa: E402


def test_merchant_page_is_not_consumer_policy():
    html = '<a href="/en-US/for-retailers">Privacy</a>'
    main, _ = links_from_page("Afterpay", html, "https://www.afterpay.com/en-US")
    assert main == ""


def test_promo_modal_is_not_policy():
    html = '<a href="/content/subway/content-pages/us/en_us/modals/homepage/doritos">See privacy details</a>'
    main, _ = links_from_page("Subway", html, "https://www.subway.com/en-us")
    assert main == ""


def test_common_paths_try_language_prefix_first():
    cands = common_path_candidates("https://www.afterpay.com/en-US")
    assert cands[1] == "https://www.afterpay.com/en-US/privacy-policy"
    assert "https://www.afterpay.com/privacy-policy" in cands
    assert "https://www.subway.com/en-us/privacy/privacy-policy" in common_path_candidates("https://www.subway.com/en-us")
    assert common_path_candidates("https://www.cox.com/residential/home.html")[0] == "https://www.cox.com/privacy"


def test_own_site_bonus_never_turns_ordinary_links_into_policies():
    # Regression: the +25 own-site bonus was added to every link, so "Find Stores Near Me"
    # and "Terms of Use" became "policies" on sites with no privacy link in the HTML.
    html = ('<a href="/en-US/categories/now-in-store/locations">Find Stores Near Me</a>'
            '<a href="/legal/terms">Terms of Use</a><a href="/en-us/locator">Locator</a>')
    main, _ = links_from_page("Afterpay", html, "https://www.afterpay.com/en-US")
    assert main == ""


@pytest.mark.parametrize("url, text", [
    ("https://www.indeed.com/legal/ccpa-dns?hl=en&cc=US", "California Privacy Rights"),
    ("https://www.fedex.com/content/dam/fedex-com/legal/ccpa-metrics.pdf", "CCPA Metrics"),
    ("https://privacypolicy.pg.com/CHD-en/", "Consumer Health Data Privacy Notice"),
])
def test_state_pages_that_are_not_notices(url, text):
    assert score_state_link(url, text) <= 0


# --- regressions from the scrape audit ----------------------------------------------

@pytest.mark.parametrize("url, text", [
    ("https://www.academy.com/c/fan-shop/mlb/texas-rangers", "Texas Rangers"),
    ("https://www.zillow.com/colorado-springs-co/", "Colorado Springs"),
    ("https://www.grubhub.com/delivery/dc-washington", "Washington DC"),
    ("https://www.wayfair.com/bed-bath/sb0/cal-king-c1877158.html", "California King"),
    ("https://www.washingtonpost.com/nation/2026/11/30/quake-california-aftershocks/", "California grapples with aftershocks"),
])
def test_state_names_without_privacy_context_are_not_notices(url, text):
    assert score_state_link(url, text) <= 0


def test_real_state_notices_still_count():
    assert score_state_link("https://x.com/legal/california-privacy-notice", "California Notice at Collection") > 0
    assert score_state_link("https://x.com/privacy#washington", "Washington Residents") > 0
    assert score_state_link("https://x.com/ccpa", "CCPA") > 0


@pytest.mark.parametrize("url, text", [
    ("https://www.dropbox.com/privacy#manage-cookies", "California residents: manage cookies"),
    ("https://preferences.myfitnesspal.com", "Your US State Privacy Rights"),
    ("https://policy.pepsico.com/privacystats.htm", "CCPA Statistics"),
    ("https://www.tiktok.com/transparency/en-us/california-privacy-rights-2024", "California Privacy Rights"),
    ("https://www.dyson.com/us/Dyson_Group_Consumer_Health_Data_Privacy_Policy.pdf", "Washington Consumer Health Data"),
    ("https://us.roborock.com/pages/7.%20Appeal.%20You%20may%20appeal%20our%20refusal", "California Attorney General"),
])
def test_more_state_pages_that_are_not_notices(url, text):
    assert score_state_link(url, text) <= 0


@pytest.mark.parametrize("url, text", [
    ("https://www.krispykreme.com/legal/california-supply-chains-act", "California Supply Chains Act"),
    ("https://www.walgreens.com/topic/information/california_transparency_act.jsp", "California Transparency Act Disclosure"),
    ("https://www.nissanusa.com/california-lemon-law.html", "California Lemon Law Rights"),
    ("https://www.intuit.com/privacy/previous-privacy-statements/", "California privacy notice (previous)"),
    ("https://www.amtrak.com/regions/california", "California residents"),
])
def test_non_privacy_california_pages_are_not_notices(url, text):
    assert score_state_link(url, text) <= 0
