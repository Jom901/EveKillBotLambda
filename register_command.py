#!/usr/bin/env python3
"""One-time script: register the /kills slash command with Discord globally."""
import os
import sys

import requests

DISCORD_API = "https://discord.com/api/v10"


def register():
    app_id = os.environ["DISCORD_APP_ID"]
    bot_token = os.environ["DISCORD_BOT_TOKEN"]

    resp = requests.post(
        f"{DISCORD_API}/applications/{app_id}/commands",
        headers={"Authorization": f"Bot {bot_token}"},
        json={
            "name": "kills",
            "description": "Show recent kills for an EVE Online character",
            "options": [
                {
                    "type": 3,
                    "name": "character_name",
                    "description": "EVE character name",
                    "required": True,
                }
            ],
        },
    )
    resp.raise_for_status()
    cmd = resp.json()
    print(f"Registered /{cmd['name']} (id={cmd['id']})")


if __name__ == "__main__":
    missing = [v for v in ("DISCORD_APP_ID", "DISCORD_BOT_TOKEN") if not os.environ.get(v)]
    if missing:
        print(f"Error: missing env vars: {', '.join(missing)}", file=sys.stderr)
        sys.exit(1)
    register()
