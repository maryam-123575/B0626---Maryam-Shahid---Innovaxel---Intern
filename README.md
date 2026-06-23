# Event Registration System API
**Innovaxel Backend Assessment – Summer Intern**

---

## Tech Stack
| Layer | Choice | Why |
|-------|--------|-----|
| Language | Python 3.11+ | Readable, fast to build |
| Framework | FastAPI | Auto docs, async-ready, Pydantic validation |
| Database | SQLite (WAL mode) | File-based persistence, no server needed |
| ORM | Raw SQL (sqlite3) | Full control, easy to explain in interview |

---

## Project Structure
```
event-registration/
├── main.py          # App entry point, startup hook
├── database.py      # SQLite connection + table creation
├── schemas.py       # Pydantic models (validation + serialization)
├── routes.py        # All API endpoints + business logic
├── requirements.txt
└── events.db        # Auto-created on first run
```

---

## Setup & Run

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Start the server
uvicorn main:app --reload

# 3. Open Swagger UI in browser
http://127.0.0.1:8000/docs
```

---

## API Endpoints

### Events
| Method | URL | Description |
|--------|-----|-------------|
| POST | `/api/events` | Create a new event |
| GET | `/api/events` | List all events |
| GET | `/api/events/{id}` | Get single event |
| GET | `/api/events/{id}/registrations` | List active registrations |

### Registrations
| Method | URL | Description |
|--------|-----|-------------|
| POST | `/api/registrations` | Register a user for an event |
| DELETE | `/api/registrations/{event_id}/{user_name}` | Cancel registration |

---

## Query Params for GET /api/events
| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `upcoming_only` | bool | false | Show only future events |
| `sort_by_date` | bool | true | Sort by event date ascending |

---

## Example Requests (curl)

### Create Event
```bash
curl -X POST http://localhost:8000/api/events \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Tech Conference 2025",
    "total_seats": 100,
    "event_date": "2025-12-01T10:00:00Z"
  }'
```

### Register User
```bash
curl -X POST http://localhost:8000/api/registrations \
  -H "Content-Type: application/json" \
  -d '{
    "user_name": "ali",
    "event_id": 1
  }'
```

### Cancel Registration
```bash
curl -X DELETE http://localhost:8000/api/registrations/1/ali
```

### View Upcoming Events (sorted)
```bash
curl "http://localhost:8000/api/events?upcoming_only=true&sort_by_date=true"
```

---

## Key Design Decisions (for interview)

### 1. Race Condition Prevention (Overbooking)
Instead of: read seats → check > 0 → insert (vulnerable window between read & write)

We use a single atomic UPDATE:
```sql
UPDATE events
SET available_seats = available_seats - 1
WHERE id = ? AND available_seats > 0
```
If `rowcount == 0`, the event was full. This is safe even under concurrent requests.

### 2. Duplicate Registration Prevention
- Database-level: `UNIQUE(event_id, user_name)` constraint
- Application-level: explicit check before insert (clear error message)
- Both layers protect against duplicates

### 3. SQLite WAL Mode
```python
conn.execute("PRAGMA journal_mode=WAL;")
```
WAL (Write-Ahead Logging) allows multiple concurrent readers while a write is in progress — better for a web API.

### 4. Cancellation Logic
- Sets `status = 'cancelled'` (keeps audit trail)
- Increments `available_seats` back
- Cancelled users excluded from active registration counts
- Re-registration after cancellation is supported

### 5. Validation (Pydantic)
- `total_seats > 0` enforced by `Field(..., gt=0)`
- `event_date` in future enforced by custom `@field_validator`
- Unique event name enforced by DB `UNIQUE` + caught as 409

---

## Error Responses
| Status | Situation |
|--------|-----------|
| 400 | Invalid input (bad date, negative seats) |
| 404 | Event or registration not found |
| 409 | Duplicate event name / duplicate registration / event full |
