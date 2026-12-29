import json
import os
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT.parent / "docs/evidence"
url = os.environ.get("CONSOLE_URL", (ROOT / "dist/Caliber.html").as_uri())
results = {}
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROME_BIN"), args=["--disable-gpu"])
    page = browser.new_page(viewport={"width": 1440, "height": 1050})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(url)
    page.set_default_timeout(15000)
    page.get_by_role("heading", name="Model registry").wait_for()
    page.get_by_role("button", name="Model card v1").wait_for()
    page.add_script_tag(path=str(ROOT / "node_modules/axe-core/axe.min.js"))

    def check(name):
        page.wait_for_timeout(500)
        violations = page.evaluate(
            "async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})).violations.map(v=>[v.id,v.nodes.map(n=>n.target)])"
        )
        results[name] = violations
        print(name, violations, flush=True)
        assert not page.get_by_role("button", name="Deny").count()
        assert not page.get_by_role("button", name="Approve").count()
        if name in ["registry", "model-card", "shadow", "monitoring", "abstention", "rollback"]:
            page.screenshot(path=EVIDENCE / (name + ".png"), full_page=True)

    def button(name):
        target = page.get_by_role("button", name=name, exact=True)
        try:
            target.press("Enter")
        except PlaywrightTimeoutError:
            page.wait_for_timeout(500)
            target.press("Enter")

    check("registry")
    page.get_by_label("Challenger calibration").select_option("raw")
    page.locator("summary").first.press("Enter")
    assert page.get_by_text("Mean estimate").count() == 2
    button("Model card v1")
    assert "Leakage prevented" in page.inner_text("body")
    check("model-card")
    button("Prediction explorer")
    button("Score packet")
    try:
        page.get_by_text("Largest contributions").wait_for(timeout=5000)
    except PlaywrightTimeoutError:
        button("Score packet")
        page.get_by_text("Largest contributions").wait_for()
    check("explorer")
    page.get_by_label("Scenario").select_option(label="Out of distribution")
    button("Score packet")
    try:
        page.get_by_text("No score").wait_for(timeout=5000)
    except PlaywrightTimeoutError:
        button("Score packet")
        page.get_by_text("No score").wait_for()
    for t in ["Unseen intake channel", "Page count outside", "older than 24 hours"]:
        assert t in page.inner_text("body")
    check("abstention")
    button("Shadow report")
    assert "Promotion blocked" in page.inner_text("body")
    check("shadow")
    button("Monitoring")
    check("monitoring")
    page.get_by_label("Comparison").select_option("12")
    assert "Investigate" not in page.inner_text("body")
    button("Threshold simulator")
    page.locator("input").first.press("ArrowRight")
    if "36%" not in page.inner_text("body"):
        page.wait_for_timeout(500)
        if "36%" not in page.inner_text("body"):
            page.locator("input").first.press("ArrowRight")
    assert "36%" in page.inner_text("body")
    check("simulator")
    button("Evaluation")
    check("evaluation")
    button("Audit log")
    check("audit")
    button("View rollback drill")
    assert "Restored v1" in page.inner_text("body")
    check("rollback")
    button("Model registry")
    page.set_viewport_size({"width": 390, "height": 844})
    for label in [
        "Model registry",
        "Prediction explorer",
        "Shadow report",
        "Monitoring",
        "Threshold simulator",
        "Evaluation",
        "Audit log",
    ]:
        for _ in range(3):
            button("Navigation")
            try:
                page.get_by_role("button", name=label, exact=True).wait_for(
                    state="visible", timeout=2000
                )
                break
            except PlaywrightTimeoutError:
                continue
        button(label)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), label
        if label == "Prediction explorer":
            page.screenshot(path=EVIDENCE / "mobile.png", full_page=True)
    assert not errors, errors
    (EVIDENCE / "axe.json").write_text(json.dumps(results, indent=2))
    assert not any(results.values())
