"""The live map page, against the skeleton server and against the mock's own page.

Headless only. Every row of "See it in the mock" (docs/design-brief.md) is opened twice, on the live page and on
the mock, and compared two ways: the words of the page (DOM facts) and the picture (screenshots, with the
animation frozen by the mock's own `t` address). Then marks, comments and undo are made, and found again after a reload.
"""
import base64
import json
import re
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
MOCK = (ROOT / "docs/mocks/visual_design_map_mock.html").as_uri()
ROWS = re.findall(r"^\| (\S+(?:, \S+)*) \| ([^|]+) \| \[open\]\(mocks/visual_design_map_mock\.html#([^)]+)\) \|$",
                  (ROOT / "docs/design-brief.md").read_text(), re.M)
DESIGN, PROJECT = "team-invitations", "/tmp"
API = f"/api/designs/{DESIGN}"
TEXT_OF = ["#ttl", "#sub", "#cnt", "#rounds", "#pad", "#slack", "#old", "#walk", "#ocap", "#card", "#sunstats", "#zstats",
           "#linkpop", "#hits", "#pop", "#key", "#toast", "#home"]
SAME_PICTURE = 0.01  # at most 1 in 100 pixels may differ clearly


def live_url(server, hash_="", design=DESIGN):
    return f"{server}/map/?project={PROJECT}&design={design}#{hash_}"


DRAWN = "document.fonts.ready.then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))))"  # two frames drawn


def open_page(page, url):
    """Opened afresh and drawn. A page opened at an address with a place on it puts the camera there at once (no flight),
    so nothing need settle. Afresh: the same address again would only move the old page to its new place."""
    if page.url != "about:blank":
        page.goto("about:blank")
    page.goto(url)
    page.wait_for_function("document.querySelector('#ttl').textContent.length > 0")
    page.evaluate(DRAWN)


def words(page):
    """What the page says, region by region: only what is shown.

    The reason under a link between zones is left out: the skeleton's sample design carries no `depends_why`."""
    return page.evaluate("""sel => Object.fromEntries(sel.map(s => { const e = document.querySelector(s);
        if (!(e && !e.hidden && e.getClientRects().length)) return [s, ""];
        const c = e.cloneNode(true); if (s === "#linkpop") c.querySelectorAll("small").forEach(x => x.remove());
        return [s, (s === "#linkpop" ? c.textContent : e.innerText).replace(/\\s+/g, " ").trim()]; }))""", TEXT_OF)


def differing_share(browser, a: bytes, b: bytes) -> float:
    scratch = browser.new_page()
    try:
        return scratch.evaluate("""async ([a, b]) => {
            const load = s => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = "data:image/png;base64," + s; });
            const px = async s => { const i = await load(s), c = document.createElement("canvas"); c.width = i.width; c.height = i.height;
              const g = c.getContext("2d"); g.drawImage(i, 0, 0); return g.getImageData(0, 0, i.width, i.height).data; };
            const [x, y] = [await px(a), await px(b)]; let n = 0;
            for (let i = 0; i < x.length; i += 4) if (Math.max(Math.abs(x[i] - y[i]), Math.abs(x[i + 1] - y[i + 1]), Math.abs(x[i + 2] - y[i + 2])) > 48) n++;
            return n / (x.length / 4); }""", [base64.b64encode(a).decode(), base64.b64encode(b).decode()])
    finally:
        scratch.close()


def feed_large(page, mock_page):
    """The skeleton has only the small design: the large sample of the mock is served to the live page in its place."""
    rounds = mock_page.evaluate("JSON.stringify(ROUNDS_LARGE)")
    rounds = json.loads(rounds)
    n = len(rounds)
    state = {"id": "large", "title": "Large", "feature": "", "mode": "basic", "step": "map", "steps": {
        s: {"status": "open", "rounds": list(range(1, n + 1)) if s == "map" else [], "session_id": None, "reattach_command": None, "has_result": False}
        for s in ("zones", "map", "tasks")}}
    status = {"state": "idle", "step": "map", "latest_round": {"zones": 0, "map": n, "tasks": 0}, "started_at": None,
              "session_id": None, "reattach_command": None, "live_line": None, "faults": []}

    def answer(route):
        u = route.request.url.split("?")[0]
        if u.endswith("/state"): body = state
        elif u.endswith("/status"): body = status
        elif u.endswith("/changes"): body = {"map_id": "large", "round": n, "sent_by": "human", "settings": {}, "restored_from": None, "zones": [], "decisions": []}
        else: body = {"step": "map", "round": int(u.rsplit("/", 1)[1]), "failed": False, "faults": [], "content": rounds[int(u.rsplit("/", 1)[1]) - 1]}
        route.fulfill(json=body)
    page.route(re.compile(r".*/api/designs/large/.*"), answer)


