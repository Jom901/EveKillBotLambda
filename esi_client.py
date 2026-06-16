from dataclasses import dataclass

import requests

ESI_BASE = "https://esi.evetech.net/latest"
ZKB_BASE = "https://zkillboard.com/api"
PAGE_SIZE = 3


class CharacterNotFoundError(Exception):
    pass


class NoKillsError(Exception):
    pass


class ESIError(Exception):
    pass


@dataclass
class KillData:
    killmail_id: int
    killmail_time: str
    ship_name: str
    ship_type_id: int
    victim_name: str
    victim_corp: str
    system_name: str
    region_name: str
    attacker_count: int
    is_loss: bool = False


@dataclass
class KillsPage:
    kills: list[KillData]
    total_available: int
    offset: int


def resolve_character_id(character_name: str) -> int:
    resp = requests.post(f"{ESI_BASE}/universe/ids/", json=[character_name])
    _check(resp)
    characters = resp.json().get("characters", [])
    if not characters:
        raise CharacterNotFoundError(f"No character found: {character_name!r}")
    return characters[0]["id"]


def get_kills_page(character_id: int, offset: int) -> KillsPage:
    stubs = _get_killmail_stubs(character_id)
    page_stubs = stubs[offset : offset + PAGE_SIZE]
    if not page_stubs:
        raise NoKillsError(f"No kills at offset {offset}")
    details = [_get_killmail_detail(s["killmail_id"], s["killmail_hash"]) for s in page_stubs]
    kills = _build_kill_data(details, character_id)
    return KillsPage(kills=kills, total_available=len(stubs), offset=offset)


def _get_killmail_stubs(character_id: int) -> list[dict]:
    resp = requests.get(f"{ZKB_BASE}/characterID/{character_id}/")
    _check(resp)
    data = resp.json()
    if not data:
        raise NoKillsError("Character has no recent kills or losses")
    return [{"killmail_id": e["killmail_id"], "killmail_hash": e["zkb"]["hash"]} for e in data]


def _get_killmail_detail(killmail_id: int, killmail_hash: str) -> dict:
    resp = requests.get(f"{ESI_BASE}/killmails/{killmail_id}/{killmail_hash}/")
    _check(resp)
    return resp.json()


def _build_kill_data(details: list[dict], character_id: int) -> list[KillData]:
    ids: set[int] = set()
    system_ids: set[int] = set()

    for km in details:
        v = km["victim"]
        if v.get("character_id"):
            ids.add(v["character_id"])
        ids.add(v["corporation_id"])
        ids.add(v["ship_type_id"])
        system_ids.add(km["solar_system_id"])

    # Resolve system → constellation → region before the single names call
    system_to_region = _get_region_ids(system_ids)
    ids |= system_ids | set(system_to_region.values())

    name_map = _resolve_names(ids)

    return [
        KillData(
            killmail_id=km["killmail_id"],
            killmail_time=km["killmail_time"],
            ship_name=name_map.get(km["victim"]["ship_type_id"], "Unknown Ship"),
            ship_type_id=km["victim"]["ship_type_id"],
            victim_name=name_map.get(km["victim"].get("character_id"), "Unknown Pilot"),
            victim_corp=name_map.get(km["victim"]["corporation_id"], "Unknown Corp"),
            system_name=name_map.get(km["solar_system_id"], "Unknown System"),
            region_name=name_map.get(system_to_region.get(km["solar_system_id"]), "Unknown Region"),
            attacker_count=len(km["attackers"]),
            is_loss=km["victim"].get("character_id") == character_id,
        )
        for km in details
    ]


def _get_region_ids(system_ids: set[int]) -> dict[int, int]:
    """Returns system_id -> region_id by chaining system and constellation lookups."""
    result: dict[int, int] = {}
    for sys_id in system_ids:
        resp = requests.get(f"{ESI_BASE}/universe/systems/{sys_id}/")
        _check(resp)
        constellation_id = resp.json()["constellation_id"]

        resp2 = requests.get(f"{ESI_BASE}/universe/constellations/{constellation_id}/")
        _check(resp2)
        result[sys_id] = resp2.json()["region_id"]
    return result


def _resolve_names(ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    resp = requests.post(f"{ESI_BASE}/universe/names/", json=list(ids))
    _check(resp)
    return {entry["id"]: entry["name"] for entry in resp.json()}


def _check(resp: requests.Response) -> None:
    if not resp.ok:
        raise ESIError(f"ESI {resp.status_code}: {resp.text[:200]}")
