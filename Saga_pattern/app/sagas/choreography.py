"""In-process event choreography for offline alert escalation."""

from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timezone
import uuid
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.sagas.models import ChoreographyIncident


class EventEnvelope(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    correlation_id: str
    causation_id: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProbeMarkedOffline(EventEnvelope):
    target_ip: str


class IncidentOpened(EventEnvelope):
    incident_id: str
    target_ip: str


class EscalationNotified(EventEnvelope):
    incident_id: str


class EscalationFailed(EventEnvelope):
    incident_id: str
    reason: str


ChoreographyEvent = ProbeMarkedOffline | IncidentOpened | EscalationNotified | EscalationFailed
EventHandler = Callable[[Any], None]


class InProcessEventBus:
    """Synchronous event bus with per-subscriber event-id deduplication."""

    def __init__(self) -> None:
        self._subscriptions: dict[type[BaseModel], list[tuple[str, EventHandler]]] = defaultdict(list)
        self._delivered: set[tuple[str, str]] = set()
        self.events: list[ChoreographyEvent] = []

    def subscribe(self, event_type: type[BaseModel], subscriber: str, handler: EventHandler) -> None:
        self._subscriptions[event_type].append((subscriber, handler))

    def publish(self, event: ChoreographyEvent) -> None:
        if any(existing.event_id == event.event_id for existing in self.events):
            return
        self.events.append(event)
        for subscriber, handler in self._subscriptions[type(event)]:
            delivery_key = (subscriber, event.event_id)
            if delivery_key in self._delivered:
                continue
            self._delivered.add(delivery_key)
            handler(event)


class IncidentService:
    def __init__(self, session_factory: Callable[[], Any], bus: InProcessEventBus) -> None:
        self.session_factory = session_factory
        self.bus = bus
        bus.subscribe(ProbeMarkedOffline, "incident-service.open", self._open_incident)
        bus.subscribe(EscalationFailed, "incident-service.compensate", self._mark_undelivered)

    def _open_incident(self, event: ProbeMarkedOffline) -> None:
        incident_id = str(uuid.uuid4())
        with self.session_factory() as session, session.begin():
            session.add(
                ChoreographyIncident(
                    incident_id=incident_id,
                    target_ip=event.target_ip,
                    status="OPEN",
                )
            )
        self.bus.publish(
            IncidentOpened(
                incident_id=incident_id,
                target_ip=event.target_ip,
                correlation_id=event.correlation_id,
                causation_id=event.event_id,
            )
        )

    def _mark_undelivered(self, event: EscalationFailed) -> None:
        with self.session_factory() as session, session.begin():
            incident = session.scalar(
                select(ChoreographyIncident).where(ChoreographyIncident.incident_id == event.incident_id)
            )
            if incident is not None:
                incident.status = "ESCALATION_UNDELIVERED"


class NotificationService:
    def __init__(
        self,
        bus: InProcessEventBus,
        dispatch: Callable[[IncidentOpened], None] | None = None,
    ) -> None:
        self.bus = bus
        self.dispatch = dispatch or (lambda event: None)
        bus.subscribe(IncidentOpened, "notification-service.dispatch", self._notify)

    def _notify(self, event: IncidentOpened) -> None:
        try:
            self.dispatch(event)
        except Exception as exc:
            self.bus.publish(
                EscalationFailed(
                    incident_id=event.incident_id,
                    reason=str(exc),
                    correlation_id=event.correlation_id,
                    causation_id=event.event_id,
                )
            )
            return
        self.bus.publish(
            EscalationNotified(
                incident_id=event.incident_id,
                correlation_id=event.correlation_id,
                causation_id=event.event_id,
            )
        )