@pytest.fixture
def mock_page(browser):
    p = browser.new_page(viewport={"width": 1600, "height": 1000})
    yield p
    p.close()


@pytest.mark.parametrize("line,what,hash_", ROWS, ids=[f"{r[0]} {r[1]}" for r in ROWS])
def test_row_of_see_it_in_the_mock(browser, page, mock_page, server_url, tmp_path, line, what, hash_):
    """The live page shows what the mock shows, for this row of the brief."""
    h = hash_ + "&t=3"  # the mock's own freeze of the animation, so two pictures can be laid over each other
    large = "data=large" in hash_
    open_page(mock_page, f"{MOCK}#{h}")
    design = DESIGN
    if large:
        feed_large(page, mock_page)
        design = "large"
    open_page(page, live_url(server_url, h.replace("data=large&", "").replace("&data=large", ""), design))
    safe = re.sub(r"\W+", "_", f"{line}_{what}")
    shots = []
    for name, p in (("mock", mock_page), ("live", page)):
        shots.append(p.screenshot(path=str(tmp_path / f"{safe}-{name}.png")))
    mock_words, live_words = words(mock_page), words(page)
    for sel in TEXT_OF:
        assert live_words[sel] == mock_words[sel], f"{sel} differs; pictures in {tmp_path}"
    share = differing_share(browser, shots[0], shots[1])
    assert share <= SAME_PICTURE, f"{share:.4f} of the picture differs; pictures in {tmp_path}"


# ---------- the live page: marks are saved, the status is followed, the strip holds the real rounds ----------

def api(page, server, path, method="get", **kw):
    r = getattr(page.request, method)(f"{server}{API}{path}?project={PROJECT}", **kw)
    return r.json()


def saved(page, server, enough, wait=3.0):
    """The changes the server holds, once `enough` says they hold what was just done (a save takes a moment)."""
    end, ch = time.monotonic() + wait, None
    while time.monotonic() < end:
        ch = api(page, server, "/steps/map/changes")
        if enough(ch):
            return ch
        time.sleep(0.1)
    raise AssertionError(f"not saved in time: {ch}")


def ids(ch, key="decisions"):
    return {x["id"]: x for x in ch[key]}


def test_a_mark_a_comment_and_an_undo_are_saved_and_found_after_a_reload(page, server_url):
    url = live_url(server_url, "sel=api-accept&key=0")
    open_page(page, url)
    page.click("[data-mark=approve]")
    page.fill("#note", "Say how long a token lives.")
    page.press("#note", "Enter")  # Enter saves the text and closes the card
    ch = saved(page, server_url, lambda c: ids(c).get("api-accept", {}).get("comment"))
    assert ids(ch)["api-accept"] == {"id": "api-accept", "mark": "approve", "choice": None, "comment": "Say how long a token lives."}
    assert ch["round"] == 4 and ch["map_id"] == DESIGN and ch["sent_by"] == "human"
    # a second mark, then an undo: the undone mark leaves the server too
    page.goto(live_url(server_url, "sel=sec-token&key=0"))
    page.wait_for_selector("[data-mark=reject]")
    page.click("[data-mark=reject]")
    saved(page, server_url, lambda c: "sec-token" in ids(c))
    page.click("#undo")
    saved(page, server_url, lambda c: "sec-token" not in ids(c))
    marks = page.inner_text("#cnt")
    page.reload()
    page.wait_for_function("document.querySelector('#cnt').textContent.length > 0")
    assert page.inner_text("#cnt") == marks == "1 approved · 1 comment"
    page.goto(live_url(server_url, "sel=api-accept&key=0"))
    page.reload()
    page.wait_for_selector("[data-mark=approve].on")
    assert page.input_value("#note") == "Say how long a token lives."
    assert page.inner_text("#cnt") == marks


def test_pressing_the_same_mark_or_option_again_clears_it(page, server_url):
    """Brief B10: clicking an active mark again clears it, on the screen and on the server; a fork's option the same."""
    for hash_, button, key, value, tally in (("sel=api-accept", "[data-mark=approve]", "mark", "approve", "1 approved"),
                                             ("sel=api-bulk", "[data-choice=fifty]", "choice", "fifty", "1 chosen")):
        did = hash_.split("=")[1]
        open_page(page, live_url(server_url, hash_ + "&key=0"))
        page.click(button)
        saved(page, server_url, lambda c: ids(c).get(did, {}).get(key) == value)
        assert page.get_attribute(button, "aria-pressed") == "true" and page.inner_text("#cnt") == tally
        page.click(button)  # the same one again
        saved(page, server_url, lambda c: not ids(c).get(did, {}).get(key))
        assert page.get_attribute(button, "aria-pressed") == "false" and page.inner_text("#cnt") == "nothing marked yet"
        page.reload()
        page.wait_for_selector(f"{button}[aria-pressed=false]")
        assert page.inner_text("#cnt") == "nothing marked yet"


