import json

from evaluation.site import DOCS, build, captions


def test_public_demo_matches_recorded_decisions():
    data = build()
    assert data == json.loads((DOCS / "demo.json").read_text())
    assert len(data["policy"]) == 1024
    for case in data["samples"].values():
        for version in ("v1", "v2"):
            run = case[version]
            key = "".join(str(int(run["facts"][f])) for f in data["fields"])
            step = run["steps"][0]
            assert data["policy"][key] == [step["classification"], step["points"], step["action"]]
    assert (DOCS / "leadflow-demo.vtt").read_text() == captions()
