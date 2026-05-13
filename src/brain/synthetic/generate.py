"""Generate a realistic synthetic company for the license-audit demo.

Produces:
  data/synthetic/generated/
    roster.json              — current employees with departments and start dates
    seats/<tool>.json        — seat lists with last_active timestamps
    invoices/<tool>.pdf      — monthly invoice PDFs (parsed at ingest time)
    slack/<channel>.json     — channel exports with messages mentioning tools
    github/seats.json        — GitHub org seats with last commit timestamps

The data is seeded so the demo is reproducible.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from brain.config import settings

SEED = 42

TOOLS = [
    ("Figma", 15.00, "billing@figma.com"),
    ("Notion", 10.00, "billing@notion.so"),
    ("Linear", 12.00, "billing@linear.app"),
    ("Datadog", 31.00, "billing@datadog.com"),
    ("Sentry", 26.00, "billing@sentry.io"),
    ("PagerDuty", 21.00, "billing@pagerduty.com"),
    ("1Password", 8.00, "billing@1password.com"),
    ("Loom", 12.50, "billing@loom.com"),
    ("Mixpanel", 28.00, "billing@mixpanel.com"),
    ("Vercel", 20.00, "billing@vercel.com"),
    ("Retool", 50.00, "billing@retool.com"),
    ("CircleCI", 15.00, "billing@circleci.com"),
]

DEPARTMENTS = ["Engineering", "Design", "Product", "Sales", "Marketing", "Ops", "Finance"]

FIRST = ["Aarav", "Maya", "Noah", "Priya", "Liam", "Zara", "Owen", "Saanvi", "Eli", "Anika",
         "Wyatt", "Riya", "Mateo", "Aanya", "Jude", "Kavya", "Ezra", "Ishaan", "Nora", "Vihaan"]
LAST = ["Patel", "Singh", "Garcia", "Chen", "Kim", "Nguyen", "Cohen", "Reddy", "Khan", "Park",
        "Mehta", "Lopez", "Rao", "Shah", "Wong", "Iyer", "Das", "Bose", "Kapoor", "Joshi"]


def _seed():
    random.seed(SEED)


def _employees(n: int) -> list[dict]:
    _seed()
    out = []
    used = set()
    for i in range(n):
        while True:
            first = random.choice(FIRST)
            last = random.choice(LAST)
            email = f"{first.lower()}.{last.lower()}@acme.co"
            if email not in used:
                used.add(email)
                break
        start = datetime(2022, 1, 1) + timedelta(days=random.randint(0, 1100))
        out.append({
            "id": f"E{i:04d}",
            "name": f"{first} {last}",
            "email": email,
            "department": random.choice(DEPARTMENTS),
            "start_date": start.date().isoformat(),
            "still_employed": random.random() > 0.08,  # ~8% are offboarded ghosts
        })
    return out


def _seats(tool: str, roster: list[dict], today: datetime) -> list[dict]:
    """Some employees have seats. Some seats belong to ex-employees. Some are dormant."""
    # tool-specific reasonable population
    population = [e for e in roster if random.random() < {
        "Figma": 0.35, "Notion": 0.95, "Linear": 0.55, "Datadog": 0.20,
        "Sentry": 0.20, "PagerDuty": 0.15, "1Password": 0.95, "Loom": 0.30,
        "Mixpanel": 0.25, "Vercel": 0.30, "Retool": 0.18, "CircleCI": 0.25,
    }.get(tool, 0.4)]
    seats = []
    for e in population:
        # dormancy distribution: most active, some dormant, some ancient
        roll = random.random()
        if roll < 0.55:
            days = random.randint(0, 14)
        elif roll < 0.80:
            days = random.randint(15, 59)
        elif roll < 0.95:
            days = random.randint(60, 200)
        else:
            days = random.randint(200, 600)
        seats.append({
            "tool": tool,
            "email": e["email"],
            "employee_id": e["id"],
            "last_active": (today - timedelta(days=days)).date().isoformat(),
        })
    return seats


def _invoice_pdf(path: Path, tool: str, unit_cost: float, n_seats: int, billing_contact: str) -> None:
    c = canvas.Canvas(str(path), pagesize=letter)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(72, 720, f"{tool} — Monthly Invoice")
    c.setFont("Helvetica", 11)
    today = datetime.utcnow().date().isoformat()
    c.drawString(72, 695, f"Invoice date: {today}")
    c.drawString(72, 680, f"Billed to: ACME Co.")
    c.drawString(72, 665, f"Billing contact: {billing_contact}")
    c.drawString(72, 640, f"Seats: {n_seats}")
    c.drawString(72, 625, f"Unit price: ${unit_cost:.2f} / seat / month")
    c.drawString(72, 610, f"Total: ${unit_cost * n_seats:.2f}")
    c.drawString(72, 570, "Cancel or modify seats by emailing the billing contact above.")
    c.save()


def _slack_export(tools: list[str], roster: list[dict]) -> dict[str, list[dict]]:
    """Tiny synthetic Slack archive: one channel per department, messages occasionally
    reference tools. The Investigator uses this corpus to find evidence of recent use."""
    channels: dict[str, list[dict]] = {}
    for dept in DEPARTMENTS:
        people = [e for e in roster if e["department"] == dept and e["still_employed"]]
        if not people:
            continue
        msgs = []
        for _ in range(random.randint(20, 60)):
            speaker = random.choice(people)
            tool = random.choice(tools)
            templates = [
                f"pushed the latest design to {tool}, can someone review?",
                f"having issues with {tool} again, ticket open",
                f"reminder: please update your status in {tool} before EOD",
                f"the new {tool} dashboard is finally usable",
                f"do we still need {tool}? haven't opened it in weeks",
            ]
            msgs.append({
                "ts": (datetime.utcnow() - timedelta(days=random.randint(0, 90))).isoformat(),
                "user": speaker["email"],
                "text": random.choice(templates),
            })
        channels[f"#{dept.lower()}"] = sorted(msgs, key=lambda m: m["ts"])
    return channels


def generate_company(n_employees: int = 50, n_tools: int = 8) -> Path:
    _seed()
    out = settings.data_dir / "synthetic" / "generated"
    (out / "seats").mkdir(parents=True, exist_ok=True)
    (out / "invoices").mkdir(parents=True, exist_ok=True)
    (out / "slack").mkdir(parents=True, exist_ok=True)
    (out / "github").mkdir(parents=True, exist_ok=True)

    roster = _employees(n_employees)
    (out / "roster.json").write_text(json.dumps(roster, indent=2))

    tools = TOOLS[:n_tools]
    today = datetime.utcnow()
    all_seat_tools = []
    for tool, cost, billing in tools:
        seats = _seats(tool, roster, today)
        (out / "seats" / f"{tool}.json").write_text(json.dumps(seats, indent=2))
        _invoice_pdf(out / "invoices" / f"{tool}.pdf", tool, cost, len(seats), billing)
        all_seat_tools.append(tool)

    slack = _slack_export([t[0] for t in tools], roster)
    for ch, msgs in slack.items():
        (out / "slack" / f"{ch.lstrip('#')}.json").write_text(json.dumps(msgs, indent=2))

    # GitHub seats: a subset of engineers, with last commit timestamps
    eng = [e for e in roster if e["department"] == "Engineering"]
    gh = []
    for e in eng:
        gh.append({
            "login": e["email"].split("@")[0].replace(".", "-"),
            "email": e["email"],
            "last_commit": (today - timedelta(days=random.randint(0, 240))).date().isoformat(),
        })
    (out / "github" / "seats.json").write_text(json.dumps(gh, indent=2))

    return out
