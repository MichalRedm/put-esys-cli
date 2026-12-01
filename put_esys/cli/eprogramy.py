from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from put_esys.cli.helpers import catch_errors, handle_output
from put_esys.services.config import load_credentials
from put_esys.services.eprogramy import EProgramyClient, authenticate_eprogramy

eprogramy_app = typer.Typer(help="PUT eProgramy software portal operations")
console = Console()


@eprogramy_app.command("status")
@catch_errors
def status(
    json_format: bool = typer.Option(False, "--json", help="Output raw JSON"),
    output: Optional[str] = typer.Option(None, "-o", "--output", help="Write output to file"),
):
    """Check PUT eProgramy authentication status."""
    client = EProgramyClient()
    data = {
        "system": "eProgramy",
        "url": "https://eprogramy.put.poznan.pl/",
        "authenticated": client.is_authenticated,
    }

    def display(d):
        if d["authenticated"]:
            console.print("[green]Authenticated with PUT eProgramy.[/green]")
        else:
            console.print(
                "[yellow]Not authenticated with PUT eProgramy. "
                "Run 'put-esys eprogramy login'.[/yellow]"
            )

    handle_output(data, output, json_format, display)


@eprogramy_app.command("login")
@catch_errors
def login(
    username: Optional[str] = typer.Option(None, help="PUT username"),
    password: Optional[str] = typer.Option(None, help="PUT password", hide_input=True),
):
    """Authenticate with PUT eProgramy via PUT eLogin SSO."""
    if not username or not password:
        creds = load_credentials()
        if creds:
            username = username or creds["username"]
            password = password or creds["password"]
        else:
            console.print(
                "[yellow]No credentials provided and none stored. "
                "Run 'put-esys config set' first.[/yellow]"
            )
            raise typer.Exit(code=1)

    console.print(f"Logging in to PUT eProgramy as [bold]{username}[/bold]...")
    authenticate_eprogramy(username, password)
    console.print("[green]Successfully authenticated with PUT eProgramy.[/green]")


@eprogramy_app.command("list")
@catch_errors
def list_software(
    query: Optional[str] = typer.Option(None, "--query", "-q", help="Filter by name or group"),
    json_format: bool = typer.Option(False, "--json", help="Output raw JSON"),
    output: Optional[str] = typer.Option(None, "-o", "--output", help="Write output to file"),
):
    """List available software packages in PUT eProgramy."""
    client = EProgramyClient()
    items = client.list_software(query=query)

    def display(rows):
        table = Table(title=f"PUT eProgramy Software ({len(rows)} items)")
        table.add_column("ID", style="cyan", no_wrap=True)
        table.add_column("Program Name", style="bold")
        table.add_column("Group", style="magenta")
        for r in rows:
            table.add_row(str(r["id"]), r["program_name"], r["program_group_name"])
        console.print(table)

    handle_output(items, output, json_format, display)


@eprogramy_app.command("show")
@catch_errors
def show_program(
    program_id_or_name: str = typer.Argument(..., help="Program ID or name substring"),
    json_format: bool = typer.Option(False, "--json", help="Output raw JSON"),
    output: Optional[str] = typer.Option(None, "-o", "--output", help="Write output to file"),
):
    """Show downloadable files for a specific software package."""
    client = EProgramyClient()
    details = client.get_program(program_id_or_name)

    def display(d):
        table = Table(title=f"{d['name']} (ID: {d['id']})")
        table.add_column("File ID", style="cyan", no_wrap=True)
        table.add_column("Kind", style="dim")
        table.add_column("Name", style="bold")
        table.add_column("OS", style="green")
        table.add_column("Size (MB)", style="magenta")
        for f in d["files"]:
            table.add_row(str(f["file_id"]), f["kind"], f["name"], f["os"], f["size_mb"])
        console.print(table)

    handle_output(details, output, json_format, display)


@eprogramy_app.command("download")
@catch_errors
def download(
    program_id_or_name: str = typer.Argument(..., help="Program ID or name substring"),
    file_id: Optional[int] = typer.Argument(None, help="File ID (auto-selected if only 1 file)"),
    accept_license: bool = typer.Option(
        False, "--accept-license", help="Automatically accept program license if required"
    ),
    output: Optional[str] = typer.Option(
        None, "-o", "--output", help="Destination directory or file path"
    ),
    json_format: bool = typer.Option(False, "--json", help="Output raw JSON"),
):
    """Download a software installer or file from PUT eProgramy."""
    client = EProgramyClient()
    details = client.get_program(program_id_or_name)
    files = details["files"]
    if not files:
        console.print(f"[red]No downloadable files found for program {details['id']}.[/red]")
        raise typer.Exit(code=1)

    selected = None
    if file_id is None:
        if len(files) == 1:
            selected = files[0]
        else:
            opts = ", ".join(f"{f['file_id']} ({f['name']})" for f in files)
            console.print(
                f"[red]Multiple files available for {details['name']}: {opts}. "
                "Specify FILE_ID.[/red]"
            )
            raise typer.Exit(code=1)
    else:
        for f in files:
            if f["file_id"] == file_id:
                selected = f
                break
        if not selected:
            selected = {"program_id": details["id"], "file_id": file_id, "kind": "file"}

    result = client.download_file(
        program_id=details["id"],
        file_id=selected["file_id"],
        output_path=output,
        accept_license=accept_license,
        kind=selected.get("kind", "file"),
    )

    def display(d):
        console.print(
            f"[green]Downloaded [bold]{d['path']}[/bold] "
            f"({d['bytes_written']:,} bytes).[/green]"
        )

    handle_output(result, None, json_format, display)
