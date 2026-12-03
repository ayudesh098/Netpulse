from sqlalchemy import select

from app.sagas.choreography import (
    EscalationFailed,
    EscalationNotified,
    IncidentOpened,
    IncidentService,
    InProcessEventBus,
    NotificationService,
    ProbeMarkedOffline,
)
from app.sagas.models import ChoreographyIncident


def build_services(session_factory, dispatch=None):
    bus = InProcessEventBus()
    IncidentService(session_factory, bus)
    NotificationService(bus, dispatch=dispatch)
    return bus


def test_notification_failure_triggers_incident_compensation(session_factory):
    def fail_notification(event):
        raise RuntimeError("webhook gateway unavailable")

    bus = build_services(session_factory, dispatch=fail_notification)
    bus.publish(ProbeMarkedOffline(target_ip="192.0.2.30", correlation_id="correlation-30"))

    failed_events = [event for event in bus.events if isinstance(event, EscalationFailed)]
    assert len(failed_events) == 1
    assert {event.correlation_id for event in bus.events} == {"correlation-30"}
    opened = next(event for event in bus.events if isinstance(event, IncidentOpened))
    failed = failed_events[0]
    assert opened.causation_id == bus.events[0].event_id
    assert failed.causation_id == opened.event_id

    with session_factory() as session:
        incident = session.scalar(select(ChoreographyIncident))
        assert incident.status == "ESCALATION_UNDELIVERED"

    bus.publish(failed)
    assert len([event for event in bus.events if isinstance(event, EscalationFailed)]) == 1


def test_successful_notification_emits_causally_linked_event(session_factory):
    bus = build_services(session_factory)
    bus.publish(ProbeMarkedOffline(target_ip="192.0.2.31", correlation_id="correlation-31"))

    notified = next(event for event in bus.events if isinstance(event, EscalationNotified))
    opened = next(event for event in bus.events if isinstance(event, IncidentOpened))
    assert notified.correlation_id == opened.correlation_id
    assert notified.causation_id == opened.event_id

    with session_factory() as session:
        incident = session.scalar(select(ChoreographyIncident))
        assert incident.status == "OPEN"