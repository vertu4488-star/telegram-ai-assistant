"""Booking contract and notification delivery tests; all Telegram calls are mocked."""
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMessage
from app.bot.handlers import (
    REPAIR_MODELS, REPAIR_SERVICES, REPAIR_PROMPT, OWNER_TELEGRAM_ID,
    website_repair_selection, handle_start, handle_website_repair,
)


def test_every_website_payload():
    assert len(REPAIR_MODELS) == 38
    for slug, model in REPAIR_MODELS.items():
        assert website_repair_selection(f"/start repair_{slug}") == model
        for key, service in REPAIR_SERVICES.items():
            payload = f"repair_{slug}_{key}"
            assert len(payload) <= 64
            assert website_repair_selection("/start " + payload) == f"{model} — {service}"


def test_calculator_cleaning_payload_for_all_models():
    for slug, model in REPAIR_MODELS.items():
        assert website_repair_selection(f"/start repair_{slug}_cleaning") == f"{model} — Чистка устройства"


@pytest.mark.parametrize("command", [
    "/start", "/start repair_fake_display", "/start repair_15_fake",
    "/start repair_15_display_extra", "/start repair_15_display?x",
    "/help repair_15_display", "/start repair_15_display trailing",
])
def test_invalid_payload(command):
    assert website_repair_selection(command) is None


def fake_message():
    bot = SimpleNamespace(id=111, send_message=AsyncMock())
    user = SimpleNamespace(id=222, first_name="QA", full_name="QA", username="qa")
    parent = SimpleNamespace(from_user=SimpleNamespace(id=111, is_bot=True),
        text=REPAIR_PROMPT + "iPhone XS Max — Замена аккумулятора\nОтветьте")
    return SimpleNamespace(bot=bot, from_user=user, chat=SimpleNamespace(type="private"),
        reply_to_message=parent, text="Можно завтра?", answer=AsyncMock())


@pytest.mark.asyncio
async def test_start_does_not_send_lead():
    message = fake_message()
    message.text = "/start repair_xs-max_battery"
    await handle_start(message)
    assert "iPhone XS Max — Замена аккумулятора" in message.answer.await_args.args[0]
    assert message.answer.await_args.kwargs["reply_markup"].force_reply
    message.bot.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_reply_contains_selection_and_customer_message():
    message = fake_message()
    await handle_website_repair(message)
    message.bot.send_message.assert_awaited_once()
    args = message.bot.send_message.await_args.args
    assert args[0] == OWNER_TELEGRAM_ID
    assert "iPhone XS Max — Замена аккумулятора" in args[1]
    assert "Можно завтра?" in args[1]
    assert "Заявка передана" in message.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_failed_delivery_is_not_reported_as_success():
    message = fake_message()
    message.bot.send_message.side_effect = TelegramBadRequest(
        method=SendMessage(chat_id=1, text="QA"), message="mock failure")
    await handle_website_repair(message)
    assert "Не удалось подтвердить" in message.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_foreign_or_unrecognized_prompt_does_not_notify_owner():
    message = fake_message()
    message.reply_to_message.from_user.id = 999
    await handle_website_repair(message)
    message.bot.send_message.assert_not_awaited()
    message.reply_to_message.from_user.id = 111
    message.reply_to_message.text = REPAIR_PROMPT + "fake"
    await handle_website_repair(message)
    message.bot.send_message.assert_not_awaited()
