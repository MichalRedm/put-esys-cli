import json
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from put_esys.cli.helpers import catch_errors
from put_esys.services.apd import APDClient, authenticate_apd
from put_esys.services.apd.export import format_topics_markdown
from put_esys.services.config import load_credentials

apd_app = typer.Typer(help="USOS APD (Archiwum Prac Dyplomowych) operations")
console = Console()


@apd_app.command("status")
@catch_errors
def status(
    json_output: bool = typer.Option(False, "--json", help="Output raw JSON"),
    output: Optional[str] = typer.Option(None, "-o", "--output", help="Write output to file"),
):
    """Check APD authentication and connection status."""
    client = APDClient()
    is_auth = client.is_authenticated

    data = {
        "system": "USOS APD",
        "url": "https://usosapd.put.poznan.pl/",
        "authenticated": is_auth,
    }

    if json_output:
        content = json.dumps(data, indent=2, ensure_ascii=False)
        if output:
            with open(output, "w", encoding="utf-8") as f:
                f.write(content)
        else:
            typer.echo(content)
        return

    if is_auth:
        console.print("[green]Authenticated with USOS APD successfully.[/green]")
    else:
        msg = (
            "[yellow]Not authenticated with USOS APD. "
            "Use 'put-esys apd login' to authenticate.[/yellow]"
        )
        console.print(msg)


@apd_app.command("login")
@catch_errors
def login(
    username: Optional[str] = typer.Option(None, help="PUT username"),
    password: Optional[str] = typer.Option(None, help="PUT password", hide_input=True),
):
    """Authenticate with USOS APD via PUT eLogin SSO."""
    if not username or not password:
        creds = load_credentials()
        if creds:
            username = username or creds["username"]
            password = password or creds["password"]
        else:
            console.print(
                "[yellow]No credentials provided and none stored. "
                "Run 'put-esys config set' or pass options.[/yellow]"
            )
            return

    console.print(f"Logging in to USOS APD as [bold]{username}[/bold]...")
    try:
        authenticate_apd(username, password)
        console.print("[green]Successfully authenticated with USOS APD and session saved.[/green]")
    except Exception as e:
        console.print(f"[red]APD login failed: {e}[/red]")
        raise typer.Exit(code=1)


