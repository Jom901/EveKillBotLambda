# EVE Kills Bot

A Discord slash command bot that looks up recent kills and losses for any EVE Online character via the public ESI and zKillboard APIs. Runs as a single AWS Lambda behind API Gateway.

**Command:** `/kills <character_name>`

<img width="893" height="608" alt="image" src="https://github.com/user-attachments/assets/e6965bf0-c918-4b5e-b384-20461044ea8c" />


Results are shown as paginated Discord embeds (3 per page) with Next/Previous buttons. Kills are green, losses are red.

---

## Prerequisites

- Python 3.12+
- [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) configured with a deploy user (see below)
- A Discord application with a bot

---

## Credentials you'll need

From the [Discord Developer Portal](https://discord.com/developers/applications), open your application and collect:

| Variable | Where to find it |
|---|---|
| `DISCORD_PUBLIC_KEY` | General Information → Public Key |
| `DISCORD_APP_ID` | General Information → Application ID |
| `DISCORD_BOT_TOKEN` | Bot → Token (click Reset Token if needed) |

Create a `.env` file in the project root — **never commit this file**:

```
DISCORD_PUBLIC_KEY=<your public key>
DISCORD_APP_ID=<your app id>
DISCORD_BOT_TOKEN=<your bot token>
```

---

## AWS setup

Create an IAM user for deployments (e.g. `eve-kills-deploy`) with these managed policies:

- `AWSLambda_FullAccess`
- `IAMFullAccess`
- `AmazonAPIGatewayAdministrator`

Then configure the CLI:

```
aws configure
```

Enter the user's access key ID, secret, and set the default region to `us-east-1`.

---

## First-time deploy

```bash
make create   # builds zip, creates IAM role + Lambda
make apigw    # creates API Gateway HTTP API and wires it to the Lambda
```

`make apigw` prints the interactions endpoint URL at the end. Copy it.

In the Discord Developer Portal → your app → **General Information**, paste it into **Interactions Endpoint URL** and save. Discord will send a PING to verify it.

Then register the `/kills` slash command globally (run once):

```bash
make register
```

Finally, invite the bot to your server via **OAuth2 → URL Generator** in the Developer Portal. Select the `applications.commands` and `bot` scopes, open the generated URL, and pick your server.

---

## Updating after code changes

```bash
make update   # rebuilds zip and redeploys Lambda code + env vars
```

API Gateway does not need to be touched for code-only changes.

---

## Running tests

```bash
python3 -m venv .venv
source .venv/bin/activate   # or .venv/bin/activate.fish for fish shell
pip install -r requirements-dev.txt
pytest
```

---

## Smoke test (without Discord)

Invoke the Lambda directly to test the ESI pipeline end-to-end:

```bash
aws lambda invoke \
  --function-name eve-kills-bot \
  --region us-east-1 \
  --payload '{"source":"self","interaction_token":"test","character_name":"Defta minta"}' \
  --cli-binary-format raw-in-base64-out \
  --log-type Tail \
  --query 'LogResult' \
  --output text \
  /tmp/out.json | base64 -d
```

A successful run resolves the character, fetches kills/losses from zKillboard and ESI, and fails only at the final Discord patch (expected — `"test"` is not a real interaction token).

---

## Useful make targets

| Target | Description |
|---|---|
| `make build` | Build the deployment zip without deploying |
| `make create` | First-time setup: IAM role + Lambda |
| `make apigw` | Create API Gateway HTTP API (run once, or after migrating from Function URL) |
| `make update` | Redeploy code + env vars to existing Lambda |
| `make register` | Register the `/kills` slash command with Discord |
| `make url` | Print the current API Gateway invoke URL |
| `make clean` | Remove build artifacts |

---

## Architecture

Discord interactions use a two-phase pattern to satisfy the 3-second response deadline:

1. **Phase 1 (HTTP handler, <3s):** API Gateway receives the Discord interaction, Lambda verifies the Ed25519 signature, immediately returns a deferred ACK (`type 5` or `type 6`), and fires an async self-invocation with the character name/offset.

2. **Phase 2 (async self-invoke, up to 30s):** The second Lambda invocation calls zKillboard for the kill list, fetches killmail details and names from ESI, formats Discord embeds, and patches the original message via webhook.

Pagination state (`character_id` + `offset`) is encoded in each button's `custom_id` as `kills:<character_id>:<offset>`, so no external storage is needed.
