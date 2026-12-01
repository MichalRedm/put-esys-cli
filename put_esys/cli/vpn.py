from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from put_esys.cli.helpers import catch_errors, handle_output
from put_esys.services.config import load_credentials
from put_esys.services.vpn import (
    DEFAULT_SITE,
    check_public_ip,
    connect,
    disconnect,
    get_status,
)

vpn_app = typer.Typer(help="Manage PUT Campus VPN (Check Point Endpoint VPN).")
console = Console()


@vpn_app.command("status")
@catch_errors
def vpn_status(
    json_format: bool = typer.Option(False, "--json", help="Output raw JSON data"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output file path"),
):
    """Show Check Point VPN installation and connection status."""
    data = get_status()

    def display(d):
        table = Table(title="PUT Campus VPN Status")
        table.add_column("Field", style="cyan")
        table.add_column("Value", style="magenta")
        table.add_row("Installed", str(d.get("installed", False)))
        table.add_row("Connected", str(d.get("connected", False)))
        if d.get("site"):
            table.add_row("Site", d["site"])
        if d.get("vpn_ip"):
            table.add_row("VPN IP", d["vpn_ip"])
        if d.get("error"):
            table.add_row("Note", d["error"])
        console.print(table)

    handle_output(data, output, json_format, display)


@vpn_app.command("connect")
@catch_errors
def vpn_connect(
    site: str = typer.Option(DEFAULT_SITE, "--site", "-s", help="Check Point site/gateway name"),
    username: Optional[str] = typer.Option(None, "--username", "-u", help="PUT eKonto email"),
    password: Optional[str] = typer.Option(
        None, "--password", "-p", help="PUT eKonto password", hide_input=True
    ),
    json_format: bool = typer.Option(False, "--json", help="Output raw JSON data"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output file path"),
):
    """Connect to PUT Campus VPN using stored eKonto credentials."""
    if not username or not password:
        creds = load_credentials()
        if creds:
            username = username or creds.get("username")
            password = password or creds.get("password")

    if not username or not password:
        console.print(
            "[red]No credentials provided and none stored. "
            "Run 'put-esys config set' or pass --username/--password.[/red]"
        )
        raise typer.Exit(code=1)

    data = connect(username=username, password=password, site=site)

    def display(d):
        console.print(f"[green]Connected to PUT VPN ({d['site']}) as {d['username']}.[/green]")

    handle_output(data, output, json_format, display)


@vpn_app.command("disconnect")
@catch_errors
def vpn_disconnect(
    json_format: bool = typer.Option(False, "--json", help="Output raw JSON data"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output file path"),
):
    """Disconnect from PUT Campus VPN."""
    data = disconnect()

    def display(d):
        console.print("[green]Disconnected from PUT VPN.[/green]")

    handle_output(data, output, json_format, display)


@vpn_app.command("check-ip")
@catch_errors
def vpn_check_ip(
    json_format: bool = typer.Option(False, "--json", help="Output raw JSON data"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output file path"),
):
    """Check public egress IP and whether traffic exits via PUT (150.254.x.x)."""
    data = check_public_ip()

    def display(d):
        status_color = "green" if d["is_put_network"] else "yellow"
        console.print(
            f"Public IP: [{status_color}]{d['ip']}[/{status_color}] "
            f"(PUT network: {d['is_put_network']}, routing: {d['routing']})"
        )

    handle_output(data, output, json_format, display)
