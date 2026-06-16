from datetime import datetime

from esi_client import KillData, KillsPage, PAGE_SIZE

_EVE_IMAGE_CDN = "https://images.evetech.net/types/{type_id}/render?size=64"
_ZKB_KILL_URL = "https://zkillboard.com/kill/{killmail_id}/"
_GREEN = 0x2ECC71
_RED = 0xFF0000


def format_kills_page(page: KillsPage) -> list[dict]:
    return [_embed(k) for k in page.kills]


def format_page_buttons(page: KillsPage, character_id: int) -> list[dict]:
    buttons = []
    if page.offset > 0:
        buttons.append({
            "type": 2,
            "style": 2,
            "label": "Previous",
            "custom_id": f"kills:{character_id}:{max(0, page.offset - PAGE_SIZE)}",
        })
    if page.offset + len(page.kills) < page.total_available:
        buttons.append({
            "type": 2,
            "style": 2,
            "label": "Next",
            "custom_id": f"kills:{character_id}:{page.offset + PAGE_SIZE}",
        })
    if not buttons:
        return []
    return [{"type": 1, "components": buttons}]


def _embed(kill: KillData) -> dict:
    return {
        "title": f"{kill.ship_name} lost" if kill.is_loss else f"{kill.ship_name} destroyed",
        "url": _ZKB_KILL_URL.format(killmail_id=kill.killmail_id),
        "color": _RED if kill.is_loss else _GREEN,
        "thumbnail": {"url": _EVE_IMAGE_CDN.format(type_id=kill.ship_type_id)},
        "fields": [
            {"name": "Victim", "value": f"{kill.victim_name} ({kill.victim_corp})", "inline": True},
            {"name": "Location", "value": f"{kill.system_name} ({kill.region_name})", "inline": True},
            {"name": "Attackers", "value": str(kill.attacker_count), "inline": True},
            {"name": "Time", "value": _discord_ts(kill.killmail_time), "inline": True},
        ],
    }


def _discord_ts(iso_time: str) -> str:
    dt = datetime.fromisoformat(iso_time.replace("Z", "+00:00"))
    return f"<t:{int(dt.timestamp())}:f>"
