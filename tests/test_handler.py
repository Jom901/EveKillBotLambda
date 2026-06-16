import json
from unittest.mock import MagicMock, patch

import pytest

import handler
from esi_client import CharacterNotFoundError, ESIError, NoKillsError


def _http_event(interaction: dict) -> dict:
    return {
        "requestContext": {"http": {"method": "POST"}},
        "headers": {
            "x-signature-ed25519": "sig",
            "x-signature-timestamp": "ts",
        },
        "body": json.dumps(interaction),
    }


def _context(arn="arn:aws:lambda:us-east-1:123456789012:function:eve-kills-bot"):
    ctx = MagicMock()
    ctx.invoked_function_arn = arn
    return ctx


def _self_event(character_name="Test Pilot", token="interaction_token_abc"):
    return {"source": "self", "interaction_token": token, "character_name": character_name}


def _pagination_event(character_id=90000001, offset=3, token="tok"):
    return {"source": "self", "interaction_token": token, "character_id": character_id, "offset": offset}


# ---------------------------------------------------------------------------
# HTTP path — PING (regression check for Phase 1)
# ---------------------------------------------------------------------------

@patch("handler.verify", return_value=True)
def test_ping_returns_pong(mock_verify):
    result = handler.lambda_handler(_http_event({"type": 1}), _context())
    assert json.loads(result["body"]) == {"type": 1}


# ---------------------------------------------------------------------------
# HTTP path — APPLICATION_COMMAND
# ---------------------------------------------------------------------------

@patch("handler.verify", return_value=True)
@patch("handler.boto3")
def test_application_command_returns_deferred_ack(mock_boto3, mock_verify):
    mock_boto3.client.return_value = MagicMock()
    interaction = {
        "type": 2,
        "token": "tok",
        "data": {"options": [{"name": "character_name", "value": "Test Pilot"}]},
    }
    result = handler.lambda_handler(_http_event(interaction), _context())
    assert result["statusCode"] == 200
    assert json.loads(result["body"]) == {"type": 5}


@patch("handler.verify", return_value=True)
@patch("handler.boto3")
def test_application_command_self_invokes_with_correct_payload(mock_boto3, mock_verify):
    mock_lambda_client = MagicMock()
    mock_boto3.client.return_value = mock_lambda_client
    ctx = _context(arn="arn:aws:lambda:us-east-1:123:function:eve-kills-bot")
    interaction = {
        "type": 2,
        "token": "interaction_token_abc",
        "data": {"options": [{"name": "character_name", "value": "Test Pilot"}]},
    }

    handler.lambda_handler(_http_event(interaction), ctx)

    mock_lambda_client.invoke.assert_called_once()
    kwargs = mock_lambda_client.invoke.call_args.kwargs
    assert kwargs["FunctionName"] == ctx.invoked_function_arn
    assert kwargs["InvocationType"] == "Event"
    payload = json.loads(kwargs["Payload"])
    assert payload["source"] == "self"
    assert payload["character_name"] == "Test Pilot"
    assert payload["interaction_token"] == "interaction_token_abc"


# ---------------------------------------------------------------------------
# Async self-invocation path
# ---------------------------------------------------------------------------

@patch("handler.discord_client")
@patch("handler.kill_formatter")
@patch("handler.get_kills_page")
@patch("handler.resolve_character_id")
def test_async_path_fetches_kills_and_posts_embeds(mock_resolve, mock_get_page, mock_formatter, mock_dc):
    mock_resolve.return_value = 90000001
    mock_page = MagicMock()
    mock_get_page.return_value = mock_page
    mock_embeds = [{"title": "Merlin destroyed"}]
    mock_buttons = [{"type": 1, "components": []}]
    mock_formatter.format_kills_page.return_value = mock_embeds
    mock_formatter.format_page_buttons.return_value = mock_buttons

    result = handler.lambda_handler(_self_event("Test Pilot", "tok"), _context())

    assert result["statusCode"] == 200
    mock_resolve.assert_called_once_with("Test Pilot")
    mock_get_page.assert_called_once_with(90000001, 0)
    mock_dc.edit_deferred_message.assert_called_once_with("tok", mock_embeds, mock_buttons)


