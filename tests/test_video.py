"""The daily video: what it may say, when it is made, and that it is published once."""

import json
import socket
import threading
from datetime import UTC, datetime
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

import httpx
import pytest
import respx

from warrenbot.config import SecretsConfig

pytest.importorskip("numpy")
import daily  # noqa: E402
import facts  # noqa: E402
import publish  # noqa: E402
import signin  # noqa: E402
import timeline  # noqa: E402
import voice  # noqa: E402
import write  # noqa: E402


@pytest.fixture
def exported() -> dict:
    day = "2026-12-23"
    return {
        "equity_curve": [
            {"date": "2026-12-22", "bot_unit_nav": 100.0, "sp500_unit_nav": 100.0, "free_cash": 3000.0, "total_nav": 30000.0},
            {"date": day, "bot_unit_nav": 99.5, "sp500_unit_nav": 101.0, "free_cash": 1000.0, "total_nav": 29850.0},
        ],
        "recent_runs": [{"id": 1, "run_mode": "MARKET_SESSION", "status": "COMPLETED", "started_at": f"{day}T15:00:00+00:00", "summary_markdown": "Screened **12** companies and kept 2 of them."}],
        "latest_positions": [{"ticker": "MSFT_US_EQ", "yf_symbol": "MSFT", "instrument_type": "STOCK", "averagePrice": 464.0, "weight_pct": 3.5}],
        "theses": [
            {"yf_symbol": s, "t212_ticker": f"{s}_US_EQ", "company_name": n, "status": "WATCHING", "conviction": 3, "bull_case": "", "bear_case": "", "red_team_verdict": "", "created_at": "2026-12-20", "updated_at": "2026-12-20"}
            for s, n in (("MSFT", "Microsoft"), ("TMUS", "T-Mobile US"), ("PGR", "Progressive"))
        ],
        "price_history": {s: {"dates": [f"2026-12-{d:02}" for d in range(1, 24)], "closes": [float(last)] * 23} for s, last in (("MSFT", 460), ("TMUS", 170), ("PGR", 230))},
        "armed_alerts": [{"yf_symbol": s, "metric": "PRICE", "operator": "<=", "threshold": t, "created_at": day} for s, t in (("TMUS", 156.0), ("PGR", 212.0))],
        "recent_orders": [{"t212_ticker": "MSFT_US_EQ", "side": "BUY", "status": "NEW", "requested_notional_ccy": 1049.92, "reasoning": "", "created_at": day}],
        "episodic_memories": [],
        "research_tasks": [],
    }


@pytest.fixture
def known(exported) -> dict:
    return facts.build(exported, "2026-12-23")


def draft(**changes) -> write.Draft:
    line = lambda scene, phrases, title=(), subjects=(): {"scene": scene, "phrases": phrases, "title": list(title), "subjects": list(subjects), "count": "", "kept": ""}  # noqa: E731
    base = {
        "angle": "I bought Microsoft and fell behind.", "headline": "I bought one company", "summary": "I bought Microsoft for {MSFT.traded}.", "hero": "Day {day}", "notes": [],
        "lines": [
            line("hook", ["I finally bought something today.", "It took me a while to dare."]),
            line("trade", ["I put {MSFT.traded} into Microsoft,", "at {MSFT.paid} a share.", "That makes it {MSFT.weight} of everything I own."], ["First pick"], ["MSFT"]),
            line("score", ["Since {start}, I'm {me_total}.", "The S&P 500 is {index_total}.", "So I'm {gap}."]),
            line("alarms", ["For everything else I set a price alarm.", "T-Mobile, at {TMUS.alarm}.", "Progressive, at {PGR.alarm}."], ["Still too dear"], ["TMUS", "PGR"]),
            line("statement", ["The rest of me is still cash,", "and cash has never beaten anything."], ["Slow and", "a little late"]),
        ],
    }  # fmt: skip
    return write.Draft(**(base | changes))


