"""Offline tests for src/04_extract_llm.py: a fake client stands in for the API."""

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
spec = importlib.util.spec_from_file_location("llm", SRC / "04_extract_llm.py")
llm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(llm)

POLICY = ("We collect your email address and browsing history to process your orders. "
          "We share browsing history with advertising partners for targeted advertising. "
          "We use your email address to send you marketing.")


def fake_output():
    empty = {**{s: "N" for s in llm.STATES}, **{f"evidence_{s}": "" for s in llm.STATES}, "purposes": []}
    cats = {name: dict(empty) for name in llm.CATEGORY_NAMES}
    cats["Identifiers"] = {**empty, "collected": "Y", "evidence_collected": "We collect your email address",
                           "purposes": ["to process your orders", "to send you marketing"]}
    cats["Internet / network activity"] = {**empty, "collected": "Y", "shared": "Y",
                                           "evidence_collected": "browsing history to process your orders",
                                           "evidence_shared": "We sell browsing history to the highest bidder",  # not in text
                                           "purposes": ["to wibble the frobnicator"]}                          # not in the map
    flags = [{"flag": f, "value": "N", "evidence": ""} for f, _ in llm.FLAGS]
    return {"policy_scope": "brand", "purpose_linkage": "per_category", "blanket_purposes": [],
            "categories": [{"category": k, **v} for k, v in cats.items()], "flags": flags}


class FakeStream:
    def __init__(self, calls, kwargs):
        calls.append(kwargs)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return SimpleNamespace(stop_reason="end_turn", model="claude-opus-5-5", stop_details=None,
                               content=[SimpleNamespace(type="text", text=json.dumps(fake_output()))],
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=500))


class FakeClient:
    def __init__(self):
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=lambda **kw: FakeStream(self.calls, kw)))


def _env(tmp_path, monkeypatch):
    (tmp_path / "policies").mkdir()
    (tmp_path / "policies" / "acme.md").write_text(POLICY)
    pd.DataFrame([{"company": "Acme", "utility_tier": "Tier 1a", "doc_type": "policy", "quality": "ok",
                   "text_path": "policies/acme.md"}]).to_csv(tmp_path / "manifest.csv", index=False)
    for name, val in (("ROOT", tmp_path), ("MANIFEST_CSV", tmp_path / "manifest.csv"), ("RAW_DIR", tmp_path / "raw"),
                      ("CATEGORIES_CSV", tmp_path / "cats.csv"), ("COMPANIES_CSV", tmp_path / "comps.csv"),
                      ("UNMAPPED_CSV", tmp_path / "unmapped.csv")):
        monkeypatch.setattr(llm, name, val)


def test_schema_is_strict_and_compact():
    s = llm.output_schema()
    assert s["additionalProperties"] is False
    cat = s["properties"]["categories"]["items"]
    assert cat["properties"]["category"]["enum"] == llm.CATEGORY_NAMES
    assert cat["additionalProperties"] is False and set(cat["required"]) == set(cat["properties"])
    assert len(json.dumps(s)) < 3000      # one category shape, not 21 copies (API grammar-size limit)


def test_normalize_reports_missing_and_repeated():
    out = fake_output()
    out["categories"] = out["categories"][1:] + [out["categories"][2]]    # drop Identifiers, repeat one
    out["flags"] = out["flags"][1:]
    norm, problems = llm.normalize(out)
    assert norm["categories"]["Identifiers"]["collected"] == "unclear"
    assert "missing category: Identifiers" in problems and any(p.startswith("repeated") for p in problems)
    assert any(p.startswith("missing flag") for p in problems)


def test_request_shape(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    client = FakeClient()
    llm.run(["Acme"], "claude-opus-5-5", "high", refresh=False, client=client)
    kw = client.calls[0]
    assert kw["model"] == "claude-opus-5-5" and kw["output_config"]["effort"] == "high"
    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in kw["betas"]
    assert "<privacy_policy>" in kw["messages"][0]["content"] and POLICY in kw["messages"][0]["content"]
    assert "temperature" not in kw and "thinking" not in kw


def test_rows_buckets_quote_check_and_cache(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    client = FakeClient()
    comps = llm.run(["Acme"], "claude-opus-5-5", "high", refresh=False, client=client)
    cats = pd.read_csv(tmp_path / "cats.csv", keep_default_na=False).set_index("category")
    ids = cats.loc["Identifiers"]
    assert ids["purpose_deliver"] == "Y" and ids["purpose_monetize"] == "Y"        # buckets from purpose_map.csv
    net = cats.loc["Internet / network activity"]
    assert net["shared_evidence"].startswith("[QUOTE NOT FOUND IN TEXT]")
    assert comps.iloc[0]["quotes_not_found"] == 1 and comps.iloc[0]["quotes_checked"] == 3
    assert list(pd.read_csv(tmp_path / "unmapped.csv")["phrase"]) == ["to wibble the frobnicator"]
    assert cats.loc["Genetic data", "collected"] == "N"

    llm.run(["Acme"], "claude-opus-5-5", "high", refresh=False, client=client)   # cached: no second call
    assert len(client.calls) == 1
    llm.run(["Acme"], "claude-opus-5-5", "medium", refresh=False, client=client) # different effort: called again
    assert len(client.calls) == 2


def test_quote_found_tolerates_whitespace_and_ellipsis():
    text = llm._norm("We may share your  precise\nlocation with partners for targeted advertising.")
    assert llm.quote_found("share your precise location ... for targeted advertising", text)
    assert not llm.quote_found("we sell your precise location", text)


def test_models_keep_separate_outputs_and_haiku_has_no_fallback(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    monkeypatch.setattr(llm, "CATEGORIES_CSV", tmp_path / "extracted_llm_categories.csv")
    monkeypatch.setattr(llm, "COMPANIES_CSV", tmp_path / "extracted_llm_companies.csv")
    monkeypatch.setattr(llm, "UNMAPPED_CSV", tmp_path / "extracted_llm_unmapped_purposes.csv")
    client = FakeClient()
    llm.run(["Acme"], "claude-opus-5-5", "high", refresh=False, client=client)
    llm.run(["Acme"], "claude-haiku-5-5", "high", refresh=False, client=client)
    assert "fallbacks" in client.calls[0] and "fallbacks" not in client.calls[1] and "betas" not in client.calls[1]
    assert (tmp_path / "extracted_llm_categories.csv").exists() and (tmp_path / "extracted_llm_haiku_categories.csv").exists()
    assert (tmp_path / "raw" / "claude-opus-5-5" / "acme.json").exists()
    assert (tmp_path / "raw" / "claude-haiku-5-5" / "acme.json").exists()


def test_sold_or_shared_derived(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    llm.run(["Acme"], "claude-opus-5-5", "high", refresh=False, client=FakeClient())
    cats = pd.read_csv(tmp_path / "cats.csv", keep_default_na=False).set_index("category")
    assert cats.loc["Internet / network activity", "sold_or_shared"] == "Y"     # shared = Y
    assert cats.loc["Identifiers", "sold_or_shared"] == "N"
