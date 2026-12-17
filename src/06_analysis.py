"""Stage 6: how much data do everyday products say they collect, compared with online services?

Reads data/collection_metrics.csv (stage 5) and data/companies_urls_500.csv (sector, partial exemptions) and
writes:

  data/analysis/tier_summary.csv        medians (with bootstrap 95% CIs) per tier, every measure
  data/analysis/tier_models.csv         regression of each measure on tier, controlling for policy length
  data/analysis/category_by_tier.csv    share of companies whose policy lists each CCPA category as collected, per tier, with a
                                        chi-square test per category (Benjamini-Hochberg adjusted)
  data/analysis/outliers.csv            companies listing far more (or fewer) items than their policy length predicts
  figures/tier_effects.png              tier differences after controlling for length, under both item measures
  figures/items_vs_length.png           items against policy length, one panel per tier
  figures/category_heatmap.png          share of companies listing each category as collected, per tier

Everything describes what policies *say* companies collect or may collect, not what they collect.

Item counts are analysed two ways (METHODOLOGY.md §5a): `items` counts every data item a company names,
including examples it chose for a CCPA category; `items_strict` counts only items named in a direct statement.
Results are reported under both, so a conclusion that holds under one but not the other is visible.

Models: ordinary least squares with heteroskedasticity-robust (HC3) standard errors,
    measure ~ tier + log(words) + has_state_notice + partly_exempt,
Tier 1a (offline products and food) is the reference. A Poisson model gives the same comparison as a
robustness check. Companies that are partly exempt under GLBA/HIPAA are also dropped in a sensitivity run.

A further sensitivity run counts the items stage 5 leaves out as legal lists (California's protected-classes list,
the sensitive-information definition and similar text pasted from a law; kind `legal_list` in
data/collection_items.csv), to check that the legal-list rule doesn't drive the tier comparison.
"""

import argparse
from pathlib import Path

import matplotlib
import matplotlib.ticker
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.multitest import multipletests

ROOT = Path(__file__).resolve().parent.parent
METRICS_CSV = ROOT / "data" / "collection_metrics.csv"
URLS_CSV = ROOT / "data" / "companies_urls_500.csv"
ITEMS_CSV = ROOT / "data" / "collection_items.csv"      # item-level hits from stage 5 (quotes policy text; not in git)
OUT = ROOT / "data" / "analysis"
FIG = ROOT / "figures"
SEED = 20261203

TIERS = ["Tier 1a", "Tier 1b", "Tier 2", "Tier 3"]
TIER_NAMES = {"Tier 1a": "1a Offline Products & Food", "Tier 1b": "1b Connected Devices",
              "Tier 2": "2 Retail & Services", "Tier 3": "3 Online Services"}
SMALL_WORDS = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to", "vs."}


def title_case(label: str) -> str:
    """Chart labels in title case: "Account log-in and password" -> "Account Log-In and Password"."""
    def cap(word, first):
        if word.lower() in SMALL_WORDS and not first:
            return word.lower()
        return "-".join(part[:1].upper() + part[1:] for part in word.split("-"))
    return " ".join(cap(w, i == 0) for i, w in enumerate(label.split(" ")))
MEASURES = ["breadth", "sensitive_breadth", "items", "items_strict", "sensitive_items", "sensitive_items_strict"]

# Reference palette (dataviz skill, light mode).
SURFACE, INK, INK_2, INK_MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1"
SERIES = ["#2a78d6", "#eb6834"]                       # categorical slots 1-2
SEQUENTIAL = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]


def load(metrics_csv: Path = METRICS_CSV, urls_csv: Path = URLS_CSV) -> pd.DataFrame:
    m = pd.read_csv(metrics_csv)
    u = pd.read_csv(urls_csv, keep_default_na=False)[["company", "sub_sector", "regulated_exemption"]]
    d = m.merge(u, on="company", how="left")
    d["log_words"] = np.log(d["words"])
    d["partly_exempt"] = (d["regulated_exemption"] == "partial").astype(int)
    d["has_state_notice"] = d["has_state_notice"].astype(int)
    d["tier"] = pd.Categorical(d["utility_tier"], categories=TIERS)
    return d