def test_numbers_are_spoken_as_people_say_them():
    assert [facts.spell(n) for n in (0, 20, 156, 1050, 0.6)] == ["zero", "twenty", "one hundred fifty-six", "one thousand fifty", "zero point six"]
    assert facts.dollars(156.2, "").say == "one hundred fifty-six dollars"
    assert facts.euros(1049.92, "") == facts.Token("€1,050", "one thousand fifty euros", "")
    assert [facts.ordinal(n)[1] for n in (1, 12, 20, 23)] == ["first", "twelfth", "twentieth", "twenty-third"]


def test_direction_is_part_of_the_number(known):
    show = {k: t.show for k, t in known["tokens"].items()}
    assert (show["me_total"], show["index_total"], show["gap"]) == ("down 0.5%", "up 1%", "1.5 points behind")
    assert facts.moved(0.04, "").show == "flat"
    assert show["TMUS.to_go"] == "8.2%"


def test_a_good_draft_passes(known):
    assert write.rules(draft(), known, []) == []
    lines = write.finish(draft(), known)["lines"]
    assert lines[-1]["scene"] == "signoff"
    assert lines[1]["phrases"][0]["show"] == "I put €1,050 into Microsoft,"


@pytest.mark.parametrize(
    ("words", "why"),
    [
        ("I spent 1,050 euros today.", "not a token"),
        ("I set three alarms today.", "not a token"),
        ("This is only a demo account.", "what kind of money"),
        ("None of it is real money.", "what kind of money"),
        ("At least the cash is actually mine.", "what kind of money"),
        ("I'm WarrenBOTfett.", "never name"),
        ("Buffett would be proud of me.", "never name"),
        ("You should buy it too.", "advice"),
        ("The company faces a lawsuit.", "accusations"),
        ("I'm down {me_total}.", "already says"),
        ("I paid {MSFT.price}.", "no token"),
        ("What a day!", "exclamation"),
    ],
)
def test_forbidden_words_are_refused(known, words, why):
    d = draft()
    d.lines[0].phrases[0] = words
    assert any(why in problem for problem in write.rules(d, known, []))


def test_a_trade_cannot_be_left_out(known):
    d = draft()
    d.lines[1].scene, d.lines[1].subjects = "company", ["MSFT"]
    assert any("needs its own trade scene" in p for p in write.rules(d, known, []))


def test_the_cash_like_fund_is_never_called_an_sp500_fund(exported):
    order = lambda ticker, side: {"t212_ticker": ticker, "side": side, "status": "NEW", "requested_notional_ccy": 27000.0, "reasoning": "", "created_at": "2026-12-23"}  # noqa: E731
    exported["recent_orders"] = [order("SXR8d_EQ", "SELL"), order("DBXTd_EQ", "BUY")]
    exported["latest_positions"].append({"ticker": "DBXTd_EQ", "yf_symbol": "XEON.DE", "instrument_type": "ETF", "category": "Cash-Like Fund", "averagePrice": 151.2, "weight_pct": 91.2})
    moved = facts.build(exported, "2026-12-23")
    assert moved["events"][:2] == ["SELL an S&P 500 fund (symbol FUND)", "BUY a fund that behaves like cash (symbol CASHFUND)"]
    assert "fund_share" not in moved["tokens"] and moved["tokens"]["cash_fund_share"].show == "91%"
    account = moved["stage"]["account"]
    assert (account["fund"], account["cashFund"], [s["symbol"] for s in account["stocks"]]) == (0, 91.2, ["MSFT"])

    d = draft(headline="I left the S&P 500", summary="I sold my S&P 500 fund.")
    sale, purchase = d.lines[1], d.lines[1].model_copy()
    sale.subjects, sale.phrases = ["FUND"], ["I sold my whole S&P 500 fund,", "all {FUND.traded} of it."]
    purchase.subjects, purchase.phrases = ["CASHFUND"], ["Now {cash_fund_share} of me waits in a new fund,", "one that behaves like cash."]
    assert "today's trade in CASHFUND needs its own trade scene" in write.rules(d, moved, [])
    d.lines.insert(2, purchase)
    assert write.rules(d, moved, []) == []


def test_a_draft_without_lines_is_refused_not_a_crash(known):
    assert write.rules(draft(lines=[]), known, [])


