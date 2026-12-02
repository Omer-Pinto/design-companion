"""Brief B25: a comment on the whole design is typed on the sun, as a zone's is typed on its planet.

It is saved live in the current changes as the reply's general `comment`, counted, undone, sent, gone when the next
round arrives, and not offered where nothing can be marked. The sun sends out the rings a commented planet does.
Headless only, on the sample server.
"""
import json

import pytest

from test_map_live import DRAWN, MOCK, api, live_url, open_page, saved, send_changes

SUN = "focus=sun&key=0"
TEXT = "We need to start wrapping this up."
# the rings are drawn on the canvas, in the colour of a comment and of nothing else near the sun: their pixels are counted
# in a square around the middle of the sky, where the sun stands when the whole system is in view
RING_PIXELS = """() => { const c = document.querySelector("#scene"), k = c.width / innerWidth, s = Math.round(150 * k);
    const d = c.getContext("2d").getImageData(Math.round(c.width / 2) - s, Math.round((innerHeight / 2 - 35) * k) - s, 2 * s, 2 * s).data; let n = 0;
    for (let i = 0; i < d.length; i += 4) if (d[i] < 150 && d[i + 1] > 180 && d[i + 2] > 215 && d[i + 1] - d[i] > 70) n++;
    return n; }"""


def rings(page):
    page.evaluate(DRAWN)
    return page.evaluate(RING_PIXELS)


def puts(page):
    sent = []
    page.on("request", lambda q: q.method == "PUT" and "/steps/map/changes" in q.url and sent.append(q.post_data))
    return sent


def test_the_opened_sun_offers_the_comment_field_of_an_opened_planet(page, server_url):
    open_page(page, live_url(server_url, "focus=api&core=1&key=0"))
    page.wait_for_selector("#znote")
    look = "s => { const e = document.querySelector(s), c = getComputedStyle(e), b = e.getBoundingClientRect(), d = e.nextElementSibling; " \
           "return [c.fontSize, c.backgroundColor, c.borderRadius, c.padding, e.parentElement.className, d.className, d.textContent, e.rows, e.tagName]; }"
    planet = page.evaluate(look, "#znote")
    open_page(page, live_url(server_url, SUN))
    page.wait_for_selector("#snote")
    assert page.evaluate(look, "#snote") == planet  # the same field, with the same Done beside it
    assert page.get_attribute("#snote", "placeholder") == "Say something about the whole design…"
    assert page.is_enabled("#snote") and page.input_value("#snote") == ""
    assert page.evaluate("document.querySelector('#sunstats .ss').lastElementChild.className") == "zend"  # last, as on the planet


def test_a_comment_typed_on_the_sun_is_saved_counted_and_found_after_a_reload(page, server_url):
    sent = puts(page)
    open_page(page, live_url(server_url, SUN))
    page.fill("#snote", TEXT)
    ch = saved(page, server_url, lambda c: c.get("comment"))
    assert ch["comment"] == TEXT and ch["zones"] == [] and ch["decisions"] == []  # the general comment of the reply, nothing else
    assert list(json.loads(sent[-1])) == ["map_id", "round", "sent_by", "settings", "restored_from", "comment", "zones", "decisions"]
    assert page.inner_text("#cnt") == "1 general comment" and not page.is_hidden("#draft")
    page.press("#snote", "Enter")  # Enter finishes: the opened sun closes, as an opened planet does
    page.wait_for_function("document.querySelector('#sunstats').style.display === 'none'")
    assert "1 mark" in page.inner_text("#pad")
    page.reload()
    page.wait_for_selector("#snote")
    assert page.input_value("#snote") == TEXT and page.inner_text("#cnt") == "1 general comment"
    assert "1 general comment" in page.inner_text("#sunstats .krow")  # among "Your marks so far"
    page.click("#sunstats [data-act=gnote]")  # its chip puts the cursor in the field
    assert page.evaluate("document.activeElement.id") == "snote"


