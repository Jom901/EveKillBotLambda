import json
import os

import boto3

import discord_client
import kill_formatter
from discord_verifier import verify
from esi_client import (
    CharacterNotFoundError,
    ESIError,
    NoKillsError,
    get_kills_page,
    resolve_character_id,
)

DISCORD_PUBLIC_KEY = os.environ["DISCORD_PUBLIC_KEY"]

_PING = 1
_APPLICATION_COMMAND = 2
_MESSAGE_COMPONENT = 3


def lambda_handler(event, context):
    if event.get("source") == "self":
        return _handle_async(event)

    if "http" not in event.get("requestContext", {}):
        return {"statusCode": 400, "body": "Not an HTTP interaction"}

    return _handle_http(event, context)


def _handle_http(event, context):
    headers = {k.lower(): v for k, v in event.get("headers", {}).items()}
    signature = headers.get("x-signature-ed25519", "")
    timestamp = headers.get("x-signature-timestamp", "")
    body = event.get("body") or ""

    if not signature or not timestamp:
        return {"statusCode": 401, "body": "Missing signature headers"}

    if not verify(DISCORD_PUBLIC_KEY, signature, timestamp, body):
        return {"statusCode": 401, "body": "Invalid request signature"}

    interaction = json.loads(body)

    if interaction["type"] == _PING:
        return _json_response({"type": 1})

    if interaction["type"] == _APPLICATION_COMMAND:
        character_name = interaction["data"]["options"][0]["value"]
        boto3.client("lambda").invoke(
            FunctionName=context.invoked_function_arn,
            InvocationType="Event",
            Payload=json.dumps({
                "source": "self",
                "interaction_token": interaction["token"],
                "character_name": character_name,
            }).encode(),
        )
        return _json_response({"type": 5})

    if interaction["type"] == _MESSAGE_COMPONENT:
        _, character_id_str, offset_str = interaction["data"]["custom_id"].split(":")
        boto3.client("lambda").invoke(
            FunctionName=context.invoked_function_arn,
            InvocationType="Event",
            Payload=json.dumps({
                "source": "self",
                "interaction_token": interaction["token"],
                "character_id": int(character_id_str),
                "offset": int(offset_str),
            }).encode(),
        )
        return _json_response({"type": 6})

    return {"statusCode": 400, "body": "Unhandled interaction type"}


def _handle_async(event):
    token = event["interaction_token"]
    character_name = event.get("character_name")
    character_id = event.get("character_id")
    offset = event.get("offset", 0)
    try:
        if character_id is None:
            character_id = resolve_character_id(character_name)
        page = get_kills_page(character_id, offset)
        embeds = kill_formatter.format_kills_page(page)
        components = kill_formatter.format_page_buttons(page, character_id)
        discord_client.edit_deferred_message(token, embeds, components)
    except CharacterNotFoundError:
        discord_client.post_error_message(token, f"Character '{character_name}' not found.")
    except NoKillsError:
        name = character_name or f"character #{character_id}"
        discord_client.post_error_message(token, f"No recent kills or losses found for '{name}'.")
    except ESIError:
        discord_client.post_error_message(token, "EVE API is currently unavailable. Please try again later.")
    return {"statusCode": 200}


def _json_response(body: dict) -> dict:
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }
