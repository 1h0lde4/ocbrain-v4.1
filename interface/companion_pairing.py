"""Owner-controlled, in-process OCBrain Companion pairing listener.

The listener is deliberately separate from the owner API:
- it binds only after the owner explicitly starts pairing (or has persisted
  companion.enabled=True);
- it exposes only pairing/connection/device endpoints, never the general API;
- it uses TLS with a persistent PC key whose SPKI fingerprint is delivered in
  the owner-generated QR;
- the QR secret is high-entropy, single-use, short-lived, and stored hashed;
- each paired phone receives an independent opaque credential stored hashed
  on the PC and protected by Android Keystore encryption on the phone.

This is an embedded component of the OCBrain process, not a Windows service.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import secrets
import socket
import ssl
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import qrcode
from qrcode.image.svg import SvgPathImage
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

log = logging.getLogger(__name__)

PROTOCOL_VERSION = 1
PAIRING_TTL_SECONDS = 120
MAX_PAIRING_ATTEMPTS = 5
ATTEMPT_WINDOW_SECONDS = 60
MAX_DEVICE_NAME_LENGTH = 64
DEFAULT_PORT = 7438


class CompanionPairingError(RuntimeError):
    """A pairing or embedded listener operation failed safely."""


class PairingRequest(BaseModel):
    pairing_id: str = Field(min_length=36, max_length=36)
    pairing_secret: str = Field(min_length=40, max_length=64)
    device_name: str = Field(min_length=1, max_length=MAX_DEVICE_NAME_LENGTH)


@dataclass(frozen=True)
class PendingPairing:
    pairing_id: str
    secret_hash: bytes
    expires_at: float
    expires_at_iso: str
    endpoints: tuple[str, ...]
    spki_sha256: str
    qr_svg: str


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def _sha256(value: bytes) -> bytes:
    return hashlib.sha256(value).digest()


def _private_file(path: Path) -> None:
    """Reuse OCBrain's tested owner-only ACL/mode enforcement."""
    from interface.auth import _enforce_private_mode

    _enforce_private_mode(path)


def discover_lan_addresses() -> tuple[str, ...]:
    """Return private, routable local addresses without transmitting packets."""
    candidates: set[str] = set()
    try:
        for result in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            candidates.add(result[4][0])
    except OSError:
        pass

    # A UDP connect only asks the OS routing table which interface it would use;
    # no application data is sent to the TEST-NET destination.
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        candidates.add(probe.getsockname()[0])
    except OSError:
        pass
    finally:
        probe.close()

    valid: list[str] = []
    for value in sorted(candidates):
        try:
            address = ipaddress.ip_address(value.split("%", 1)[0])
        except ValueError:
            continue
        if address.is_loopback or address.is_link_local or address.is_multicast or address.is_unspecified:
            continue
        # The first pairing route is intentionally local/private only. A VPN
        # interface can still be supported later as an owner-configured route.
        if address.is_private and value not in valid:
            valid.append(value)
    return tuple(valid)


