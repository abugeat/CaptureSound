from capturesound.telegram import Telegram


class FakeResponse:
    def json(self):
        return {"ok": True, "result": []}


def test_api_timeout_param_is_not_http_timeout(monkeypatch):
    seen = {}

    def fake_post(url, **kwargs):
        seen.update(kwargs)
        return FakeResponse()

    tg = Telegram("token")
    monkeypatch.setattr(tg.session, "post", fake_post)
    tg.get_updates()
    tg.acknowledge(5)
    assert seen["timeout"] == 60
    assert seen["json"]["timeout"] == 0
    assert seen["json"]["offset"] == 6
