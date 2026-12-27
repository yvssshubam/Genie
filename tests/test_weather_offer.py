"""The weather offer: the rules, the weather service (always a pretend one here) and the route."""

import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from time import monotonic, sleep

import httpx2
import pytest

from app import config
from app.genie.shortcuts import FIXED
from app.policy.location import CITY_POINTS
from app.policy.weather_offer import Weather, choose_offer
from app.services import weather
from app.services.weather import weather_in
from tests.helpers import FakeAI, new_browser, open_chat, set_up, sign_up
from tests.test_chat import with_preview
from tests.test_menu_chat import send, tap
from tests.test_waiter import ask, last_search, look, shown

RAIN = {"temperature_2m": 24.3, "precipitation": 1.2, "weather_code": 61}
HOT = {"temperature_2m": 35.6, "precipitation": 0.0, "weather_code": 0}
COLD = {"temperature_2m": 14.2, "precipitation": 0, "weather_code": 3}
NORMAL = {"temperature_2m": 27.9, "precipitation": 0.0, "weather_code": 1}

ROUTE = "/api/menu/weather"


class PretendWeather:
    """In the place of Open-Meteo. `now` is its answer. "slow" and "gone" are its problems."""

    def __init__(self) -> None:
        self.now: dict | str = NORMAL
        self.status = 200
        self.requests: list[httpx2.Request] = []

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.now == "slow":
            raise httpx2.ReadTimeout("too slow", request=request)
        if self.now == "gone":
            raise httpx2.ConnectError("not there", request=request)
        if isinstance(self.now, str):
            return httpx2.Response(self.status, text=self.now)
        return httpx2.Response(self.status, json={"current": self.now})


@pytest.fixture(autouse=True)
def service(monkeypatch):
    pretend = PretendWeather()
    monkeypatch.setattr(weather, "TRANSPORT", httpx2.MockTransport(pretend.answer))
    monkeypatch.setattr(weather, "kept", {})
    monkeypatch.delenv("VERCEL", raising=False)
    return pretend


@pytest.fixture
def clock(monkeypatch):
    """clock[0] is the time in seconds."""
    time = [1_000_000.0]
    monkeypatch.setattr(weather, "seconds_now", lambda: time[0])
    return time


# The rules


@pytest.mark.parametrize(
    ("degrees", "rain", "code", "reason", "wish"),
    [
        (24, 0.1, 51, "rain", "Something spicy"),
        (24, 2.0, 65, "rain", "Something spicy"),
        (24, 0.4, 80, "rain", "Something spicy"),
        (24, 5.0, 95, "rain", "Something spicy"),
        (38, 1.0, 61, "rain", "Something spicy"),  # rain wins over heat
        (12, 1.0, 61, "rain", "Something spicy"),
        (20, 0, 0, "cold", "Something spicy"),
        (19.6, 0, 3, "cold", "Something spicy"),
        (-2, 0, 0, "cold", "Something spicy"),
        (33, 0, 0, "hot", "Something mild"),
        (41.2, 0, 1, "hot", "Something mild"),
    ],
)
def test_an_offer(degrees, rain, code, reason, wish):
    offer = choose_offer("Pune", Weather(degrees, rain, code))
    assert (offer.reason, offer.wish, offer.city) == (reason, wish, "Pune")
    assert offer.degrees == round(degrees)


@pytest.mark.parametrize(
    ("degrees", "rain", "code"),
    [
        (20.1, 0, 0),
        (27, 0, 1),
        (32.9, 0, 0),
        (25, 0, 61),  # the code says rain, but no water fell: we don't say that it rains
        (25, 0.3, 3),  # and the other way round
        (25, 0.3, 45),  # fog
        (25, 0.3, 73),  # snow
        (25, 0, 95),  # thunder without rain
    ],
)
def test_no_offer(degrees, rain, code):
    assert choose_offer("Pune", Weather(degrees, rain, code)) is None


def test_every_offer_is_a_wish_that_our_code_knows():
    offers = [choose_offer("Pune", Weather(*one)) for one in ((24, 1, 61), (10, 0, 0), (40, 0, 0))]
    assert {offer.wish.casefold() for offer in offers} <= set(FIXED)


