import sys
from datetime import date, datetime, timedelta, timezone
from typing import TypedDict

import psycopg
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from agents.calling import call_customer, mongo
from agents.decision import SLOTS, decide
from agents.detail import collect_details
import os


class DayState(TypedDict, total=False):
    queue: list[int]
    build_schedule: bool
    visit_id: int
    outcome: str
    needs_human: bool
    reasons: list[str]


def next_node(state: DayState):
    queue = state["queue"]
    if not queue:
        return {"visit_id": None}
    return {"visit_id": queue[0], "queue": queue[1:],
            "outcome": "", "needs_human": False, "reasons": []}


def call_node(state: DayState):
    outcome = call_customer(state["visit_id"])
    result = {"outcome": outcome}
    if outcome in ("no_answer", "wrong_key", "do_not_call"):
        result["reasons"] = [f"Call result: {outcome}"]
    return result


def detail_node(state: DayState):
    record = collect_details(state["visit_id"])
    return {"needs_human": record["needs_human"], "reasons": record["reasons"]}


def human_node(state: DayState):
    reply = interrupt({"visit_id": state["visit_id"], "reasons": state["reasons"]})
    status = {"c": "confirmed", "x": "cancelled"}.get(reply["action"], "needs_human")
    with psycopg.connect(os.environ["POSTGRES_URL"]) as conn:
        conn.execute("UPDATE visits SET status = %s WHERE id = %s",
                     (status, state["visit_id"]))
    mongo.human_cases.insert_one({
        "visit_id": state["visit_id"],
        "reasons": state["reasons"],
        **reply,
        "created_at": datetime.now(timezone.utc),
    })
    return {}


def ask_staff():
    action, slot = "", ""
    while action not in ("c", "x", "h"):
        action = input("c = confirm, x = cancel, h = hold: ").strip().lower()
    if action == "c":
        slot = input("New slot (Enter = keep current): ").strip()
        while slot and slot not in SLOTS:
            slot = input(f"Choose from {SLOTS} or press Enter: ").strip()
    return {"action": action, "slot": slot or None, "note": input("Staff note: ")}


def decision_node(state: DayState):
    print("\n=== TOMORROW'S SCHEDULE ===")
    decide()
    return {}


def after_next(state: DayState):
    if state["visit_id"] is not None:
        return "call"
    return "decision" if state["build_schedule"] else END


def after_call(state: DayState):
    if state["outcome"] in ("confirmed", "reschedule"):
        return "detail"
    if state["outcome"] == "cancelled":
        return "next"
    return "human"


def after_detail(state: DayState):
    return "human" if state["needs_human"] else "next"


builder = StateGraph(DayState)
builder.add_node("next", next_node)
builder.add_node("call", call_node)
builder.add_node("detail", detail_node)
builder.add_node("human", human_node)
builder.add_node("decision", decision_node)
builder.add_edge(START, "next")
builder.add_conditional_edges("next", after_next, ["call", "decision", END])
builder.add_conditional_edges("call", after_call, ["detail", "human", "next"])
builder.add_conditional_edges("detail", after_detail, ["human", "next"])
builder.add_edge("human", "next")
builder.add_edge("decision", END)
graph = builder.compile(checkpointer=InMemorySaver())


def all_visit_ids():
    with psycopg.connect(os.environ["POSTGRES_URL"]) as conn:
        rows = conn.execute("SELECT id FROM visits WHERE visit_date = %s ORDER BY id",
                            (date.today() + timedelta(days=1),)).fetchall()
    return [row[0] for row in rows]


def run(visit_ids, build_schedule):
    config = {"configurable": {"thread_id": "day"}, "recursion_limit": 100}
    result = graph.invoke({"queue": visit_ids, "build_schedule": build_schedule}, config)
    while "__interrupt__" in result:
        print("\n--- HUMAN HANDOFF ---", result["__interrupt__"][0].value)
        result = graph.invoke(Command(resume=ask_staff()), config)


if __name__ == "__main__":
    chosen = [int(x) for x in sys.argv[1:]]
    run(chosen or all_visit_ids(), build_schedule=not chosen)