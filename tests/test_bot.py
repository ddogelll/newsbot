import sys, time, json
from email.utils import formatdate
from pathlib import Path
import pytest, yaml, requests
sys.path.insert(0, str(Path(__file__).parent.parent))
import bot
CFG = KR = bot.load_cfg()
EMPTY = {"seen_links": [], "seen_titles": []}
BODY = ("Nvidia shares fell 3.5% on Monday after the Commerce Department said it would review export licenses. "
        "The company expects a charge of $5.5 billion in the first quarter. Analysts at Morgan Stanley cut the "
        "price target to $180 from $200. The Nasdaq Composite lost 1.2%. ") * 2
GOOD = {"n": 0, "ok": True, "tag": "미국·반도체", "title": "엔비디아 3.5% 하락, 수출 허가 재검토 여파",
        "lines": ["엔비디아 주가가 3.5% 내렸습니다.", "회사는 1분기 55억 달러의 비용을 예상했습니다."],
        "evidence": ["Nvidia shares fell 3.5% on Monday", "a charge of $5.5 billion in the first quarter"]}

def rss(items):
    return ("<rss version='2.0'><channel>" + "".join(
        f"<item><title>{t}</title><link>{l}</link><pubDate>{formatdate(ts)}</pubDate>{x}</item>"
        for t, l, ts, x in items) + "</channel></rss>").encode()

@pytest.mark.parametrize("line,ok", [
    ("9,400억 달러다", True), ("9,500억 달러다", False), ("1조 2,000억 달러다", True), ("25bp 내렸다", True),
    ("2027년 말까지다", True), ("12월에 결정한다", True), ("7% 올랐다", False), ("331-0으로 통과했다", True),
    ("10년물 금리다", True), ("3만 5,000명이다", True), ("0.94조 달러다", True), ("3분기 실적이다", True)])
def test_numbers(line, ok):
    src = ("alpha beta gamma. delta epsilon zeta. $940 billion, 1.2 trillion, a quarter-point cut by end of 2027, "
           "Dec. meeting, passed 331-0, 10-year yield, 35,000 people, third quarter")
    p = {"tag": "미국", "title": "제목", "lines": [line + "는 내용입니다.", "문장입니다."], "evidence": ["alpha beta gamma", "delta epsilon zeta"]}
    assert (bot.problems(p, src) == []) is ok, bot.problems(p, src)

def test_fake_evidence_link_question():
    assert bot.problems(GOOD, BODY) == []
    assert bot.problems({**GOOD, "evidence": ["Nvidia shares soared", GOOD["evidence"][0]]}, BODY)
    assert bot.problems({**GOOD, "title": "왜 하락했나?"}, BODY)
    assert bot.problems({**GOOD, "title": "@spam 참고"}, BODY)

def test_word_match():
    assert not bot.has_word("He said the chair", ["AI"]) and bot.has_word("New AI chip", ["ai"])
    assert bot.has_word("S&P 500 slides", ["S&P"]) and bot.has_word("미 연준은", ["연준"])

def test_google_feed_and_exclude():
    now = time.time()
    f = bot.parse_feed(rss([
        ("Nvidia falls - Reuters", "https://news.google.com/x", now - 60, "<source url='u'>Reuters</source>"),
        ("Nvidia stock forecast - The Motley Fool", "https://news.google.com/y", now, "<source url='u'>The Motley Fool</source>"),
        ("Nvidia old - AP", "https://news.google.com/z", now - 9e4, "<source url='u'>AP</source>")]),
        {"name": "Google News", "group": "해외"})
    assert f[0]["title"] == "Nvidia falls" and f[0]["outlet"] == "Reuters"
    assert [a["outlet"] for a in bot.prefilter(f, EMPTY, CFG, now)] == ["Reuters"]

def test_sec():
    d = {"filings": {"recent": {"form": ["4", "8-K"], "accessionNumber": ["1-1-1", "0001045810-26-000001"],
         "acceptanceDateTime": ["2026-12-16T22:04:49.000Z"] * 2, "primaryDocument": ["a", "nvda.htm"], "items": ["", "2.02"]}}}
    a, = bot.parse_sec(d, CFG["sec"])
    assert a["link"].endswith("/1045810/000104581026000001/nvda.htm")

