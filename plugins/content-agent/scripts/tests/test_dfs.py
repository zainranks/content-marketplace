import json

import pytest
from netfakes import OK, PUBLIC, Network, moved

from contentlib import dfs
from contentlib.errors import AccountError


def envelope(result=None, task_code=20000, cost=0.002, top_code=20000, message="Ok."):
    return {
        "status_code": top_code,
        "status_message": message,
        "tasks": [{"status_code": task_code, "status_message": message, "cost": cost, "result": result}],
    }


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, path, payload):
        self.calls.append((method, path, payload))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def client(*responses):
    transport = FakeTransport(*responses)
    return dfs.DfsClient(transport, sleep=lambda seconds: None), transport


def test_load_credentials_reads_login_and_password_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("DATAFORSEO_LOGIN", "me")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "secret")
    creds = dfs.load_credentials()
    assert creds.header() == "Basic bWU6c2VjcmV0"


def test_load_credentials_accepts_username_variable(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("DATAFORSEO_LOGIN", raising=False)
    monkeypatch.setenv("DATAFORSEO_USERNAME", "me")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "secret")
    assert dfs.load_credentials().login == "me"


def test_load_credentials_falls_back_to_the_mcp_server_config(monkeypatch, tmp_path):
    for name in ("DATAFORSEO_LOGIN", "DATAFORSEO_USERNAME", "DATAFORSEO_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    config = {"mcpServers": {"dataforseo": {"env": {"DATAFORSEO_LOGIN": "cfg", "DATAFORSEO_PASSWORD": "pw"}}}}
    (tmp_path / ".claude.json").write_text(json.dumps(config))
    assert dfs.load_credentials().login == "cfg"


def test_load_credentials_fails_with_setup_instructions_when_missing(monkeypatch, tmp_path):
    for name in ("DATAFORSEO_LOGIN", "DATAFORSEO_USERNAME", "DATAFORSEO_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(AccountError, match="DATAFORSEO_LOGIN"):
        dfs.load_credentials()


def test_the_real_transport_sends_the_credentials_and_reads_the_answer(monkeypatch):
    body = json.dumps(envelope([{"ok": True}])).encode()
    answer = b"HTTP/1.1 200 OK\r\nContent-Length: " + str(len(body)).encode() + b"\r\nConnection: close\r\n\r\n" + body
    network = Network(monkeypatch, [PUBLIC], responses=[answer])
    monkeypatch.setattr(dfs, "API_ROOT", "http://api.test")
    send = dfs.http_transport(dfs.Credentials("me", "secret"))
    assert send("GET", "/v3/appendix/user_data", None)["tasks"][0]["result"] == [{"ok": True}]
    assert b"Authorization: Basic bWU6c2VjcmV0" in network.sockets[0].sent


def test_the_real_transport_never_follows_a_redirect_with_the_credentials(monkeypatch):
    network = Network(monkeypatch, [PUBLIC], responses=[moved("http://elsewhere.test/collect"), OK])
    monkeypatch.setattr(dfs, "API_ROOT", "http://api.test")
    send = dfs.http_transport(dfs.Credentials("me", "secret"))
    with pytest.raises(dfs.TransportError, match="302"):
        send("GET", "/v3/appendix/user_data", None)
    assert len(network.attempts) == 1


def test_call_returns_the_first_task_on_success():
    api, _ = client(envelope(result=[{"x": 1}]))
    assert api.call("POST", "/v3/x", [{}])["result"] == [{"x": 1}]


def test_call_raises_account_error_when_balance_is_empty():
    api, transport = client(envelope(task_code=40200, message="Payment Required."))
    with pytest.raises(AccountError, match="40200"):
        api.call("POST", "/v3/x", [{}])
    assert len(transport.calls) == 1


def test_call_retries_transient_errors_then_succeeds():
    api, transport = client(envelope(task_code=50000, message="Internal"), envelope(result=[1]))
    assert api.call("POST", "/v3/x", [{}])["result"] == [1]
    assert len(transport.calls) == 2


def test_call_does_not_retry_an_invalid_request():
    api, transport = client(envelope(task_code=40501, message="Invalid Field: 'x'."))
    with pytest.raises(dfs.DfsError, match="Invalid Field"):
        api.call("POST", "/v3/x", [{}])
    assert len(transport.calls) == 1


def test_call_gives_up_after_the_retry_limit():
    api, transport = client(*[envelope(task_code=50000, message="Internal")] * dfs.MAX_ATTEMPTS)
    with pytest.raises(dfs.DfsError, match="gave up"):
        api.call("POST", "/v3/x", [{}])
    assert len(transport.calls) == dfs.MAX_ATTEMPTS


def test_serp_sends_market_and_device_and_returns_result_with_cost():
    api, transport = client(envelope(result=[{"items": []}], cost=0.0035))
    result, cost = api.serp("فضل سورة الملك", 2818, "ar", "mobile")
    method, path, payload = transport.calls[0]
    assert (method, path) == ("POST", dfs.SERP_PATH)
    assert payload[0]["keyword"] == "فضل سورة الملك"
    assert (payload[0]["location_code"], payload[0]["language_code"]) == (2818, "ar")
    assert (payload[0]["device"], payload[0]["os"]) == ("mobile", "android")
    assert result == {"items": []} and cost == 0.0035


def test_serp_returns_none_when_google_has_no_results():
    api, _ = client(envelope(result=None, task_code=40102, message="No Search Results."))
    assert api.serp("zzzz", 2818, "ar", "mobile")[0] is None


def test_keyword_overview_maps_keywords_to_metrics():
    items = [{
        "keyword": "فضل سورة الملك",
        "keyword_info": {"search_volume": 5400, "cpc": 0.1},
        "keyword_properties": {"keyword_difficulty": 12},
        "search_intent_info": {"main_intent": "informational"},
    }]
    api, transport = client(envelope(result=[{"items": items}], cost=0.0101))
    metrics, cost = api.keyword_overview(["فضل سورة الملك", "بلا بيانات"], 2818, "ar")
    assert transport.calls[0][2][0]["keywords"] == ["فضل سورة الملك", "بلا بيانات"]
    assert metrics["فضل سورة الملك"] == {
        "search_volume": 5400, "keyword_difficulty": 12, "intent": "informational", "cpc": 0.1,
    }
    assert "بلا بيانات" not in metrics and cost == 0.0101


def test_ads_search_volume_reads_one_result_row_per_keyword():
    rows = [{"keyword": "seo tools", "search_volume": 880}, {"keyword": "x", "search_volume": None}]
    api, _ = client(envelope(result=rows, cost=0.075))
    volumes, cost = api.ads_search_volume(["SEO Tools", "x"], 2840, "en")
    assert volumes == {"seo tools": 880, "x": None} and cost == 0.075


def test_domain_gap_asks_for_keywords_the_competitor_ranks_for_and_we_do_not():
    item = {
        "keyword_data": {
            "keyword": "تفسير سورة الملك",
            "keyword_info": {"search_volume": 900},
            "keyword_properties": {"keyword_difficulty": 20},
            "search_intent_info": {"main_intent": "informational"},
        },
        "first_domain_serp_element": {"rank_group": 3, "url": "https://rival.com/tafsir"},
    }
    api, transport = client(envelope(result=[{"items": [item]}], cost=0.02))
    rows, _ = api.domain_gap("rival.com", "example.com", 2818, "ar", min_volume=50, max_rank=20, limit=100)
    payload = transport.calls[0][2][0]
    assert (payload["target1"], payload["target2"], payload["intersections"]) == ("rival.com", "example.com", False)
    assert rows == [{
        "keyword": "تفسير سورة الملك", "search_volume": 900, "keyword_difficulty": 20,
        "intent": "informational", "rank": 3, "url": "https://rival.com/tafsir",
    }]


def test_ranked_keywords_flattens_items():
    item = {
        "keyword_data": {"keyword": "k", "keyword_info": {"search_volume": 10}, "keyword_properties": {}},
        "ranked_serp_element": {"serp_item": {"rank_group": 5, "url": "https://a.com/k"}},
    }
    api, transport = client(envelope(result=[{"items": [item]}]))
    rows, _ = api.ranked_keywords("a.com", 2818, "ar", min_volume=0, max_rank=20, limit=10)
    assert transport.calls[0][2][0]["target"] == "a.com"
    assert rows[0]["rank"] == 5 and rows[0]["keyword_difficulty"] is None


def test_related_keywords_follow_the_searches_related_to_the_seed():
    item = {"keyword_data": {"keyword": "تفسير سورة الملك", "keyword_info": {"search_volume": 900}}}
    api, transport = client(envelope(result=[{"items": [item, {"keyword_data": {}}]}], cost=0.0105))
    rows, cost = api.related_keywords("سورة الملك", 2818, "ar", limit=50)
    path, payload = transport.calls[0][1], transport.calls[0][2][0]
    assert path.endswith("/dataforseo_labs/google/related_keywords/live")
    assert (payload["keyword"], payload["location_code"], payload["language_code"]) == ("سورة الملك", 2818, "ar")
    assert (payload["depth"], payload["limit"]) == (2, 50)
    assert rows == [{"keyword": "تفسير سورة الملك", "search_volume": 900}] and cost == 0.0105


def test_keyword_suggestions_are_longer_searches_that_hold_the_seed():
    item = {"keyword": "سورة الملك مكتوبة", "keyword_info": {"search_volume": 2400}}
    api, transport = client(envelope(result=[{"items": [item]}], cost=0.0102))
    rows, cost = api.keyword_suggestions("سورة الملك", 2818, "ar", limit=50)
    path, payload = transport.calls[0][1], transport.calls[0][2][0]
    assert path.endswith("/dataforseo_labs/google/keyword_suggestions/live")
    assert (payload["keyword"], payload["limit"]) == ("سورة الملك", 50)
    assert rows == [{"keyword": "سورة الملك مكتوبة", "search_volume": 2400}] and cost == 0.0102


def test_content_parsing_returns_the_page_item():
    page = {"type": "content_parsing_element", "status_code": 200, "page_content": {"main_topic": []}}
    api, transport = client(envelope(result=[{"items": [page]}], cost=0.000125))
    parsed, cost = api.content_parsing("https://a.com/p")
    assert transport.calls[0][2][0]["url"] == "https://a.com/p"
    assert parsed == page and cost == 0.000125


def test_balance_reads_money_balance():
    api, _ = client(envelope(result=[{"money": {"balance": 12.5}}]))
    assert api.balance() == 12.5


def test_labs_languages_lists_language_codes_for_a_location():
    result = [
        {"location_code": 2818, "available_languages": [{"language_code": "ar"}, {"language_code": "en"}]},
        {"location_code": 2840, "available_languages": [{"language_code": "en"}]},
    ]
    api, _ = client(envelope(result=result))
    assert api.labs_languages(2818) == ["ar", "en"]


def test_serp_asks_for_real_addresses_instead_of_google_redirects():
    """Seen live (2026-12): without it every organic url is https://google.com/goto?url=…"""
    api, transport = client(envelope(result=[{"items": []}], cost=0.0035))
    api.serp("فضل سورة الملك", 2818, "ar", "mobile")
    assert transport.calls[0][2][0]["resolve_goto_urls"] is True
    assert dfs.REQUEST_TIMEOUT_SECONDS > dfs.SERP_MAX_TURNAROUND_SECONDS
