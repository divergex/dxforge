import sys
import threading
from collections.abc import Mapping, Sequence
from typing import cast, override

import dxcore
from records import Records
from settings import load


class PaperBroker(dxcore.TradingInterface):

    def __init__(self, name: str, mesh: dxcore.MeshClient, feed: str, records: Records) -> None:
        super().__init__()
        self._name = name
        self._mesh = mesh
        self._feed = feed
        self._records = records
        self._lock = threading.Lock()
        self._orders: list[dict[str, object]] = []
        self._fills: list[dict[str, object]] = []

    @override
    def submit_order(self, order: Mapping[str, object]) -> int:
        with self._lock:
            order_id = len(self._orders) + 1
            ref = f"{self._name}/{order_id}"
            status, filled, fill = self._execute(order_id, order)
            events = [self._records.event("order_received", ref=ref, data={"order": dict(order)})]
            if fill is not None:
                events.append(self._records.event("fill", ref=ref, data={**fill, "symbol": order["symbol"], "side": order["side"]}))
            elif isinstance(status, dict):
                events.append(self._records.event("order_rejected", ref=ref, data={"reason": status["Rejected"]}))
            self._records.send(events)
            self._orders.append(
                {"id": order_id, "order": dict(order), "status": status, "filled_quantity": filled}
            )
            if fill is not None:
                self._fills.append(fill)
            return order_id

    @override
    def orders(self) -> Sequence[Mapping[str, object]]:
        with self._lock:
            return list(self._orders)

    @override
    def executions(self) -> Sequence[Mapping[str, object]]:
        with self._lock:
            return list(self._fills)

    def _execute(
        self, order_id: int, order: Mapping[str, object]
    ) -> tuple[object, float, dict[str, object] | None]:
        quantity = order["quantity"]
        if not isinstance(quantity, Mapping) or "Abs" not in quantity:
            return {"Rejected": "only absolute share quantities are supported"}, 0.0, None
        if order["order_type"] != "Market":
            return "Pending", 0.0, None
        shares = float(cast(float, quantity["Abs"]))
        instrument = dxcore.Instrument(0, str(order["symbol"]), "STK", "SMART", "USD")
        try:
            quote = dxcore.TradingProxy(self._mesh.find(self._feed).url).quote(instrument, 1)
        except RuntimeError as error:
            return {"Rejected": f"no quote: {error}"}, 0.0, None
        if quote is None:
            return {"Rejected": f"{self._feed} has no quote for {instrument.symbol}"}, 0.0, None
        price = quote["levels"][0]["ask" if order["side"] == "Buy" else "bid"]
        if price is None:
            return {"Rejected": f"{self._feed} quotes one side only for {instrument.symbol}"}, 0.0, None
        fill: dict[str, object] = {
            "order_id": order_id,
            "timestamp": quote["timestamp"],
            "price": price,
            "quantity": shares,
        }
        return "Filled", shares, fill


def main() -> int:
    cfg = load()
    records = Records(cfg.records_url, cfg.records_key.reveal(), role="broker", source=cfg.name)
    broker = PaperBroker(cfg.name, dxcore.MeshClient(cfg.mesh_url), cfg.feed, records)
    with dxcore.ServiceManager() as manager:
        manager.add(cfg.name, dxcore.TradingService(broker, name=cfg.name), tags=cfg.tags)
        manager.bind(cfg.name, cfg.addr)
        manager.start()
        manager.register_to_mesh(cfg.mesh_url, retry_for=60)
        print(f"[{cfg.name}] serving http://{manager.addr(cfg.name)}, registered on {cfg.mesh_url}", flush=True)
        manager.wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
