import json
import re
from dataclasses import fields

import pytest

from lineuplab import minutes, report, trials
from lineuplab.config import SETTINGS, WEB, Settings

DOCS = report.TARGET.parent


@pytest.fixture(scope="module")
def evidence():
    return json.loads((WEB / "data" / "evidence.json").read_text())


def test_documents_belong_to_the_evidence_of_the_app(evidence):
    assert report.TARGET.read_text(encoding="utf-8") == report.text(evidence)
    readme = report.README.read_text(encoding="utf-8")
    assert readme == report.filled(readme, evidence)


def test_numbers_in_the_running_text_are_up_to_date(evidence):
    model = json.loads((WEB / "data" / "league.json").read_text())["model"]
    r, habits, inside = model["returns"], evidence["habits"], evidence["intervals"]["inside"]
    shapes = {s["name"]: s for s in evidence["shapes"]}
    possessions = sum(a["possessions"] for a in evidence["audits"]) / 1e6
    exact = [100 * a["plus_minus_exact"] for a in evidence["audits"]]
    method, readme = (p.read_text(encoding="utf-8") for p in (DOCS / "METHOD.md", report.README))
    for words in (
        f"since 2015-16: {possessions:.1f} million possessions",
        f"equal in {min(exact):.0f}% to {max(exact):.1f}% of cases",
        f"net = O + D - {r['usage']:.2f} * (q(U) - average)",
        f"+ {r['first']:.2f} * (min(T, {r['enough']:.0f}) - average)",
        f"- {r['surplus']:.2f} * (max(O - {r['knee']:.0f}, 0) - average)",
        f"by about {-model['lead']:.2f} points per 100 at each end for every point",
        f"the {model['pace']:.0f} possessions of a game about {100 * model['kept']:.0f}% of the simple sum",
        f"spread around their forecasts by {model['margin_sd']:.1f}",
        f"* kept / {model['margin_sd']:.1f})",
        f"playoff minutes of {habits['runs']:,} playoff runs",
        f"{habits['spells']:,} times a player with {minutes.REGULAR} minutes or more in the game came on",
        f"stayed for {habits['spell']:.1f} minutes in the median",
        f"ended within {habits['spell_high']:.1f} minutes, a full quarter",
        f"About {100 * model['shape']['share']:.0f}% of real play this season",
        "About {:.0f}%, {:.0f}% and {:.0f}% of regular fives".format(*(100 * v for v in inside.values())),
    ):
        assert words in method, words
    assert "Shorter fives did about three points per 100 worse" in method
    assert round(shapes["short"]["net"]) == -3
    assert f"every possession since 2015, {possessions:.1f} million in all" in readme
    assert f"by about {-2 * model['lead']:.1f} points per 100 for every point it is ahead" in readme


def test_every_table_is_complete(evidence):
    for block in re.findall(r"(?:^\|.*\n)+", report.text(evidence), re.M):
        lines = block.splitlines()
        assert len(lines) > 2 and len({line.count("|") for line in lines}) == 1
        assert not re.search(r"nan|inf|None", block)


def test_links_between_documents_lead_somewhere():
    for page in [report.README, *DOCS.glob("*.md")]:
        for target in re.findall(r"\]\(([^)#]+)\)", page.read_text(encoding="utf-8")):
            assert target.startswith("http") or (page.parent / target).exists(), f"{page.name}: {target}"


def test_every_setting_has_been_varied_in_both_directions():
    for field in fields(Settings):
        tried = [changes[field.name] for changes in trials.TRIALS.values() if field.name in changes]
        usual = getattr(SETTINGS, field.name)
        assert min(tried) < usual < max(tried), field.name