def median_ci(x: pd.Series, n_boot: int = 2000, seed: int = SEED) -> tuple[float, float, float]:
    """Median with a percentile bootstrap 95% interval."""
    x = x.dropna().to_numpy()
    rng = np.random.default_rng(seed)
    boots = np.median(rng.choice(x, size=(n_boot, len(x)), replace=True), axis=1)
    return float(np.median(x)), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


# Tier 1a is "the main product doesn't connect to the internet"; these sub-sectors also sell some connected models
# (Keurig, KitchenAid, Whirlpool), so tier 1a is also compared without them.
BORDERLINE_1A = ["Smart Kitchen", "Personal Care IoT", "Smart Audio", "Connected Fitness", "Home Appliances"]


def borderline(d: pd.DataFrame) -> pd.Series:
    return (d["utility_tier"] == "Tier 1a") & d["sub_sector"].isin(BORDERLINE_1A)


def tier_summary(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for tier in TIERS:
        g = d[d["tier"] == tier]
        row = {"tier": tier, "n": len(g), "median_words": float(g["words"].median())}
        for m in MEASURES:
            med, lo, hi = median_ci(g[m])
            row |= {f"{m}_median": med, f"{m}_ci_low": lo, f"{m}_ci_high": hi}
        rows.append(row)
    return pd.DataFrame(rows)


FORMULA = "{y} ~ C(tier, Treatment('Tier 1a')) + log_words + has_state_notice + partly_exempt"


def tier_models(d: pd.DataFrame, sample: str = "all", measures: list[str] = MEASURES) -> pd.DataFrame:
    """Tier effects (vs Tier 1a) for every measure, OLS with HC3 errors, plus a Poisson check and a joint
    test that all tier effects are zero."""
    rows = []
    for y in measures:
        formula = FORMULA.format(y=y)
        if d["partly_exempt"].nunique() == 1:           # the sensitivity run without partly exempt companies
            formula = formula.replace(" + partly_exempt", "")
        ols = smf.ols(formula, d).fit(cov_type="HC3")
        pois = smf.poisson(formula, d).fit(disp=0, cov_type="HC0")
        names = [c for c in ols.params.index if c.startswith("C(tier")]
        R = np.zeros((len(names), len(ols.params)))
        for i, n in enumerate(names):
            R[i, list(ols.params.index).index(n)] = 1
        joint = ols.wald_test(R, scalar=True)
        for n in names:
            tier = n.split("[T.")[1].rstrip("]")
            lo, hi = ols.conf_int().loc[n]
            rows.append({"sample": sample, "measure": y, "tier": tier, "difference_vs_1a": ols.params[n],
                         "ci_low": lo, "ci_high": hi, "p": ols.pvalues[n],
                         "poisson_ratio": float(np.exp(pois.params[n])), "poisson_p": pois.pvalues[n],
                         "joint_tier_p": float(joint.pvalue), "log_words_coef": ols.params["log_words"],
                         "r2": ols.rsquared, "n": int(ols.nobs)})
    return pd.DataFrame(rows)


LEGAL_MEASURES = ["items", "sensitive_items"]


def with_legal_lists(d: pd.DataFrame, hits: pd.DataFrame) -> pd.DataFrame:
    """`items` and `sensitive_items` with the items left out as legal lists added back. Stage 5 records a legal_list
    hit only for an item the company doesn't otherwise name, so adding them never counts an item twice."""
    from policy_text import SENSITIVE
    legal = hits[hits["kind"] == "legal_list"]
    extra = legal.groupby("company").size()
    extra_sensitive = legal[legal["category"].isin(SENSITIVE)].groupby("company").size()
    out = d.copy()
    out["items"] = out["items"] + out["company"].map(extra).fillna(0).astype(int)
    out["sensitive_items"] = out["sensitive_items"] + out["company"].map(extra_sensitive).fillna(0).astype(int)
    return out


def category_by_tier(d: pd.DataFrame) -> pd.DataFrame:
    cats = [c for c in d.columns if c.startswith("cat_")]
    rows = []
    for c in cats:
        table = pd.crosstab(d["tier"], d[c].astype(bool)).reindex(columns=[False, True], fill_value=0)
        p = stats.chi2_contingency(table)[1] if table[True].sum() and table[False].sum() else 1.0
        share = d.groupby("tier", observed=False)[c].mean()
        rows.append({"category": c[4:], **{t: float(share[t]) for t in TIERS}, "overall": float(d[c].mean()), "p": p})
    out = pd.DataFrame(rows)
    out["p_adjusted"] = multipletests(out["p"], method="fdr_bh")[1]
    return out.sort_values("overall", ascending=False)


def outliers(d: pd.DataFrame, top: int = 10) -> pd.DataFrame:
    """Companies whose item count is furthest from what policy length (and a state notice) predict."""
    rows = []
    for y in ["items", "items_strict"]:
        fit = smf.ols(f"{y} ~ log_words + has_state_notice", d).fit()
        r = d.assign(predicted=fit.fittedvalues.round(1), residual=fit.resid.round(1))
        picks = [("above, all tiers", r.nlargest(top, "residual")),
                 ("above, everyday products (1a/1b)", r[r["tier"].isin(["Tier 1a", "Tier 1b"])].nlargest(top, "residual")),
                 ("below, all tiers", r.nsmallest(top, "residual"))]
        for label, g in picks:
            for x in g.itertuples():
                rows.append({"measure": y, "group": label, "company": x.company, "tier": x.utility_tier,
                             "sub_sector": x.sub_sector, "items": getattr(x, y), "words": x.words,
                             "predicted": x.predicted, "residual": x.residual})
    return pd.DataFrame(rows)


# --- figures -------------------------------------------------------------------------------------

def _style(ax):
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def plot_tier_effects(models: pd.DataFrame, path: Path) -> None:
    """Difference from Tier 1a in items named, after controlling for length; both item measures."""
    m = models[(models["sample"] == "all") & models["measure"].isin(["items", "items_strict"])]
    tiers = ["Tier 1b", "Tier 2", "Tier 3"]
    fig, ax = plt.subplots(figsize=(7.5, 3.6), facecolor=SURFACE)
    _style(ax)
    labels = {"items": "All Items Listed", "items_strict": "Direct Statements Only"}
    for k, (measure, color) in enumerate(zip(["items", "items_strict"], SERIES)):
        g = m[m["measure"] == measure].set_index("tier").loc[tiers]
        ys = np.arange(len(tiers)) + (k - 0.5) * 0.28
        ax.hlines(ys, g["ci_low"], g["ci_high"], color=color, linewidth=2)
        ax.scatter(g["difference_vs_1a"], ys, s=60, color=color, edgecolor=SURFACE, linewidth=2, zorder=3,
                   label=labels[measure])
    ax.axvline(0, color=INK_MUTED, linewidth=1)
    ax.set_yticks(range(len(tiers)), [TIER_NAMES[t] for t in tiers], color=INK)
    ax.invert_yaxis()
    ax.set_xlabel("Kinds of Data Listed as Collected: Difference vs. Tier 1a (Offline Products & Food), 95% CI", color=INK_2, fontsize=9)
    ax.set_title("Controlling for Length, Each Tier Lists About as Much Data as Tier 1a",
                 loc="left", color=INK, fontsize=11, pad=26)
    ax.legend(frameon=False, fontsize=9, labelcolor=INK_2, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2,
              borderaxespad=0.2, handletextpad=0.3, columnspacing=1.2)
    fig.tight_layout()
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


def plot_items_vs_length(d: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, 4, figsize=(11, 3.3), sharex=True, sharey=True, facecolor=SURFACE)
    fit = smf.ols("items ~ log_words", d).fit()
    xs = np.linspace(d["log_words"].min(), d["log_words"].max(), 50)
    for ax, tier in zip(axes, TIERS):
        _style(ax)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        g = d[d["tier"] == tier]
        ax.scatter(g["words"], g["items"], s=14, color=SERIES[0], alpha=0.55, linewidth=0)
        ax.plot(np.exp(xs), fit.params["Intercept"] + fit.params["log_words"] * xs, color=INK_MUTED, linewidth=1.5)
        ax.set_xscale("log")
        ax.xaxis.set_major_locator(matplotlib.ticker.FixedLocator([1000, 3000, 10000, 30000]))
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1000:g}k"))
        ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.set_title(TIER_NAMES[tier], loc="left", color=INK, fontsize=9.5)
        ax.set_xlabel("Policy Length (Words, Log Scale)", color=INK_2, fontsize=8.5)
    axes[0].set_ylabel("Kinds of Data Listed as Collected", color=INK_2, fontsize=9)
    fig.suptitle("Longer Policies List More Kinds of Data as Collected, in Every Tier (Gray Line: All Companies)", x=0.01, ha="left",
                 color=INK, fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


def plot_category_heatmap(cats: pd.DataFrame, path: Path) -> None:
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("blue", SEQUENTIAL)
    values = cats[TIERS].to_numpy() * 100
    fig, ax = plt.subplots(figsize=(7.2, 8.2), facecolor=SURFACE)
    ax.set_facecolor(SURFACE)
    im = ax.imshow(values, cmap=cmap, vmin=0, vmax=100, aspect="auto")
    # 2px surface gap between cells
    ax.set_xticks(np.arange(-0.5, len(TIERS)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(cats)), minor=True)
    ax.grid(which="minor", color=SURFACE, linewidth=2)
    ax.tick_params(which="minor", length=0)
    heads = ["1a\nOffline Products\n& Food", "1b\nConnected\nDevices", "2\nRetail &\nServices", "3\nOnline\nServices"]
    ax.set_xticks(range(len(TIERS)), heads, color=INK, fontsize=8.5)
    ax.xaxis.tick_top()
    labels = [f"{title_case(c)}{' *' if p < 0.05 else ''}" for c, p in zip(cats["category"], cats["p_adjusted"])]
    ax.set_yticks(range(len(cats)), labels, color=INK, fontsize=8.5)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            v = values[i, j]
            ax.text(j, i, f"{v:.0f}%", ha="center", va="center", fontsize=8, color=INK if v < 55 else SURFACE)
    ax.set_title("Share of Companies Whose Policy Lists Each Data Category\n"
                 "* Tiers differ (chi-square, Benjamini-Hochberg adjusted p < 0.05)",
                 loc="left", color=INK, fontsize=10, pad=48)
    fig.tight_layout()
    fig.savefig(path, dpi=200, facecolor=SURFACE)
    plt.close(fig)


def main() -> None:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(exist_ok=True)
    d = load()
    summary = tier_summary(d)
    models = pd.concat([tier_models(d), tier_models(d[d["partly_exempt"] == 0], sample="excluding partly exempt"),
                        tier_models(d[~borderline(d)], sample="tier 1a without borderline connected brands")])
    legal = None
    if ITEMS_CSV.exists():
        legal = with_legal_lists(d, pd.read_csv(ITEMS_CSV, usecols=["company", "category", "kind"]))
        models = pd.concat([models, tier_models(legal, sample="counting legal-list items", measures=LEGAL_MEASURES)])
    else:
        print(f"{ITEMS_CSV.relative_to(ROOT)} not found (run stage 5): skipping the legal-list sensitivity run.")
    cats = category_by_tier(d)
    outs = outliers(d)
    summary.to_csv(OUT / "tier_summary.csv", index=False)
    models.to_csv(OUT / "tier_models.csv", index=False)
    cats.to_csv(OUT / "category_by_tier.csv", index=False)
    outs.to_csv(OUT / "outliers.csv", index=False)
    plot_tier_effects(models, FIG / "tier_effects.png")
    plot_items_vs_length(d, FIG / "items_vs_length.png")
    plot_category_heatmap(cats, FIG / "category_heatmap.png")

    pd.set_option("display.width", 200)
    print(f"{len(d)} companies. Medians per tier:")
    print(summary[["tier", "n", "median_words"] + [f"{m}_median" for m in MEASURES]].to_string(index=False))
    print("\nDifference vs Tier 1a after controlling for length (OLS, HC3):")
    show = models[models["sample"] == "all"][["measure", "tier", "difference_vs_1a", "ci_low", "ci_high", "p", "joint_tier_p"]]
    print(show.round(3).to_string(index=False))
    if legal is not None:
        added = int((legal["items"] - d["items"]).sum())
        print(f"\nCounting legal-list items ({added} items added across {int((legal['items'] > d['items']).sum())} companies):")
        show = models[models["sample"].isin(["all", "counting legal-list items"]) & models["measure"].isin(LEGAL_MEASURES)]
        print(show[["sample", "measure", "tier", "difference_vs_1a", "ci_low", "ci_high", "p", "joint_tier_p"]]
              .round(3).to_string(index=False))
    print(f"\nWrote {OUT.relative_to(ROOT)}/ and figures/.")


if __name__ == "__main__":
    main()
