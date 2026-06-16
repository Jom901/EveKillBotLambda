import responses as rsps
import pytest

from esi_client import (
    ESI_BASE,
    ZKB_BASE,
    PAGE_SIZE,
    CharacterNotFoundError,
    ESIError,
    KillData,
    NoKillsError,
    get_kills_page,
    resolve_character_id,
)

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

CHARACTER_NAME = "Test Pilot"
CHARACTER_ID = 90000001
CORP_ID = 98000001
SHIP_TYPE_ID = 582          # Merlin
SYSTEM_ID = 30000142        # Jita
CONSTELLATION_ID = 20000020
REGION_ID = 10000002        # The Forge
KILLMAIL_ID = 100001
KILLMAIL_HASH = "abc123def456abc123def456abc123def456abc1"


def _killmail(killmail_id=KILLMAIL_ID, killmail_hash=KILLMAIL_HASH, system_id=SYSTEM_ID):
    return {
        "killmail_id": killmail_id,
        "killmail_time": "2024-01-15T12:30:00Z",
        "solar_system_id": system_id,
        "victim": {
            "character_id": CHARACTER_ID,
            "corporation_id": CORP_ID,
            "ship_type_id": SHIP_TYPE_ID,
            "damage_taken": 5000,
        },
        "attackers": [
            {"character_id": 90000002, "corporation_id": 98000002, "final_blow": True, "damage_done": 5000}
        ],
    }


def _zkb_stub(killmail_id=KILLMAIL_ID, killmail_hash=KILLMAIL_HASH):
    return {"killmail_id": killmail_id, "zkb": {"hash": killmail_hash, "totalValue": 0.0}}


FULL_NAMES = [
    {"id": CHARACTER_ID, "name": "Test Pilot", "category": "character"},
    {"id": CORP_ID, "name": "Test Corp", "category": "corporation"},
    {"id": SHIP_TYPE_ID, "name": "Merlin", "category": "inventory_type"},
    {"id": SYSTEM_ID, "name": "Jita", "category": "solar_system"},
    {"id": REGION_ID, "name": "The Forge", "category": "region"},
]


def _register_system_chain():
    rsps.add(rsps.GET, f"{ESI_BASE}/universe/systems/{SYSTEM_ID}/",
             json={"constellation_id": CONSTELLATION_ID, "system_id": SYSTEM_ID, "name": "Jita"})
    rsps.add(rsps.GET, f"{ESI_BASE}/universe/constellations/{CONSTELLATION_ID}/",
             json={"constellation_id": CONSTELLATION_ID, "region_id": REGION_ID, "name": "Kimotoro"})


# ---------------------------------------------------------------------------
# resolve_character_id
# ---------------------------------------------------------------------------

@rsps.activate
def test_resolve_character_id_returns_id():
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/ids/",
             json={"characters": [{"id": CHARACTER_ID, "name": CHARACTER_NAME}]})
    assert resolve_character_id(CHARACTER_NAME) == CHARACTER_ID


@rsps.activate
def test_resolve_character_id_not_found():
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/ids/", json={})
    with pytest.raises(CharacterNotFoundError):
        resolve_character_id("Nobody Here")


@rsps.activate
def test_resolve_character_id_esi_error():
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/ids/", status=502)
    with pytest.raises(ESIError):
        resolve_character_id(CHARACTER_NAME)


# ---------------------------------------------------------------------------
# get_kills_page — happy path
# ---------------------------------------------------------------------------

@rsps.activate
def test_get_kills_page_returns_all_fields():
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/",
             json=[_zkb_stub()])
    rsps.add(rsps.GET, f"{ESI_BASE}/killmails/{KILLMAIL_ID}/{KILLMAIL_HASH}/",
             json=_killmail())
    _register_system_chain()
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/names/", json=FULL_NAMES)

    page = get_kills_page(CHARACTER_ID, 0)

    assert page.offset == 0
    assert page.total_available == 1
    assert len(page.kills) == 1
    k = page.kills[0]
    assert isinstance(k, KillData)
    assert k.killmail_id == KILLMAIL_ID
    assert k.killmail_time == "2024-01-15T12:30:00Z"
    assert k.ship_name == "Merlin"
    assert k.ship_type_id == SHIP_TYPE_ID
    assert k.victim_name == "Test Pilot"
    assert k.victim_corp == "Test Corp"
    assert k.system_name == "Jita"
    assert k.region_name == "The Forge"
    assert k.attacker_count == 1


@rsps.activate
def test_get_kills_page_single_names_call():
    """All IDs (chars, corps, ships, systems, regions) resolved in one /universe/names/ call."""
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/",
             json=[_zkb_stub()])
    rsps.add(rsps.GET, f"{ESI_BASE}/killmails/{KILLMAIL_ID}/{KILLMAIL_HASH}/",
             json=_killmail())
    _register_system_chain()
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/names/", json=FULL_NAMES)

    get_kills_page(CHARACTER_ID, 0)

    names_calls = [c for c in rsps.calls if "/universe/names/" in c.request.url]
    assert len(names_calls) == 1


