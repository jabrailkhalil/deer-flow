"""Use the original files as saved. Only the extension's own code runs."""
import json
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from show12 import ThreadingHTTPServer,Page

shots=Path("shots")
shots.mkdir(exist_ok=True)
states=json.loads(Path("lab12/study12.json").read_bytes())["states"]
examples=json.loads(Path("lab12/selection.json").read_bytes())
with ThreadingHTTPServer(("127.0.0.1",0),Page) as server,sync_playwright() as pw:
 Thread(target=server.serve_forever,daemon=True).start()
 url="http://127.0.0.1:"+str(server.server_port)+"/"
 browser=pw.chromium.launch()
 for width,height in [(1280,950),(390,880),(316,660)]:
    page=browser.new_page(viewport={"width":width,"height":height},locale="ru-RU")
    faults=[]
    def intercept(route):
        if route.request.method!="GET" or not route.request.url.startswith(url):
            faults.append(route.request.method)
            route.abort()
        else:route.continue_()
    page.route("**/*",intercept)
    page.on("pageerror",lambda e:faults.append(str(e)))
    page.on("console",lambda msg:faults.append(msg.text) if msg.type=="error" else None)
    page.goto(url+"#trace")
    card=page.locator("#evidence")
    def check(key):
        expect(card).to_have_attribute("data-example",key,timeout=5000)
        expect(card).to_have_attribute("data-state",states[key]["state"])
        expect(page.locator("#alert")).to_be_hidden()
        assert not faults, faults
    def snap(tag):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),(width,tag)
        page.screenshot(path=shots/f"{tag}-{width}.png",full_page=True)
    check("season21")
    expect(card.locator(".bars button")).to_have_count(2)
    expect(card.locator(".matrix .key")).to_have_text("83")
    expect(card.locator(".calc")).to_contain_text("83 / 131")
    expect(card.locator(".years a")).to_have_count(3)
    snap("season")
    card.locator(".score").nth(4).click()
    expect(card.locator(".calc")).to_contain_text("83 / 123")
    card.locator(".score").nth(5).click()
    expect(card.locator(".calc")).to_contain_text("2 × 83")
    card.locator(".years a").nth(0).click()
    check("season20")
    page.locator("#cases").get_by_text("Ирисы").click()
    check("iris")
    expect(card.locator(".matrix b")).to_have_count(9)
    expect(card.locator(".bars button")).to_have_count(6)
    page.locator("#math").click()
    expect(page.locator("#values tr")).to_have_count(6)
    expect(page.locator("#values")).to_contain_text("0.900000")
    snap("iris")
    card.locator(".bars button").nth(2).click()
    expect(page.locator("#c24.chosen")).to_contain_text("precision_score")
    page.locator("#source summary").click()
    page.locator("#cases").get_by_text("Две модели").click()
    check("models")
    expect(card.locator(".years")).to_contain_text("y_pred_dt")
    snap("models")
    page.locator("#evidence .action").click()
    panel=page.locator("[data-single-review=ready]")
    expect(panel).to_be_visible(timeout=12000)
    expect(panel.locator("[data-operand-warning=different]").first).to_be_visible()
    snap("plugin")
    page.locator("#back").click()
    check("models")
    page.locator("#cases").get_by_text("Старый прогноз").click()
    check("reuse")
    expect(card.locator(".years")).to_contain_text("y5_pred")
    page.locator("#cases").get_by_text("Пример в тексте").click()
    check("digits")
    card.locator(".score").nth(1).click()
    expect(card.locator(".calc")).to_contain_text("56 / 57")
    expect(card.locator(".matrix b")).to_have_count(100)
    snap("digits")
    page.locator("nav a[href='#audit']").click()
    expect(page.locator("#auditList .item")).to_have_count(7)
    page.locator("#filters button").nth(1).click()
    expect(page.locator("#auditList .item")).to_have_count(3)
    page.locator("nav a[href='#study']").click()
    expect(page.locator("#stats")).to_contain_text("Первая выборка")
    expect(page.locator("#long .item")).to_have_count(len(examples["lessons"]))
    snap("study")
    if width==1280:
        for e in examples['notes']+examples['lessons']:
            page.goto(url+"#trace/"+e['id'])
            check(e['id'])
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),e['id']
        for k,query,txt in [
            ("season21","[data-caption-warning]","2020"),
            ("digits","[data-caption-warning]","example"),
            ("week","[data-auto-link]","AUC"),
            ("direction","[data-caption-warning]","ground truth"),
            ("reuse","[data-operand-warning=prior]","y5_pred"),
        ]:
            page.goto(url+"#trace/"+k)
            check(k)
            card.locator(".action").click()
            expect(panel).to_be_visible(timeout=12000)
            expect(panel.locator(query).filter(has_text=txt).first).to_be_visible(timeout=10000)
            page.locator("#back").click()
            check(k)
    assert not faults, faults
    print(width,"passed, no external requests")
    page.close()
 browser.close()