def test_a_fork_choice_a_zone_comment_a_rename_and_a_setting_are_saved_too(page, server_url):
    open_page(page, live_url(server_url, "sel=api-bulk&key=0"))
    page.click("[data-choice=fifty]")
    page.goto(live_url(server_url, "focus=api&core=1&key=0"))
    page.wait_for_selector("#znote")
    page.fill("#zname", "Interface")
    page.fill("#znote", "Think about abuse.")
    page.press("#znote", "Enter")
    page.click("[data-slack='5']")
    ch = saved(page, server_url, lambda c: c["settings"].get("agent_runway") == 5 and c["zones"] and c["decisions"])
    assert ids(ch)["api-bulk"]["choice"] == "fifty"
    assert ids(ch, "zones")["api"]["rename"] == "Interface" and ids(ch, "zones")["api"]["comment"] == "Think about abuse."
    tally = page.inner_text("#cnt")
    page.reload()
    page.wait_for_function("document.querySelector('#cnt').textContent.length > 0")
    assert page.inner_text("#cnt") == tally
    assert page.locator("#slack .pips button.on").count() == 5


def test_a_failed_save_is_shown_plainly(page, server_url):
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    page.route("**/steps/map/changes*", lambda r: r.fulfill(status=500, json={"error": "the disk is full"}) if r.request.method == "PUT" else r.continue_())
    page.click("[data-mark=approve]")
    page.wait_for_function("document.querySelector('#draft').textContent.includes('Not saved')")
    assert "the disk is full" in page.inner_text("#draft")


def test_the_strip_lists_the_real_rounds_and_opens_one_as_it_arrived(page, server_url):
    open_page(page, live_url(server_url, "key=0"))
    assert page.locator("#rounds .stop").count() == len(api(page, server_url, "/state")["steps"]["map"]["rounds"]) == 4
    page.click("#rounds .stop[data-round='1']")
    assert "Round 2, as it arrived" in page.inner_text("#sub")
    assert "frozen" in page.inner_text("#old")
    assert page.locator("[data-mark]").count() == 0 and page.is_disabled("#save")


def test_current_changes_is_a_mark_of_the_place_and_a_button_only_from_an_old_round(page, server_url):
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    page.click("[data-mark=approve]")
    pad = lambda: page.evaluate("""() => { const p = document.querySelector('#pad'), c = getComputedStyle(p);
        return { tag: p.tagName, tab: p.tabIndex, act: p.dataset.act || null, here: p.getAttribute('aria-current'), cursor: c.cursor, fill: c.backgroundColor, line: c.borderTopStyle, text: p.innerText.replace(/\\s+/g, ' ') } }""")
    gold = page.evaluate("getComputedStyle(document.querySelector('#save')).backgroundColor")
    on = pad()  # on current changes: where you are, nothing to press
    assert (on["tag"], on["tab"], on["act"], on["here"], on["cursor"]) == ("SPAN", -1, None, "true", "default")
    assert on["fill"] != gold and "Current changes" in on["text"] and "1 mark" in on["text"]
    sub = page.inner_text("#sub")
    page.click("#pad")  # a click does nothing, and says nothing
    assert page.inner_text("#sub") == sub and not page.is_visible("#old") and not page.is_visible("#toast")
    page.click("#rounds .stop[data-round='1']")  # an old round: the button back
    old = pad()
    assert (old["tag"], old["tab"], old["act"], old["here"], old["cursor"], old["line"]) == ("BUTTON", 0, "now", None, "pointer", "dashed")
    assert old["fill"] != gold and "1 mark" in old["text"] and page.get_attribute("#rounds .stop.view", "aria-current") == "true"
    assert page.evaluate("getComputedStyle(document.querySelector('#old [data-act=now]')).backgroundColor") != gold  # gold fill is Send changes alone
    page.focus("#pad")
    page.keyboard.press("Enter")
    assert "Current changes on round 4" in page.inner_text("#sub") and pad()["tag"] == "SPAN" and page.locator("#rounds .stop.view").count() == 0


def test_bringing_an_old_round_back_calls_the_server(page, server_url):
    open_page(page, live_url(server_url, "round=2&key=0"))
    page.click("[data-act=ask]")
    page.fill("#why", "The lifetime was better before.")
    page.click("[data-act=restore]")
    page.wait_for_function("document.querySelectorAll('#rounds .stop').length === 5")
    assert "brought back from round 2" in page.inner_text("#sub")
    latest = api(page, server_url, "/steps/map/rounds/5")["content"]
    assert latest["restored_from"] == {"round": 2, "note": "The lifetime was better before."}


