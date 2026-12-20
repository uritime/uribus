"""BUS-002 structural runtime protocol regression tests."""
from __future__ import annotations

from contextlib import closing
from tempfile import TemporaryDirectory

import uribus
from uribus import RouterProtocol, StoreProtocol, TransportProtocol
from urtlog import InMemoryUriTransport, UriBus, UrtLogStore


class _Incomplete:
    pass


def test_runtime_objects_satisfy_structural_protocols():
    with TemporaryDirectory() as state:
        with closing(UrtLogStore(state)) as store, closing(UriBus(store)) as bus:
            transport = InMemoryUriTransport()
            assert isinstance(store, StoreProtocol)
            assert isinstance(transport, TransportProtocol)
            assert isinstance(bus, RouterProtocol)
            assert not isinstance(_Incomplete(), StoreProtocol)
            assert not isinstance(_Incomplete(), TransportProtocol)
            assert not isinstance(_Incomplete(), RouterProtocol)
            assert uribus.StoreProtocol is StoreProtocol
            assert uribus.TransportProtocol is TransportProtocol
            assert uribus.RouterProtocol is RouterProtocol
