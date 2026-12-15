"""Chromium pointer regression. CDP input is relative to the visual viewport in CSS pixels."""
from qa.journey.run import Case, Quiet, app, make_server, Thread, sync_playwright, patch, prices, expect
import os
from qa.provenance import output_dir, record


def probe(t):
    p = t.page
    t.boot()
    t.compare()
    t.execute()
    session = p.context.new_cdp_session(p)
    try:
        session.send("Emulation.setPageScaleFactor", {"pageScaleFactor": 2})
        t.draft()
        submit = t.l("#result button[type=submit]")
        submit.evaluate("e => e.scrollIntoView({block:'center', inline:'center'})")
        p.wait_for_timeout(280)
        position = submit.evaluate("""e => {
            const b=e.getBoundingClientRect(), v=visualViewport;
            const cx=b.x+b.width/2, cy=b.y+b.height/2;
            return {x:cx-v.offsetLeft, y:cy-v.offsetTop, scale:v.scale,
                    visible:document.elementFromPoint(cx,cy)===e, w:v.width, h:v.height};
        }""")
        print(position)
        assert position["scale"] == 2 and position["visible"]
        assert 0 < position["x"] < position["w"] and 0 < position["y"] < position["h"]
        p.evaluate("""() => window.addEventListener('pointerdown',e=>{window.captured=[e.clientX,e.clientY,e.target.tagName,e.target.id]},true)""")
        p.mouse.click(position["x"], position["y"])
        assert p.evaluate("window.captured[2]") == "BUTTON"
        expect(t.l(".budget")).to_contain_text("79.99 Div", timeout=5000)
        print('PASS pointer')
    finally:
        session.detach()


if __name__ == "__main__":
    record("pointer", output_dir("journey", os.getenv("JOURNEY_OUT")))
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.environ.get("CRAFTPATH_BROWSER", "msedge"))
            t = Case(browser, f"http://127.0.0.1:{server.server_port}", "pointer")
            with patch.object(prices, "market", t.feed):
                probe(t)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)
