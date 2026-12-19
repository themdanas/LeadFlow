import json
from collections import Counter

from app.extraction import Extraction
from app.prompts import PROMPTS
from evaluation.capture import MODEL, ROOT
from evaluation.run import evaluate, report
from policy import Facts, decide


def test_coverage_and_labelled_policy():
    cases = json.loads((ROOT / "cases.json").read_text())
    assert len({r[0] for r in cases}) == len(cases) >= 30
    assert Counter(r[0][0] for r in cases) >= Counter(H=5, W=5, C=5, I=5, D=3, A=4, N=3)
    for key, source, message, flags, tier, action, values in cases:
        assert source in ("instagram", "website")
        assert all(v in message for v in values.values())
        assert all(message not in prompt for prompt in PROMPTS.values())
        baseline = decide(Facts(**dict.fromkeys(flags.split(), True)))
        assert (baseline["tier"], baseline["action"]) == (tier, action), key


def test_metrics_and_cross_channel_replay():
    case = ["D3", "instagram", "Please quote for a new website", "need fit intent",
            "Warm", "follow_up", {}]
    empty = dict.fromkeys(Extraction.model_fields)
    base = dict(model=MODEL, attempts=1, error=None, ms=25, tokens=[[100, 50]])
    records = {
        "D3-v1": dict(base, output=empty),
        "D3-v2": dict(base, output=dict(empty, business_need="new website",
                      service_relevance="website", buying_intent="Please quote")),
    }
    results = evaluate([case], records)
    assert results["v1"]["metrics"]["matrix"]["Warm"]["Cold"] == 1
    assert results["v1"]["metrics"]["routing"] == 0
    assert results["v1"]["metrics"]["classes"]["Hot"]["recall"] is None
    assert results["v2"]["metrics"]["mean_usd"] == 0.00028
    assert results["v2"]["metrics"]["accuracy"] == 1
    assert results["v2"]["rows"][0]["duplicate"] == {
        "leads": 1, "events": 2, "qualifications": 2, "sent": 1, "passed": True}
    assert "expected Warm / follow_up, got Cold / park" in report(results)


def test_prompt_pack_matches_executable_contract():
    from app.schemas import InstagramPayload, LeadInput, WebsitePayload

    pack = ROOT.parent / "docs" / "prompts"
    for version, prompt in PROMPTS.items():
        assert (pack / f"{version}.txt").read_text() == prompt
    for name, model in [("instagram", InstagramPayload), ("website", WebsitePayload),
                        ("lead", LeadInput), ("extraction", Extraction)]:
        assert json.loads((pack / f"{name}.v1.json").read_text()) == model.model_json_schema()


def test_saved_report_replays_without_network():
    import hashlib

    cases = (ROOT / "cases.json").read_bytes()
    run = json.loads((ROOT / "live.json").read_text())
    assert run["inputs"] == hashlib.sha256(cases + json.dumps(PROMPTS).encode()).hexdigest()
    saved = json.loads((ROOT / "results.json").read_text())
    assert report(saved) == (ROOT / "report.md").read_text()
    replay = evaluate(json.loads(cases), run["responses"])
    for version in PROMPTS:
        for result in (saved, replay):
            result[version]["metrics"].pop("mean_local_ms")
            for row in result[version]["rows"]:
                row.pop("local_ms")
    assert saved == replay
