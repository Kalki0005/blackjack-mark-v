"""Which Table class plays which game. Create and restore tables through here."""

from british_pontoon import BritishPontoonTable
from free_bet import FreeBetTable
from game import Table
from pontoon import PontoonTable
from spanish21 import Spanish21Table
from blackjack_switch import SwitchTable

TABLES = {"classic": Table, "pontoon": PontoonTable, "spanish21": Spanish21Table,
          "british": BritishPontoonTable, "freebet": FreeBetTable,
          "switch": SwitchTable}


def _table_class(settings):
    variant = settings.get("variant") if isinstance(settings, dict) else None
    return TABLES.get(variant, Table) if isinstance(variant, str) else Table


def make_table(settings=None, **kwargs):
    """A table for the chosen game."""
    return _table_class(settings)(settings=settings, **kwargs)


def restore_table(snapshot):
    return _table_class((snapshot or {}).get("settings")).from_snapshot(snapshot)