def test_a_number_from_the_report_needs_its_exact_quote(known):
    note = lambda quote, number="12": [write.Note(key="seen", number=number, quote=quote)]  # noqa: E731
    assert write.rules(draft(notes=note("Screened 12 companies and kept")), known, []) == []
    assert write.rules(draft(notes=note("Screened 15 companies and kept", "15")), known, [])
    assert write.rules(draft(notes=note("Screened 12 companies and kept", "2")), known, [])


def test_captions_follow_the_words_and_wrong_numbers_are_noticed():
    lines = [{"phrases": [{"show": "I'm up 1.6%,"}, {"show": "and T-Mobile is at $156."}]}]
    heard = [("I'm", 0.3, 0.4), ("up", 0.5, 0.6), ("1.6%", 0.7, 1.2), ("and", 1.5, 1.6), ("T-Mobile", 1.7, 2.1), ("is", 2.2, 2.3), ("at", 2.3, 2.4), ("156.", 2.5, 3.0)]
    starts, wrong = timeline.align(lines, [(0.25, 3.1)], heard)
    assert starts == [[0.25, 1.5]] and not wrong
    heard[-1] = ("166.", 2.5, 3.0)
    assert timeline.align(lines, [(0.25, 3.1)], heard)[1]


@pytest.mark.parametrize(
    ("runs", "now", "expected"),
    [
        ([("MARKET_SESSION", "2026-12-29T15:00")], "2026-12-29T15:05", None),
        ([("SNAPSHOT_ONLY", "2026-12-29T21:20")], "2026-12-29T21:25", "2026-12-29"),
        ([("SNAPSHOT_ONLY", "2026-12-29T21:20"), ("SNAPSHOT_ONLY", "2026-12-30T02:07")], "2026-12-30T02:10", "2026-12-29"),
        ([("SNAPSHOT_ONLY", "2026-12-29T21:20")], "2026-12-30T15:05", None),
        ([("DEEP_RESEARCH", "2026-12-27T16:00")], "2026-12-27T16:10", "2026-12-27"),
    ],
)
def test_when_a_video_is_due(runs, now, expected):
    data = {"recent_runs": [{"run_mode": m, "status": "COMPLETED", "started_at": f"{at}:00+00:00"} for m, at in runs]}
    assert daily.due(data, datetime.fromisoformat(now).replace(tzinfo=UTC)) == expected


@pytest.fixture
def episode(tmp_path, monkeypatch, known):
    (tmp_path / "script.json").write_text(json.dumps(write.finish(draft(), known)))
    (tmp_path / "video.mp4").write_bytes(b"0123456789")
    monkeypatch.setattr(publish.time, "sleep", lambda _: None)
    monkeypatch.setattr(publish, "load_secrets", lambda *_: SecretsConfig(youtube_client_id="id", youtube_client_secret="secret", youtube_refresh_token="token"))
    return tmp_path


def signed_in(name: str = "WarrenBOTfett", found: str = publish.CHANNEL_ID) -> None:
    respx.post(publish.TOKEN).respond(json={"access_token": "a", "refresh_token": "lasting"})
    respx.get(publish.CHANNELS).respond(json={"items": [{"id": found, "snippet": {"title": name}}]})


@respx.mock
def test_publishing_sends_the_whole_video_even_if_the_connection_breaks(episode):
    signed_in()
    opened = respx.post(publish.UPLOAD).respond(headers={"location": "https://upload.test/1"})
    done = httpx.Response(201, json={"id": "abc", "status": {"privacyStatus": "public"}})
    sent = respx.put("https://upload.test/1").mock(side_effect=[httpx.WriteError("broken"), httpx.Response(308, headers={"range": "bytes=0-3"}), done])
    publish.publish(episode, 35)
    assert sent.calls.last.request.content == b"456789"
    assert sent.calls.last.request.headers["content-range"] == "bytes 4-9/10"
    details = json.loads(opened.calls.last.request.content)
    assert details["status"] == {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}
    assert "demo" not in json.dumps(details).lower()
    assert "https://warrenbotfett.vercel.app/runs/35\n" in details["snippet"]["description"]
    assert json.loads(publish.note(episode).read_text())["id"] == "abc" and publish.known(episode)


