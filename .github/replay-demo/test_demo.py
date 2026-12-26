"""Exercise the demo with real saved notebook outputs, without running a kernel."""
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from show10 import ThreadingHTTPServer,Page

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
        page.goto(url+"#trace")
        pick=lambda text:page.locator("#trace").get_by_text(text,exact=True)
        proof=page.locator("#tr-proof")
        def snap(tag):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            assert proof.evaluate("e=> e.scrollWidth <= e.clientWidth+1")
            page.screenshot(full_page=True,path=shots/f"{tag}-{width}.png")
        expect(pick("26 → 31")).to_be_visible()
        expect(pick("197 из 220 верно")).to_be_visible()
        snap("trace")
        length=page.locator("#tr-length")
        for n in [8,12,24]:
            length.get_by_text(str(n),exact=True).click()
            expect(proof.get_by_text(f"26 → {25+n}",exact=True)).to_be_visible()
            if n==24:snap("long")
            pick("Подменить прогноз").click()
            expect(proof.get_by_text("Связь разорвана",exact=True)).to_be_visible()
            expect(pick("197 из 220 верно")).to_be_visible()
            if n==24:snap("substitution")
            pick("Вернуть прогноз").click()
            expect(proof.get_by_text("Связь найдена",exact=True)).to_be_visible()
        length.get_by_text("25",exact=True).click()
        expect(proof.get_by_text("Лимит в 24 перехода превышен",exact=True)).to_be_visible()
        pick("Оригинал").click()
        live=page.locator("#tr-live")
        expect(live).to_have_text("Открыть в Replay →")
        live.click()
        saved=lambda text:page.locator("#workspace").get_by_text(text,exact=True)
        expect(saved("Table pairs checked · 1")).to_be_visible()
        expect(saved("197 / 220")).to_be_visible()
        saved("View saved code").click()
        expect(saved("cm = confusion_matrix(y_val, y_val_pred)")).to_be_visible()
        expect(saved("print(classification_report(y_val, y_val_pred))")).to_be_visible()
        page.screenshot(full_page=True,path=shots/f"installed-{width}.png")
        page.locator("#return").click()
        for title,signal in [("График и F1","Проверены числа перед графиком"),("Предупреждение","Частичная сверка"),
                             ("Имена классов","Сохранены оба названия классов"),("Повтор запуска","Повторяются номера запусков"),
                             ("Лишняя пара","Отчёт уже связан в ячейке 22")]:
            pick(title).click()
            expect(proof.get_by_text(signal,exact=True)).to_be_visible()
            if title=="Предупреждение":snap("warning")
            if title=="График и F1":
                expect(proof.get_by_text("11 ← 10",exact=True)).to_be_visible()
                snap("plot")
            if title=="Имена классов":
                expect(proof.get_by_text("14 ← 12",exact=True)).to_be_visible()
        pick("Разбор 14 пропусков").click()
        expect(page.locator("#tr-cases .tr-miss")).to_have_count(14)
        expect(page.locator("#tr-cases .yes")).to_have_count(11)
        pick("Разбор 14 пропусков").click()
        pick("Как проверяли связи на новых проектах").click()
        expect(pick("Новые 840")).to_be_visible()
        snap("results")
        pick("Как проверяли связи на новых проектах").click()
        pick("Две выборки").click()
        length.get_by_text("24",exact=True).click()
        live.click()
        expect(saved("Table pairs checked · 1")).to_be_visible()
        expect(saved("Report accuracy · Cell 49")).to_be_visible()
        page.locator("#return").click()
        pick("Подменить прогноз").click()
        live.click()
        expect(saved("No tables were paired automatically.")).to_be_visible()
        expect(page.locator("#workspace [data-auto-link]")).to_have_count(0)
        assert not faults, faults
        print(width,"six projects, saved sources, 8/12/24, boundary 25 and substitution passed, no external requests")
        page.close()
    b.close()
    server.shutdown()