# The weather service


def test_only_the_middle_of_the_city_is_sent(service):
    assert weather_in("Mumbai") == Weather(27.9, 0.0, 1)
    (request,) = service.requests
    lat, lng = CITY_POINTS["Mumbai"]
    assert dict(request.url.params) == {
        "latitude": str(lat),
        "longitude": str(lng),
        "current": "temperature_2m,precipitation,weather_code",
    }
    assert (request.method, request.url.scheme, request.content) == ("GET", "https", b"")
    assert request.url.host == "api.open-meteo.com"
    assert not {"cookie", "authorization", "referer", "x-forwarded-for"} & set(request.headers)


def test_each_city_is_asked_once_in_30_minutes(service, clock):
    for _ in range(5):
        weather_in("Pune")
        weather_in("Delhi")
    assert len(service.requests) == 2
    clock[0] += 30 * 60 - 1
    service.now = HOT
    assert weather_in("Pune").degrees == 27.9
    clock[0] += 2
    assert weather_in("Pune").degrees == 35.6
    assert len(service.requests) == 3


BROKEN = [
    "slow",
    "gone",
    "<html>Bad gateway</html>",
    "",
    "null",
    "[]",
    "{}",
    '{"current": null}',
    '{"error": true, "reason": "no"}',
    {},
    {"temperature_2m": 25.0, "precipitation": 0.0},
    RAIN | {"temperature_2m": None},
    RAIN | {"temperature_2m": "24"},
    RAIN | {"temperature_2m": 95.7},  # Fahrenheit, or a mistake
    RAIN | {"temperature_2m": -60},
    RAIN | {"precipitation": -1},
    RAIN | {"precipitation": None},
    RAIN | {"weather_code": 400},
    RAIN | {"weather_code": "61"},
    RAIN | {"weather_code": True},
    '{"current": {"temperature_2m": NaN, "precipitation": 1, "weather_code": 61}}',
]


@pytest.mark.parametrize("now", BROKEN, ids=str)
def test_a_wrong_answer_is_no_weather(service, now):
    service.now = now
    assert weather_in("Pune") is None


@pytest.mark.parametrize("status", [301, 400, 429, 500, 503])
def test_a_refusal_is_no_weather(service, status):
    service.now, service.status = RAIN, status
    assert weather_in("Pune") is None


def test_after_a_failure_it_rests_for_some_minutes(service, clock):
    """Or each page would wait for a service that is away."""
    service.now = "gone"
    assert weather_in("Pune") is None
    service.now = RAIN
    assert weather_in("Pune") is None
    assert len(service.requests) == 1
    clock[0] += 5 * 60 + 1
    assert weather_in("Pune") == Weather(24.3, 1.2, 61)


def test_a_service_that_says_nothing_is_not_waited_for(monkeypatch):
    """A real server on this computer, which never answers in time."""

    class Slow(BaseHTTPRequestHandler):
        def do_GET(self):
            sleep(1.5)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=server.handle_request, daemon=True).start()
    monkeypatch.setattr(weather, "TRANSPORT", None)
    monkeypatch.setattr(weather, "URL", f"http://127.0.0.1:{server.server_port}/")
    assert weather.TIMEOUT.read <= 3
    monkeypatch.setattr(weather, "TIMEOUT", httpx2.Timeout(0.2))
    start = monotonic()
    assert weather_in("Pune") is None
    assert monotonic() - start < 1.4
    server.server_close()


# The setting for a local computer


@pytest.mark.parametrize(("name", "reason"), [("rain", "rain"), ("hot", "hot"), ("COLD ", "cold")])
def test_pretend_weather_on_this_computer(service, monkeypatch, name, reason):
    monkeypatch.setenv("PRETEND_WEATHER", name)
    assert choose_offer("Pune", weather_in("Pune")).reason == reason
    assert service.requests == []


def test_it_does_nothing_on_the_live_site(service, monkeypatch):
    monkeypatch.setenv("PRETEND_WEATHER", "rain")
    monkeypatch.setenv("VERCEL", "1")
    assert config.pretend_weather() is None
    assert weather_in("Pune") == Weather(27.9, 0.0, 1)


