from __future__ import annotations

import json
import pytest
from fastapi.testclient import TestClient

from interface import companion_pairing as pairing


PAIRING_SECRET = "p" * 43
DEVICE_TOKEN = "d" * 43
LAN_ADDRESSES = ("192.168.50.10",)


def make_manager(tmp_path, clock=lambda: 100.0):
    return pairing.CompanionPairingManager(
        data_dir=tmp_path / "companion",
        port=17438,
        clock=clock,
        address_provider=lambda: LAN_ADDRESSES,
    )


def fixed_tokens(monkeypatch):
    values = iter((PAIRING_SECRET, DEVICE_TOKEN))
    monkeypatch.setattr(pairing.secrets, "token_urlsafe", lambda size: next(values))


def test_pairing_qr_has_short_lifetime_private_endpoint_and_pin(tmp_path, monkeypatch):
    fixed_tokens(monkeypatch)
    manager = make_manager(tmp_path)
    result = manager.create_pairing()

    assert result["expires_in_seconds"] == pairing.PAIRING_TTL_SECONDS
    assert result["endpoints"] == ["https://192.168.50.10:17438"]
    assert len(result["pairing_id"]) == 36
    assert len(result["qr_svg"]) > 100
    assert "pairing_secret" not in result["qr_svg"]
    assert len(result["qr_svg"]) > 0
    assert len(result["endpoints"]) == 1


def test_pairing_is_single_use_and_device_secret_is_not_persisted(tmp_path, monkeypatch):
    fixed_tokens(monkeypatch)
    manager = make_manager(tmp_path)
    result = manager.create_pairing()
    paired = manager.claim_pairing(
        pairing_id=result["pairing_id"],
        pairing_secret=PAIRING_SECRET,
        device_name="Boss phone",
        client_address="192.168.50.22",
    )

    assert paired["status"] == "paired"
    assert paired["device_name"] == "Boss phone"
    assert paired["device_credential"] == DEVICE_TOKEN
    assert paired["permissions"] == ["connection.read"]

    registry = (tmp_path / "companion" / "devices.json").read_text(encoding="utf-8")
    assert DEVICE_TOKEN not in registry
    assert pairing.hashlib.sha256(DEVICE_TOKEN.encode()).hexdigest() in registry
    assert manager.authenticate_device(DEVICE_TOKEN)["device_id"] == paired["device_id"]

    with pytest.raises(pairing.CompanionPairingError):
        manager.claim_pairing(
            pairing_id=result["pairing_id"],
            pairing_secret=PAIRING_SECRET,
            device_name="Second phone",
            client_address="192.168.50.23",
        )


def test_expired_pairing_is_rejected(tmp_path, monkeypatch):
    fixed_tokens(monkeypatch)
    current = [100.0]
    manager = make_manager(tmp_path, clock=lambda: current[0])
    result = manager.create_pairing()
    current[0] += pairing.PAIRING_TTL_SECONDS + 1

    with pytest.raises(pairing.CompanionPairingError):
        manager.claim_pairing(
            pairing_id=result["pairing_id"],
            pairing_secret=PAIRING_SECRET,
            device_name="Phone",
            client_address="192.168.50.22",
        )


def test_wrong_pairing_secret_is_rate_limited_and_does_not_consume_code(tmp_path, monkeypatch):
    fixed_tokens(monkeypatch)
    manager = make_manager(tmp_path)
    result = manager.create_pairing()

    for _ in range(pairing.MAX_PAIRING_ATTEMPTS):
        with pytest.raises(pairing.CompanionPairingError):
            manager.claim_pairing(
                pairing_id=result["pairing_id"],
                pairing_secret="x" * 43,
                device_name="Phone",
                client_address="192.168.50.22",
            )

    with pytest.raises(pairing.CompanionPairingError):
        manager.claim_pairing(
            pairing_id=result["pairing_id"],
            pairing_secret=PAIRING_SECRET,
            device_name="Phone",
            client_address="192.168.50.22",
        )


def test_device_revocation_invalidates_existing_credential(tmp_path, monkeypatch):
    fixed_tokens(monkeypatch)
    manager = make_manager(tmp_path)
    result = manager.create_pairing()
    paired = manager.claim_pairing(
        pairing_id=result["pairing_id"],
        pairing_secret=PAIRING_SECRET,
        device_name="Phone",
    )

    manager.revoke_device(paired["device_id"])
    with pytest.raises(pairing.CompanionPairingError):
        manager.authenticate_device(DEVICE_TOKEN)
    assert manager.list_devices()[0]["revoked"] is True



def test_pairing_http_claim_and_connection_are_private_host_scoped(tmp_path, monkeypatch):
    fixed_tokens(monkeypatch)
    manager = make_manager(tmp_path)
    result = manager.create_pairing()
    client = TestClient(
        manager.app,
        base_url="https://192.168.50.10:17438",
        client=("192.168.50.22", 43000),
    )

    claimed = client.post(
        "/v1/pairing/claim",
        json={
            "pairing_id": result["pairing_id"],
            "pairing_secret": PAIRING_SECRET,
            "device_name": "Android phone",
        },
    )
    assert claimed.status_code == 200, claimed.text
    assert claimed.headers["cache-control"] == "no-store"
    credential = claimed.json()["device_credential"]

    connected = client.get(
        "/v1/connection",
        headers={"Authorization": f"Bearer {credential}"},
    )
    assert connected.status_code == 200, connected.text
    assert connected.headers["cache-control"] == "no-store"
    assert connected.json()["status"] == "connected"
    assert connected.json()["device_id"] == claimed.json()["device_id"]


def test_listener_rejects_non_private_peers_and_unadvertised_hosts(tmp_path):
    manager = make_manager(tmp_path)
    manager.create_pairing()

    public_peer = TestClient(
        manager.app,
        base_url="https://192.168.50.10:17438",
        client=("8.8.8.8", 43000),
    )
    assert public_peer.get("/v1/health").status_code == 403

    invalid_host = TestClient(
        manager.app,
        base_url="https://example.com:17438",
        client=("192.168.50.22", 43000),
    )
    assert invalid_host.get("/v1/health").status_code == 400


def test_default_registry_location_follows_per_user_ocbrain_data_dir(tmp_path, monkeypatch):
    from interface import auth

    expected_token = tmp_path / "profile" / "api_token"
    monkeypatch.setattr(auth, "default_token_path", lambda: expected_token)
    manager = pairing.CompanionPairingManager(
        port=17438,
        address_provider=lambda: LAN_ADDRESSES,
    )
    assert manager.data_dir == expected_token.parent / "companion"


def test_tls_public_key_pin_is_stable_across_manager_restarts(tmp_path):
    first = make_manager(tmp_path)
    first.create_pairing()
    first_pin = first._pending.spki_sha256

    second = make_manager(tmp_path)
    second.create_pairing()
    assert second._pending.spki_sha256 == first_pin


def test_listener_socket_factory_rejects_public_interface(tmp_path):
    manager = make_manager(tmp_path)
    with pytest.raises(pairing.CompanionPairingError):
        manager._create_listener_sockets(("8.8.8.8",))


def test_no_private_lan_address_fails_closed(tmp_path):
    manager = pairing.CompanionPairingManager(
        data_dir=tmp_path / "companion",
        port=17438,
        address_provider=lambda: (),
    )
    with pytest.raises(pairing.CompanionPairingError):
        manager.create_pairing()
