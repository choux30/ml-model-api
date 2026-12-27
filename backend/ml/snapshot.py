from app.contract import BASE, canonical
from app.main import snapshot
from ml.train import HOME


def export():
    d = snapshot()
    if (HOME / "benchmark.json").exists():
        import json

        d["benchmark"] = json.loads((HOME / "benchmark.json").read_text())
    (HOME / "console.json").write_bytes(canonical(d))
    evidence = BASE.parent / "docs/evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    if "benchmark" in d:
        (evidence / "benchmark.json").write_bytes(canonical(d["benchmark"]))
    for name in ["shadow", "drill", "monitor", "golden"]:
        (evidence / f"{name}.json").write_bytes(
            canonical(
                dict(
                    synthetic=True,
                    schema="FS-1",
                    corpus="GC-1",
                    data="DS-1",
                    policy="TP-1",
                    models=["v1", "v2"],
                    report=d[name],
                )
            )
        )
    for model in d["models"]:
        (evidence / (model["id"] + "-report.json")).write_bytes(canonical(model["manifest"]))


if __name__ == "__main__":
    export()