@apd_app.command("topics")
@catch_errors
def topics(
    type: Optional[str] = typer.Option(
        None,
        "--type",
        "-t",
        help="Thesis type: bsc (licencjacka), ing (inżynierska), msc (magisterska), phd, pst",
    ),
    field: Optional[str] = typer.Option(
        None,
        "--field",
        "-f",
        help="Study field substring or code (e.g. 'Sztuczna inteligencja' or 'SI-E')",
    ),
    status: Optional[str] = typer.Option(
        None,
        "--status",
        "-s",
        help="Status: AVAILABLE, NOT_FULL, NEGOTIATING, TAKEN",
    ),
    dept: Optional[str] = typer.Option(
        None,
        "--dept",
        "-d",
        help="Department code or name substring",
    ),
    page: int = typer.Option(
        1,
        "--page",
        "-p",
        help="Page number (default 1)",
    ),
    all_pages: bool = typer.Option(
        False,
        "--all",
        "-a",
        help="Fetch all matching topics across all pages",
    ),
    detailed: bool = typer.Option(
        False,
        "--detailed",
        help="Fetch full details (descriptions, supervisor, notes) for each topic",
    ),
    json_output: bool = typer.Option(False, "--json", help="Output raw JSON"),
    output: Optional[str] = typer.Option(None, "-o", "--output", help="Write output to file"),
):
    """Browse and filter thesis topics from APD catalog."""
    client = APDClient()
    if not client.is_authenticated:
        console.print("[red]Not authenticated with USOS APD. Run 'put-esys apd login' first.[/red]")
        raise typer.Exit(code=1)

    if type or field or status or dept:
        client.set_filters(
            thesis_type=type,
            study_field=field,
            status=status,
            department=dept,
        )

    if detailed:
        # Detailed mode: fetch full details for all matching topics
        if not json_output:
            console.print("[blue]Fetching matching topics and detailed descriptions...[/blue]")

        detailed_topics = []
        if not json_output:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                MofNCompleteColumn(),
                console=console,
            ) as progress:
                task = progress.add_task("Retrieving topic details...", total=None)

                def on_progress(cur, total, summary):
                    progress.update(
                        task,
                        total=total,
                        completed=cur - 1,
                        description=f"Fetching #{summary.id} ({summary.title[:30]}...)",
                    )

                detailed_topics = client.get_all_topics_detailed(progress_callback=on_progress)
                progress.update(task, completed=len(detailed_topics))
        else:
            detailed_topics = client.get_all_topics_detailed()

        if json_output:
            data = [t.model_dump() for t in detailed_topics]
            content = json.dumps(data, indent=2, ensure_ascii=False)
            if output:
                with open(output, "w", encoding="utf-8") as f:
                    f.write(content)
            else:
                typer.echo(content)
            return

        table = Table(title=f"Detailed APD Topics (Total: {len(detailed_topics)})")
        table.add_column("ID", style="cyan", no_wrap=True)
        table.add_column("Title", style="bold")
        table.add_column("Supervisor", style="green")
        table.add_column("Description Preview", style="white")

        for t in detailed_topics:
            desc_preview = (
                (t.description or "-")[:60] + "..."
                if t.description and len(t.description) > 60
                else (t.description or "-")
            )
            table.add_row(
                t.id,
                t.title,
                t.supervisor or "-",
                desc_preview,
            )
        console.print(table)
        return

    if all_pages:
        topic_list = client.get_all_topics()
        if json_output:
            data = [t.model_dump() for t in topic_list]
            content = json.dumps(data, indent=2, ensure_ascii=False)
            if output:
                with open(output, "w", encoding="utf-8") as f:
                    f.write(content)
            else:
                typer.echo(content)
            return

        table = Table(title=f"APD Thesis Topics (Total: {len(topic_list)})")
        table.add_column("ID", style="cyan", no_wrap=True)
        table.add_column("Title", style="bold")
        table.add_column("Supervisor", style="green")
        table.add_column("Type", style="magenta")
        table.add_column("Status", style="yellow")
        table.add_column("Updated", style="dim")

        for t in topic_list:
            table.add_row(
                t.id,
                t.title,
                t.supervisor or "-",
                t.thesis_type or "-",
                t.status or "-",
                t.updated_date or "-",
            )

        console.print(table)
    else:
        browse_res = client.list_topics(page=page)
        if json_output:
            content = json.dumps(browse_res.model_dump(), indent=2, ensure_ascii=False)
            if output:
                with open(output, "w", encoding="utf-8") as f:
                    f.write(content)
            else:
                typer.echo(content)
            return

        title_msg = (
            f"APD Thesis Topics (Page {browse_res.page}, "
            f"Showing {len(browse_res.topics)} of {browse_res.total_count})"
        )
        table = Table(title=title_msg)
        table.add_column("ID", style="cyan", no_wrap=True)
        table.add_column("Title", style="bold")
        table.add_column("Supervisor", style="green")
        table.add_column("Type", style="magenta")
        table.add_column("Status", style="yellow")
        table.add_column("Updated", style="dim")

        for t in browse_res.topics:
            table.add_row(
                t.id,
                t.title,
                t.supervisor or "-",
                t.thesis_type or "-",
                t.status or "-",
                t.updated_date or "-",
            )

        console.print(table)


