"""NVIDIA Nemotron 3 Ultra and Kimi K3.1 Pro providers (17 Dec 2026). No network: requests is replaced."""
import pytest

from core import llm_router as router
from memory import config_manager as cm


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setattr(cm, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(cm, "CONFIG_FILE", tmp_path / "api_keys.json")
    for name in ("NVIDIA_API_KEY", "KIMI_API_KEY", "MOONSHOT_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    router.reset_health()
    return tmp_path


class Resp:
    def __init__(self, status=200, payload=None):
        self.status_code, self._payload, self.text = status, payload or {}, ""

    def json(self):
        return self._payload

    def close(self):
        pass


def test_keys_are_saved_and_read_without_touching_other_keys(config):
    cm.save_provider_keys(gemini="AIza" + "g" * 35)
    cm.save_provider_keys(nvidia="nvapi-" + "n" * 40, kimi="sk-" + "k" * 40)
    assert cm.get_api_key("nvidia").startswith("nvapi-")
    assert cm.get_api_key("kimi").startswith("sk-")
    assert cm.get_api_key("gemini").startswith("AIza")              # a later save keeps the earlier key
    cm.save_provider_keys(nvidia="", kimi=None)                        # blank keeps what is stored
    assert cm.get_api_key("nvidia") and cm.get_api_key("kimi")


def test_moonshot_environment_variable_is_a_kimi_key(config, monkeypatch):
    monkeypatch.setenv("MOONSHOT_API_KEY", "sk-" + "m" * 40)
    assert cm.get_api_key("kimi") == "sk-" + "m" * 40


def test_kimi_uses_nvidia_catalog_for_an_nvapi_key_and_moonshot_otherwise(config):
    cm.save_provider_keys(kimi="nvapi-" + "x" * 40)
    assert router.endpoint("kimi")["base"] == router.NVIDIA_BASE
    assert router.pick_models("kimi", "smart", cached_only=True) == [router.KIMI_ON_NVIDIA]
    cm.save_provider_keys(kimi="sk-" + "y" * 40)
    assert router.endpoint("kimi")["base"] == router.MOONSHOT_BASE
    assert router.pick_models("kimi", "smart", cached_only=True) == [router.KIMI_ON_MOONSHOT]
    assert router.endpoint("nvidia")["base"] == router.NVIDIA_BASE


def test_owner_can_pin_a_model_and_an_https_base_url(config):
    cm.save_provider_keys(nvidia="nvapi-" + "n" * 40)
    cm.save_pref("provider_models", {"nvidia": "nvidia/some-other-model"})
    cm.save_pref("provider_base_urls", {"kimi": "https://api.moonshot.cn/v1/", "nvidia": "http://plain.example"})
    assert router.pick_models("nvidia", "fast", cached_only=True) == ["nvidia/some-other-model", router.NEMOTRON_ULTRA]
    assert router.endpoint("kimi")["base"] == "https://api.moonshot.cn/v1"
    assert router.endpoint("nvidia")["base"] == router.NVIDIA_BASE   # a plain-http override is ignored


def test_chat_goes_to_the_right_url_with_the_right_model(config, monkeypatch):
    cm.save_provider_keys(nvidia="nvapi-" + "n" * 40, kimi="sk-" + "k" * 40)
    seen = []

    def post(url, headers=None, json=None, stream=False, timeout=None):
        seen.append((url, headers["Authorization"], json))
        return Resp(200, {"choices": [{"message": {"content": "hello from " + json["model"]}}]})
    monkeypatch.setattr(router.requests, "post", post)
    monkeypatch.setattr(router, "list_models", lambda provider, force=False: [])
    nv = router.chat([{"role": "user", "content": "hi"}], only="nvidia", tier="smart")
    ki = router.chat([{"role": "user", "content": "hi"}], only="kimi")
    assert nv.provider == "nvidia" and nv.model == router.NEMOTRON_ULTRA and nv.text.endswith(router.NEMOTRON_ULTRA)
    assert ki.provider == "kimi" and ki.model == router.KIMI_ON_MOONSHOT
    (u1, a1, b1), (u2, a2, b2) = seen
    assert u1 == router.NVIDIA_BASE + "/chat/completions" and a1 == "Bearer nvapi-" + "n" * 40
    assert u2 == router.MOONSHOT_BASE + "/chat/completions" and a2 == "Bearer sk-" + "k" * 40
    for body in (b1, b2):
        assert body["max_tokens"] == 4096 and "reasoning_effort" not in body and "thinking" not in body


def test_new_providers_never_get_image_requests(config):
    cm.save_provider_keys(nvidia="nvapi-" + "n" * 40, kimi="sk-" + "k" * 40)
    assert "nvidia" in router.provider_order() and "kimi" in router.provider_order()
    assert not {"nvidia", "kimi"} & set(router.provider_order(need_vision=True))
    assert not router._supports("nvidia", router.NEMOTRON_ULTRA, tools=False, vision=True)


def test_key_shapes(config):
    assert router.key_shape_problem("nvidia", "nvapi-" + "a" * 40) == ""
    assert "nvapi-" in router.key_shape_problem("nvidia", "sk-" + "a" * 40)
    assert router.key_shape_problem("kimi", "sk-" + "a" * 40) == ""
    assert router.key_shape_problem("kimi", "nvapi-" + "a" * 40) == ""


def test_providers_listed_for_integrations_and_council_names(config):
    from core import council, providers
    names = [p["name"] for p in providers.all_status()]
    assert names[-2:] == ["nvidia", "kimi"]
    assert council.NAMES["nvidia"] == "Nemotron 3 Ultra" and council.NAMES["kimi"] == "Kimi K3.1 Pro"
    assert council.anonymise("As Nemotron, I think so. Developed by NVIDIA.") == "[a model], I think so. [a model]."


def test_an_account_with_no_credit_is_skipped_for_an_hour_but_a_gemini_rate_limit_is_not(config, monkeypatch):
    assert router.billing_problem("openai 429: You have no credits remaining. Add credits", "openai")
    assert not router.billing_problem("gemini 429: You exceeded your current quota, check billing details", "gemini")
    assert not router.billing_problem("rate limit reached for requests", "openai")
    cm.save_provider_keys(openai="sk-" + "o" * 48, gemini="AIza" + "g" * 35)
    cm.save_pref("brain_priority", ["openai", "gemini"])
    tried = []

    def call(provider, model, *a, **k):
        tried.append(provider)
        if provider == "openai":
            raise router.LLMError("openai 429: You have no credits remaining. Add credits to continue", "quota", 429, "openai")
        return router.LLMResult(text="hi from gemini", provider=provider, model=model)
    monkeypatch.setattr(router, "_call", call)
    monkeypatch.setattr(router, "list_models", lambda provider, force=False: [])
    assert router.chat([{"role": "user", "content": "hi"}]).text == "hi from gemini"
    assert tried == ["openai", "gemini"]
    assert "openai" not in router.available()                         # skipped until credit is added (an hour)
    tried.clear()
    router.chat([{"role": "user", "content": "again"}])
    assert tried == ["gemini"]                                       # no failed OpenAI call before every answer


def test_gemini_is_never_asked_for_a_deadline_under_its_10_second_minimum(config, monkeypatch):
    cm.save_provider_keys(gemini="AIza" + "g" * 35)
    seen = {}
    from google import genai

    class Stop(Exception):
        pass

    def client(api_key=None, http_options=None):
        seen["ms"] = http_options.timeout
        raise Stop()
    monkeypatch.setattr(genai, "Client", client)
    with pytest.raises(Exception):
        router._chat_gemini("gemini-3.1-flash-lite", [{"role": "user", "content": "hi"}], None, None, "fast", False,
                            None, 3.0)
    assert seen["ms"] >= router.GEMINI_MIN_DEADLINE_MS == 10_000