@respx.mock
def test_a_refused_sign_in_uploads_nothing_and_can_be_tried_again(episode):
    respx.post(publish.TOKEN).respond(400, json={"error": "invalid_grant"})
    with pytest.raises(SystemExit, match="signin.py"):
        publish.publish(episode, 35)
    assert not publish.known(episode)


@respx.mock
def test_an_unclear_upload_is_never_repeated(episode):
    signed_in()
    respx.post(publish.UPLOAD).respond(headers={"location": "https://upload.test/1"})
    respx.put("https://upload.test/1").respond(503)
    with pytest.raises(SystemExit, match="YouTube Studio"):
        publish.publish(episode, 35)
    assert publish.known(episode)


@respx.mock
def test_a_video_that_youtube_keeps_private_is_reported(episode):
    signed_in()
    respx.post(publish.UPLOAD).respond(headers={"location": "https://upload.test/1"})
    respx.put("https://upload.test/1").respond(json={"id": "abc", "status": {"privacyStatus": "private"}})
    with pytest.raises(SystemExit, match="made it private"):
        publish.publish(episode, 35)
    assert publish.known(episode)


@pytest.fixture
def browser(monkeypatch, tmp_path):
    """Google's sign-in page, played by a thread that first opens a silent connection, as Chrome does."""
    saved, spare = [], []

    def visit(address: str, **changed: str) -> None:
        ask = {k: v[0] for k, v in parse_qs(urlparse(address).query).items()}
        back = urlparse(ask["redirect_uri"])
        spare.append(socket.create_connection((back.hostname, back.port)))
        reply = {"code": "one-time", "state": ask["state"]} | changed
        urlopen(f"{ask['redirect_uri']}/?" + "&".join(f"{k}={v}" for k, v in reply.items())).read()

    def use(**changed: str) -> list:
        monkeypatch.setattr(signin.webbrowser, "open", lambda address: threading.Thread(target=visit, args=(address,), kwargs=changed).start())
        return saved

    monkeypatch.setattr(signin, "load_secrets", lambda *_: SecretsConfig(youtube_client_id="id", youtube_client_secret="secret"))
    monkeypatch.setattr(signin, "resolve_sops_secrets_file", lambda *_, **__: tmp_path / "secrets.sops.yaml")
    monkeypatch.setattr(signin, "find_sops_binary", lambda: "sops")
    monkeypatch.setattr(signin, "subprocess", SimpleNamespace(run=lambda args, **options: saved.append((args, options["input"]))))
    yield use
    for connection in spare:
        connection.close()


@respx.mock
def test_sign_in_saves_the_permission_without_showing_it(browser, capsys):
    signed_in()
    saved = browser()
    signin.main()
    form = parse_qs(respx.calls[1].request.content.decode())  # the first call only checks the client
    assert form["code"] == ["one-time"] and form["code_verifier"]
    args, value = saved[0]
    assert value == '"lasting"' and "lasting" not in " ".join(args)
    assert "lasting" not in capsys.readouterr().out


@respx.mock
@pytest.mark.parametrize("changed", [{"state": "someone-else"}, {"error": "access_denied"}])
def test_a_wrong_or_refused_sign_in_saves_nothing(browser, changed):
    respx.post(publish.TOKEN).respond(400, json={"error": "invalid_grant"})
    saved = browser(**changed)
    with pytest.raises(SystemExit):
        signin.main()
    assert not saved


@respx.mock
def test_signing_in_with_the_personal_channel_saves_nothing(browser):
    signed_in("Some Person", "UC-personal")
    saved = browser()
    with pytest.raises(SystemExit, match="You chose Some Person, not WarrenBOTfett"):
        signin.main()
    assert not saved


@respx.mock
@pytest.mark.parametrize("answer", [{"items": [{"id": "UC-other", "snippet": {"title": name}}]} for name in ("Some Person", "WarrenBOTfett")] + [{"items": []}, {}])
def test_nothing_is_uploaded_to_another_channel(episode, answer):
    respx.post(publish.TOKEN).respond(json={"access_token": "a"})
    respx.get(publish.CHANNELS).respond(json=answer)
    with pytest.raises(SystemExit, match="not for the WarrenBOTfett channel") as stopped:
        publish.publish(episode, 35)
    assert "Some Person" not in str(stopped.value)  # the job's log is public
    assert not publish.known(episode)


