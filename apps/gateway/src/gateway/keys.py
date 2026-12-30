"""CLI for managing gateway API keys.

Keys are shown once at creation and stored only as salted hashes.
"""

from __future__ import annotations

import argparse
import contextlib
import sys
from pathlib import Path

from gateway.auth import KeyStore, generate_key
from gateway.config import get_settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gateway-keys", description="Manage gateway API keys")
    parser.add_argument("--store", default=None, help="Path to the key store JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create", help="Create a new API key")
    create.add_argument("--name", default="", help="Human-readable label")
    create.add_argument("--expires-days", type=int, default=None)
    create.add_argument("--rpm", type=int, default=None, help="Per-key RPM override")
    create.add_argument("--tpm", type=int, default=None, help="Per-key TPM override")

    sub.add_parser("list", help="List keys (metadata only)")

    revoke = sub.add_parser("revoke", help="Disable a key")
    revoke.add_argument("key_id")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    path = Path(args.store) if args.store else settings.api_key_store
    store = KeyStore(path)
    with contextlib.suppress(Exception):
        store.load()  # missing or corrupt store starts empty

    if args.command == "create":
        secret, record = generate_key(
            name=args.name,
            expires_days=args.expires_days,
            rpm=args.rpm,
            tpm=args.tpm,
        )
        store.add(record)
        store.save()
        print("API key (shown once; store it now):")
        print(secret)
        print(f"id={record.id} prefix={record.prefix} name={record.name}")
        return 0

    if args.command == "list":
        for record in store.list():
            print(
                f"{record.id} prefix={record.prefix} name={record.name} "
                f"enabled={record.enabled} expires={record.expires_at} "
                f"rpm={record.rpm} tpm={record.tpm}"
            )
        return 0

    if args.command == "revoke":
        if store.revoke(args.key_id):
            store.save()
            print(f"revoked {args.key_id}")
            return 0
        print(f"key not found: {args.key_id}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