def test_a_reply_with_no_comment_on_the_sun_is_what_it_was(page, server_url):
    sent = puts(page)
    open_page(page, live_url(server_url, "sel=api-accept&key=0"))
    page.click("[data-mark=approve]")
    saved(page, server_url, lambda c: c["decisions"])
    first = sent[-1]
    assert list(json.loads(first)) == ["map_id", "round", "sent_by", "settings", "restored_from", "zones", "decisions"]  # no `comment` at all
    # typed and then emptied (also to spaces only): the field leaves the reply again
    open_page(page, live_url(server_url, SUN))
    page.fill("#snote", TEXT)
    saved(page, server_url, lambda c: c.get("comment"))
    page.fill("#snote", "   ")
    saved(page, server_url, lambda c: "comment" not in c)
    assert sent[-1] == first and page.inner_text("#cnt") == "1 approved"  # byte for byte the reply without it


def test_the_sun_sends_out_rings_while_it_carries_a_comment(page, server_url):
    open_page(page, live_url(server_url, "key=0&t=3"))
    none = rings(page)
    open_page(page, live_url(server_url, SUN))
    page.fill("#snote", TEXT)
    page.press("#snote", "Enter")
    saved(page, server_url, lambda c: c.get("comment"))
    open_page(page, live_url(server_url, "key=0&t=3"))  # the whole system: the only comment is the sun's
    assert rings(page) > none + 400  # three rings around the sun
    open_page(page, live_url(server_url, "round=2&key=0&t=3"))  # an old round is only what the agents made (B13)
    assert rings(page) < 100
    open_page(page, live_url(server_url, SUN + "&t=3"))
    page.fill("#snote", "")
    saved(page, server_url, lambda c: "comment" not in c)
    open_page(page, live_url(server_url, "key=0&t=3"))
    assert rings(page) == none


def test_undo_takes_the_suns_comment_back_on_the_screen_on_the_server_and_after_a_reload(page, server_url):
    open_page(page, live_url(server_url, SUN + "&t=3"))
    before = page.inner_html("#sunstats")
    assert page.is_disabled("#undo")
    page.click("#snote")
    page.keyboard.type(TEXT)
    saved(page, server_url, lambda c: c.get("comment") == TEXT)
    assert page.is_enabled("#undo")
    page.click("#undo")
    saved(page, server_url, lambda c: "comment" not in c)
    assert page.inner_html("#sunstats") == before and page.inner_text("#cnt") == "nothing marked yet" and page.is_disabled("#undo")
    # typed in two visits: each visit is one step back
    page.fill("#snote", "First.")
    page.press("#snote", "Tab")
    page.fill("#snote", "First. Second.")
    page.press("#snote", "Tab")
    page.click("#undo")
    assert saved(page, server_url, lambda c: c.get("comment") == "First.")["comment"] == "First."
    assert page.input_value("#snote") == "First."
    # Esc in the field leaves it, and what was typed in this visit is not kept (D15)
    page.click("#snote")
    page.keyboard.type(" Third.")
    page.keyboard.press("Escape")
    saved(page, server_url, lambda c: c.get("comment") == "First.")
    assert page.input_value("#snote") == "First."
    page.reload()
    page.wait_for_selector("#snote")
    assert page.input_value("#snote") == "First."


@pytest.mark.quick_rounds
def test_the_suns_comment_is_sent_as_the_general_comment_and_is_gone_when_the_next_round_arrives(page, server_url):
    sent = puts(page)
    open_page(page, live_url(server_url, SUN))
    page.fill("#snote", TEXT)
    page.press("#snote", "Tab")
    saved(page, server_url, lambda c: c.get("comment"))
    page.click("#save")
    assert "1 general comment" in page.inner_text("#pop")  # the question before sending names it
    page.click("[data-act=send]")
    page.wait_for_function("document.querySelector('#savet').textContent.includes('Changes sent')")
    assert json.loads(sent[-1])["comment"] == TEXT  # what went out with the round
    assert "1 general comment" in page.inner_text("#pop")  # the "Changes sent" box
    page.wait_for_selector("#snote:disabled")  # sent: the turn is over, the field is off like a zone's
    assert page.input_value("#snote") == TEXT and page.is_disabled("#sunstats .zend .donebtn")
    page.wait_for_function("document.querySelectorAll('#rounds .stop').length === 5", timeout=8000)  # round 5 arrived
    page.wait_for_selector("#snote:enabled")
    assert page.input_value("#snote") == "" and page.inner_text("#cnt") == "nothing marked yet"  # it lived one round (B13)
    assert "general comment" not in page.inner_text("#sunstats")
    assert "comment" not in api(page, server_url, "/steps/map/changes")
    page.reload()
    page.wait_for_selector("#snote")
    assert page.input_value("#snote") == ""


