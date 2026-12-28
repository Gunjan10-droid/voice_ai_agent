# Integration design (proposed, not built)

```mermaid
flowchart LR
    B[Booking platform] -->|1. GET tomorrow's visits| A[Agent service]
    A -->|2. start call| P[Twilio / Exotel]
    P -->|3. webhook: key, speech, status| A
    A --> PG[(PostgreSQL)]
    A --> M[(MongoDB)]
    A -->|4. send status and schedule| B
    A --> Q[Staff queue]
    Q -->|decision| A
```

## APIs
| Call | Purpose |
|---|---|
| GET /visits?date= (booking platform) | Fetch tomorrow's visits |
| PATCH /visits/{id} (booking platform) | Update status and slot |
| POST /schedules (booking platform) | Send the final schedule |
| POST /human-cases/{id}/resolve (agent) | Save a staff decision |

## Webhooks
| Webhook | Action |
|---|---|
| /webhooks/call-input | Key press or speech |
| /webhooks/call-status | Answered, busy, no answer, failed |
| /webhooks/booking-changed | Customer changed the booking elsewhere |

## Database tables
- Existing: customers, technicians, visits, waiting_list, call_responses, schedule
- New: webhook_events (unique event_id), outbox (updates waiting to be sent)
- MongoDB: transcripts, extractions, decisions, human_cases

## Failure handling
| Failure | Handling |
|---|---|
| Same webhook arrives twice | Ignore repeated event_id |
| Call fails or not answered | Retry once, then staff |
| LLM error or bad output | Send to staff |
| Booking platform is down | Keep update in outbox, retry with growing delay |
| Two bookings for one slot | Unique constraint rejects the second |
| Agent service restarts | Save LangGraph state in PostgreSQL |
| Unsigned webhook | Verify provider signature, else reject |