class CompanionPairingManager:
    """Owns pairing state, device registry, TLS material, and the embedded app."""

    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        port: int = DEFAULT_PORT,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], datetime] = _utc_now,
        address_provider: Callable[[], tuple[str, ...]] = discover_lan_addresses,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else Path(__file__).resolve().parents[1] / "data" / "companion"
        self.port = int(port)
        if not 1024 <= self.port <= 65535:
            raise ValueError("Companion port must be between 1024 and 65535")
        self._clock = clock
        self._wall_clock = wall_clock
        self._address_provider = address_provider
        self._lock = threading.RLock()
        self._pending: PendingPairing | None = None
        self._failed_attempts: dict[str, list[float]] = {}
        self._devices_path = self.data_dir / "devices.json"
        self._key_path = self.data_dir / "tls_private_key.pem"
        self._cert_path = self.data_dir / "tls_certificate.pem"
        self._registry: dict[str, dict[str, Any]] = self._load_registry()
        self._server: uvicorn.Server | None = None
        self._server_task: asyncio.Task | None = None
        self._server_started = False
        self.app = self._build_app()

    def _ensure_data_dir(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.data_dir.is_symlink():
            raise CompanionPairingError("Companion data directory must not be a symlink")

    def _load_registry(self) -> dict[str, dict[str, Any]]:
        self._ensure_data_dir()
        if not self._devices_path.exists():
            return {}
        if self._devices_path.is_symlink():
            raise CompanionPairingError("Companion device registry must not be a symlink")
        try:
            _private_file(self._devices_path)
            raw = json.loads(self._devices_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise CompanionPairingError("Companion device registry is unreadable; refusing to start") from exc
        if not isinstance(raw, dict) or raw.get("version") != 1 or not isinstance(raw.get("devices"), list):
            raise CompanionPairingError("Companion device registry has an unsupported format")
        devices: dict[str, dict[str, Any]] = {}
        for item in raw["devices"]:
            if not isinstance(item, dict):
                raise CompanionPairingError("Companion device registry contains an invalid entry")
            device_id = item.get("device_id")
            token_hash = item.get("credential_sha256")
            if not isinstance(device_id, str) or not isinstance(token_hash, str) or len(token_hash) != 64:
                raise CompanionPairingError("Companion device registry contains an invalid credential entry")
            devices[device_id] = dict(item)
        return devices

    def _save_registry(self) -> None:
        self._ensure_data_dir()
        payload = json.dumps(
            {"version": 1, "devices": list(self._registry.values())},
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        fd, temp_name = tempfile.mkstemp(prefix=".devices-", suffix=".tmp", dir=self.data_dir)
        temp_path = Path(temp_name)
        try:
            if os.name != "nt":
                os.chmod(temp_path, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self._devices_path)
            _private_file(self._devices_path)
        except Exception:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def _ensure_tls_material(self, addresses: tuple[str, ...]) -> tuple[Path, Path, str]:
        self._ensure_data_dir()
        if self._key_path.is_symlink() or self._cert_path.is_symlink():
            raise CompanionPairingError("Companion TLS files must not be symlinks")

        if self._key_path.exists():
            _private_file(self._key_path)
            private_key = serialization.load_pem_private_key(
                self._key_path.read_bytes(), password=None
            )
            if not isinstance(private_key, ec.EllipticCurvePrivateKey):
                raise CompanionPairingError("Stored Companion TLS key has an unsupported type")
        else:
            private_key = ec.generate_private_key(ec.SECP256R1())
            encoded = private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
            fd = os.open(self._key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            _private_file(self._key_path)

        now = self._wall_clock()
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, "OCBrain Companion PC")
        ])
        san = x509.SubjectAlternativeName([
            x509.IPAddress(ipaddress.ip_address(address.split("%", 1)[0]))
            for address in addresses
        ])
        certificate = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(private_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before((now - timedelta(minutes=5)).replace(tzinfo=None))
            .not_valid_after((now + timedelta(days=30)).replace(tzinfo=None))
            .add_extension(san, critical=False)
            .add_extension(
                x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
                critical=False,
            )
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(private_key, hashes.SHA256())
        )
        self._cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
        if os.name != "nt":
            os.chmod(self._cert_path, 0o600)
        _private_file(self._cert_path)

        spki = private_key.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        spki_pin = base64.b64encode(_sha256(spki)).decode("ascii")
        return self._key_path, self._cert_path, spki_pin

    def _build_app(self) -> FastAPI:
        app = FastAPI(
            title="OCBrain Companion",
            version="1.0",
            docs_url=None,
            redoc_url=None,
            openapi_url=None,
        )

        @app.post("/v1/pairing/claim")
        async def claim(request: Request, body: PairingRequest):
            client = request.client.host if request.client else "unknown"
            try:
                return self.claim_pairing(
                    pairing_id=body.pairing_id,
                    pairing_secret=body.pairing_secret,
                    device_name=body.device_name,
                    client_address=client,
                )
            except CompanionPairingError as exc:
                # Keep response errors deliberately generic: do not reveal
                # whether an ID exists, has expired, or has already been used.
                raise HTTPException(status_code=401, detail="Pairing code is invalid or expired") from exc

        @app.get("/v1/connection")
        async def connection(request: Request):
            credential = self._bearer(request)
            try:
                device = self.authenticate_device(credential)
            except CompanionPairingError as exc:
                raise HTTPException(status_code=401, detail="Device authentication required") from exc
            return {
                "status": "connected",
                "protocol_version": PROTOCOL_VERSION,
                "device_id": device["device_id"],
                "device_name": device["device_name"],
                "pc_name": socket.gethostname(),
                "permissions": device.get("permissions", []),
            }

        @app.delete("/v1/devices/self")
        async def disconnect(request: Request):
            credential = self._bearer(request)
            try:
                device = self.authenticate_device(credential)
                self.revoke_device(device["device_id"])
            except CompanionPairingError as exc:
                raise HTTPException(status_code=401, detail="Device authentication required") from exc
            return {"status": "revoked"}

        @app.get("/v1/health")
        async def health():
            return {"status": "ready", "protocol_version": PROTOCOL_VERSION}

        return app

    @staticmethod
    def _bearer(request: Request) -> str:
        value = request.headers.get("authorization", "")
        scheme, separator, token = value.partition(" ")
        if not separator or scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(status_code=401, detail="Device authentication required")
        return token.strip()

    def create_pairing(self) -> dict[str, Any]:
        """Create a two-minute QR enrollment payload. Caller must start listener first."""
        addresses = self._address_provider()
        if not addresses:
            raise CompanionPairingError("No private LAN address is available")
        _, _, pin = self._ensure_tls_material(addresses)
        now_mono = self._clock()
        expires_wall = self._wall_clock() + timedelta(seconds=PAIRING_TTL_SECONDS)
        pairing_id = str(uuid.uuid4())
        pairing_secret = secrets.token_urlsafe(32)
        endpoints = tuple(
            f"https://[{address}]:{self.port}" if ":" in address else f"https://{address}:{self.port}"
            for address in addresses
        )
        payload = {
            "type": "ocbrain-companion-pairing",
            "version": PROTOCOL_VERSION,
            "pairing_id": pairing_id,
            "pairing_secret": pairing_secret,
            "expires_at": _iso(expires_wall),
            "endpoints": list(endpoints),
            "spki_sha256": pin,
        }
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_Q,
            box_size=7,
            border=4,
        )
        qr.add_data(json.dumps(payload, separators=(",", ":"), sort_keys=True))
        qr.make(fit=True)
        svg_image = qr.make_image(image_factory=SvgPathImage)
        svg = svg_image.to_string(encoding="unicode")
        pending = PendingPairing(
            pairing_id=pairing_id,
            secret_hash=_sha256(pairing_secret.encode("utf-8")),
            expires_at=now_mono + PAIRING_TTL_SECONDS,
            expires_at_iso=_iso(expires_wall),
            endpoints=endpoints,
            spki_sha256=pin,
            qr_svg=svg,
        )
        with self._lock:
            self._pending = pending
            self._failed_attempts.clear()
        return {
            "pairing_id": pairing_id,
            "expires_at": pending.expires_at_iso,
            "expires_in_seconds": PAIRING_TTL_SECONDS,
            "endpoints": list(endpoints),
            "qr_svg": svg,
        }

    def cancel_pairing(self) -> None:
        with self._lock:
            self._pending = None
            self._failed_attempts.clear()

    def _admit_attempt(self, client_address: str) -> bool:
        now = self._clock()
        attempts = self._failed_attempts.setdefault(client_address, [])
        attempts[:] = [item for item in attempts if now - item < ATTEMPT_WINDOW_SECONDS]
        if len(self._failed_attempts) > 256:
            self._failed_attempts = {
                key: values
                for key, values in self._failed_attempts.items()
                if any(now - item < ATTEMPT_WINDOW_SECONDS for item in values)
            }
        return len(attempts) < MAX_PAIRING_ATTEMPTS

    def claim_pairing(
        self,
        *,
        pairing_id: str,
        pairing_secret: str,
        device_name: str,
        client_address: str = "unknown",
    ) -> dict[str, Any]:
        name = " ".join(str(device_name).split()).strip()
        if not name or len(name) > MAX_DEVICE_NAME_LENGTH:
            raise CompanionPairingError("Invalid device name")
        if any(ord(char) < 32 or ord(char) == 127 for char in name):
            raise CompanionPairingError("Invalid device name")
        with self._lock:
            pending = self._pending
            if not self._admit_attempt(client_address):
                raise CompanionPairingError("Pairing attempt limit reached")
            if pending is None or self._clock() >= pending.expires_at:
                self._pending = None
                raise CompanionPairingError("Pairing code is invalid or expired")
            if not hmac.compare_digest(pairing_id, pending.pairing_id):
                self._failed_attempts.setdefault(client_address, []).append(self._clock())
                raise CompanionPairingError("Pairing code is invalid or expired")
            supplied_hash = _sha256(pairing_secret.encode("utf-8"))
            if not hmac.compare_digest(supplied_hash, pending.secret_hash):
                self._failed_attempts.setdefault(client_address, []).append(self._clock())
                raise CompanionPairingError("Pairing code is invalid or expired")

            device_id = str(uuid.uuid4())
            credential = secrets.token_urlsafe(32)
            record = {
                "device_id": device_id,
                "device_name": name,
                "credential_sha256": _sha256(credential.encode("utf-8")).hex(),
                "created_at": _iso(self._wall_clock()),
                "last_seen_at": None,
                "revoked": False,
                # Initial authority is intentionally read-only. Command scopes
                # require a separate owner-side permission decision.
                "permissions": ["workspace.read"],
            }
            self._registry[device_id] = record
            try:
                self._save_registry()
            except Exception as exc:
                self._registry.pop(device_id, None)
                raise CompanionPairingError("Could not persist paired device securely") from exc
            # Single-use: consume before returning the credential.
            self._pending = None
            self._failed_attempts.clear()
            log.info("OCBrain Companion device paired: device_id=%s", device_id)
            return {
                "status": "paired",
                "protocol_version": PROTOCOL_VERSION,
                "device_id": device_id,
                "device_name": name,
                "device_credential": credential,
                "permissions": list(record["permissions"]),
                "pc_name": socket.gethostname(),
            }

    def authenticate_device(self, credential: str) -> dict[str, Any]:
        if not isinstance(credential, str) or not 1 <= len(credential) <= 128:
            raise CompanionPairingError("Invalid device credential")
        supplied = _sha256(credential.encode("utf-8"))
        with self._lock:
            for record in self._registry.values():
                expected_hex = record.get("credential_sha256", "")
                if record.get("revoked") or not isinstance(expected_hex, str):
                    continue
                try:
                    expected = bytes.fromhex(expected_hex)
                except ValueError:
                    continue
                if hmac.compare_digest(supplied, expected):
                    record["last_seen_at"] = _iso(self._wall_clock())
                    self._save_registry()
                    return dict(record)
        raise CompanionPairingError("Invalid device credential")

    def list_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "device_id": item["device_id"],
                    "device_name": item["device_name"],
                    "created_at": item["created_at"],
                    "last_seen_at": item.get("last_seen_at"),
                    "revoked": bool(item.get("revoked")),
                    "permissions": list(item.get("permissions", [])),
                }
                for item in self._registry.values()
            ]

    def revoke_device(self, device_id: str) -> None:
        with self._lock:
            item = self._registry.get(device_id)
            if item is None:
                raise CompanionPairingError("Device not found")
            item["revoked"] = True
            item["credential_sha256"] = secrets.token_hex(32)
            self._save_registry()

    async def start_listener(self) -> None:
        if self._server_task is not None and not self._server_task.done() and self._server_started:
            return
        addresses = self._address_provider()
        if not addresses:
            raise CompanionPairingError("No private LAN address is available")
        key_path, cert_path, _ = self._ensure_tls_material(addresses)
        config = uvicorn.Config(
            self.app,
            host="0.0.0.0",
            port=self.port,
            ssl_keyfile=str(key_path),
            ssl_certfile=str(cert_path),
            log_level="warning",
            access_log=False,
            server_header=False,
            date_header=False,
            loop="asyncio",
        )
        self._server = uvicorn.Server(config)
        # The main OCBrain process already owns its SIGINT/SIGTERM handlers.
        self._server.install_signal_handlers = lambda: None
        self._server_started = False
        self._server_task = asyncio.create_task(
            self._server.serve(), name="ocbrain-companion-listener"
        )
        deadline = self._clock() + 5.0
        while self._clock() < deadline:
            if self._server.started:
                self._server_started = True
                return
            if self._server_task.done():
                exception = self._server_task.exception()
                self._server_task = None
                self._server = None
                raise CompanionPairingError("Could not start Companion listener") from exception
            await asyncio.sleep(0.05)
        self._server.should_exit = True
        await asyncio.gather(self._server_task, return_exceptions=True)
        self._server_task = None
        self._server = None
        raise CompanionPairingError("Companion listener did not start before timeout")

    async def stop_listener(self) -> None:
        self.cancel_pairing()
        if self._server is not None:
            self._server.should_exit = True
        if self._server_task is not None:
            await asyncio.gather(self._server_task, return_exceptions=True)
        self._server = None
        self._server_task = None
        self._server_started = False

    def status(self) -> dict[str, Any]:
        with self._lock:
            pending = self._pending
            active_pairing = pending is not None and self._clock() < pending.expires_at
            return {
                "listener_running": bool(self._server_started),
                "pairing_active": active_pairing,
                "pairing_expires_at": pending.expires_at_iso if active_pairing else None,
                "paired_devices": sum(not item.get("revoked") for item in self._registry.values()),
            }

    async def start_for_pairing(self) -> dict[str, Any]:
        was_running = self._server_started
        await self.start_listener()
        try:
            from core.config import config
            config.set("companion.enabled", True)
            return self.create_pairing()
        except Exception:
            if not was_running:
                try:
                    from core.config import config
                    config.set("companion.enabled", False)
                finally:
                    await self.stop_listener()
            raise

    async def disable(self) -> None:
        from core.config import config
        config.set("companion.enabled", False)
        await self.stop_listener()


_manager: CompanionPairingManager | None = None
_manager_lock = threading.Lock()


def get_companion_manager() -> CompanionPairingManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            from core.config import config
            configured_port = config.get("companion.port", DEFAULT_PORT)
            _manager = CompanionPairingManager(port=int(configured_port))
        return _manager


async def start_configured_companion() -> None:
    from core.config import config
    if config.get("companion.enabled", False):
        await get_companion_manager().start_listener()


async def shutdown_companion() -> None:
    global _manager
    if _manager is not None:
        await _manager.stop_listener()