def test_while_a_round_runs_nothing_can_be_marked_and_the_new_round_arrives_by_itself(page, server_url):
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    page.click("[data-mark=approve]")
    saved(page, server_url, lambda c: "api-accept" in ids(c))
    page.click("#save")  # Send changes is Run Round
    page.click("[data-act=send]")
    page.wait_for_function("document.querySelector('#savet').textContent.includes('Changes sent')")
    assert api(page, server_url, "/status")["state"] == "running"
    # all marking is off
    assert page.locator("#slack .pips button:not([disabled])").count() == 0 and page.is_disabled("#undo")
    page.press("body", "Escape")
    page.goto(live_url(server_url, "sel=api-accept&key=0"))
    page.reload()
    page.wait_for_selector("[data-mark=approve][disabled]")
    assert page.locator("[data-mark]:not([disabled])").count() == 0 and page.locator("#note").count() == 0
    assert "Nothing can be marked" in page.inner_text("#card")
    # the round arrives by itself: it is the latest, and the current changes start empty
    page.wait_for_function("document.querySelectorAll('#rounds .stop').length === 5", timeout=8000)
    assert "round 5" in page.inner_text("#sub")
    page.wait_for_function("document.querySelectorAll('#slack .pips button:not([disabled])').length === 5")  # marking is on again
    assert page.inner_text("#cnt") == "nothing marked yet"
    assert not ids(api(page, server_url, "/steps/map/changes"))


def test_marking_is_off_when_the_page_opens_on_a_running_round(page, server_url):
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    page.click("[data-mark=approve]")
    saved(page, server_url, lambda c: "api-accept" in ids(c))
    api(page, server_url, "/steps/map/run", "post")
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    assert page.locator("[data-mark]:not([disabled])").count() == 0
    assert page.locator("#slack .pips button:not([disabled])").count() == 0
    assert "Changes sent" in page.inner_text("#old")
    page.press("body", "Control+z")  # the key does not undo either
    assert "api-accept" in ids(api(page, server_url, "/steps/map/changes"))


def test_marking_is_off_and_says_why_when_the_run_is_stopped(page, server_url):
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    page.click("[data-mark=approve]")
    saved(page, server_url, lambda c: "api-accept" in ids(c))
    api(page, server_url, "/steps/map/run", "post")
    api(page, server_url, "/steps/map/stop", "post")
    assert api(page, server_url, "/status")["state"] == "stopped"
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    assert page.locator("[data-mark]:not([disabled])").count() == 0
    assert page.locator("#slack .pips button:not([disabled])").count() == 0
    assert "stopped: press Run to continue" in page.inner_text("#draft")
    assert "frozen" not in page.inner_text("#old") and "stopped: press Run to continue" in page.inner_text("#old")
    assert page.locator("#old [data-act=ask]").count() == 0
    page.press("body", "Control+z")
    assert "api-accept" in ids(api(page, server_url, "/steps/map/changes"))


def test_marking_is_off_and_says_why_when_the_map_was_accepted(page, server_url):
    open_page(page, live_url(server_url, "sel=api-accept&key=0", "done-sample"))
    assert page.locator("[data-mark]:not([disabled])").count() == 0
    assert page.locator("#slack .pips button:not([disabled])").count() == 0
    assert "the map was accepted" in page.inner_text("#draft")
    # nothing can be sent and no round brought back: neither control is offered
    assert page.is_disabled("#save")
    page.click("#rounds .stop[data-round='1']")
    assert page.is_disabled("#old [data-act=ask]") and page.is_disabled("#save")
    assert page.locator("#old [data-act=now]").is_enabled()


def test_a_failed_round_is_shown_with_its_faults(page, server_url):
    open_page(page, live_url(server_url, "key=0", "failed-sample"))
    text = page.inner_text("#faults")
    assert "failed" in text and "db-cache, which does not exist" in text and "api-rate changed" in text


def test_the_agents_own_progress_line_is_on_the_sun_of_a_frozen_round(page, server_url):
    line = "Settling: Security and Email are closed, the open work is all in API."

    def with_progress(route):
        body = route.fetch().json()
        body["content"]["report"]["progress"] = line
        route.fulfill(json=body)
    page.route("**/steps/map/rounds/4*", with_progress)
    open_page(page, live_url(server_url, "round=4&focus=sun&key=0"))
    assert line in page.inner_text("#sunstats")
    # a round with no progress line keeps the page's own word
    open_page(page, live_url(server_url, "round=3&focus=sun&key=0"))
    assert page.inner_text("#sunstats .verdict") in {"First sketch", "Converging", "Growing", "Holding", "Reopened", "Diverging"}


