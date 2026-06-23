import sqlite3
from fastapi import APIRouter, HTTPException, Query
from database import get_connection
from schemas import (
    EventCreate, EventResponse,
    RegisterRequest, RegistrationResponse,
    MessageResponse,
)

router = APIRouter()


# ─────────────────────────────────────────────
# HELPER
# ─────────────────────────────────────────────

def _event_or_404(conn: sqlite3.Connection, event_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Event not found")
    return row


# ─────────────────────────────────────────────
# 1. CREATE EVENT
# ─────────────────────────────────────────────

@router.post("/events", response_model=EventResponse, status_code=201)
def create_event(payload: EventCreate):
    conn = get_connection()
    try:
        event_date_str = payload.event_date.isoformat()
        cur = conn.execute(
            """
            INSERT INTO events (name, total_seats, available_seats, event_date)
            VALUES (?, ?, ?, ?)
            """,
            (payload.name, payload.total_seats, payload.total_seats, event_date_str),
        )
        conn.commit()
        event_id = cur.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Event name already exists")

    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    return _format_event(conn, row)


# ─────────────────────────────────────────────
# 2. VIEW EVENTS
# ─────────────────────────────────────────────

@router.get("/events", response_model=list[EventResponse])
def list_events(
    upcoming_only: bool = Query(False, description="Show only future events"),
    sort_by_date:  bool = Query(True,  description="Sort results by event date"),
):
    conn = get_connection()
    query = "SELECT * FROM events"
    params: list = []

    if upcoming_only:
        query += " WHERE event_date > datetime('now')"

    if sort_by_date:
        query += " ORDER BY event_date ASC"

    rows = conn.execute(query, params).fetchall()
    return [_format_event(conn, r) for r in rows]


@router.get("/events/{event_id}", response_model=EventResponse)
def get_event(event_id: int):
    conn = get_connection()
    row = _event_or_404(conn, event_id)
    return _format_event(conn, row)


def _format_event(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    total_reg = conn.execute(
        "SELECT COUNT(*) FROM registrations WHERE event_id = ? AND status = 'active'",
        (row["id"],),
    ).fetchone()[0]
    return {
        "id":                  row["id"],
        "name":                row["name"],
        "total_seats":         row["total_seats"],
        "available_seats":     row["available_seats"],
        "event_date":          row["event_date"],
        "created_at":          row["created_at"],
        "total_registrations": total_reg,
    }


# ─────────────────────────────────────────────
# 6. UPDATE EVENT
# ─────────────────────────────────────────────

@router.put("/events/{event_id}", response_model=EventResponse)
def update_event(event_id: int, payload: EventCreate):
    conn = get_connection()
    row = _event_or_404(conn, event_id)

    # If reducing total_seats, ensure available_seats doesn't go negative
    new_total = payload.total_seats
    used_seats = row["total_seats"] - row["available_seats"]
    if new_total < used_seats:
        raise HTTPException(
            status_code=400,
            detail=f"total_seats cannot be less than already registered ({used_seats})",
        )

    new_available = new_total - used_seats

    try:
        conn.execute(
            """
            UPDATE events
            SET name = ?, total_seats = ?, available_seats = ?, event_date = ?
            WHERE id = ?
            """,
            (payload.name, new_total, new_available, payload.event_date.isoformat(), event_id),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Event name already exists")

    row2 = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    return _format_event(conn, row2)


# ─────────────────────────────────────────────
# 7. DELETE EVENT
# ─────────────────────────────────────────────

@router.delete("/events/{event_id}", response_model=MessageResponse)
def delete_event(event_id: int):
    conn = get_connection()
    _event_or_404(conn, event_id)

    # Prevent deletion if there are active registrations
    active = conn.execute(
        "SELECT COUNT(*) FROM registrations WHERE event_id = ? AND status = 'active'", (event_id,)
    ).fetchone()[0]
    if active > 0:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete event with active registrations",
        )

    conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
    conn.commit()
    return {"message": "Event deleted"}


# ─────────────────────────────────────────────
# 3. REGISTER USER
# ─────────────────────────────────────────────

@router.post("/registrations", response_model=RegistrationResponse, status_code=201)
def register_user(payload: RegisterRequest):
    conn = get_connection()

    # ── Atomic seat check + decrement using a single UPDATE ──────────────────
    # This prevents race conditions (overbooking) without needing a separate lock.
    # The UPDATE only succeeds if available_seats > 0; we then check affected rows.
    try:
        # 1. Verify event exists first (gives a clear 404)
        _event_or_404(conn, payload.event_id)

        # 2. Check for duplicate registration
        existing = conn.execute(
            """
            SELECT status FROM registrations
            WHERE event_id = ? AND user_name = ?
            """,
            (payload.event_id, payload.user_name),
        ).fetchone()

        if existing:
            if existing["status"] == "active":
                raise HTTPException(
                    status_code=409,
                    detail="User is already registered for this event",
                )
            # Previously cancelled → re-activate and reclaim seat
            cur = conn.execute(
                """
                UPDATE events
                SET available_seats = available_seats - 1
                WHERE id = ? AND available_seats > 0
                """,
                (payload.event_id,),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=409, detail="Event is full")

            conn.execute(
                """
                UPDATE registrations
                SET status = 'active', registered_at = datetime('now')
                WHERE event_id = ? AND user_name = ?
                """,
                (payload.event_id, payload.user_name),
            )
            conn.commit()
            reg = conn.execute(
                "SELECT * FROM registrations WHERE event_id = ? AND user_name = ?",
                (payload.event_id, payload.user_name),
            ).fetchone()
            return dict(reg)

        # 3. Decrement seat atomically
        cur = conn.execute(
            """
            UPDATE events
            SET available_seats = available_seats - 1
            WHERE id = ? AND available_seats > 0
            """,
            (payload.event_id,),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=409, detail="Event is full")

        # 4. Insert registration
        cur2 = conn.execute(
            """
            INSERT INTO registrations (event_id, user_name)
            VALUES (?, ?)
            """,
            (payload.event_id, payload.user_name),
        )
        conn.commit()
        reg = conn.execute(
            "SELECT * FROM registrations WHERE id = ?", (cur2.lastrowid,)
        ).fetchone()
        return dict(reg)

    except HTTPException:
        conn.rollback()
        raise
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=409, detail="User is already registered for this event"
        )


# ─────────────────────────────────────────────
# 4. CANCEL REGISTRATION
# ─────────────────────────────────────────────

@router.delete(
    "/registrations/{event_id}/{user_name}",
    response_model=MessageResponse,
)
def cancel_registration(event_id: int, user_name: str):
    conn = get_connection()

    _event_or_404(conn, event_id)

    reg = conn.execute(
        """
        SELECT * FROM registrations
        WHERE event_id = ? AND user_name = ? AND status = 'active'
        """,
        (event_id, user_name),
    ).fetchone()

    if not reg:
        raise HTTPException(
            status_code=404,
            detail="Active registration not found for this user and event",
        )

    # Mark cancelled and free the seat
    conn.execute(
        "UPDATE registrations SET status = 'cancelled' WHERE id = ?", (reg["id"],)
    )
    conn.execute(
        "UPDATE events SET available_seats = available_seats + 1 WHERE id = ?",
        (event_id,),
    )
    conn.commit()

    return {"message": f"Registration cancelled for '{user_name}'"}


# ─────────────────────────────────────────────
# 5. VIEW REGISTRATIONS FOR AN EVENT
# ─────────────────────────────────────────────

@router.get("/events/{event_id}/registrations", response_model=list[RegistrationResponse])
def event_registrations(event_id: int):
    conn = get_connection()
    _event_or_404(conn, event_id)
    rows = conn.execute(
        "SELECT * FROM registrations WHERE event_id = ? AND status = 'active'",
        (event_id,),
    ).fetchall()
    return [dict(r) for r in rows]