@patch("handler.discord_client")
@patch("handler.get_kills_page")
@patch("handler.resolve_character_id", side_effect=CharacterNotFoundError("nope"))
def test_async_path_posts_error_on_character_not_found(mock_resolve, mock_get_page, mock_dc):
    handler.lambda_handler(_self_event("Nobody"), _context())
    mock_dc.post_error_message.assert_called_once()
    assert "Nobody" in mock_dc.post_error_message.call_args.args[1]


@patch("handler.discord_client")
@patch("handler.get_kills_page", side_effect=NoKillsError("no kills"))
@patch("handler.resolve_character_id", return_value=12345)
def test_async_path_posts_error_on_no_kills(mock_resolve, mock_get_page, mock_dc):
    handler.lambda_handler(_self_event("Test Pilot"), _context())
    mock_dc.post_error_message.assert_called_once()
    assert "Test Pilot" in mock_dc.post_error_message.call_args.args[1]


@patch("handler.discord_client")
@patch("handler.get_kills_page", side_effect=ESIError("boom"))
@patch("handler.resolve_character_id", return_value=12345)
def test_async_path_posts_error_on_esi_failure(mock_resolve, mock_get_page, mock_dc):
    handler.lambda_handler(_self_event("Test Pilot"), _context())
    mock_dc.post_error_message.assert_called_once()
    assert "unavailable" in mock_dc.post_error_message.call_args.args[1].lower()


# ---------------------------------------------------------------------------
# HTTP path — MESSAGE_COMPONENT (button click)
# ---------------------------------------------------------------------------

@patch("handler.verify", return_value=True)
@patch("handler.boto3")
def test_message_component_returns_deferred_update(mock_boto3, mock_verify):
    mock_boto3.client.return_value = MagicMock()
    interaction = {
        "type": 3,
        "token": "tok",
        "data": {"custom_id": "kills:90000001:3"},
    }
    result = handler.lambda_handler(_http_event(interaction), _context())
    assert result["statusCode"] == 200
    assert json.loads(result["body"]) == {"type": 6}


@patch("handler.verify", return_value=True)
@patch("handler.boto3")
def test_message_component_self_invokes_with_correct_payload(mock_boto3, mock_verify):
    mock_lambda_client = MagicMock()
    mock_boto3.client.return_value = mock_lambda_client
    interaction = {
        "type": 3,
        "token": "tok",
        "data": {"custom_id": "kills:90000001:3"},
    }
    handler.lambda_handler(_http_event(interaction), _context())
    kwargs = mock_lambda_client.invoke.call_args.kwargs
    payload = json.loads(kwargs["Payload"])
    assert payload["source"] == "self"
    assert payload["character_id"] == 90000001
    assert payload["offset"] == 3
    assert payload["interaction_token"] == "tok"


# ---------------------------------------------------------------------------
# Async pagination path
# ---------------------------------------------------------------------------

@patch("handler.discord_client")
@patch("handler.kill_formatter")
@patch("handler.get_kills_page")
def test_async_pagination_uses_character_id_and_offset(mock_get_page, mock_formatter, mock_dc):
    mock_page = MagicMock()
    mock_get_page.return_value = mock_page
    mock_formatter.format_kills_page.return_value = []
    mock_formatter.format_page_buttons.return_value = []

    handler.lambda_handler(_pagination_event(character_id=90000001, offset=3), _context())

    mock_get_page.assert_called_once_with(90000001, 3)
    mock_dc.edit_deferred_message.assert_called_once()


# ---------------------------------------------------------------------------
# Invalid / unhandled events
# ---------------------------------------------------------------------------

@patch("handler.verify", return_value=False)
def test_invalid_signature_returns_401(mock_verify):
    result = handler.lambda_handler(_http_event({"type": 1}), _context())
    assert result["statusCode"] == 401


def test_missing_http_context_returns_400():
    result = handler.lambda_handler({"source": "unknown"}, _context())
    assert result["statusCode"] == 400


@patch("handler.verify", return_value=True)
def test_unhandled_interaction_type_returns_400(mock_verify):
    result = handler.lambda_handler(_http_event({"type": 99}), _context())
    assert result["statusCode"] == 400
