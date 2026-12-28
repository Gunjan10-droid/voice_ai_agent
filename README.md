# 📞 Voice AI Agent: Repair Visit Confirmation
 
**It calls tomorrow's customers, collects the details and builds the technician schedule, and hands risky or unclear cases to a person.**
 
A home appliance repair service has 10 visits booked, 3 technicians and 4 customers waiting. Technicians should not reach locked or unready homes.
 
> This is a **text simulation** with **mock data**. No real phone calls are made.
 
| Resource | Link |
|---|---|
| ✅ Successful LangSmith trace | https://aws.smith.langchain.com/public/86e42b74-6074-4614-95fd-138ba34b84e2/r/01a2bca4-ab2d-7054-b23e-b6b694ac2c20?start_time=2026-12-28T12%3A33%3A58.060856Z |
| ❌ Failed LangSmith trace (wrong model name) | https://aws.smith.langchain.com/public/dc329ba5-39b2-41d0-a277-a16a15626dab/r/01a2b352-145d-75fa-b45a-25c83aa7121a?start_time=2026-12-26T17%3A07%3A10.556696Z |
| 🎥 Demo video | https://drive.google.com/file/d/1jjjN-T7i2jAYz-LMyGIszf2NY59p036V/view?usp=sharing |
| 🔀 Agent flow | [docs/flow.md](docs/flow.md) |
| 🔌 Integration design | [docs/integration.md](docs/integration.md) |
 
## ✨ What makes it useful
 
| Situation | Manual calling | Basic IVR (press 1/2/3) | This project |
|---|---|---|---|
| Records every response | Depends on staff | Key presses | Key presses, transcripts and decisions |
| Understands Hindi, Hinglish, English | Yes | No | Yes, for follow-up answers |
| Spots safety risks | Depends on staff | No | Keywords and LLM |
| Refills cancelled slots | By hand | No | From the waiting list |
| Explains each scheduling choice | Rarely | No | One-line reason |
 
## 🧠 How it works
 
```mermaid
flowchart TD
    S([Start]) --> C[1. Calling agent]
    C -->|confirm or reschedule| D[2. Detail agent + FAQ search]
    C -->|cancel| N[Next customer]
    C -->|no answer, wrong key, do not call| H[Human handoff]
    D -->|clear| N
    D -->|urgent, unclear, unknown question| H
    H --> N
    N -->|more visits| C
    N -->|all called| X[3. Decision agent]
    X --> R([Schedule and human queue])
```
 
**Design rule:** the LLM reads language, and code handles key presses, booking and safety checks.
 
## 🛠️ Tech stack
 
| Part | Tool |
|---|---|
| Agent graph, state, human handoff | LangGraph |
| Prompts and structured output | LangChain |
| Model | `openai/gpt-oss-120b` on Groq |
| FAQ search (RAG) | FAISS with a multilingual Hugging Face embedding model |
| Relational data | PostgreSQL |
| Transcripts and logs | MongoDB |
| Tracing | LangSmith |
| Local databases | Docker Compose |
 
## 📁 Project structure
 
```
agents/
  calling.py     1. call menu, retries, saving responses
  detail.py      2. follow-up questions to JSON
  decision.py    3. schedule and waiting list
  faq.py         answers from the FAQ
data/            faq.md, samples.jsonl
db/              schema, seed data, demo queries
docs/            flow diagram, integration design
graph.py         connects everything
```
 
## 🚀 Setup
 
You need Python 3.11, Git, Docker Desktop, and free API keys from Groq and LangSmith. Commands are for Windows PowerShell.
 
**1. Clone and install**
```powershell
git clone https://github.com/Gunjan10-droid/voice_ai_agent.git
cd voice_ai_agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
 
**2. Create a `.env` file**
```
GROQ_API_KEY=your_key
GROQ_MODEL=openai/gpt-oss-120b
LANGSMITH_API_KEY=your_key
LANGSMITH_TRACING=true
LANGSMITH_PROJECT=voice-agent
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
POSTGRES_URL=postgresql://voice:voice123@localhost:5433/voice_agent
MONGO_URL=mongodb://localhost:27017
```
 
**3. Start the databases and create the tables** (open Docker Desktop first)
```powershell
docker compose up -d
docker compose cp db/schema.sql postgres:/tmp/schema.sql
docker compose exec postgres psql -U voice -d voice_agent -f /tmp/schema.sql
```
 
**4. Run**
```powershell
python db\seed.py    # load mock data (clears earlier runs)
python graph.py      # call all visits and build the schedule
python graph.py 3    # or call a single visit
```
 
## 🧪 Test cases
 
| # | Customer behaviour | What the system does |
|---|---|---|
| 1 | Presses 7 | Says it is invalid and repeats the menu (3 tries, then staff) |
| 2 | Does not answer | Calls once more, then staff |
| 3 | Presses 1, then "I will not be home" | Flags it for staff |
| 4 | "Come sometime after lunch, maybe" | Marks the time unclear, staff decides |
| 5 | Asks for a full slot | Sends to staff with the free slots |
| 6 | Reports a burning smell | Gives a safety message, sends to staff |
| 7 | "How much will the repair cost?" | Says it does not know, sends to staff |
| 8 | "Do not call me again" | Stops, blocks future calls, sends to staff |
 
## 🗄️ Databases
 
| Database | Stores | Why |
|---|---|---|
| PostgreSQL | Customers, visits, technicians, waiting list, call responses, schedule | Related, fixed-shape data that needs transactions |
| MongoDB | Transcripts, extracted JSON, decision logs, staff decisions | Nested data that varies between calls |
 
**No double booking:** the `schedule` table has `UNIQUE (technician_id, visit_date, slot)`.
 
**Demo queries**
```powershell
# tomorrow's schedule by technician
docker compose cp db/schedule_by_technician.sql postgres:/tmp/q.sql
docker compose exec postgres psql -U voice -d voice_agent -f /tmp/q.sql
 
# one saved document and cases sent to a human
docker compose cp db/queries.js mongo:/tmp/queries.js
docker compose exec mongo mongosh --quiet /tmp/queries.js
```
 
## 📝 Training samples
 
[data/samples.jsonl](data/samples.jsonl) has 10 Hindi, Hinglish and English examples. No model was trained.
 
## ⚠️ Limitations
 
- Calls are simulated in the terminal, and the call menu is in English only.
- A paused human handoff is kept in memory and is lost on restart.
- Waiting list customers get a slot but still need a confirmation call.
- Safety and "do not call" keyword checks cover common phrases only.
 
## 👩‍💻 Author
 
**Gunjan Agrawal** ([@Gunjan10-droid](https://github.com/Gunjan10-droid))
 