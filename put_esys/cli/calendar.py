from typing import Optional

import typer
from rich.console import Console

from put_esys.cli.display import display_calendar_event_details, display_calendar_events
from put_esys.cli.helpers import catch_errors, check_authenticated, handle_output
from put_esys.services.ekursy import CalendarService, EKursyClient

calendar_app = typer.Typer(help="View upcoming eKursy calendar deadlines")
err_console = Console(stderr=True)


@calendar_app.command("upcoming")
@catch_errors
def calendar_upcoming(
    days: int = typer.Option(
        14, "--days", "-d", help="Number of days ahead to look for deadlines"
    ),
    json_format: bool = typer.Option(False, "--json", help="Output raw JSON data"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output file path"),
):
    """List upcoming eKursy deadlines sorted by due date."""
    if not json_format and not output:
        err_console.print(f"Fetching upcoming deadlines for the next [bold]{days}[/bold] days...")

    client = EKursyClient()
    check_authenticated(client)

    service = CalendarService(client.session)
    events = service.get_upcoming_events(days=days)
    handle_output(events, output, json_format, display_calendar_events)


@calendar_app.command("show")
@catch_errors
def calendar_show(
    event_or_url: str = typer.Argument(
        ..., help="Calendar event ID, activity ID, or eKursy URL"
    ),
    json_format: bool = typer.Option(False, "--json", help="Output raw JSON data"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output file path"),
):
    """Show details for a specific calendar event or activity deadline."""
    if not json_format and not output:
        err_console.print(f"Fetching calendar event [bold]{event_or_url}[/bold]...")

    client = EKursyClient()
    check_authenticated(client)

    service = CalendarService(client.session)
    event, error = service.get_event_details(event_or_url)
    if error:
        err_console.print(f"[red]Error: {error}[/red]")
        raise typer.Exit(code=1)

    handle_output(event, output, json_format, display_calendar_event_details)
