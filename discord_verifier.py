from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey


def verify(public_key_hex: str, signature_hex: str, timestamp: str, body: str) -> bool:
    try:
        verify_key = VerifyKey(bytes.fromhex(public_key_hex))
        verify_key.verify(f"{timestamp}{body}".encode(), bytes.fromhex(signature_hex))
        return True
    except (BadSignatureError, ValueError):
        return False