def test_the_page_works_inside_an_iframe_and_adds_no_strip_of_its_own(page, server_url):
    page.goto(f"{server_url}/map/")  # any page of the server, to host the frame
    page.set_content(f'<iframe id="f" style="width:1400px;height:900px;border:0" src="{live_url(server_url, "key=0")}"></iframe>')
    frame = page.frame_locator("#f")
    frame.locator("#ttl").wait_for()
    assert frame.locator("#ttl").inner_text() == "Team invitations by email"
    assert frame.locator("body > header, body > nav").count() == 1  # only the map's own header: no strip added


def test_without_a_design_in_the_address_the_page_is_the_demo(page, server_url):
    open_page(page, f"{server_url}/map/#key=0")
    assert page.is_visible(".seg") and not page.is_visible("#faults")
    assert page.inner_text("#ttl") == "Team invitations by email" and page.locator("#rounds .stop").count() == 4
    calls = []
    page.on("request", lambda r: calls.append(r.url) if "/api/" in r.url else None)
    page.reload()
    page.wait_for_function("document.querySelector('#ttl').textContent.length > 0")
    page.evaluate(DRAWN)  # a live page asks for its rounds before it draws its title, and for its status as it draws
    assert calls == []
    open_page(page, live_url(server_url, "key=0"))
    assert not page.is_visible(".seg")


def send_changes(page):
    page.click("#save")
    page.click("[data-act=send]")


def test_after_a_failed_run_round_a_second_send_really_calls_the_server(page, server_url):
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    page.click("[data-mark=approve]")
    saved(page, server_url, lambda c: "api-accept" in ids(c))
    runs = []

    def run(route):
        runs.append(1)
        route.fulfill(status=500, json={"error": "no worker"}) if len(runs) == 1 else route.continue_()
    page.route("**/steps/map/run*", run)
    send_changes(page)
    page.wait_for_function("document.querySelector('#draft').textContent.includes('Not sent')")
    send_changes(page)
    page.wait_for_function("document.querySelector('#savet').textContent.includes('Changes sent')")
    assert len(runs) == 2


def test_a_double_click_on_send_calls_the_server_once_and_shows_no_error(page, server_url):
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    page.click("[data-mark=approve]")
    saved(page, server_url, lambda c: "api-accept" in ids(c))
    runs = []

    def run(route):
        runs.append(1)
        time.sleep(0.5)
        route.continue_()
    page.route("**/steps/map/run*", run)
    page.click("#save")
    page.evaluate("() => { const b = document.querySelector('[data-act=send]'); b.click(); b.click(); }")
    page.wait_for_function("document.querySelector('#savet').textContent.includes('Changes sent')")
    assert len(runs) == 1 and "Not sent" not in page.inner_text("#draft")


def test_in_the_demo_ctrl_z_still_undoes_a_mark_after_changes_sent(page, server_url):
    open_page(page, f"{server_url}/map/#sel=api-accept&key=0")
    page.click("[data-mark=approve]")
    assert page.inner_text("#cnt") == "1 approved"
    send_changes(page)
    page.wait_for_function("document.querySelector('#savet').textContent.includes('Changes sent')")
    assert "1 approved" in page.inner_text("#pop")
    page.press("body", "Control+z")  # as in the mock: the last mark is undone
    assert "nothing marked yet" in page.inner_text("#pop")


# ---------- sub-wave 5B: the tab title, the note, the runway after a send, the zone comment ----------

def test_the_tab_shows_the_designs_title_and_the_demo_keeps_its_own(page, server_url):
    open_page(page, live_url(server_url, "key=0"))
    assert page.title() == "Team invitations by email"
    page.goto(f"{server_url}/map/#key=0")
    assert page.title() == "Visual design map · mock"


def overlaps(a, b):
    return a["x"] < b["x"] + b["width"] and b["x"] < a["x"] + a["width"] and a["y"] < b["y"] + b["height"] and b["y"] < a["y"] + a["height"]


def test_the_stopped_note_does_not_cover_the_switch_or_undo(page, server_url):
    api(page, server_url, "/steps/map/run", "post")
    api(page, server_url, "/steps/map/stop", "post")
    for width in (1600, 1100):
        page.set_viewport_size({"width": width, "height": 800})
        open_page(page, live_url(server_url, "key=0"))
        assert "stopped: press Run to continue" in page.inner_text("#draft")
        note = page.locator("#draft").bounding_box()
        for sel in ("#find", ".sw", "#undo", "#save"):
            assert not overlaps(note, page.locator(sel).bounding_box()), f"the note covers {sel} at {width}"
        assert not any(overlaps(page.locator(a).bounding_box(), page.locator(b).bounding_box()) for a, b in (("#find", ".sw"), ("#find", "#undo")))


