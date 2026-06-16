from esi_client import KillData, KillsPage, PAGE_SIZE
from kill_formatter import format_kills_page, format_page_buttons


def _kill(**overrides):
    defaults = dict(
        killmail_id=100001,
        killmail_time="2024-01-15T12:30:00Z",
        ship_name="Merlin",
        ship_type_id=582,
        victim_name="Test Pilot",
        victim_corp="Test Corp",
        system_name="Jita",
        region_name="The Forge",
        attacker_count=5,
    )
    return KillData(**{**defaults, **overrides})


def _page(*kills, offset=0, total=None):
    ks = list(kills)
    return KillsPage(kills=ks, total_available=total if total is not None else len(ks), offset=offset)


# ---------------------------------------------------------------------------
# Embed structure
# ---------------------------------------------------------------------------

def test_title_contains_ship_name():
    embeds = format_kills_page(_page(_kill(ship_name="Merlin", is_loss=False)))
    assert embeds[0]["title"] == "Merlin destroyed"


def test_title_is_lost_for_deaths():
    embeds = format_kills_page(_page(_kill(ship_name="Merlin", is_loss=True)))
    assert embeds[0]["title"] == "Merlin lost"


def test_color_is_green_for_kills():
    embeds = format_kills_page(_page(_kill(is_loss=False)))
    assert embeds[0]["color"] == 0x2ECC71


def test_color_is_red_for_losses():
    embeds = format_kills_page(_page(_kill(is_loss=True)))
    assert embeds[0]["color"] == 0xFF0000


def test_url_is_zkillboard_link():
    embeds = format_kills_page(_page(_kill(killmail_id=100001)))
    assert embeds[0]["url"] == "https://zkillboard.com/kill/100001/"


def test_thumbnail_contains_ship_type_id():
    embeds = format_kills_page(_page(_kill(ship_type_id=582)))
    assert "582" in embeds[0]["thumbnail"]["url"]


def test_victim_field_contains_name_and_corp():
    embeds = format_kills_page(_page(_kill(victim_name="Test Pilot", victim_corp="Test Corp")))
    victim = next(f for f in embeds[0]["fields"] if f["name"] == "Victim")
    assert "Test Pilot" in victim["value"]
    assert "Test Corp" in victim["value"]


def test_location_field_contains_system_and_region():
    embeds = format_kills_page(_page(_kill(system_name="Jita", region_name="The Forge")))
    location = next(f for f in embeds[0]["fields"] if f["name"] == "Location")
    assert "Jita" in location["value"]
    assert "The Forge" in location["value"]


def test_attackers_field_value():
    embeds = format_kills_page(_page(_kill(attacker_count=7)))
    attackers = next(f for f in embeds[0]["fields"] if f["name"] == "Attackers")
    assert attackers["value"] == "7"


def test_solo_kill_attacker_count_is_one():
    embeds = format_kills_page(_page(_kill(attacker_count=1)))
    attackers = next(f for f in embeds[0]["fields"] if f["name"] == "Attackers")
    assert attackers["value"] == "1"


def test_time_field_is_discord_timestamp():
    embeds = format_kills_page(_page(_kill(killmail_time="2024-01-15T12:30:00Z")))
    time_field = next(f for f in embeds[0]["fields"] if f["name"] == "Time")
    assert time_field["value"].startswith("<t:")
    assert time_field["value"].endswith(":f>")


# ---------------------------------------------------------------------------
# Multiple kills / edge cases
# ---------------------------------------------------------------------------

def test_three_kills_returns_three_embeds():
    page = _page(_kill(killmail_id=1), _kill(killmail_id=2), _kill(killmail_id=3))
    assert len(format_kills_page(page)) == 3


def test_empty_page_returns_empty_list():
    assert format_kills_page(_page()) == []


def test_each_embed_has_correct_killmail_url():
    page = _page(_kill(killmail_id=111), _kill(killmail_id=222))
    embeds = format_kills_page(page)
    assert embeds[0]["url"] == "https://zkillboard.com/kill/111/"
    assert embeds[1]["url"] == "https://zkillboard.com/kill/222/"


# ---------------------------------------------------------------------------
# Pagination buttons
# ---------------------------------------------------------------------------

def test_no_buttons_when_only_one_page():
    page = _page(_kill(), _kill(), offset=0, total=2)
    assert format_page_buttons(page, character_id=123) == []


def test_next_button_only_on_first_page():
    page = _page(_kill(), _kill(), _kill(), offset=0, total=6)
    rows = format_page_buttons(page, character_id=123)
    buttons = rows[0]["components"]
    assert len(buttons) == 1
    assert buttons[0]["label"] == "Next"
    assert buttons[0]["custom_id"] == f"kills:123:{PAGE_SIZE}"


def test_prev_button_only_on_last_page():
    page = _page(_kill(), _kill(), _kill(), offset=3, total=6)
    rows = format_page_buttons(page, character_id=123)
    buttons = rows[0]["components"]
    assert len(buttons) == 1
    assert buttons[0]["label"] == "Previous"
    assert buttons[0]["custom_id"] == "kills:123:0"


def test_both_buttons_on_middle_page():
    page = _page(_kill(), _kill(), _kill(), offset=3, total=9)
    rows = format_page_buttons(page, character_id=123)
    buttons = rows[0]["components"]
    labels = [b["label"] for b in buttons]
    assert "Previous" in labels
    assert "Next" in labels


def test_next_custom_id_encodes_correct_offset():
    page = _page(_kill(), _kill(), _kill(), offset=3, total=9)
    rows = format_page_buttons(page, character_id=456)
    next_btn = next(b for b in rows[0]["components"] if b["label"] == "Next")
    assert next_btn["custom_id"] == f"kills:456:{3 + PAGE_SIZE}"


def test_buttons_are_wrapped_in_action_row():
    page = _page(_kill(), _kill(), _kill(), offset=0, total=6)
    rows = format_page_buttons(page, character_id=1)
    assert rows[0]["type"] == 1