@rsps.activate
def test_get_kills_page_full_page_of_three():
    stubs = [_zkb_stub(100001, "hash1"), _zkb_stub(100002, "hash2"), _zkb_stub(100003, "hash3")]
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/",
             json=stubs)
    for km_id, km_hash in [(100001, "hash1"), (100002, "hash2"), (100003, "hash3")]:
        rsps.add(rsps.GET, f"{ESI_BASE}/killmails/{km_id}/{km_hash}/",
                 json=_killmail(km_id, km_hash))
    _register_system_chain()
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/names/", json=FULL_NAMES)

    page = get_kills_page(CHARACTER_ID, 0)

    assert len(page.kills) == PAGE_SIZE
    assert page.total_available == 3


@rsps.activate
def test_get_kills_page_offset_skips_earlier_kills():
    stubs = [_zkb_stub(100001, "hash1"), _zkb_stub(100002, "hash2"), _zkb_stub(100003, "hash3"),
             _zkb_stub(100004, "hash4"), _zkb_stub(100005, "hash5")]
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/",
             json=stubs)
    # Only kills at offset 3 and 4 should be fetched
    rsps.add(rsps.GET, f"{ESI_BASE}/killmails/100004/hash4/", json=_killmail(100004, "hash4"))
    rsps.add(rsps.GET, f"{ESI_BASE}/killmails/100005/hash5/", json=_killmail(100005, "hash5"))
    _register_system_chain()
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/names/", json=FULL_NAMES)

    page = get_kills_page(CHARACTER_ID, offset=3)

    assert page.offset == 3
    assert page.total_available == 5
    assert len(page.kills) == 2
    assert page.kills[0].killmail_id == 100004
    assert page.kills[1].killmail_id == 100005


@rsps.activate
def test_get_kills_page_npc_victim_has_no_character_id():
    km = _killmail()
    del km["victim"]["character_id"]
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/",
             json=[_zkb_stub()])
    rsps.add(rsps.GET, f"{ESI_BASE}/killmails/{KILLMAIL_ID}/{KILLMAIL_HASH}/", json=km)
    _register_system_chain()
    names_without_char = [e for e in FULL_NAMES if e["id"] != CHARACTER_ID]
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/names/", json=names_without_char)

    page = get_kills_page(CHARACTER_ID, 0)

    assert page.kills[0].victim_name == "Unknown Pilot"


# ---------------------------------------------------------------------------
# get_kills_page — kill vs loss detection
# ---------------------------------------------------------------------------

@rsps.activate
def test_is_loss_true_when_character_is_victim():
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/", json=[_zkb_stub()])
    rsps.add(rsps.GET, f"{ESI_BASE}/killmails/{KILLMAIL_ID}/{KILLMAIL_HASH}/", json=_killmail())
    _register_system_chain()
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/names/", json=FULL_NAMES)

    page = get_kills_page(CHARACTER_ID, 0)

    assert page.kills[0].is_loss is True


@rsps.activate
def test_is_loss_false_when_character_is_attacker():
    km = _killmail()
    km["victim"]["character_id"] = 99999999  # someone else died
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/", json=[_zkb_stub()])
    rsps.add(rsps.GET, f"{ESI_BASE}/killmails/{KILLMAIL_ID}/{KILLMAIL_HASH}/", json=km)
    _register_system_chain()
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/names/", json=FULL_NAMES)

    page = get_kills_page(CHARACTER_ID, 0)

    assert page.kills[0].is_loss is False


# ---------------------------------------------------------------------------
# get_kills_page — error cases
# ---------------------------------------------------------------------------

@rsps.activate
def test_no_kills_when_zkb_returns_empty():
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/", json=[])
    with pytest.raises(NoKillsError):
        get_kills_page(CHARACTER_ID, 0)


@rsps.activate
def test_no_kills_when_offset_exceeds_available():
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/",
             json=[_zkb_stub()])
    with pytest.raises(NoKillsError):
        get_kills_page(CHARACTER_ID, offset=10)


@rsps.activate
def test_zkb_error_on_kills_list():
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/", status=502)
    with pytest.raises(ESIError):
        get_kills_page(CHARACTER_ID, 0)


@rsps.activate
def test_esi_error_on_killmail_detail():
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/",
             json=[_zkb_stub()])
    rsps.add(rsps.GET, f"{ESI_BASE}/killmails/{KILLMAIL_ID}/{KILLMAIL_HASH}/", status=500)
    with pytest.raises(ESIError):
        get_kills_page(CHARACTER_ID, 0)


@rsps.activate
def test_esi_error_on_names_resolution():
    rsps.add(rsps.GET, f"{ZKB_BASE}/characterID/{CHARACTER_ID}/",
             json=[_zkb_stub()])
    rsps.add(rsps.GET, f"{ESI_BASE}/killmails/{KILLMAIL_ID}/{KILLMAIL_HASH}/",
             json=_killmail())
    _register_system_chain()
    rsps.add(rsps.POST, f"{ESI_BASE}/universe/names/", status=422)
    with pytest.raises(ESIError):
        get_kills_page(CHARACTER_ID, 0)