SAID = "#sunstats .zsaid"
LONG = ("You asked to wrap up. " * 8)[:160]  # the longest summary the agents may write (skills/limits.json, map.summary)
# the answer as the sun shows it: its label, its words, and what stands right under it
ANSWER = """() => { const p = document.querySelector('#sunstats .zsaid'); if (!p) return null; const d = p.parentElement, n = d.nextElementSibling;
    return [d.firstElementChild.textContent, getComputedStyle(d.firstElementChild).textTransform, p.textContent, n ? n.className : null]; }"""
# all of the opened sun's content stays under the top band and over the round strip, and the answer is no wider than a zone's sentence
FITS = """() => { const r = e => e.getBoundingClientRect(), ss = document.querySelector('#sunstats .ss'), all = [...ss.children].map(r);
    return Math.min(...all.map(b => b.top)) > 110 && Math.max(...all.map(b => b.bottom)) < innerHeight - 62 && r(ss.querySelector('.zsaid')).width <= r(ss).width * 380 / 460 + 1; }"""


@pytest.mark.quick_rounds
def test_the_opened_sun_shows_the_agents_answer_when_the_round_answers_a_general_comment_and_not_otherwise(page, server_url):
    summary = lambda n: api(page, server_url, f"/steps/map/rounds/{n}")["content"]["report"]["summary"]
    open_page(page, live_url(server_url, f"round=3&{SUN}"))  # round 3 came from a reply with no general comment
    page.wait_for_selector("#sunstats .verdict")
    assert page.evaluate(ANSWER) is None and "answer" not in page.inner_text("#sunstats").lower()
    open_page(page, live_url(server_url, f"round=4&{SUN}"))  # the sample's round 4 answers one: as it arrived, after the bars
    assert page.evaluate(ANSWER) == ["The agents' answer", "uppercase", summary(4), None]
    assert page.locator("#sunstats .verdict").count() == 1  # the page's word for the round stays
    open_page(page, live_url(server_url, SUN))  # and in current changes on it: right above the field for the next comment
    assert page.evaluate(ANSWER) == ["The agents' answer", "uppercase", summary(4), "zend"]
    # a comment is sent from the sun: the round that comes back shows its answer where he lands
    long = lambda r: (lambda a: r.fulfill(response=a, json=a.json() | {"content": a.json()["content"] | {"report": a.json()["content"]["report"] | {"summary": LONG}}}))(r.fetch())
    page.route("**/steps/map/rounds/5?*", long)
    page.fill("#snote", TEXT)
    page.press("#snote", "Tab")
    saved(page, server_url, lambda c: c.get("comment"))
    send_changes(page)
    page.wait_for_function("document.querySelectorAll('#rounds .stop').length === 5", timeout=8000)
    assert api(page, server_url, "/steps/map/rounds/5")["answers_comment"] is True
    page.wait_for_function(f"(({ANSWER})() || [])[2] === {json.dumps(LONG)}")
    assert page.evaluate(ANSWER)[3] == "zend" and page.input_value("#snote") == ""
    # the longest answer, his marks and his next comment together: nothing leaves the sun, at both widths
    page.fill("#snote", TEXT)
    page.press("#snote", "Tab")
    saved(page, server_url, lambda c: c.get("comment"))
    for size in ({"width": 1600, "height": 1000}, {"width": 1280, "height": 800}):
        page.set_viewport_size(size)
        for at in (SUN, f"round=5&{SUN}"):
            open_page(page, live_url(server_url, at))
            assert page.evaluate(ANSWER)[2] == LONG and page.evaluate(FITS), (size, at)
            assert at != SUN or "1 general comment" in page.inner_text("#sunstats .krow")
    # a reply with no general comment: the round that comes back shows no answer
    page.set_viewport_size({"width": 1600, "height": 1000})
    open_page(page, live_url(server_url, SUN))
    page.fill("#snote", "")
    saved(page, server_url, lambda c: "comment" not in c)
    send_changes(page)
    page.wait_for_function("document.querySelectorAll('#rounds .stop').length === 6", timeout=8000)
    page.wait_for_selector("#snote:enabled")
    assert api(page, server_url, "/steps/map/rounds/6")["answers_comment"] is False and page.evaluate(ANSWER) is None