def test_briefing_window():
    at = lambda h, m: bot.datetime(2026, 12, 22, h, m, tzinfo=bot.KST).timestamp()
    assert bot.before_briefing(at(6, 0), CFG) and bot.before_briefing(at(23, 0), CFG)
    assert not bot.before_briefing(at(10, 0), CFG)

def test_cross_check_needs_two_outlets():
    a = {"google": True, "outlet": "Reuters", "title": "t", "desc": "", "link": "g"}
    assert bot.build_source([a]) is None and bot.build_source([a, {**a, "outlet": "reuters"}]) is None
    assert bot.build_source([a, {**a, "outlet": "AP"}])["main"]["link"] == "g"

def test_channel():
    assert bot.parse_channel("<div class='tgme_widget_message_text js-x'>[속보]<br/>연준</div>") == ["[속보] 연준"]

class R:
    def __init__(s, content=b"", js=None, code=200):
        s.content, s.text, s._j, s.status_code, s.ok = content, content.decode(), js, code, code < 400
    def json(s): return s._j
    def raise_for_status(s):
        if not s.ok: raise requests.HTTPError(str(s.status_code))

@pytest.fixture
def world(monkeypatch, tmp_path):
    w = {"sent": [], "tg": "ok", "ai": 0, "drafts": [GOOD]}
    now = time.time()
    feed = rss([("Nvidia shares fall on export review", "https://www.cnbc.com/a", now - 300, "<description>d</description>")])
    def get(url, **k):
        if "cnbc.com/rs" in url: return R(feed)
        if url == "https://www.cnbc.com/a":
            return R(f"<html><body><article><h1>Nvidia</h1><p>{BODY}</p></article></body></html>".encode())
        return R(code=503)
    def post(url, json=None, **k):
        if "telegram" in url:
            if w["tg"] == "timeout": raise requests.ReadTimeout()
            if w["tg"] == "bad": return R(js={"ok": False, "description": "no rights"}, code=400)
            w["sent"].append(json["text"]); return R(js={"ok": True})
        w["ai"] += 1
        p = json["contents"][0]["parts"][0]["text"]
        if "데스크" in p: out = {"issues": [{"ids": [0, 99], "region": "해외", "issue": "엔비디아 하락", "importance": 4, "market_wrap": False, "posted_match": "", "development": "새사건"}]}
        else: out = {"posts": [w["drafts"].pop(0) if len(w["drafts"]) > 1 else w["drafts"][0]]}
        return R(js={"candidates": [{"content": {"parts": [{"text": __import__("json").dumps(out)}]}}]})
    monkeypatch.setattr(bot.requests, "get", get); monkeypatch.setattr(bot.requests, "post", post)
    monkeypatch.setattr(bot, "STATE", tmp_path / "state")
    if "old" not in w: (tmp_path / "state").mkdir(); (tmp_path / "state/seen.json").write_text('{"initialized": true}')
    monkeypatch.setenv("AI_API_KEY", "x"); monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "SECRET")
    return w

def test_live_once(world):
    bot.run("live", CFG); n = world["ai"]; bot.run("live", CFG)
    assert len(world["sent"]) == 1 and world["ai"] == n     # 두 번째 실행은 AI도 안 부름
    t = world["sent"][0]; print(t)
    assert t.startswith("<b>[미국·반도체] 엔비디아") and '<a href="https://www.cnbc.com/a">원문 보기(CNBC)</a>' in t

def test_bad_draft_rewritten(world):
    world["drafts"] = [{**GOOD, "title": "엔비디아 9% 급락"}, GOOD]
    bot.run("live", CFG); assert len(world["sent"]) == 1 and "9%" not in world["sent"][0]

def test_always_bad_never_sent(world):
    world["drafts"] = [{**GOOD, "title": "엔비디아 9% 급락"}]
    bot.run("live", CFG); assert world["sent"] == []