def test_the_runway_sent_is_shown_while_the_round_runs_and_when_it_is_stopped(page, server_url):
    emptied = {"map_id": DESIGN, "round": 4, "sent_by": "human", "settings": {}, "restored_from": None, "zones": [], "decisions": []}
    # the real server empties the current changes when they are sent: the page must not fall back to the old value
    sent = []
    page.route("**/steps/map/changes*", lambda route: route.fulfill(json=emptied) if sent and route.request.method == "GET" else route.continue_())
    open_page(page, live_url(server_url, "key=0"))
    assert page.locator("#slack .pips button.on").count() == 3
    page.click("[data-slack='5']")
    saved(page, server_url, lambda c: c["settings"].get("agent_runway") == 5)
    send_changes(page)
    page.wait_for_function("document.querySelector('#savet').textContent.includes('Changes sent')")
    assert page.locator("#slack .pips button.on").count() == 5
    sent.append(1)
    page.reload()  # opens on the running round, whose changes the server has emptied
    page.wait_for_function("document.querySelector('#ttl').textContent.length > 0")
    page.evaluate(DRAWN)
    assert page.locator("#slack .pips button.on").count() == 5
    api(page, server_url, "/steps/map/stop", "post")
    page.reload()
    page.wait_for_function("document.querySelector('#ttl').textContent.length > 0")
    page.evaluate(DRAWN)
    assert "stopped" in page.inner_text("#draft") and page.locator("#slack .pips button.on").count() == 5
    # the round that comes after the stop starts from its own settings again
    api(page, server_url, "/steps/map/run", "post")
    page.wait_for_function("document.querySelectorAll('#rounds .stop').length === 5", timeout=8000)
    assert page.locator("#slack .pips button.on").count() == 3


def test_a_zones_comment_field_is_off_like_the_marks_when_nothing_can_be_marked(page, server_url):
    open_page(page, live_url(server_url, "focus=api&core=1&key=0"))
    page.wait_for_selector("#znote")
    assert page.is_enabled("#znote")
    api(page, server_url, "/steps/map/run", "post")
    api(page, server_url, "/steps/map/stop", "post")
    open_page(page, live_url(server_url, "focus=api&core=1&key=0"))
    page.wait_for_selector("#znote")
    assert page.is_disabled("#znote") and page.is_disabled(".zend .donebtn")
    open_page(page, live_url(server_url, "focus=api&core=1&key=0", "done-sample"))  # the map was accepted
    page.wait_for_selector("#znote")
    assert page.is_disabled("#znote")
    open_page(page, live_url(server_url, "focus=api&core=1&key=0", "failed-sample"))
    page.wait_for_selector("#znote")
    assert page.is_disabled("#znote")


def test_the_limit_shown_is_the_limit_sent_also_when_the_map_has_none_and_nothing_is_marked(page, server_url):
    def no_limit(route):
        body = route.fetch().json()
        body["content"]["settings"].pop("max_new_per_round", None)
        route.fulfill(json=body)
    page.route("**/steps/map/rounds/*", no_limit)
    sent = []
    page.on("request", lambda q: q.method == "PUT" and "/steps/map/changes" in q.url and sent.append(q.post_data_json))
    open_page(page, live_url(server_url, "key=0"))
    page.click("[data-act=set]")
    shown = int(page.inner_text("#set .numb b"))
    assert page.inner_text("#cnt") == "nothing marked yet"  # the default is not a change of his
    send_changes(page)
    page.wait_for_function("document.querySelector('#savet').textContent.includes('Changes sent')")
    assert sent[-1]["settings"]["max_new_per_round"] == shown == 8 and sent[-1]["settings"].get("expand_zones") is None


# ---------- undo: every kind of thing he does goes back on the screen, on the server and after a reload ----------

def seen(page):
    """Every place of the page that shows a mark, a comment, a rename or a setting (hidden ones as hidden)."""
    return page.evaluate("""() => { const o = Object.fromEntries(["#card", "#zstats", "#set", "#slack", "#pad", "#cnt", "#sunstats", "#home"].map(s => {
        const e = document.querySelector(s); return [s, e.hidden ? "" : e.innerHTML]; }));
        o.undo_off = document.querySelector("#undo").disabled; o.draft = document.querySelector("#draft").hidden; return o; }""")


def marks(ch):
    """The saved changes; the server's empty ones carry no settings, the page's first save carries the round's own."""
    return {"settings": {"agent_runway": 3, "max_new_per_round": 8, **ch["settings"]}, "zones": ch["zones"], "decisions": ch["decisions"]}


