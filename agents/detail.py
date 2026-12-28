import os
import sys
import re
from datetime import datetime, timezone
from typing import Literal

import psycopg
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field

from agents.calling import STOP_PHRASES, mongo  # also loads .env
from agents.faq import answer_question

QUESTIONS = [
    "What problem is the appliance having? / Appliance mein kya dikkat hai?",
    "Any landmark near your address? / Ghar ke paas koi landmark?",
    "Which time slot suits you: 09-11, 11-13, 14-16 or 16-18? / Kaunsa time theek rahega?",
    "Do you have any question for us? / Koi sawal hai?",
]
URGENT_WORDS = ("burning", "smoke", "spark", "shock", "gas leak", "jalne", "dhua", "जलने", "धुआं")

DAMAGE = r"(?:damag|burn|cut|broken|kharab|kharb|jal|toot|tut)"
WIRE_RISK = re.compile(rf"wir(?:e|ing).*{DAMAGE}|\b{DAMAGE}.*wir(?:e|ing)")
SAFETY = "Please switch off the appliance and unplug it if it is safe. A person will call you."


class Details(BaseModel):
    problem: str | None = Field(description="Appliance problem, in short English")
    landmark: str | None = Field(description="Address landmark")
    preferred_slot: Literal["09-11", "11-13", "14-16", "16-18"] | None = Field(
        description="Only if the customer clearly chose this time, else null")
    time_unclear: bool = Field(description="True if the time is vague or unsure")
    not_home: bool = Field(description="True if the customer says they will not be home")
    urgent: bool = Field(description="True for burning, smoke, sparks, shock, gas leak "
                                        "or a damaged or exposed wire")
    do_not_call: bool = Field(description="True if the customer asks not to be called")
    question: str | None = Field(description="A question the customer asked, else null")


PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "Extract repair visit details from the conversation. The customer may use Hindi, "
     "Hinglish or English. Never guess: use null if something was not said."),
    ("human", "{conversation}"),
])


def extract(conversation):
    llm = ChatGroq(model=os.environ["GROQ_MODEL"], temperature=0)
    chain = PROMPT | llm.with_structured_output(Details, method="json_schema", strict=True)
    return chain.invoke({"conversation": conversation})


def human_reasons(data, text):
    reasons = []
    if data["urgent"] or any(word in text for word in URGENT_WORDS) or WIRE_RISK.search(text):
        reasons.append("Possible safety risk")
    if data["do_not_call"] or any(phrase in text for phrase in STOP_PHRASES):
        reasons.append("Customer asked not to be called")
    if data["not_home"]:
        reasons.append("Customer may not be home")
    if data["time_unclear"]:
        reasons.append("Preferred time is unclear")
    return reasons


def collect_details(visit_id, ask=input):
    turns, answers = [], []
    for question in QUESTIONS:
        print("Agent:", question)
        reply = ask("Customer: ")
        turns += [{"agent": question}, {"customer": reply}]
        answers.append(reply)
        lower = reply.lower()
        if any(word in lower for word in URGENT_WORDS):
            print("Agent:", SAFETY)
            turns.append({"agent": SAFETY})
            break
        if any(phrase in lower for phrase in STOP_PHRASES):
            break

    conversation = "\n".join(f"{k}: {v}" for turn in turns for k, v in turn.items())
    try:
        data = extract(conversation).model_dump()
        reasons = human_reasons(data, " ".join(answers).lower())
    except Exception as error:  # model down, rate limit, bad output
        data = None
        reasons = [f"Extraction failed: {type(error).__name__}"]
        text = " ".join(answers).lower()
        if any(word in text for word in URGENT_WORDS):
            reasons.append("Possible safety risk")
        if any(phrase in text for phrase in STOP_PHRASES):
            reasons.append("Customer asked not to be called")

    if data and data["question"]:
        try:
            result = answer_question(data["question"])
            found, message = result.found, result.answer
        except Exception:
            found, message = False, ""
        if not found:
            message = "I don't have that information. A person will get back to you."
            reasons.append("Question not answered by FAQ")
        print("Agent:", message)
        turns.append({"agent": message})

    with psycopg.connect(os.environ["POSTGRES_URL"]) as conn:
        if reasons:
            conn.execute("UPDATE visits SET status = 'needs_human' WHERE id = %s", (visit_id,))
        if "Customer asked not to be called" in reasons:
            conn.execute(
                "UPDATE customers SET do_not_call = TRUE WHERE id = "
                "(SELECT customer_id FROM visits WHERE id = %s)", (visit_id,))

    record = {
        "visit_id": visit_id,
        "extracted": data,
        "needs_human": bool(reasons),
        "reasons": reasons,
        "turns": turns,
        "created_at": datetime.now(timezone.utc),
    }
    mongo.extractions.insert_one(dict(record))
    print("\nJSON:", data)
    print("Needs human:", reasons or "no")
    return record


if __name__ == "__main__":
    collect_details(int(sys.argv[1]))