def test_dry_sends_nothing(world):
    bot.run("dry", CFG); assert world["sent"] == [] and "posted" not in (bot.STATE / "seen.json").read_text()

def test_timeout_not_resent(world):
    world["tg"] = "timeout"; bot.run("live", CFG); world["tg"] = "ok"; bot.run("live", CFG)
    assert world["sent"] == []

def test_rejected_send_retries_next_run(world, capsys):
    world["tg"] = "bad"
    with pytest.raises(RuntimeError): bot.run("live", CFG)
    world["tg"] = "ok"; bot.run("live", CFG)
    assert len(world["sent"]) == 1 and "SECRET" not in capsys.readouterr().out


# ---------- 국내 ----------
KBODY = ("삼성전자가 미국 고객사와 5조 2,000억원 규모의 반도체 공급 계약을 맺었다고 22일 공시했다. 계약 기간은 2030년까지다. "
         "이는 지난해 매출의 1.7%에 해당한다. 삼성전자 주가는 장중 4.1% 올랐다. ") * 4
KGOOD = {"n": 0, "ok": True, "tag": "국내", "title": "삼성전자, 5조2,000억원 공급 계약 <공시>",
         "lines": ["삼성전자가 5조 2,000억원 규모의 공급 계약을 공시했습니다.", "주가는 장중 4.1% 올랐습니다."],
         "evidence": ["5조 2,000억원 규모의 반도체 공급 계약", "삼성전자 주가는 장중 4.1% 올랐다"]}

@pytest.fixture
def kr(world, monkeypatch):
    (bot.STATE / "seen.json").unlink()
    now = time.time()
    w = {**world, "items": [("코스피 상승 출발", "https://www.yna.co.kr/old", now - 600, "")], "n": 0, "chat": None, "pick": [0]}
    def get(url, **k):
        if "economy.xml" in url: return R(rss(w["items"]))
        if "news.google" in url: return R(rss(w.get("google", []))) if w.get("google") else R(code=503)
        if url.endswith("/a"): return R(f"<html><body><article><h1>x</h1><p>{KBODY}</p></article></body></html>".encode())
        return R(code=503)
    def post(url, json=None, **k):
        if "telegram" in url:
            w["sent"].append(json); return R(js={"ok": True})
        w["n"] += 1
        p = json["contents"][0]["parts"][0]["text"]
        out = ({"issues": [{"ids": w["pick"], "region": "국내", "issue": "계약", "importance": 5, "market_wrap": False, "posted_match": "", "development": "새사건"}]} if "데스크" in p else {"posts": [KGOOD]})
        return R(js={"candidates": [{"content": {"parts": [{"text": __import__("json").dumps(out)}]}}]})
    monkeypatch.setattr(bot.requests, "get", get); monkeypatch.setattr(bot.requests, "post", post)
    w["sent"] = []
    w["new"] = ("삼성전자 5조2천억 공급계약", "https://www.yna.co.kr/a", now - 60, "")
    return w

def test_kr_config_and_filter():
    now = time.time()
    assert len(KR["feeds"]) == 10 and len(KR["groups"]["국내"]["include_regex"]) > 150
    mk = lambda t, age=0: {"title": t, "link": t, "t": now - age, "google": False, "group": "국내"}
    ok = lambda t, age=0: bool(bot.prefilter([mk(t, age)], EMPTY, KR, now))
    assert ok("삼성전자 대규모 수주") and ok("kospi 급락") and not ok("오늘 날씨 맑음")
    assert not ok("[MK시그널] 삼성전자 매수") and not ok("[코스피] 장종료 2.2% 하락") and not ok("[외환] 원/달러 환율 15:30 기준가")
    assert ok("삼성전자 수주", 5 * 3600) and not ok("삼성전자 수주", 7 * 3600)

def test_kr_max_15_per_feed():
    f = rss([(f"코스피 {i}", f"u{i}", time.time(), "") for i in range(30)])
    assert len(bot.parse_feed(f, KR["feeds"][0])) == 15

