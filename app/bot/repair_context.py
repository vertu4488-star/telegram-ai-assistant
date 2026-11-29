"""Validated website repair links; no arbitrary data from Telegram start payloads."""
import re

MODELS = {
    "11": "11", "12": "12", "13": "13", "13-pro": "13 Pro", "13-pro-max": "13 Pro Max",
    "14": "14", "14-pro": "14 Pro", "14-pro-max": "14 Pro Max",
    "15": "15", "15-pro": "15 Pro", "15-pro-max": "15 Pro Max", "16": "16",
    "16-pro": "16 Pro", "16-pro-max": "16 Pro Max", "17-pro-max": "17 Pro Max",
    "17-pro": "17 Pro", "17": "17", "17-air": "17 Air", "16-plus": "16 Plus", "16e": "16e",
    "15-plus": "15 Plus", "14-plus": "14 Plus", "13-mini": "13 mini",
    "12-pro-max": "12 Pro Max", "12-pro": "12 Pro", "12-mini": "12 mini",
    "11-pro-max": "11 Pro Max", "11-pro": "11 Pro", "xs-max": "XS Max",
    "xs": "XS", "xr": "XR", "x": "X", "8-plus": "8 Plus", "8": "8",
    "7-plus": "7 Plus", "7": "7", "se-2022": "SE (2022)", "se-2020": "SE (2020)",
}
SERVICES = {
    "general": "ремонт (услугу уточнить)",
    "battery": "замена аккумулятора", "display": "замена дисплея",
    "camera": "замена основной камеры", "charging-port": "замена разъёма зарядки",
    "speaker": "замена разговорного динамика", "back-glass": "замена заднего стекла / крышки",
}
START = re.compile(r"/start(?:@[A-Za-z0-9_]+)?(?:\s+repair_([a-z0-9-]+)_([a-z0-9-]+))?\s*")


def parse_start_context(text: str):
    """Return a readable, allowlisted label or None."""
    match = START.fullmatch(text)
    if not match:
        return None
    model, service = match.groups()
    if model not in MODELS or service not in SERVICES:
        return None
    return f"iPhone {MODELS[model]} — {SERVICES[service]}"


def repair_context_from_history(history):
    """Use the latest user start command, never one quoted by the assistant.
    
    The first subsequent user message triggers a lead even if it lacks keywords.
    A normal /start clears the previous website selection; /newchat clears history.
    """
    first_reply = True
    for entry in reversed(history):
        if entry.role != "user":
            continue
        content = entry.content or ""
        if content.split(maxsplit=1) and content.split(maxsplit=1)[0].split("@", 1)[0] == "/start":
            return parse_start_context(content), first_reply
        first_reply = False
    return None, False
