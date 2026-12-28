import os
from datetime import date, datetime, timedelta, timezone

import psycopg

from agents.calling import mongo

SLOTS = ["09-11", "11-13", "14-16", "16-18"]


def requested_slot(visit_id):
    staff = mongo.human_cases.find_one(
        {"visit_id": visit_id, "action": "c"}, sort=[("created_at", -1)])
    if staff:
        return staff["slot"]
    doc = mongo.extractions.find_one({"visit_id": visit_id}, sort=[("created_at", -1)])
    return ((doc or {}).get("extracted") or {}).get("preferred_slot")


def decide():
    tomorrow = date.today() + timedelta(days=1)
    logs = []

    with psycopg.connect(os.environ["POSTGRES_URL"]) as conn:
        if conn.execute("SELECT 1 FROM schedule WHERE visit_date = %s", (tomorrow,)).fetchone():
            print("Schedule already built. Run db/seed.py to start again.")
            return []

        techs = conn.execute("SELECT id, name FROM technicians ORDER BY id").fetchall()
        free = {slot: list(techs) for slot in SLOTS}

        def log(visit_id, name, reason, slot=None, technician=None, needs_human=False):
            logs.append({
                "visit_id": visit_id, "customer": name, "slot": slot,
                "technician": technician, "reason": reason,
                "needs_human": needs_human, "created_at": datetime.now(timezone.utc),
            })

        def book(visit_id, name, slot, reason):
            tech_id, tech_name = free[slot].pop(0)
            conn.execute(
                "INSERT INTO schedule (visit_id, technician_id, visit_date, slot, reason) "
                "VALUES (%s, %s, %s, %s, %s)",
                (visit_id, tech_id, tomorrow, slot, reason))
            conn.execute("UPDATE visits SET slot = %s WHERE id = %s", (slot, visit_id))
            log(visit_id, name, reason, slot, tech_name)

        visits = conn.execute(
            "SELECT v.id, c.name, v.slot, v.status FROM visits v "
            "JOIN customers c ON c.id = v.customer_id "
            "WHERE v.visit_date = %s ORDER BY v.id", (tomorrow,)).fetchall()

        # 1. reserve places that must not be given away
        changes = []
        for visit_id, name, slot, status in visits:
            wanted = requested_slot(visit_id)
            if status in ("needs_human", "booked"):
                free[slot].pop(0)
                log(visit_id, name, "Not clearly confirmed; slot held for staff",
                    slot, needs_human=True)
            elif status == "confirmed" and wanted in (None, slot):
                book(visit_id, name, slot, "Customer confirmed this slot")
            elif status == "confirmed":
                changes.append((visit_id, name, slot, wanted, free[slot].pop(0)))
            elif status == "reschedule":
                changes.append((visit_id, name, slot, wanted, None))
            elif status == "cancelled":
                log(visit_id, name, "Cancelled; slot is free", slot)

        # 2. customers who want a different time
        for visit_id, name, old_slot, wanted, held in changes:
            if wanted and free[wanted]:
                book(visit_id, name, wanted, f"Moved to requested slot {wanted}")
                if held:
                    free[old_slot].append(held)
            else:
                open_slots = ", ".join(s for s in SLOTS if free[s]) or "none"
                problem = f"Slot {wanted} is full" if wanted else "No new time chosen"
                log(visit_id, name, f"{problem}; free now: {open_slots}",
                    wanted, needs_human=True)
                conn.execute("UPDATE visits SET status = 'needs_human' WHERE id = %s",
                             (visit_id,))

        # 3. fill free places from the waiting list
        waiting = conn.execute(
            "SELECT w.id, w.customer_id, c.name, w.appliance, w.preferred_slot "
            "FROM waiting_list w JOIN customers c ON c.id = w.customer_id "
            "WHERE w.status = 'waiting' AND NOT c.do_not_call ORDER BY w.id").fetchall()

        for waiting_id, customer_id, name, appliance, preferred in waiting:
            options = [preferred] if preferred else SLOTS
            slot = next((s for s in options if free[s]), None)
            if slot is None:
                log(None, name, "No suitable free slot; stays on waiting list", preferred)
                continue
            visit_id = conn.execute(
                "INSERT INTO visits (customer_id, visit_date, slot, appliance) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (customer_id, tomorrow, slot, appliance)).fetchone()[0]
            book(visit_id, name, slot, "From waiting list; needs confirmation call")
            conn.execute("UPDATE waiting_list SET status = 'booked' WHERE id = %s",
                         (waiting_id,))

    if logs:
        mongo.decisions.insert_many(logs)
    for d in logs:
        flag = "HUMAN" if d["needs_human"] else "AUTO "
        print(f"{flag} | {d['customer']:<13} | {d['slot'] or '-':<5} | "
              f"{d['technician'] or '-':<7} | {d['reason']}")
    return logs


if __name__ == "__main__":
    decide()