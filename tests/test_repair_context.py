"""Offline contract tests for the website-to-Telegram repair context."""
from types import SimpleNamespace
from app.bot.repair_context import MODELS, SERVICES, parse_start_context, repair_context_from_history


def entry(content, role="user"):
    return SimpleNamespace(role=role, content=content)


def test_every_supported_model_and_service():
    assert len(MODELS) == 38
    for model in MODELS:
        for service in SERVICES:
            payload = f"repair_{model}_{service}"
            assert len(payload) <= 64
            assert parse_start_context("/start " + payload) == f"iPhone {MODELS[model]} — {SERVICES[service]}"


def test_invalid_and_normal_start():
    for text in ("/start", "/start repair_fake_camera", "/start repair_15_fake",
                 "/start repair_15_camera extra", "/start repair_15_camera<script>",
                 "quoted /start repair_15_camera"):
        assert parse_start_context(text) is None


def test_first_reply_and_later_reply():
    start = entry("/start repair_xs-max_battery")
    label = "iPhone XS Max — замена аккумулятора"
    assert repair_context_from_history([start]) == (label, True)
    assert repair_context_from_history([start, entry("Да")]) == (label, False)
    assert repair_context_from_history([start, entry("ответ", "assistant")]) == (label, True)


def test_new_start_and_assistant_cannot_spoof():
    assert repair_context_from_history([entry("/start repair_x_camera"), entry("/start")]) == (None, True)
    assert repair_context_from_history([entry("/start repair_x_camera", "assistant")]) == (None, False)
    assert repair_context_from_history([]) == (None, False)