def test_kr_baseline_then_send(kr):
    bot.run("live", KR)
    st = json.loads((bot.STATE / "seen.json").read_text("utf-8"))
    assert kr["sent"] == [] and kr["n"] == 0 and st["initialized"] and st["seen_links"] == ["https://www.yna.co.kr/old"]
    kr["items"].insert(0, kr["new"]); bot.run("live", KR); bot.run("live", KR)
    m, = kr["sent"]; print(m["text"])
    assert m["parse_mode"] == "HTML" and m["text"].startswith("<b>[국내 속보] 삼성전자") and "&lt;공시&gt;" in m["text"]
    assert '<a href="https://www.yna.co.kr/a">원문 보기(연합뉴스)</a> · @newspaper82' in m["text"]

def test_kr_chat_id(kr, monkeypatch):
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "-1001"); bot.run("live", KR)
    kr["items"].insert(0, kr["new"]); bot.run("live", KR); assert kr["sent"][0]["chat_id"] == "-1001"

def test_kr_without_ai(kr, monkeypatch):
    monkeypatch.delenv("AI_API_KEY"); bot.run("live", KR)
    kr["items"][:0] = [kr["new"], ("코스피 사이드카 발동", "https://www.yna.co.kr/s", time.time(), "")]
    bot.run("live", KR); bot.run("live", KR)
    assert len(kr["sent"]) == 1 and "사이드카" in kr["sent"][0]["text"] and kr["n"] == 0

def test_unverified_held_without_repeat_calls(kr):
    bot.run("live", KR); g = lambda o, i: (f"삼성전자 대형 계약 {i} - {o}", f"https://news.google.com/{i}", time.time() - 60, f"<source url='u'>{o}</source>")
    kr["google"] = [g("한경", 1)]
    bot.run("live", KR); bot.run("live", KR); assert kr["n"] == 1 and kr["sent"] == []
    kr["google"].append(g("서경", 2)); kr["pick"] = [0, 1]; bot.run("live", KR); assert kr["n"] >= 3

def test_seen_limit(monkeypatch, tmp_path):
    monkeypatch.setattr(bot, "STATE", tmp_path); st = bot.load_state(KR, 0)
    for i in range(1500): bot.mark(st, {"link": str(i), "title": str(i)})
    bot.save_state(st, KR, 0); assert len(st["seen_links"]) == 1000 and st["seen_links"][0] == "1499"

def test_all_feeds_fail(kr, monkeypatch):
    monkeypatch.setattr(bot.requests, "get", lambda *a, **k: R(code=503))
    with pytest.raises(RuntimeError): bot.run("live", KR)

def test_mixed_regions_one_ai_call(kr, monkeypatch):
    bot.run("live", KR); old = bot.requests.get
    ov = rss([("Nvidia shares fall on export review", "https://www.cnbc.com/b/a", time.time() - 60, "")])
    monkeypatch.setattr(bot.requests, "get", lambda u, **k: R(ov) if "10000664" in u else
        R(f"<html><body><article><p>{BODY}</p></article></body></html>".encode()) if "cnbc.com/b" in u else old(u, **k))
    kr["items"].insert(0, kr["new"]); post0 = bot.requests.post
    def post(url, json=None, **k):
        if "telegram" in url: return post0(url, json=json, **k)
        kr["n"] += 1; p = json["contents"][0]["parts"][0]["text"]
        if "데스크" in p:
            i = lambda s: int(next(l for l in p.splitlines() if s in l and l[0].isdigit()).split(".")[0])
            out = {"issues": [{"ids": [i("삼성전자 5조")], "region": "국내", "issue": "a", "importance": 5, "market_wrap": False, "posted_match": "", "development": "새사건"},
                              {"ids": [i("Nvidia shares fall")], "region": "해외", "issue": "b", "importance": 3, "market_wrap": False, "posted_match": "", "development": "새사건"}]}
        else: out = {"posts": [KGOOD, {**GOOD, "n": 1}]}
        return R(js={"candidates": [{"content": {"parts": [{"text": __import__("json").dumps(out)}]}}]})
    monkeypatch.setattr(bot.requests, "post", post); bot.run("live", KR)
    assert [m["text"][:9] for m in kr["sent"]] == ["<b>[국내 속보", "<b>[미국·반도"[:9]] and kr["n"] == 3  # 고르기, 쓰기, 중복 검사 한 번씩

