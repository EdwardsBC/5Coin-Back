"""Conciliación de movimientos del sistema vs estado de cuenta bancario."""
from __future__ import annotations

from dataclasses import dataclass

from app.bcp_parser import BcpStatementLine
from app.models import Transaction


def _money2(value: float) -> float:
    return round(float(value) + 1e-9, 2)


@dataclass(frozen=True)
class SystemTxView:
    id: str
    date: str
    description: str
    amount: float
    kind: str
    category: str


@dataclass(frozen=True)
class ReconcileMatch:
    id: str
    amount: float
    system: SystemTxView
    statement: dict


@dataclass(frozen=True)
class ReconcileResult:
    matches: list[ReconcileMatch]
    system_only: list[SystemTxView]
    statement_only: list[dict]


def _system_kind(tx: Transaction) -> str | None:
    if tx.type == "expense":
        return "expense"
    if tx.type == "income":
        return "income"
    return None


def _tx_to_view(tx: Transaction) -> SystemTxView:
    kind = _system_kind(tx) or "expense"
    return SystemTxView(
        id=tx.id,
        date=tx.date,
        description=tx.description,
        amount=_money2(float(tx.amount)),
        kind=kind,
        category=tx.category,
    )


def _statement_to_dict(row: BcpStatementLine) -> dict:
    return {
        "id": row.id,
        "date": row.date,
        "description": row.description,
        "amount": row.amount,
        "kind": row.kind,
    }


def reconcile_by_amount(
    system_rows: list[Transaction],
    statement_rows: list[BcpStatementLine],
    *,
    year: int,
    month: int,
) -> ReconcileResult:
    prefix = f"{year:04d}-{month:02d}"
    sys_pool = [_tx_to_view(t) for t in system_rows if t.type != "transfer" and t.date.startswith(prefix)]
    stmt_pool = [_statement_to_dict(r) for r in statement_rows if r.date.startswith(prefix)]

    matches: list[ReconcileMatch] = []
    used_system: set[str] = set()
    used_statement: set[str] = set()
    match_seq = 0

    by_amount: dict[tuple[str, float], list[SystemTxView]] = {}
    for row in sys_pool:
        key = (row.kind, row.amount)
        by_amount.setdefault(key, []).append(row)

    stmt_by_amount: dict[tuple[str, float], list[dict]] = {}
    for row in stmt_pool:
        key = (row["kind"], row["amount"])
        stmt_by_amount.setdefault(key, []).append(row)

    all_keys = set(by_amount) | set(stmt_by_amount)
    for key in sorted(all_keys, key=lambda k: (k[0], k[1])):
        sys_list = sorted(by_amount.get(key, []), key=lambda r: (r.date, r.description, r.id))
        stmt_list = sorted(stmt_by_amount.get(key, []), key=lambda r: (r["date"], r["description"], r["id"]))
        pair_count = min(len(sys_list), len(stmt_list))
        for i in range(pair_count):
            s = sys_list[i]
            st = stmt_list[i]
            if s.id in used_system or st["id"] in used_statement:
                continue
            match_seq += 1
            matches.append(
                ReconcileMatch(
                    id=f"match-{match_seq}",
                    amount=s.amount,
                    system=s,
                    statement=st,
                )
            )
            used_system.add(s.id)
            used_statement.add(st["id"])

    system_only = [r for r in sys_pool if r.id not in used_system]
    statement_only = [r for r in stmt_pool if r["id"] not in used_statement]
    return ReconcileResult(matches=matches, system_only=system_only, statement_only=statement_only)
