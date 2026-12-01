"""Pure-Python Stellar XDR TTLEntry decoder/encoder and checkpoint diff verifier."""
import base64
import struct

from .campaign import Inconclusive
from .scenario import verify_contract_durability


def encode_ttl_entry_xdr(key_hash_hex: str, live_until_ledger_seq: int) -> str:
    """Encode a Stellar XDR TTLEntry (32-byte key_hash + uint32 live_until_ledger_seq) to base64."""
    key_bytes = bytes.fromhex(key_hash_hex)
    if len(key_bytes) != 32:
        raise Inconclusive(f"TTLEntry key_hash must be 32 bytes (64 hex chars), got {len(key_bytes)} bytes")
    if live_until_ledger_seq < 0 or live_until_ledger_seq > 0xFFFFFFFF:
        raise Inconclusive(f"live_until_ledger_seq out of uint32 range: {live_until_ledger_seq}")
    raw = key_bytes + struct.pack(">I", live_until_ledger_seq)
    return base64.b64encode(raw).decode("ascii")


def decode_ttl_entry_xdr(b64_xdr: str, current_ledger: int | None = None) -> dict:
    """Decode a base64 Stellar XDR TTLEntry (or LedgerEntryData::TTL prefixed with discriminant 8)."""
    try:
        raw = base64.b64decode(b64_xdr.strip(), validate=True)
    except Exception as exc:
        raise Inconclusive(f"invalid base64 XDR TTLEntry: {exc}") from exc

    if len(raw) == 40:
        # LedgerEntryData union: 4-byte discriminant (8 == TTL) + 32-byte key_hash + 4-byte live_until
        disc = struct.unpack(">I", raw[:4])[0]
        if disc != 8:
            raise Inconclusive(f"expected LedgerEntryData::TTL discriminant 8, got {disc}")
        key_bytes = raw[4:36]
        live_until = struct.unpack(">I", raw[36:40])[0]
        encoding = "LedgerEntryData::TTL"
    elif len(raw) == 36:
        # Raw TTLEntry: 32-byte key_hash + 4-byte live_until
        key_bytes = raw[:32]
        live_until = struct.unpack(">I", raw[32:36])[0]
        encoding = "TTLEntry"
    else:
        raise Inconclusive(f"unexpected TTLEntry XDR length: {len(raw)} bytes (expected 36 or 40)")

    out = {
        "encoding": encoding,
        "key_hash": key_bytes.hex(),
        "live_until_ledger_seq": live_until,
    }
    if current_ledger is not None:
        remaining = live_until - current_ledger
        out["current_ledger"] = current_ledger
        out["remaining_ledgers"] = remaining
        out["expired"] = remaining < 0
    return out


def diff_checkpoints(before: dict, after: dict) -> dict:
    """Compare pre-archival and post-restore checkpoint snapshots for state durability and TTL extension."""
    before_state = before.get("state", before.get("baseline", {}))
    after_state = after.get("state", after.get("baseline", {}))
    durable_ok, durable_err = verify_contract_durability(before_state, after_state)

    before_ttl = before.get("live_until_ledger")
    after_ttl = after.get("live_until_ledger")
    ttl_delta = None
    ttl_extended = None
    if isinstance(before_ttl, int) and isinstance(after_ttl, int):
        ttl_delta = after_ttl - before_ttl
        ttl_extended = ttl_delta > 0

    passed = durable_ok and (ttl_extended is not False)
    return {
        "status": "PASS" if passed else "FAIL",
        "state_durable": durable_ok,
        "durability_error": durable_err,
        "before_live_until": before_ttl,
        "after_live_until": after_ttl,
        "ttl_delta": ttl_delta,
        "ttl_extended": ttl_extended,
    }
