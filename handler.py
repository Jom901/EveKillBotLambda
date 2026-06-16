import json
import os

from discord_verifier import verify

DISCORD_PUBLIC_KEY = os.environ["DISCORD_PUBLIC_KEY"]

_PING = 1


def lambda_handler(event, context):
    if "http" not in event.get("requestContext", {}):
        return {"statusCode": 400, "body": "Not an HTTP interaction"}

    return _handle_http(event)


def _handle_http(event):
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
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"type": 1}),
        }

    return {"statusCode": 400, "body": "Unhandled interaction type"}