def test_domestic_needs_higher_importance(monkeypatch):
    a = {"title": "t", "outlet": "o", "desc": "", "link": "l"}
    for region, n in (("국내", 0), ("해외", 1)):
        monkeypatch.setattr(bot, "ask", lambda *_: {"issues": [{"ids": [0], "region": region, "issue": "", "importance": 3, "market_wrap": False, "posted_match": "", "development": "새사건"}]})
        assert len(bot.select([a], [], CFG)) == n

def test_plunge_needs_percent():
    p = {**GOOD, "title": "엔비디아 급락", "lines": ["엔비디아 주가가 내렸습니다.", "회사는 비용을 예상했습니다."]}
    assert any("등락률" in b for b in bot.problems(p, BODY))
    assert bot.problems({**p, "title": "엔비디아 3.5% 급락"}, BODY) == []

def test_reaction_to_posted_issue_dropped(monkeypatch):
    a = {"title": "t", "outlet": "o", "desc": "", "link": "l"}
    for match, dev, n in (("S.6088 통과", "반응", 0), ("S.6088 통과", "새사건", 0), ("S.6088 통과", "공식진전", 1), ("", "새사건", 1), ("", "재탕", 0)):
        monkeypatch.setattr(bot, "ask", lambda *_: {"issues": [{"ids": [0], "region": "해외", "issue": "", "importance": 5,
            "market_wrap": False, "posted_match": match, "development": dev}]})
        assert len(bot.select([a], [], CFG)) == n, (match, dev)

def test_test_mode_sends_one_marked_message(world):
    bot.run("test", CFG); assert len(world["sent"]) == 1 and "[테스트]" in world["sent"][0] and world["ai"] == 0

def test_polite_endings_required():
    assert any("~니다" in b for b in bot.problems({**GOOD, "lines": ["엔비디아 주가가 3.5% 내렸다.", GOOD["lines"][1]]}, BODY))

def test_already_sent():
    old = ["이탈리아, 우크라이나에 최대 2조 8천억 원 규모 군사 지원 승인 / 이탈리아가", "[미국·반도체] 엔비디아 3.5% 하락, 수출 허가 재검토 여파 엔비디아"]
    assert bot.already_sent("이탈리아, 우크라이나에 최대 2조8천억원 규모 군사 지원 승인", old)
    assert bot.already_sent("엔비디아 3.5% 하락, 수출 허가 재검토 여파", old)
    assert not bot.already_sent("엔비디아, 새 AI 칩 공개", old) and not bot.already_sent("독일, 우크라이나에 방공망 지원 승인", old)

def test_same_story_in_channel_not_resent(world, monkeypatch):
    monkeypatch.setattr(bot, "channel_posts", lambda cfg: ["[미국·반도체] " + GOOD["title"] + " 엔비디아 주가가"])
    bot.run("live", CFG); assert world["sent"] == []

def test_spelled_out_acronyms_rejected():
    p = lambda x: {**GOOD, "lines": [x, GOOD["lines"][1]]}
    assert any("한글로" in b for b in bot.problems(p("에스앤피가 등급을 에이에이 마이너스로 내렸습니다."), BODY))
    assert bot.problems(p("S&P가 등급을 AA-로 내렸습니다."), BODY) == []

def test_no_decision_articles_dropped(monkeypatch):
    a = {"title": "t", "outlet": "o", "desc": "", "link": "l"}
    for issue, n in (("트럼프, 수출통제 법안 서명 고심", 0), ("트럼프, 수출통제 법안 서명", 1)):
        monkeypatch.setattr(bot, "ask", lambda *_: {"issues": [{"ids": [0], "region": "해외", "issue": issue, "importance": 5,
            "market_wrap": False, "posted_match": "", "development": "새사건"}]})
        assert len(bot.select([a], [], CFG)) == n