def test_an_unknown_word_is_the_real_weather(service, monkeypatch):
    monkeypatch.setenv("PRETEND_WEATHER", "tornado")
    assert weather_in("Pune") == Weather(27.9, 0.0, 1)


# The route


def someone(**profile):
    browser = new_browser()
    sign_up(browser)
    assert set_up(browser, **profile).status_code == 201
    return browser


def offer_for(browser) -> dict | None:
    answer = browser.get(ROUTE)
    assert answer.status_code == 200
    return answer.json()


@pytest.mark.parametrize(
    ("now", "offer"),
    [
        (RAIN, {"reason": "rain", "degrees": 24, "wish": "Something spicy"}),
        (HOT, {"reason": "hot", "degrees": 36, "wish": "Something mild"}),
        (COLD, {"reason": "cold", "degrees": 14, "wish": "Something spicy"}),
        (NORMAL, None),
        ("slow", None),
        ("gone", None),
        ("<html>", None),
    ],
    ids=["rain", "hot", "cold", "normal", "slow", "gone", "broken"],
)
def test_the_offer_for_a_person(seeded, service, now, offer):
    service.now = now
    browser = someone(city="Mumbai")
    assert offer_for(browser) == (offer and offer | {"city": "Mumbai"})


def test_nothing_about_the_person_is_sent(seeded, service):
    browser = someone(city="Pune", address_text="77 Secret Street", allergies=["peanut"])
    service.now = RAIN
    offer_for(browser)
    (request,) = service.requests
    lat, lng = CITY_POINTS["Pune"]
    assert request.url.params["latitude"] == str(lat)
    assert request.url.params["longitude"] == str(lng)
    everything = f"{request.url} {dict(request.headers)}".casefold()
    for secret in ("secret", "peanut", "pune", browser.get("/api/me").json()["email"]):
        assert secret not in everything


def test_only_for_a_person_who_is_logged_in(seeded, service):
    assert new_browser().get(ROUTE).status_code == 401
    assert service.requests == []


def test_no_offer_without_a_dish_for_the_food_rules(seeded, service):
    """No Jain dish in the dataset is spicy, but many are mild."""
    jain, veg = someone(diet="jain"), someone(diet="veg")
    service.now = RAIN
    assert offer_for(jain) is None
    assert offer_for(veg)
    weather.kept.clear()
    service.now = HOT
    assert offer_for(jain)["wish"] == "Something mild"


def test_no_offer_when_nothing_is_within_the_budget(seeded, service):
    """The tap keeps to the budget too, so it would only say that nothing fits."""
    service.now = RAIN
    assert offer_for(someone(budget=1)) is None


def test_no_offer_while_an_order_is_on_its_way(server, play, service, one_version):
    service.now = RAIN
    chat = open_chat(server)
    assert offer_for(chat.browser)
    with_preview(chat, play)
    assert chat.orders() == []
    chat.say("yes")
    (order,) = chat.orders()
    assert offer_for(chat.browser) is None
    done = chat.browser.post(f"/api/orders/{order['order_id']}/cancel")
    assert done.status_code == 200
    assert offer_for(chat.browser)


def test_asking_changes_nothing(server, service):
    service.now = RAIN
    chat = open_chat(server)
    pages = ("/api/menu", "/api/cart", "/api/chat", "/api/me", "/api/orders/updates")
    before = [chat.browser.get(path).json() for path in pages]
    assert offer_for(chat.browser)
    assert [chat.browser.get(path).json() for path in pages] == before


# A tap does the same as typing


@pytest.mark.parametrize(
    ("words", "read"),
    [
        ("Something spicy", {"spice_min": 4}),
        ("Something mild", {"spice_max": 2}),
        ("Show me something spicy", {"spice_min": 4}),  # the button of the offer
        ("Show me something mild", {"spice_max": 2}),
    ],
)
@pytest.mark.parametrize("rules", [{}, {"diet": "jain", "allergies": ["dairy"], "budget": 200}])
def test_a_tap_is_the_same_as_typing(server, play, words, read, rules):
    tapped, typed = open_chat(server, **rules), open_chat(server, **rules)
    tap(tapped, play, words)
    ask(typed, play, words.lower(), look(**read))  # `read`: what the AI is told to send
    assert last_search(tapped) == last_search(typed)
    assert shown(tapped) == shown(typed) != []
    assert tapped.page()["wishes"] == typed.page()["wishes"]
    assert tapped.last()["text"] == typed.last()["text"]


