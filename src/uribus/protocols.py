"""Structural runtime protocols for URIBus adapters (BUS-002).

These typing protocols document the seams already implemented by the URTLog
runtime.  They grant no authority and add no runtime dependency; callers can
use them for type checking or ``isinstance`` structural checks.
"""
from __future__ import annotations

from typing import Any, Callable, Protocol, runtime_checkable


@runtime_checkable
class StoreProtocol(Protocol):
    """Event store surface required by URIBus."""

    def append(self, record: Any, *, strict: bool = False) -> bool: ...

    def query(self, ctx: Any, **filters: Any) -> list[dict[str, Any]]: ...

    def get_record(self, event_id: str) -> Any | None: ...

    def close(self) -> None: ...


@runtime_checkable
class TransportProtocol(Protocol):
    """In-process or loopback pub/sub + request/reply transport."""

    def subscribe(
        self,
        pattern: str,
        handler: Callable[[str, Any], Any],
        *,
        queue: str | None = None,
        subscriber_site: str = "local",
    ) -> Callable[[], None]: ...

    def publish(self, subject: str, message: Any) -> int: ...

    def request(self, subject: str, message: Any) -> dict[str, Any]: ...


@runtime_checkable
class RouterProtocol(Protocol):
    """Handler registry and call boundary implemented by ``UriBus``."""

    def register_handler(
        self,
        uri_pattern: str,
        fn: Callable[[dict[str, Any], Any], Any],
        *,
        allowed_roles: Any = None,
        sensitivity: str = "internal",
        placement_mode: str = "any",
        store_result_in_vault: bool = False,
        reconcile_fn: Any = None,
        concurrent_io: bool = False,
        ephemeral_if: Any = None,
        revision: str | None = None,
    ) -> None: ...

    def resolve_handler(self, uri: str) -> Any | None: ...

    def call(self, uri: Any, arguments: dict[str, Any] | None = None, **kwargs: Any) -> dict[str, Any]: ...

    def close(self) -> None: ...


__all__ = ["RouterProtocol", "StoreProtocol", "TransportProtocol"]
