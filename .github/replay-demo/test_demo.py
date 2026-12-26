"""Exercise the demo with real saved notebook outputs, without running a kernel."""
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from show9 import ThreadingHTTPServer,Page

shots=Path("shots")
shots.mkdir(exist_ok=True)
with ThreadingHTTPServer(("127.0.0.1",0),Page) as server,sync_playwright() as pw:
    Thread(target=server.serve_forever,daemon=True).start()
    url="http://127.0.0.1:"+str(server.server_port)+"/"
    b=pw.chromium.launch()
    for width,height in [(1280,920),(390,880),(316,660)]:
        page=b.new_page(viewport={"width":width,"height":height},locale="ru-RU")
        faults=[]
        def intercept(route):
            if route.request.method!="GET" or not route.request.url.startswith(url):
                faults.append(route.request.method)
                route.abort()
            else:route.continue_()
        page.route("**/*",intercept)
        page.on("pageerror",lambda e:faults.append(str(e)))
        page.goto(url+"#links")
        pick=lambda text:page.get_by_text(text,exact=True)
        proof=page.locator("#proof")
        def snap(tag):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            assert proof.evaluate("e=> e.scrollWidth <= e.clientWidth+1")
            page.screenshot(full_page=True,path=shots/f"{tag}-{width}.png")
        expect(pick("20 → 22")).to_be_visible()
        expect(pick("21 → 23")).to_be_visible()
        snap("pairs")
        pick("Подменить прогноз").click()
        expect(pick("Нет связи")).to_be_visible()
        expect(pick("21 → 23")).to_be_visible()
        snap("changed")
        pick("Вернуть оригинал").click()
        pick("Открыть в Replay →").click()
        expect(pick("Table pairs checked · 2")).to_be_visible()
        expect(pick("139 / 192")).to_be_visible()
        expect(pick("143 / 192")).to_be_visible()
        pick("← К связям").click()
        for title,signal in [("Ложное совпадение","Нет связи"),("Общий источник","10 → 11"),("Сначала отчёт","29 → 27"),("Округление","35 → 36")]:
            pick(title).click()
            expect(proof.get_by_text(signal,exact=True)).to_be_visible()
            if title=="Ложное совпадение":snap("negative")
        pick("Как проверяли ложные связи и пропуски").click()
        expect(pick("Все новые · 480")).to_be_visible()
        assert not faults, faults
        print(width,"five projects, variable substitution and extension navigation passed")
        page.close()
    b.close()
    server.shutdown()