@pytest.mark.parametrize("how", ["typed", "spoken"])
@pytest.mark.parametrize(
    "words", ["Kuch kam teekha dikhao", "kuch kam tikha dikhao!", "कुछ कम तीखा दिखाओ"]
)
def test_the_hinglish_words_for_something_mild_search_the_same(server, play, words, how):
    """Our code reads them, or an AI could take "kam teekha" for a dish or for mildly spicy."""
    tapped, typed = open_chat(server), open_chat(server)
    tap(tapped, play, "Something mild")
    ai = play(FakeAI())
    send(typed, words, how)
    assert ai.requests == []
    assert last_search(typed) == last_search(tapped) == {"spice_max": 2}
    assert shown(typed) == shown(tapped) != []
    assert typed.page()["wishes"] == tapped.page()["wishes"]
    assert typed.page()["language"] == "hinglish"


def test_after_a_list_they_are_still_something_mild(server, play):
    """Not "less spicy than these"."""
    tapped, typed = open_chat(server), open_chat(server)
    for chat in (tapped, typed):
        ask(chat, play, "something spicy under 300", look(spice_min=4, max_price=300))
    tap(tapped, play, "Something mild")
    play(FakeAI())
    typed.say("kuch kam teekha dikhao")
    assert last_search(typed) == last_search(tapped) == {"spice_max": 2, "max_price": 300}
    assert shown(typed) == shown(tapped) != []


def button_of(wish: str) -> str:
    """The words on the button of the offer, from the page itself."""
    lines = (Path(__file__).parent.parent / "web/src/menu/talkLines.js").read_text(encoding="utf-8")
    (button,) = re.findall(rf"'{wish}': '(.*?)'", lines)
    return button


@pytest.mark.parametrize("wish", ["Something spicy", "Something mild"])
@pytest.mark.parametrize("before", ["namaste, kuch khana hai", "hello, I want some food"])
def test_the_button_works_in_every_chat_and_keeps_its_language(server, play, wish, before):
    """The button is always English. The person who writes Hinglish still gets a Hinglish answer."""
    offer, plain = open_chat(server), open_chat(server)
    for chat, words in ((offer, button_of(wish)), (plain, wish)):
        ask(chat, play, before, look())
        ai = play(FakeAI())
        send(chat, words, "tapped")
        assert ai.requests == []  # our code knows the words
    language = "hinglish" if "namaste" in before else "english"
    assert offer.page()["language"] == language
    assert last_search(offer) == last_search(plain) == FIXED[wish.casefold()]
    assert shown(offer) == shown(plain) != []
    assert offer.page()["wishes"] == plain.page()["wishes"]
    assert offer.last()["text"] == plain.last()["text"]


def test_more_words_beside_them_go_to_the_ai(server, play):
    """Our code knows only exactly these words. The rest of the sentence must not get lost."""
    chat = open_chat(server)
    read = look(spice_max=2, max_price=200)
    ai = ask(chat, play, "kuch kam teekha dikhao 200 ke andar", read)
    assert ai.requests
    assert last_search(chat) == {"spice_max": 2, "max_price": 200}


def test_in_a_swap_they_mean_less_spicy_than_the_old_dish(server, play, one_version):
    """So the AI reads them."""
    chat = open_chat(server)
    with_preview(chat, play)
    ask(chat, play, "swap it for something else", look(swap_out="it"))
    ai = play(FakeAI(look(spice_max=3, swap_out="it")))
    chat.say("kuch kam teekha dikhao")
    assert ai.requests


def test_the_tools_know_nothing_of_the_weather():
    for file in (Path(weather.__file__).parent.parent / "mcp").glob("*.py"):
        assert "weather" not in file.read_text(encoding="utf-8").casefold(), file.name
