import pytest
from nacl.signing import SigningKey

from discord_verifier import verify


@pytest.fixture
def keypair():
    signing_key = SigningKey.generate()
    public_key_hex = signing_key.verify_key.encode().hex()
    return signing_key, public_key_hex


def _sign(signing_key, timestamp: str, body: str) -> str:
    message = f"{timestamp}{body}".encode()
    return signing_key.sign(message).signature.hex()


def test_valid_signature(keypair):
    signing_key, public_key_hex = keypair
    timestamp = "1234567890"
    body = '{"type": 1}'
    sig = _sign(signing_key, timestamp, body)
    assert verify(public_key_hex, sig, timestamp, body) is True


def test_invalid_signature(keypair):
    _, public_key_hex = keypair
    assert verify(public_key_hex, "ab" * 64, "1234567890", '{"type": 1}') is False


def test_tampered_body(keypair):
    signing_key, public_key_hex = keypair
    timestamp = "1234567890"
    sig = _sign(signing_key, timestamp, '{"type": 1}')
    assert verify(public_key_hex, sig, timestamp, '{"type": 2}') is False


def test_tampered_timestamp(keypair):
    signing_key, public_key_hex = keypair
    body = '{"type": 1}'
    sig = _sign(signing_key, "1234567890", body)
    assert verify(public_key_hex, sig, "9999999999", body) is False


def test_empty_signature(keypair):
    _, public_key_hex = keypair
    assert verify(public_key_hex, "", "1234567890", '{"type": 1}') is False


def test_malformed_hex_signature(keypair):
    _, public_key_hex = keypair
    assert verify(public_key_hex, "not-valid-hex!", "1234567890", '{"type": 1}') is False


def test_wrong_public_key(keypair):
    signing_key, _ = keypair
    other_public_key = SigningKey.generate().verify_key.encode().hex()
    timestamp = "1234567890"
    body = '{"type": 1}'
    sig = _sign(signing_key, timestamp, body)
    assert verify(other_public_key, sig, timestamp, body) is False
