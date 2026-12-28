import os
import sys
from datetime import datetime, timezone

import psycopg
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()
mongo = MongoClient(os.environ["MONGO_URL"])["voice_agent"]

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
KEYS = {"1": "confirmed", "2": "cancelled", "3": "reschedule"}
REPLIES = {
    "confirmed": "Thank you, your visit is confirmed.",
    "cancelled": "Your visit is cancelled. Thank you for telling us.",
    "reschedule": "Sure, we will find another time for you.",
    "wrong_key": "Sorry, that is not a valid option.",
    "do_not_call": "Understood. We will not call you again.",
}
STOP_PHRASES = ("do not call", "don't call", "dont call", "call mat")
MAX_TRIES = {"wrong_key": 3, "no_answer": 2}


def classify(reply):
    text = reply.strip().lower()
    if not text:
        return "no_answer"
    if any(phrase in text for phrase in STOP_PHRASES):
        return "do_not_call"
    return KEYS.get(text, "wrong_key")


def call_customer(visit_id, ask=input):
    with psycopg.connect(os.environ["POSTGRES_URL"], autocommit=True) as conn:
        row = conn.execute(
            "SELECT c.id, c.name, c.do_not_call FROM visits v "
            "JOIN customers c ON c.id = v.customer_id WHERE v.id = %s",
            (visit_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"No visit with id {visit_id}")
        customer_id, name, blocked = row
        if blocked:
            print(f"{name} asked not to be called. Skipping.")
            return "do_not_call"

        tries = {"wrong_key": 0, "no_answer": 0}
        turns = []
        attempt = 0
        print(f"\nCalling {name}...")

        while True:
            attempt += 1
            print("Agent:", MENU)
            reply = ask("Customer (Enter = no answer): ")
            outcome = classify(reply)
            turns += [{"agent": MENU}, {"customer": reply}]

            conn.execute(
                "INSERT INTO call_responses (visit_id, attempt, key_pressed, outcome) "
                "VALUES (%s, %s, %s, %s)",
                (visit_id, attempt, reply.strip() or None, outcome),
            )
            if outcome in REPLIES:
                print("Agent:", REPLIES[outcome])
                turns.append({"agent": REPLIES[outcome]})

            if outcome in tries:
                tries[outcome] += 1
                if tries[outcome] < MAX_TRIES[outcome]:
                    continue
                status = "needs_human"
            elif outcome == "do_not_call":
                conn.execute(
                    "UPDATE customers SET do_not_call = TRUE WHERE id = %s",
                    (customer_id,),
                )
                status = "needs_human"
            else:
                status = outcome
            break

        conn.execute("UPDATE visits SET status = %s WHERE id = %s", (status, visit_id))

    mongo.transcripts.insert_one({
        "visit_id": visit_id,
        "turns": turns,
        "outcome": outcome,
        "status": status,
        "created_at": datetime.now(timezone.utc),
    })
    print(f"[saved: outcome={outcome}, status={status}]")
    return outcome


if __name__ == "__main__":
    call_customer(int(sys.argv[1]))