def test_in_the_mock_the_sun_shows_the_agents_answer_in_current_changes_and_in_the_round_it_came_with(page):
    open_page(page, f"{MOCK}#{SUN}")
    assert page.evaluate(ANSWER)[::3] == ["The agents' answer", "zend"] and page.evaluate(ANSWER)[2].startswith("You rejected passwordless")
    open_page(page, f"{MOCK}#round=4&{SUN}")
    assert page.evaluate(ANSWER)[::3] == ["The agents' answer", None] and page.locator("#sunstats .verdict").count() == 1
    open_page(page, f"{MOCK}#round=3&{SUN}")
    assert page.evaluate(ANSWER) is None


def test_the_suns_comment_is_not_offered_where_nothing_can_be_marked(page, server_url):
    open_page(page, live_url(server_url, SUN))
    page.fill("#snote", TEXT)
    page.press("#snote", "Tab")
    saved(page, server_url, lambda c: c.get("comment"))
    for old in (1, 2, 3, 4):  # a round as it arrived: no field, and nothing of his comment
        open_page(page, live_url(server_url, f"round={old}&{SUN}"))
        page.wait_for_selector("#sunstats .ss")
        assert page.locator("#snote").count() == 0 and TEXT not in page.inner_text("#sunstats")
    api(page, server_url, "/steps/map/run", "post")
    api(page, server_url, "/steps/map/stop", "post")
    open_page(page, live_url(server_url, SUN))  # stopped
    page.wait_for_selector("#snote")
    assert page.is_disabled("#snote") and page.is_disabled("#sunstats .zend .donebtn")
    for design in ("done-sample", "failed-sample"):  # the map was accepted; the last round failed
        open_page(page, live_url(server_url, SUN, design))
        page.wait_for_selector("#snote")
        assert page.is_disabled("#snote")


def test_the_planets_only_map_of_the_zones_screen_has_no_field(page, server_url):
    page.goto(f"{server_url}/map/?project=%2Ftmp&design=zones-rounds&step=zones&round=1#{SUN}")
    page.wait_for_function("document.documentElement.classList.contains('zones-only') && !!document.querySelector('#sunstats .ss')")
    page.evaluate(DRAWN)
    assert page.locator("#snote").count() == 0 and page.locator("#sunstats").is_hidden()


def test_in_the_mock_the_suns_comment_is_counted_sent_and_undone(page):
    open_page(page, f"{MOCK}#{SUN}")
    assert page.get_attribute("#snote", "placeholder") == "Say something about the whole design…"
    page.fill("#snote", TEXT)
    assert page.inner_text("#cnt") == "1 general comment"
    page.press("#snote", "Enter")
    page.click("#save")
    page.click("[data-act=send]")
    assert "1 general comment" in page.inner_text("#pop")
    page.click("[data-act=json]")
    assert json.loads(page.inner_text("#pop pre"))["comment"] == TEXT
    page.click("[data-act=unsend]")
    page.click("#undo")
    assert page.inner_text("#cnt") == "nothing marked yet"
    page.evaluate("localStorage.clear()")
