"""Print the seed-deterministic waste numbers from the synthetic dataset.

No API calls. Useful for verifying the case study reproduces and for catching
dataset drift if anyone tweaks the generator.

Usage:
    python -m brain.cli seed --employees 50 --tools 8
    python scripts/ground_truth.py
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

# Mirrors src/brain/synthetic/generate.py:TOOLS. Kept in sync manually.
COSTS = {
    "Figma": 15.00, "Notion": 10.00, "Linear": 12.00, "Datadog": 31.00,
    "Sentry": 26.00, "PagerDuty": 21.00, "1Password": 8.00, "Loom": 12.50,
    "Mixpanel": 28.00, "Vercel": 20.00, "Retool": 50.00, "CircleCI": 15.00,
}

DORMANCY_THRESHOLD_DAYS = 60


def main() -> None:
    root = Path("data/synthetic/generated")
    if not root.exists():
        raise SystemExit("No synthetic data found. Run `python -m brain.cli seed` first.")

    roster = json.loads((root / "roster.json").read_text())
    ghosts = {e["email"] for e in roster if not e["still_employed"]}
    today = date.today()

    rows = []
    for sf in sorted((root / "seats").glob("*.json")):
        seats = json.loads(sf.read_text())
        tool = sf.stem
        cost = COSTS.get(tool, 0.0)
        ghost_seats = sum(1 for s in seats if s["email"] in ghosts)
        dormant = sum(
            1 for s in seats
            if s["email"] not in ghosts
            and (today - datetime.fromisoformat(s["last_active"]).date()).days >= DORMANCY_THRESHOLD_DAYS
        )
        unused = ghost_seats + dormant
        rows.append({
            "tool": tool,
            "seats": len(seats),
            "mo_spend": cost * len(seats),
            "ghost_seats": ghost_seats,
            "dormant": dormant,
            "unused": unused,
            "mo_waste": cost * unused,
        })

    print(f"Roster: {len(roster)} employees ({len(roster) - len(ghosts)} current, {len(ghosts)} offboarded)")
    print(f"{'Tool':<12}{'Seats':>7}{'Mo spend':>11}{'Ghosts':>8}{'Dormant':>9}{'Unused':>8}{'Mo waste':>11}")
    print("-" * 66)
    tot_spend = tot_waste = tot_seats = tot_unused = 0
    for r in rows:
        print(f"{r['tool']:<12}{r['seats']:>7}{r['mo_spend']:>11.2f}{r['ghost_seats']:>8}{r['dormant']:>9}{r['unused']:>8}{r['mo_waste']:>11.2f}")
        tot_spend += r["mo_spend"]; tot_waste += r["mo_waste"]
        tot_seats += r["seats"]; tot_unused += r["unused"]
    print("-" * 66)
    print(f"{'TOTAL':<12}{tot_seats:>7}{tot_spend:>11.2f}{'':>8}{'':>9}{tot_unused:>8}{tot_waste:>11.2f}")
    print()
    print(f"Ground-truth waste: ${tot_waste:.2f}/mo  ·  ${tot_waste * 12:,.2f}/yr")
    print(f"Waste as % of total spend: {tot_waste / tot_spend * 100:.1f}%")


if __name__ == "__main__":
    main()
