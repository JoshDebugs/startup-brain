"""Single CLI entry point: seed, ingest, audit, review, ui."""

from __future__ import annotations

import json

import typer
from rich.console import Console
from rich.table import Table

from brain.agents import build_audit_graph
from brain.agents.state import AuditState
from brain.executor import SandboxExecutor
from brain.knowledge import KnowledgeStore
from brain.knowledge.ingest import load_github_seats, load_roster, load_seats
from brain.observability.trace import new_run
from brain.synthetic import generate_company

app = typer.Typer(help="Startup Brain — agentic OS over corporate data")
console = Console()


@app.command()
def seed(employees: int = 50, tools: int = 8) -> None:
    """Generate a fresh synthetic company on disk."""
    out = generate_company(n_employees=employees, n_tools=tools)
    console.print(f"[green]✓[/green] Synthetic company generated at [bold]{out}[/bold]")


@app.command()
def ingest() -> None:
    """Rebuild the vector index from current synthetic data."""
    with new_run("ingest"):
        store = KnowledgeStore()
        n = store.rebuild()
    console.print(f"[green]✓[/green] Indexed [bold]{n}[/bold] chunks into Chroma")


@app.command()
def audit() -> None:
    """Run the multi-agent license-audit workflow end-to-end."""
    seats = load_seats()
    roster = load_roster()
    gh = load_github_seats()
    tools_in_scope = sorted({s["tool"] for s in seats})

    init_state: AuditState = {
        "workflow_goal": "Identify unused SaaS licenses across the company and draft cancellation emails.",
        "tools_in_scope": tools_in_scope,
        "raw_invoices": [],
        "raw_seats": seats,
        "raw_roster": roster,
        "raw_github": gh,
    }

    with new_run("license_audit", tools_in_scope=tools_in_scope):
        graph = build_audit_graph()
        final: AuditState = graph.invoke(init_state)  # type: ignore[assignment]

    candidates = final.get("candidates", [])
    findings = final.get("findings", [])
    drafts = final.get("drafts", [])

    console.print(
        f"\n[bold]Auditor[/bold] flagged [cyan]{len(candidates)}[/cyan] candidate(s) → "
        f"[bold]Investigator[/bold] confirmed [green]{len(findings)}[/green]"
    )

    if findings:
        t = Table(title=f"Confirmed findings ({len(findings)})")
        for col in ("tool", "seat_email", "$/mo", "conf", "evidence", "rationale"):
            t.add_column(col)
        for f in findings:
            t.add_row(
                f.tool,
                f.seat_email,
                f"${f.monthly_cost_usd:.2f}",
                f"{f.confidence:.2f}",
                str(len(f.evidence)),
                f.rationale[:80],
            )
        console.print(t)
        monthly = sum(f.monthly_cost_usd for f in findings)
        console.print(f"\n[bold]Projected savings:[/bold] ${monthly:.2f}/mo · [bold]${monthly * 12:.2f}/yr[/bold]")

    if drafts:
        ex = SandboxExecutor()
        path = ex.enqueue(drafts)
        console.print(f"\n[yellow]→[/yellow] {len(drafts)} draft(s) queued at [bold]{path}[/bold]")
        console.print("[dim]Run `brain review` to approve/reject before any send.[/dim]")


@app.command()
def review(approve_all: bool = False) -> None:
    """Walk the queued action list and apply decisions. Nothing is dispatched even on approve."""
    ex = SandboxExecutor()
    if not ex.queue_path.exists():
        console.print("[red]No queued actions. Run `brain audit` first.[/red]")
        raise typer.Exit(1)
    decisions: dict[str, str] = {}
    for line in ex.queue_path.read_text().splitlines():
        rec = json.loads(line)
        console.rule(rec["finding_ref"])
        console.print(f"[bold]{rec.get('subject', '(no subject)')}[/bold]")
        console.print(rec["body"])
        if approve_all:
            decisions[rec["finding_ref"]] = "approve"
        else:
            ans = typer.prompt("Decision [approve/reject/skip]", default="skip")
            decisions[rec["finding_ref"]] = ans
    with new_run("review"):
        path = ex.review(decisions)  # type: ignore[arg-type]
    console.print(f"\n[green]✓[/green] Audit log updated at [bold]{path}[/bold]")


@app.command()
def ui(port: int = 8000) -> None:
    """Start the trace replay UI on http://localhost:<port>."""
    import uvicorn

    from brain.ui.server import app as fastapi_app

    uvicorn.run(fastapi_app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    app()
