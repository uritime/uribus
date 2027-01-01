"""Public URI Bus API backed by the URTLog runtime."""

from urtlog import (
    URIBUS_SCHEMA,
    AccessContext,
    CommandEnvelope,
    DataRef,
    HttpLoopbackUriTransport,
    InMemoryUriTransport,
    LanePriority,
    OperationUri,
    PayloadTooLargeError,
    UriBus,
    UriBusAuthError,
    UriBusConflictError,
    UriBusError,
    UriBusNotFoundError,
    UriBusPlacementError,
    UriBusSigner,
    UriBusTrustStore,
    UrnVault,
    UrtEventRecord,
    UrtLogStore,
    poa_bus_subject,
    subject_matches,
    urt_bus_subject,
)

__all__ = [
    "URIBUS_SCHEMA",
    "AccessContext",
    "CommandEnvelope",
    "DataRef",
    "HttpLoopbackUriTransport",
    "InMemoryUriTransport",
    "LanePriority",
    "OperationUri",
    "PayloadTooLargeError",
    "UriBus",
    "UriBusAuthError",
    "UriBusConflictError",
    "UriBusError",
    "UriBusNotFoundError",
    "UriBusPlacementError",
    "UriBusSigner",
    "UriBusTrustStore",
    "UrnVault",
    "UrtEventRecord",
    "UrtLogStore",
    "poa_bus_subject",
    "subject_matches",
    "urt_bus_subject",
]

from importlib import import_module as _import_module  # noqa: E402

from . import cli_common, fluctuations, live_client, query, record_builder, records, time, tui, uri  # noqa: E402,F401  (module surfaces; __all__ stays URTLog-identical)
from .fluctuations import analyze_stream_fluctuations  # noqa: E402,F401
from .live_client import call_uribus_procedure, validate_loopback_api_url  # noqa: E402,F401
from .records import upcast_record  # noqa: E402,F401
from .protocols import RouterProtocol, StoreProtocol, TransportProtocol  # noqa: E402,F401
from .delivery import (  # noqa: E402,F401
    DeadLetterQueue,
    RetryBudget,
    RetryDecision,
    RetryPolicy,
    evaluate_retry,
)

ADDITIVE_MODULES: tuple[str, ...] = (
    "async_bridge",
    "backpressure",
    "bus_benchmark",
    "delivery",
    "fluctuations",
    "hil",
    "interface_parity",
    "pilot_delivery",
    "plan_events",
    "protocols",
    "query",
    "query_api",
    "record_builder",
    "records",
    "registry_contract",
    "subscriptions",
    "transport_contract",
)


def __getattr__(name: str):
    if name in ADDITIVE_MODULES:
        return _import_module(f".{name}", __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted({*globals(), *__all__, *ADDITIVE_MODULES})
