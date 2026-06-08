"""Parser de estados de cuenta PDF del BCP (prefijo $BOP$ y contraseña opcional)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

BOP_PREFIX = b"$BOP$"

MONTH_ABBR = {
    "ENE": 1,
    "FEB": 2,
    "MAR": 3,
    "ABR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AGO": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DIC": 12,
}

LINE_RE = re.compile(r"^(\d{2})([A-Z]{3})\s+\d{2}[A-Z]{3}\s+(.+)$")
AMOUNT_RE = re.compile(r"([\d,]+\.\d{2})\s*$")
PERIOD_RE = re.compile(r"DEL\s+(\d{2})/(\d{2})/(\d{2})\s+AL\s+(\d{2})/(\d{2})/(\d{2})", re.I)


@dataclass(frozen=True)
class BcpStatementLine:
    id: str
    date: str
    description: str
    amount: float
    kind: str  # expense | income


def _money2(value: float) -> float:
    return round(float(value) + 1e-9, 2)


def _strip_bop_wrapper(raw: bytes) -> bytes:
    if raw.startswith(BOP_PREFIX):
        return raw[len(BOP_PREFIX) :]
    return raw


def _extract_pdf_text(raw: bytes, password: str | None) -> str:
    payload = _strip_bop_wrapper(raw)
    try:
        reader = PdfReader(BytesIO(payload))
    except PdfReadError as exc:
        raise ValueError("El archivo no es un PDF válido.") from exc

    if reader.is_encrypted:
        pwd = (password or "").strip()
        if not pwd:
            raise ValueError("Este estado de cuenta está protegido. Ingresa tu documento de identidad.")
        result = reader.decrypt(pwd)
        if result == 0:
            raise ValueError("Contraseña incorrecta. Usa tu número de documento de identidad.")

    chunks: list[str] = []
    for page in reader.pages:
        chunks.append(page.extract_text() or "")
    return "\n".join(chunks)


def _infer_period_year(text: str, fallback_year: int) -> int:
    match = PERIOD_RE.search(text)
    if not match:
        return fallback_year
    _d1, _m1, y1, _d2, _m2, y2 = match.groups()
    yy = int(y2 or y1)
    return 2000 + yy if yy < 100 else yy


def _parse_line_kind(raw_line: str, amount_str: str) -> str:
    idx = raw_line.rfind(amount_str)
    if idx < 0:
        return "expense"
    after = raw_line[idx + len(amount_str) :]
    if len(after.strip()) == 0 and len(after) >= 8:
        return "expense"
    before = raw_line[:idx]
    gap = len(before) - len(before.rstrip())
    if gap >= 20:
        return "income"
    return "expense"


def parse_bcp_statement_pdf(
    raw: bytes,
    *,
    password: str | None = None,
    year: int | None = None,
    month: int | None = None,
) -> list[BcpStatementLine]:
    if not raw:
        raise ValueError("Archivo vacío.")
    text = _extract_pdf_text(raw, password)
    period_year = _infer_period_year(text, year or date.today().year)

    rows: list[BcpStatementLine] = []
    seq = 0
    for raw_line in text.splitlines():
        line = raw_line.rstrip("\n\r")
        if not line.strip() or "SALDO ANTERIOR" in line.upper():
            continue
        match = LINE_RE.match(line.strip())
        if not match:
            continue
        day_s, mon_abbr, rest = match.groups()
        mon = MONTH_ABBR.get(mon_abbr.upper())
        if not mon:
            continue
        amount_match = AMOUNT_RE.search(rest)
        if not amount_match:
            continue
        amount = _money2(float(amount_match.group(1).replace(",", "")))
        if amount <= 0:
            continue
        desc = rest[: amount_match.start()].strip()
        if not desc:
            continue
        try:
            day = int(day_s)
        except ValueError:
            continue
        if day < 1 or day > 31:
            continue
        iso_date = f"{period_year:04d}-{mon:02d}-{day:02d}"
        if year is not None and int(iso_date[:4]) != year:
            continue
        if month is not None and int(iso_date[5:7]) != month:
            continue
        kind = _parse_line_kind(raw_line, amount_match.group(1))
        seq += 1
        rows.append(
            BcpStatementLine(
                id=f"bcp-{seq}",
                date=iso_date,
                description=desc,
                amount=amount,
                kind=kind,
            )
        )
    if not rows:
        raise ValueError(
            "No se encontraron movimientos en el PDF. Verifica banco (BCP), mes/año y contraseña."
        )
    return rows