def test_photo_card(monkeypatch):
    import api
    got = []
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "x")
    monkeypatch.setattr(api.requests, "post", lambda u, json=None, **k: got.append(json["link_preview_options"]) or R(js={"ok": True}))
    for link in ("https://www.yna.co.kr/a", "https://news.google.com/a", ""): api.send("t", CFG, link)
    api.send("t", {**CFG, "photo_card": False}, "https://www.yna.co.kr/a")
    assert got == [{"url": "https://www.yna.co.kr/a", "prefer_large_media": True}] + [{"is_disabled": True}] * 3


# ---------- 12/24 수정 ----------
def pick(monkeypatch, issue, **k):
    a = {"title": issue, "outlet": "o", "desc": "", "link": "l"}
    monkeypatch.setattr(bot, "ask", lambda *_: {"issues": [{"ids": [0], "region": "국내", "issue": issue, "importance": 5,
        "market_wrap": False, "posted_match": "", "development": "새사건", **k}]})
    return len(bot.select([a], [], CFG))

@pytest.mark.parametrize("issue,n", [
    ("대법원, 이혼 소송 상고심에서 재산분할 9440억 원 확정", 1), ("재항고심서 삼성전자 승소", 1), ("방미심위 광고심의 규정 개정", 1),
    ("트럼프, 법안 서명 고심", 0), ("트럼프 '고심' 깊어져", 0), ("반도체 업계 촉각", 0), ("금리 인상 두고 딜레마", 0)])
def test_analysis_words_only_as_words(monkeypatch, issue, n):
    assert pick(monkeypatch, issue) == n

def test_weak_kinds_dropped(monkeypatch):
    assert pick(monkeypatch, "삼성전자 대형 수주", weak="없음") == 1
    for w in bot.WEAK[1:]:
        assert pick(monkeypatch, "인천시·수은 협약", weak=w) == 0

def test_company_names_fixed_not_rejected(monkeypatch):
    p = {**GOOD, "title": "에스케이하이닉스 3.5% 하락", "lines": ["에스케이하이닉스가 3.5% 내렸습니다.", "에스앤피가 에이아이 기업 등급을 에이에이 마이너스로 내렸습니다."]}
    monkeypatch.setattr(bot, "ask", lambda *_: {"posts": [p]})
    d = bot.write([{"issue": "i", "source": {"text": BODY}}], CFG)[0]
    assert d["title"] == "SK하이닉스 3.5% 하락" and d["lines"] == ["SK하이닉스가 3.5% 내렸습니다.", "S&P가 AI 기업 등급을 AA-로 내렸습니다."]

def test_near_duplicate_title():
    old = ["한국은행과 농협중앙회 등 174개 공공기관 지방 이전 확정 / 정부는 23일 정부서울청사에서 합동 브리핑을 열었습니다."]
    assert bot.already_sent("한국은행과 농협중앙회 등 174개 공공기관 내년 하반기 지방 이전 확정", old)
    assert not bot.already_sent("한국은행과 농협중앙회 등 174개 공공기관 지방 이전 계획 전면 철회", old)
    assert not bot.already_sent("한국은행과 농협중앙회 등 180개 공공기관 내년 하반기 지방 이전 확정", old)


# ---------- 12/29 수정: 입장이 바뀐 기사는 새 소식 ----------
HESITATE = "도널드 트럼프 미국 대통령, 대중 반도체 수출통제 법안 서명에 두고보자며 고심 표명 / 도널드 트럼프 미국 대통령은 대중 반도체 수출통제 강화 법안의 서명 여부에 대해"
SIGN = ["도널드 트럼프 미국 대통령, 대중국 반도체 수출통제 강화법 서명 방침 표명", "도널드 트럼프 미국 대통령 대중국 반도체 수출통제 강화법 서명 방침 밝혀",
        "도널드 트럼프 미국 대통령, 대중 반도체 수출통제법안 서명 방침 밝혀"]

@pytest.mark.parametrize("title", SIGN)
def test_changed_stance_is_new(title):
    assert not bot.already_sent(title, [HESITATE])

