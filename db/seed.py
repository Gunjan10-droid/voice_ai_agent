import os
from datetime import date, timedelta
from pymongo import MongoClient
import psycopg
from dotenv import load_dotenv

load_dotenv()
tomorrow = date.today() + timedelta(days=1)

# name, language, appliance, slot (09-11 and 11-13 are full)
VISITS = [
    ("Amit Sharma", "en", "AC", "09-11"),
    ("Priya Verma", "hi", "Fridge", "09-11"),
    ("Rahul Jain", "en", "Washing machine", "09-11"),
    ("Sneha Gupta", "en", "Microwave", "11-13"),
    ("Vikas Yadav", "hi", "Geyser", "11-13"),
    ("Neha Singh", "en", "AC", "11-13"),
    ("Arjun Mehta", "en", "TV", "14-16"),
    ("Kavita Joshi", "hi", "Fridge", "14-16"),
    ("Rohit Das", "en", "Washing machine", "16-18"),
    ("Pooja Nair", "hi", "AC", "16-18"),
]

# name, language, appliance, preferred slot
WAITING = [
    ("Manoj Tiwari", "hi", "AC", "09-11"),
    ("Anita Roy", "en", "Fridge", "14-16"),
    ("Suresh Patel", "hi", "Geyser", "11-13"),
    ("Deepa Iyer", "en", "Microwave", None),
]


def add_customer(cur, number, name, language):
    cur.execute(
        "INSERT INTO customers (name, phone, language) VALUES (%s, %s, %s) RETURNING id",
        (name, f"TEST-{number:04d}", language),
    )
    return cur.fetchone()[0]


with psycopg.connect(os.environ["POSTGRES_URL"]) as conn, conn.cursor() as cur:
    # clear old data so the script can be run again
    cur.execute(
        "TRUNCATE schedule, call_responses, waiting_list, visits, technicians, customers "
        "RESTART IDENTITY"
    )

    for name in ("Ravi", "Imran", "Sandeep"):
        cur.execute("INSERT INTO technicians (name) VALUES (%s)", (name,))

    for number, (name, language, appliance, slot) in enumerate(VISITS, start=1):
        customer_id = add_customer(cur, number, name, language)
        cur.execute(
            "INSERT INTO visits (customer_id, visit_date, slot, appliance) "
            "VALUES (%s, %s, %s, %s)",
            (customer_id, tomorrow, slot, appliance),
        )

    for number, (name, language, appliance, slot) in enumerate(WAITING, start=11):
        customer_id = add_customer(cur, number, name, language)
        cur.execute(
            "INSERT INTO waiting_list (customer_id, appliance, preferred_slot) "
            "VALUES (%s, %s, %s)",
            (customer_id, appliance, slot),
        )

MongoClient(os.environ["MONGO_URL"]).drop_database("voice_agent")

print("Seeded 10 visits, 3 technicians, 4 waiting customers for", tomorrow)