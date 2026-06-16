import os

import requests

DISCORD_API = "https://discord.com/api/v10"
DISCORD_APP_ID = os.environ["DISCORD_APP_ID"]


def edit_deferred_message(
    interaction_token: str,
    embeds: list[dict],
    components: list[dict] | None = None,
) -> None:
    _patch_original(interaction_token, {"embeds": embeds, "components": components or []})


def post_error_message(interaction_token: str, message: str) -> None:
    _patch_original(interaction_token, {"content": message, "embeds": []})


def _patch_original(interaction_token: str, body: dict) -> None:
    url = f"{DISCORD_API}/webhooks/{DISCORD_APP_ID}/{interaction_token}/messages/@original"
    requests.patch(url, json=body).raise_for_status()
