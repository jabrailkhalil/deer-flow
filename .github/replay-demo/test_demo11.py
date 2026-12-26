"""Use the original files as saved. Only the extension's own code runs."""
import json
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from show11 import ThreadingHTTPServer,Page

shots=Path("shots")
shots.mkdir(exist_ok=True)
states=json.loads(Path("lab11/study11.json").read_bytes())["states"]
examples=json.loads(Path("lab11/selection.json").read_bytes())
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
    check("set02-31-28-44")
    expect(card.locator(".bars button")).to_have_count(17)
    expect(card.locator(".matrix .key")).to_have_text("8")
    expect(card.locator(".focus")).to_have_text("0.00")
    snap("rounding")
    page.locator("#math").click()
    expect(page.locator("#values tr")).to_have_count(4)
    expect(page.locator("#values")).to_contain_text("0.003")
    card.locator(".bars button").nth(11).click()
    expect(page.locator("#c39.chosen")).to_contain_text("recall_score")
    page.locator("#source summary").click()
    page.locator("#cases").get_by_text("Два класса").click()
    check("set10-56-29-45")
    expect(card).to_contain_text("нет отдельной строки")
    page.locator("#cases").get_by_text("Формулы").click()
    check("set07-32-99-111")
    snap("formulas")
    page.locator("#cases").get_by_text("Тепловая карта").click()
    check("set02-2-16-25")
    page.locator("#evidence .action").click()
    panel=page.locator("[data-single-review=ready]")
    expect(panel).to_be_visible(timeout=12000)
    expect(panel.locator("[data-auto-link=bridge]")).to_have_count(1)
    expect(panel).to_contain_text("intermediate calculations")
    snap("live")
    page.locator("#back").click()
    check("set02-2-16-25")
    page.locator("#cases").get_by_text("Смена модели").click()
    check("set02-20-21-32")
    expect(card).to_contain_text("Связь отклонена")
    snap("changed")
    page.locator("#cases").get_by_text("Нет порядка").click()
    check("mixed-22-33-34")
    page.locator("#evidence .action").click()
    expect(panel.locator("[data-order-issue=missing]").first).to_be_visible(timeout=12000)
    snap("manual")
    page.locator("nav a[href='#audit']").click()
    expect(page.locator("#auditList .item")).to_have_count(26)
    page.locator("#filters button").nth(2).click()
    expect(page.locator("#auditList .item")).to_have_count(3)
    snap("review")
    page.locator("nav a[href='#study']").click()
    expect(page.locator("#stats")).to_contain_text("47")
    snap("study")
    if width==1280:
        page.locator("#longlist summary").click()
        expect(page.locator("#long .item")).to_have_count(20)
        for e in examples['notes']+examples['lessons']:
            page.goto(url+"#trace/"+e['id'])
            check(e['id'])
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),e['id']
        # A second reader-only review of the uncertain execution case.
        page.goto(url+"#own/printed-54-31-32")
        expect(panel.locator("[data-order-issue=missing]").first).to_be_visible(timeout=12000)
        expect(panel.locator("[data-auto-link=same]")).to_have_count(4)
        expect(panel.locator("[data-action=check-selected]")).to_be_disabled()
        snap("manual-plus")
    assert not faults, faults
    print(width,"passed, no external requests")
    page.close()
 browser.close()
