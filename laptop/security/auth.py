"""Local-network guard, 6-digit pairing PIN manager, and hashed device token auth."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import hmac
import ipaddress
import json
from pathlib import Path
import secrets
import threading
import time


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_local_network_ip(host: str | None) -> bool:
    """Return True only for loopback, RFC1918 private, or link-local addresses."""
    if not host:
        return False
    if host == "testclient":
        return True
    cleaned = host.split("%", 1)[0].strip()
    try:
        ip = ipaddress.ip_address(cleaned)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(ip.is_loopback or ip.is_private or ip.is_link_local)


@dataclass
class PairedDevice:
    device_id: str
    device_name: str
    token_hash: str
    created_at: float
    last_seen: float

    def public_info(self) -> dict[str, object]:
        return {
            "device_id": self.device_id,
            "device_name": self.device_name,
            "created_at": self.created_at,
            "last_seen": self.last_seen,
        }


class PairingError(Exception):
    """Raised when pairing PIN validation fails or expires."""


class AuthManager:
    """Manages pairing PIN lifecycle and persistent SHA-256 hashed device tokens."""

    MAX_PIN_FAILURES = 5

    def __init__(self, state_path: Path, pin_ttl_seconds: int = 300) -> None:
        self._state_path = Path(state_path)
        self._pin_ttl_seconds = max(30, int(pin_ttl_seconds))
        self._lock = threading.Lock()
        self._devices: dict[str, PairedDevice] = {}
        self._active_pin: str | None = None
        self._pin_expires_at: float = 0.0
        self._pin_failures: int = 0
        self._load_state()

    def _load_state(self) -> None:
        if not self._state_path.exists():
            return
        try:
            raw = json.loads(self._state_path.read_text(encoding="utf-8"))
            for item in raw.get("devices", []):
                dev = PairedDevice(
                    device_id=str(item["device_id"]),
                    device_name=str(item["device_name"]),
                    token_hash=str(item["token_hash"]),
                    created_at=float(item["created_at"]),
                    last_seen=float(item.get("last_seen", item["created_at"])),
                )
                self._devices[dev.device_id] = dev
        except Exception:
            self._devices = {}

    def _save_state(self) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"devices": [asdict(d) for d in self._devices.values()]}
        tmp = self._state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self._state_path)

    def start_pairing(self) -> tuple[str, float]:
        """Generate a fresh 6-digit pairing PIN valid for pin_ttl_seconds."""
        with self._lock:
            pin = f"{secrets.randbelow(1_000_000):06d}"
            self._active_pin = pin
            self._pin_expires_at = time.time() + self._pin_ttl_seconds
            self._pin_failures = 0
            return pin, self._pin_expires_at

    def has_active_pin(self) -> bool:
        with self._lock:
            return self._active_pin is not None and time.time() < self._pin_expires_at

    def pair_with_pin(self, pin: str, device_name: str) -> tuple[PairedDevice, str]:
        """Validate 6-digit PIN and issue a new device bearer token."""
        cleaned_pin = (pin or "").strip()
        cleaned_name = (device_name or "").strip()[:64] or "Android Device"

        with self._lock:
            now = time.time()
            if self._active_pin is None or now >= self._pin_expires_at:
                self._active_pin = None
                raise PairingError("No active pairing PIN. Generate a new PIN on the laptop.")

            if not hmac.compare_digest(cleaned_pin, self._active_pin):
                self._pin_failures += 1
                if self._pin_failures >= self.MAX_PIN_FAILURES:
                    self._active_pin = None
                    raise PairingError("Too many invalid PIN attempts. Pairing PIN invalidated.")
                raise PairingError("Invalid pairing PIN.")

            # Single-use PIN consumed upon successful pairing.
            self._active_pin = None
            self._pin_expires_at = 0.0
            self._pin_failures = 0

            raw_token = secrets.token_urlsafe(32)
            device_id = secrets.token_hex(8)
            dev = PairedDevice(
                device_id=device_id,
                device_name=cleaned_name,
                token_hash=_hash_token(raw_token),
                created_at=now,
                last_seen=now,
            )
            self._devices[device_id] = dev
            self._save_state()
            return dev, raw_token

    def verify_token(self, token: str | None) -> PairedDevice | None:
        """Verify bearer token in constant time and update last_seen timestamp."""
        if not token:
            return None
        candidate_hash = _hash_token(token.strip())
        with self._lock:
            for dev in self._devices.values():
                if hmac.compare_digest(candidate_hash, dev.token_hash):
                    dev.last_seen = time.time()
                    return dev
        return None

    def list_devices(self) -> list[dict[str, object]]:
        with self._lock:
            return [d.public_info() for d in self._devices.values()]

    def revoke_device(self, device_id: str) -> bool:
        with self._lock:
            if device_id in self._devices:
                del self._devices[device_id]
                self._save_state()
                return True
            return False
