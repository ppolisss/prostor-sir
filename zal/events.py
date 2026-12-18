"""События каталога и их синхронные подписчики внутри транзакции."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .storage import UnitOfWork


@dataclass(frozen=True)
class CatalogEvent:
    venue_id: int
    version: int
    # При добавлении или переносе зала указываем, где он появился впервые.
    entered_dataset: str | None = field(default=None, kw_only=True)


class VenueAdded(CatalogEvent):
    pass


class VenueEdited(CatalogEvent):
    pass


@dataclass(frozen=True)
class TariffChanged(CatalogEvent):
    old: dict
    new: dict


class VenueRemoved(CatalogEvent):
    pass


Handler = Callable[[CatalogEvent, "UnitOfWork"], None]


class EventBus:
    def __init__(self):
        self._handlers: dict[type[CatalogEvent], list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: type[CatalogEvent], handler: Handler):
        self._handlers[event_type].append(handler)

    def publish(self, event: CatalogEvent, tx: "UnitOfWork"):
        for handle in self._handlers[type(event)]:
            handle(event, tx)


def invalidate(event: CatalogEvent, tx: "UnitOfWork"):
    # Ссылки на зал есть и у тех снимков, где он не прошёл первичный отбор.
    if not isinstance(event, VenueAdded):
        tx.history.mark_stale(event.venue_id)
    # При переносе затронут также новый набор, где ссылок на зал ещё нет.
    if event.entered_dataset is not None:
        tx.history.mark_dataset_stale(event.entered_dataset)


def catalog_bus() -> EventBus:
    bus = EventBus()
    for event_type in (VenueAdded, VenueEdited, TariffChanged, VenueRemoved):
        bus.subscribe(event_type, invalidate)
    return bus
