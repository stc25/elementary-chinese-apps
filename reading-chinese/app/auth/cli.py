"""`flask allow ...`: manage the optional sign-in allowlist (used when SSO_REQUIRE_ALLOWLIST=true)."""

import re

import click

from ..extensions import db
from ..models import AllowedLogin

IDENTIFIER = re.compile(r"^(@?[a-z0-9.-]+\.[a-z]{2,}|[a-z0-9._+-]+@[a-z0-9.-]+\.[a-z]{2,}|[a-z][a-z0-9]{1,15})$")


@click.group("allow")
def allow():
    """Who may sign in when the allowlist is on: an email, a CRSid, or @domain."""


@allow.command("add")
@click.argument("identifier")
@click.option("--note", default="", help="Who or why.")
def add(identifier, note):
    """Add an email (abc123@cam.ac.uk), a bare CRSid (abc123), or a whole domain (@ling.cam.ac.uk)."""
    identifier = identifier.strip().lower()
    if not IDENTIFIER.match(identifier):
        raise click.BadParameter("use an email address, a CRSid or @domain")
    if AllowedLogin.query.filter_by(identifier=identifier).first():
        click.echo(f"{identifier} is already on the list.")
        return
    db.session.add(AllowedLogin(identifier=identifier, note=note[:200]))
    db.session.commit()
    click.echo(f"Added {identifier}.")


@allow.command("list")
def list_():
    """Show the allowlist."""
    rows = AllowedLogin.query.order_by(AllowedLogin.identifier).all()
    for r in rows:
        click.echo(f"{r.identifier}\t{r.note}")
    click.echo(f"{len(rows)} entries.")


@allow.command("remove")
@click.argument("identifier")
def remove(identifier):
    """Remove an entry. Anyone already signed in stays signed in only until their next request."""
    row = AllowedLogin.query.filter_by(identifier=identifier.strip().lower()).first()
    if row is None:
        raise click.ClickException(f"{identifier} is not on the list.")
    db.session.delete(row)
    db.session.commit()
    click.echo(f"Removed {identifier}.")