def test_same_stance_again_is_blocked():
    old = [HESITATE, SIGN[0] + " / 트럼프 대통령은 NBC 인터뷰에서 곧 서명하겠다고 말했습니다."]
    assert bot.already_sent(SIGN[1], old) and bot.already_sent(SIGN[2], old)
    assert not bot.already_sent("도널드 트럼프 미국 대통령, 대중국 반도체 수출통제 강화법 서명 거부 표명", old)

def test_after_hesitation_decided(monkeypatch):
    assert pick(monkeypatch, "트럼프, 고심 끝에 수출통제법 서명") == 1
    assert pick(monkeypatch, "트럼프, 수출통제법 서명 고심") == 0


# ---------- 12/29 수정: 연합뉴스식 금액, 같은 사건 되풀이 ----------
@pytest.mark.parametrize("text,value", [
    ("2천738억원", 2738e8), ("1천803억", 1803e8), ("13조4천억원", 13.4e12), ("1억7천872만원", 1.7872e8), ("2만9천990달러", 29990),
    ("7천383차례", 7383), ("1조 2,000억", 1.2e12), ("3만 5,000명", 35000), ("5천만", 5e7), ("6천184만", 61840000), ("0.94조", 9.4e11),
    ("3천5백억", 3500e8), ("2,738억", 2738e8), ("2천500억달러", 2500e8)])
def test_yonhap_amounts(text, value):
    (v, _), = bot.korean_numbers(text)
    assert v == pytest.approx(value)

def test_yonhap_amount_accepted_wrong_amount_rejected():
    src = "alpha beta gamma. delta epsilon zeta. 수주 규모는 2천738억원, 이익은 1천803억원이다."
    p = lambda x: {"tag": "국내", "title": "제목", "lines": [x, "문장입니다."], "evidence": ["alpha beta gamma", "delta epsilon zeta"]}
    assert bot.problems(p("2,738억원과 1,803억원입니다."), src) == [] and bot.problems(p("2천738억원입니다."), src) == []
    assert bot.problems(p("2,783억원입니다."), src) and bot.problems(p("2,738조원입니다."), src)

def test_repeated_story_dropped(monkeypatch):
    now = 1e9; st = {"posted": [{"t": now - 300, "text": "트럼프, 쿠바 군사시설 공습 / 파괴했습니다."}]}
    done = {0: {"title": "쿠바 정밀 타격 단행", "lines": ["a"]}, 1: {"title": "쿠바, 단교 선언", "lines": ["b"]}, 2: {"title": "쿠바 표적에 폭탄 32발 투하", "lines": ["c"]}}
    ans = {"items": [{"n": 0, "same": 0, "change": "설명만 다름"}, {"n": 1, "same": -1, "change": "다른사건"}, {"n": 2, "same": 0, "change": "설명만 다름"}]}
    monkeypatch.setattr(bot, "ask", lambda *_: ans); assert bot.repeated(done, st, now, CFG) == {0}
    assert bot.repeated(done, {"posted": [{"t": now - 4 * 86400, "text": "x"}]}, now, CFG) == set()      # 최근 글이 없으면 AI도 안 부름
    def boom(*_): raise RuntimeError("x")
    monkeypatch.setattr(bot, "ask", boom); assert bot.repeated(done, st, now, CFG) == set()               # 검사 실패로 속보를 잃지 않음

def test_repeat_check_stops_sending(world, monkeypatch):
    (bot.STATE / "seen.json").write_text(json.dumps({"initialized": True, "posted": [{"t": time.time() - 60, "text": "엔비디아 3.5% 내려 / 미 상무부가 칩 수출 허가를 재검토"}]}), "utf-8")
    real = bot.ask
    monkeypatch.setattr(bot, "ask", lambda c, p, s: {"items": [{"n": 0, "same": 0, "change": "설명만 다름"}]} if "중복 검사" in p else real(c, p, s))
    bot.run("live", CFG); assert world["sent"] == []
    assert "https://www.cnbc.com/a" in json.loads((bot.STATE / "seen.json").read_text("utf-8"))["seen_links"]