@apd_app.command("export")
@catch_errors
def export_topics(
    type: Optional[str] = typer.Option(
        None,
        "--type",
        "-t",
        help="Thesis type: bsc, ing, msc, phd, pst",
    ),
    field: Optional[str] = typer.Option(
        None,
        "--field",
        "-f",
        help="Study field substring or code (e.g. 'Sztuczna inteligencja')",
    ),
    status: Optional[str] = typer.Option(
        None,
        "--status",
        "-s",
        help="Status: AVAILABLE, NOT_FULL, NEGOTIATING, TAKEN",
    ),
    dept: Optional[str] = typer.Option(
        None,
        "--dept",
        "-d",
        help="Department code or name substring",
    ),
    format: str = typer.Option(
        "json",
        "--format",
        help="Export format: json or md (markdown)",
    ),
    output: Optional[str] = typer.Option(
        None,
        "-o",
        "--output",
        help="Output file path (recommended)",
    ),
):
    """Export complete topic details matching filters into a structured JSON or Markdown file."""
    client = APDClient()
    if not client.is_authenticated:
        console.print("[red]Not authenticated with USOS APD. Run 'put-esys apd login' first.[/red]")
        raise typer.Exit(code=1)

    if type or field or status or dept:
        client.set_filters(
            thesis_type=type,
            study_field=field,
            status=status,
            department=dept,
        )

    is_silent = output is not None

    if not is_silent:
        console.print("[blue]Finding topics and downloading full details...[/blue]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        console=console,
        disable=is_silent,
    ) as progress:
        task = progress.add_task("Retrieving full topic details...", total=None)

        def on_progress(cur, total, summary):
            progress.update(
                task,
                total=total,
                completed=cur - 1,
                description=f"Fetching #{summary.id} ({summary.title[:25]}...)",
            )

        detailed_topics = client.get_all_topics_detailed(progress_callback=on_progress)
        progress.update(task, completed=len(detailed_topics))

    if format.lower() == "md" or format.lower() == "markdown":
        content = format_topics_markdown(detailed_topics)
    else:
        data = [t.model_dump() for t in detailed_topics]
        content = json.dumps(data, indent=2, ensure_ascii=False)

    if output:
        with open(output, "w", encoding="utf-8") as f:
            f.write(content)
        console.print(
            f"[green]Successfully exported {len(detailed_topics)} topics to {output}[/green]"
        )
    else:
        typer.echo(content)


@apd_app.command("topic")
@catch_errors
def show_topic(
    topic_id_or_url: str = typer.Argument(..., help="Topic ID (e.g. 26693) or full APD topic URL"),
    json_output: bool = typer.Option(False, "--json", help="Output raw JSON"),
    output: Optional[str] = typer.Option(None, "-o", "--output", help="Write output to file"),
):
    """View detailed information about a specific thesis topic."""
    client = APDClient()
    if not client.is_authenticated:
        console.print("[red]Not authenticated with USOS APD. Run 'put-esys apd login' first.[/red]")
        raise typer.Exit(code=1)

    details = client.get_topic(topic_id_or_url)

    if json_output:
        content = json.dumps(details.model_dump(), indent=2, ensure_ascii=False)
        if output:
            with open(output, "w", encoding="utf-8") as f:
                f.write(content)
        else:
            typer.echo(content)
        return

    content_lines = [
        f"[bold]Tytuł:[/bold] {details.title}",
        f"[bold]URL:[/bold] {details.url}",
        f"[bold]Typ pracy:[/bold] {details.thesis_type or '-'}",
        f"[bold]Kierunki studiów:[/bold] {details.study_fields or '-'}",
        f"[bold]Status:[/bold] {details.status or '-'}",
        f"[bold]Preferowany język:[/bold] {details.preferred_language or '-'}",
        f"[bold]Osoba zgłaszająca:[/bold] {details.proposer or '-'}",
        f"[bold]Przewidywany opiekun:[/bold] {details.supervisor or '-'}",
        f"[bold]Jednostka organizacyjna:[/bold] {details.department or '-'}",
        f"[bold]Maks. liczba autorów:[/bold] {details.max_authors or '-'}",
    ]
    if details.organizational_info:
        info_str = details.organizational_info
        content_lines.append(f"[bold]Informacje organizacyjne:[/bold] {info_str}")
    if details.description:
        content_lines.append(f"\n[bold]Opis tematu:[/bold]\n{details.description}")

    panel = Panel("\n".join(content_lines), title=f"Temat pracy #{details.id}", expand=False)
    console.print(panel)