def typed(sel, text):
    return lambda p: (p.click(sel), p.keyboard.type(text))


UNDO = lambda p: p.click("#undo")  # noqa: E731
KINDS = {  # the address to open, what he does there one after the other, and how he undoes each
    "approve": ("sel=api-accept", ["[data-mark=approve]"], UNDO),
    "needs details": ("sel=api-accept", ["[data-mark=needs_details]"], UNDO),
    "reject, with what hangs under it": ("sel=api-create", ["[data-mark=reject]"], UNDO),
    "a fork's option": ("sel=api-bulk", ["[data-choice=fifty]"], UNDO),
    "a comment on a decision": ("sel=api-accept", [typed("#note", "Say how long a token lives.")], UNDO),
    "a comment on a zone": ("focus=api&core=1", [typed("#znote", "Think about abuse.")], UNDO),
    "a zone's new name": ("focus=api&core=1", [lambda p: p.fill("#zname", "Interface")], UNDO),
    "the runway": ("set=1", ["#set [data-slack='5']"], UNDO),
    "the limit of new decisions": ("set=1", ["[data-num='1']"], UNDO),
    "the zones to expand": ("set=1", ["[data-zx=api]"], UNDO),
    "several in a row": ("sel=api-accept", ["[data-mark=approve]", typed("#note", "Why?"), "#slack [data-slack='5']", "[data-mark=reject]"], UNDO),
    "Ctrl Z with the cursor a prototype's button left in the comment": ("sel=site-proto", ["[data-mark=prototype_worked]"], lambda p: p.keyboard.press("Control+z")),
}


@pytest.mark.parametrize("kind", KINDS)
def test_undo_takes_it_back_on_the_screen_on_the_server_and_after_a_reload(page, server_url, kind):
    hash_, steps, undo = KINDS[kind]
    open_page(page, live_url(server_url, f"{hash_}&key=0&t=3"))
    screen, before = seen(page), marks(api(page, server_url, "/steps/map/changes"))
    assert screen["undo_off"]  # the round's default limit, written when the page loads, is not a step of his
    for step in steps:
        page.click(step) if isinstance(step, str) else step(page)
    saved(page, server_url, lambda c: marks(c) != before)
    assert seen(page) != screen
    for _ in steps:
        undo(page)
    saved(page, server_url, lambda c: marks(c) == before)
    assert seen(page) == screen
    page.reload()
    page.wait_for_function("document.querySelector('#ttl').textContent.length > 0")
    page.evaluate(DRAWN)
    assert seen(page) == screen and marks(api(page, server_url, "/steps/map/changes")) == before


def test_undo_from_a_frozen_round_goes_back_to_current_changes_and_undoes_there(page, server_url):
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    page.click("[data-mark=approve]")
    saved(page, server_url, lambda c: "api-accept" in ids(c))
    page.click("[data-round='1']")
    page.wait_for_function("document.querySelector('#sub').textContent.includes('as it arrived')")
    page.click("#undo")
    assert "Current changes on round 4" in page.inner_text("#sub") and page.inner_text("#cnt") == "nothing marked yet"
    saved(page, server_url, lambda c: not ids(c))
    assert page.is_disabled("#undo")


def test_a_click_that_changes_nothing_is_not_a_step_to_undo(page, server_url):
    open_page(page, live_url(server_url, "set=1&key=0"))
    page.click("#slack [data-slack='3']")  # the runway already picked
    page.click("[data-zx='*']")  # "All" when all are on
    assert page.is_disabled("#undo") and page.inner_text("#cnt") == "nothing marked yet"
    page.click("#slack [data-slack='5']")
    page.click("#slack [data-slack='5']")
    page.click("#undo")  # one click takes the one real change back
    assert page.locator("#slack .pips button.on").count() == 3 and page.is_disabled("#undo")
    saved(page, server_url, lambda c: marks(c)["settings"]["agent_runway"] == 3)


def test_undo_in_a_walk_shows_the_card_of_the_decision_it_took_back(page, server_url):
    open_page(page, live_url(server_url, "focus=api&core=1&key=0"))
    page.click("[data-act=zwalk]")
    first = page.inner_text("#card .st")
    page.click("[data-mark=approve]")
    page.click("#card [data-act=done]")  # Done, next: the next card is on screen
    second = page.inner_text("#card .st")
    assert second != first
    page.click("#walk [data-act=next]")
    page.click("#undo")
    assert page.inner_text("#card .st") == first and page.locator("#card [data-mark].on").count() == 0
    assert page.inner_text("#cnt") == "nothing marked yet" and "1 of" in page.inner_text("#card .fin")
    page.click("#walk [data-act=next]")  # the walk goes on from the card the undo opened
    assert page.inner_text("#card .st") == second