@respx.mock
def test_nothing_is_uploaded_if_the_channel_is_unknown(episode):
    respx.post(publish.TOKEN).respond(json={"access_token": "a"})
    respx.get(publish.CHANNELS).respond(403, json={"error": {"code": 403}})
    with pytest.raises(SystemExit, match="allow both permissions"):
        publish.publish(episode, 35)
    assert not publish.known(episode)


@respx.mock
def test_sign_in_asks_for_the_client_once_and_keeps_the_secret_hidden(browser, monkeypatch, capsys):
    signed_in()
    saved = browser()
    monkeypatch.setattr(signin, "load_secrets", lambda *_: SecretsConfig())
    monkeypatch.setattr("builtins.input", lambda _: " 1-a.apps.googleusercontent.com ")
    monkeypatch.setattr(signin, "getpass", lambda _: "hidden\n")
    signin.main()
    assert [(args[-1], value) for args, value in saved] == [
        ('["YOUTUBE_CLIENT_ID"]', '"1-a.apps.googleusercontent.com"'),
        ('["YOUTUBE_CLIENT_SECRET"]', '"hidden"'),
        ('["YOUTUBE_REFRESH_TOKEN"]', '"lasting"'),
    ]
    assert "hidden" not in capsys.readouterr().out


@respx.mock
def test_a_stray_key_press_in_the_saved_secret_is_repaired(browser, monkeypatch):
    signed_in()
    saved = browser()
    monkeypatch.setattr(signin, "load_secrets", lambda *_: SecretsConfig(youtube_client_id="id", youtube_client_secret="vvGOCSPX-good_one"))
    signin.main()
    assert [value for _, value in saved] == ['"id"', '"GOCSPX-good_one"', '"lasting"']


@respx.mock
def test_a_client_google_refuses_is_asked_for_again_and_never_saved(browser, monkeypatch, capsys):
    def google(request: httpx.Request) -> httpx.Response:
        good = b"GOCSPX-good" in request.content
        return httpx.Response(200, json={"access_token": "a", "refresh_token": "lasting"}) if good else httpx.Response(401, json={"error": "invalid_client"})

    signed_in()
    respx.post(publish.TOKEN).mock(side_effect=google)
    saved, pasted = browser(), iter(["GOCSPX-bad", "GOCSPX-good"])
    monkeypatch.setattr(signin, "load_secrets", lambda *_: SecretsConfig())
    monkeypatch.setattr("builtins.input", lambda _: "id")
    monkeypatch.setattr(signin, "getpass", lambda _: next(pasted))
    signin.main()
    assert "GOCSPX-bad" not in str(saved) and saved[1][1] == '"GOCSPX-good"'
    assert "GOCSPX" not in capsys.readouterr().out


def test_the_daily_voice_limit_stops_with_a_clear_message(monkeypatch, tmp_path):
    class Limited(Exception):
        status_code = 429
        response = SimpleNamespace(headers={"retry-after": "68863"})

    def refuse(*_: object) -> None:
        raise Limited

    monkeypatch.setattr(voice, "speak", refuse)
    with pytest.raises(SystemExit, match="allows more in 19.1 hours"):
        voice.record(None, tmp_path, [{"phrases": [{"show": "Hi", "say": "Hi"}]}])  # type: ignore[arg-type]


def test_a_video_links_to_the_main_session_of_its_day():
    run = lambda n, mode, at, status="COMPLETED": {"id": n, "run_mode": mode, "status": status, "started_at": f"2026-12-{at}:00+00:00"}  # noqa: E731
    runs = [
        run(24, "SNAPSHOT_ONLY", "23T21:20"), run(22, "TACTICAL_CHECK", "23T16:06"), run(20, "MARKET_SESSION", "23T15:01"),
        run(19, "MARKET_SESSION", "23T14:45"), run(18, "TACTICAL_CHECK", "22T16:00"), run(16, "MARKET_SESSION", "22T15:00", "FAILED"),
    ]  # fmt: skip
    assert facts.session({"recent_runs": runs}, "2026-12-23") == 20
    assert facts.session({"recent_runs": runs}, "2026-12-22") == 18
