import json
from typing import Optional

import typer
from rich.console import Console

from put_esys.cli.helpers import catch_errors
from put_esys.services.apd import APDClient, authenticate_apd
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