LONG_SUMMARY = ("The routes the site calls to create, list, resend and revoke an invitation and to accept one: what each takes and returns, "
                "who may call it, how errors are told apart, and what is rate limited so a script cannot spam a workspace.")


def test_a_long_zone_description_is_two_lines_under_the_planet_and_whole_in_the_opened_planet(browser, server_url):
    assert len(LONG_SUMMARY) >= 210

    def long_zone(route):
        body = route.fetch().json()
        for z in (body.get("content") or {}).get("zones", []):
            if z["id"] == "api":
                z["summary"] = LONG_SUMMARY
        route.fulfill(json=body)
    for width, height in ((1600, 1000), (1280, 800)):
        page = browser.new_page(viewport={"width": width, "height": height})
        page.route(f"**{API}/steps/map/rounds/*", long_zone)
        open_page(page, live_url(server_url, "focus=api&key=0"))  # the design-phase map, flown to a planet
        page.wait_for_function("document.querySelector('#scene').dataset.label")
        label = json.loads(page.get_attribute("#scene", "data-label"))  # canvas text: the page says what it drew and where
        assert label["zone"] == "api" and 0 <= label["left"] < label["right"] <= width, label
        assert label["lines"][0] == "API" and "approved" in label["lines"][-1]
        summary = label["lines"][1:-1]
        assert len(summary) == 2 and summary[1].endswith("…") and LONG_SUMMARY.startswith(" ".join(summary)[:-1]), summary  # two lines, then cut
        open_page(page, live_url(server_url, "focus=db&key=0"))  # a short one is one whole line, as before
        page.wait_for_function("(document.querySelector('#scene').dataset.label || '').includes('\"db\"')")
        assert json.loads(page.get_attribute("#scene", "data-label"))["lines"][1] == "What is stored for an invitation."
        # the opened planet has the description whole, inside the planet's disc, and its other parts are all there
        open_page(page, live_url(server_url, "focus=api&core=1&key=0"))  # opened by its address: there at once, no flight
        assert page.inner_text("#zstats .zsum") == LONG_SUMMARY
        assert page.locator("#zstats .zsum").evaluate("e => e.scrollWidth <= e.clientWidth + 1")
        sheet, lines = page.locator("#zstats .ss").bounding_box(), page.locator("#zstats .zsum").evaluate("e => e.getClientRects().length && Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight) / (e.getBoundingClientRect().width / e.offsetWidth))")
        assert 3 <= lines <= 6 and sheet["y"] > 60 and sheet["y"] + sheet["height"] < height - 60, (lines, sheet)  # between the map's top row and its bottom row
        assert all(page.locator(f"#zstats {x}").is_visible() for x in ("#zname", ".nums", "#znote", ".zpair"))
        page.close()


def test_the_agents_sentence_on_a_zone_shows_on_the_opened_planet_in_the_round_as_it_arrived(page, server_url):
    """The report's sentence per zone is where the agents answer a zone comment: it has a place on the page."""
    page.goto(f"{server_url}/map/#round=4&focus=api&core=1&t=1")
    page.wait_for_selector("#zstats .zsaid")
    assert page.inner_text("#zstats .zsaid").startswith("The accept route moved the token out of the address.")
    page.goto("about:blank")
    page.goto(f"{server_url}/map/#round=1&focus=api&core=1&t=1")  # a round whose report says nothing of the zone keeps the page's word
    page.wait_for_selector("#zstats .verdict")
    assert page.locator("#zstats .zsaid").count() == 0


def test_the_why_is_drawn_as_one_bullet_per_line_with_the_code_line_apart(page, server_url):
    open_page(page, live_url(server_url, "sel=api-accept&tab=why&key=0"))
    assert page.locator("#card .pane ul.why li").all_inner_texts() == [
        "The link in the email opens a page of the site.", "The page then sends the token in the body.",
        "The token never appears in server logs or in browser history."]
    open_page(page, MOCK + "#sel=api-accept&tab=why&key=0")  # the mock's page holds the same function, and there it can be called
    assert page.locator("#card .pane ul.why li").count() == 3
    drawn = lambda text: page.evaluate("t => { const e = document.createElement('div'); e.innerHTML = whyOf(t); return [...e.children].map(x => [x.tagName + '.' + x.className, [...x.querySelectorAll('li')].map(l => l.textContent).join('|') || x.textContent]); }", text)
    assert drawn("One.\n- Two.\n\nIn the code: a.py, f() does it.") == [["UL.why", "One.|Two."], ["P.code", "In the code: a.py, f() does it."]]
    assert drawn("One sentence alone.") == [["P.", "One sentence alone."]] and drawn("") == []  # a Why of one line stays a plain sentence
