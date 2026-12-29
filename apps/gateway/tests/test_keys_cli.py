"""CLI tests for gateway-keys. Evidence for AC-2.2 (keys hashed at rest)."""

from __future__ import annotations

import json

from gateway.auth import hash_key
from gateway.keys import main as keys_main


def _run(*args: str) -> int:
    return keys_main(list(args))


def test_create_shows_secret_once_and_stores_hash(tmp_path, capsys):
    path = tmp_path / "keys.json"
    rc = _run("--store", str(path), "create", "--name", "cli")
    assert rc == 0
    out = capsys.readouterr().out
    secret = next(line for line in out.splitlines() if line.startswith("vllm_live_"))

    raw = path.read_text()
    assert secret not in raw  # plaintext is never persisted

    store = json.loads(raw)
    record = store["keys"][0]
    assert record["hash"] == hash_key(secret, record["salt"])
    assert record["name"] == "cli"


def test_list_and_revoke(tmp_path, capsys):
    path = tmp_path / "keys.json"
    _run("--store", str(path), "create", "--name", "a")
    capsys.readouterr()

    assert _run("--store", str(path), "list") == 0
    key_id = capsys.readouterr().out.split()[0]

    assert _run("--store", str(path), "revoke", key_id) == 0
    assert f"revoked {key_id}" in capsys.readouterr().out

    assert _run("--store", str(path), "revoke", "does-not-exist") == 1
