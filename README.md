# Voice AI Agent: repair visit confirmation

Text simulation of an agent that calls customers, collects details and builds tomorrow's technician schedule. All data is mock.

## Setup (Windows, Python 3.11, Docker Desktop)
```
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
docker compose up -d
docker compose cp db/schema.sql postgres:/tmp/schema.sql
docker compose exec postgres psql -U voice -d voice_agent -f /tmp/schema.sql
```
Create `.env`:
```
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-120b
LANGSMITH_API_KEY=
LANGSMITH_TRACING=true
LANGSMITH_PROJECT=voice-agent
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
POSTGRES_URL=postgresql://voice:voice123@localhost:5433/voice_agent
MONGO_URL=mongodb://localhost:27017
```

## Run
```
python db\seed.py      # reset mock data
python graph.py        # call all visits and build the schedule
python graph.py 3      # call one visit only
```

## Queries
```
docker compose cp db/schedule_by_technician.sql postgres:/tmp/q.sql
docker compose exec postgres psql -U voice -d voice_agent -f /tmp/q.sql
docker compose cp db/queries.js mongo:/tmp/queries.js
docker compose exec mongo mongosh --quiet /tmp/queries.js
```

## Design
- LangGraph connects the calling, detail and decision agents. See [flow](docs/flow.md) and [integration design](docs/integration.md).
- The LLM only reads language. Code handles keys, booking and escalation.
- FAQ answers come from `data/faq.md`. Unknown questions go to staff.

## Why two databases
- **PostgreSQL:** customers, visits, technicians, waiting list, call responses and schedule are related, fixed-shape data that need transactions.
- **MongoDB:** transcripts, extracted JSON and decision logs are nested and vary between calls.
- **No double booking:** `UNIQUE (technician_id, visit_date, slot)` in `schedule`.

## Test results
| # | Customer behaviour | System response |
|---|---|---|
| 1 | Presses 7 | Says invalid, repeats menu (3 tries, then staff) |
| 2 | No answer | Calls once more, then staff |
| 3 | Presses 1, then "I will not be home" | Flagged, staff decides |
| 4 | "After lunch, maybe" | Time marked unclear, staff decides |
| 5 | Asks for a full slot | Staff, with the free slots listed |
| 6 | Burning smell | Safety message, staff |
| 7 | "How much will the repair cost?" | Says it doesn't know, staff |
| 8 | "Do not call me again" | Stops, blocks future calls, staff |

## LangSmith traces
- Successful: https://aws.smith.langchain.com/public/86e42b74-6074-4614-95fd-138ba34b84e2/r/01a2bca4-ab2d-7054-b23e-b6b694ac2c20?start_time=2026-12-28T12%3A33%3A58.060856Z
- Failed: https://aws.smith.langchain.com/public/dc329ba5-39b2-41d0-a277-a16a15626dab/r/01a2b352-145d-75fa-b45a-25c83aa7121a?start_time=2026-12-26T17%3A07%3A10.556696Z

## Training samples
`data/samples.jsonl` has 10 examples. No model was trained.

## Limitations
- Text simulation, no real phone calls.
- Paused handoffs are kept in memory and lost on restart.
- Waiting list customers are scheduled but still need a confirmation call.
- Safety keyword checks cover only common phrases.