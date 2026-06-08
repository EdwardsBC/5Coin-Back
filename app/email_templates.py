"""Plantillas HTML de correo (verificación, restablecer contraseña), alineadas con la marca 5Coin."""

from __future__ import annotations

from datetime import date, timedelta
from html import escape
from urllib.parse import urlencode

from app.alerts_preview_data import (
    AlertsPreviewSnapshot,
    format_currency_es_plain,
)

# Paleta cercana al front (indigo/slate).
COLOR_PRIMARY = "#4f46e5"
COLOR_BG_PAGE = "#f1f5f9"
COLOR_CARD = "#ffffff"
COLOR_SLATE_TEXT = "#334155"
COLOR_SLATE_MUTED = "#64748b"


def _brand_header_html(logo_url: str, document_title: str) -> str:
    """Cabecera común: moneda dorada + marca + logo SVG público + lema."""
    safe_logo = escape(logo_url, quote=True)
    doc = escape(document_title, quote=True)
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="X-UA-Compatible" content="IE=edge" />
  <title>{doc}</title>
</head>
<body style="margin:0;padding:0;background:{COLOR_BG_PAGE};font-family:system-ui,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background:{COLOR_BG_PAGE};padding:40px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="max-width:560px;background:{COLOR_CARD};border-radius:24px;overflow:hidden;box-shadow:0 25px 50px -12px rgba(15,23,42,0.12);border:1px solid #e2e8f0;">
          <tr>
            <td style="background:linear-gradient(135deg,{COLOR_PRIMARY} 0%,#6366f1 100%);padding:28px 32px;text-align:center;">
              <table role="presentation" cellspacing="0" cellpadding="0" border="0" align="center" style="margin:0 auto;">
                <tr>
                  <td style="vertical-align:middle;padding-right:14px;">
                    <table role="presentation" cellspacing="0" cellpadding="0" border="0" style="width:52px;height:52px;border-radius:999px;background:linear-gradient(145deg,#ffe082,#ffb300);border:4px solid #c98700;">
                      <tr>
                        <td align="center" valign="middle" style="font-size:24px;font-weight:800;color:#7a4b00;line-height:1;font-family:Arial,sans-serif;height:52px;">5</td>
                      </tr>
                    </table>
                  </td>
                  <td style="vertical-align:middle;text-align:left;">
                    <span style="font-size:28px;font-weight:900;color:#ffffff;letter-spacing:-0.04em;line-height:1;text-shadow:0 1px 3px rgba(0,0,0,0.15);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
                      Coin
                    </span>
                  </td>
                </tr>
              </table>
              <table role="presentation" cellspacing="0" cellpadding="0" border="0" align="center" style="margin:14px auto 0;">
                <tr>
                  <td style="text-align:center;">
                    <img src="{safe_logo}" alt="Logo 5Coin" width="48" height="48" style="display:block;margin:8px auto 0;border-radius:12px;background:#fde68a;box-shadow:0 8px 20px rgba(0,0,0,0.15);" />
                  </td>
                </tr>
              </table>
              <p style="margin:16px 0 0;color:rgba(255,255,255,0.92);font-size:15px;line-height:1.5;font-weight:500;">
                Tus finanzas, más claras
              </p>
            </td>
          </tr>"""


def _email_cta_and_footer_html(
    *,
    cta_label: str,
    safe_href: str,
    raw_link_for_display: str,
    footer_hint: str,
) -> str:
    """Bloque estándar: botón CTA, enlace plano, pie legal."""
    esc_label = escape(cta_label)
    return f"""
          <tr>
            <td style="padding:36px 32px 28px;">
              <table role="presentation" cellspacing="0" cellpadding="0" border="0" align="center" style="margin:0 auto 28px;">
                <tr>
                  <td align="center" style="border-radius:16px;background:{COLOR_PRIMARY};box-shadow:0 10px 15px -3px rgba(79,70,229,0.35);">
                    <a href="{safe_href}" target="_blank" rel="noopener noreferrer"
                       style="display:inline-block;padding:16px 40px;font-size:14px;font-weight:800;color:#ffffff;text-decoration:none;letter-spacing:0.06em;text-transform:uppercase;border-radius:16px;background:{COLOR_PRIMARY};">
                      {esc_label}
                    </a>
                  </td>
                </tr>
              </table>
              <p style="margin:0 0 12px;color:{COLOR_SLATE_MUTED};font-size:13px;line-height:1.5;">
                Si el botón no funciona, copia y pega este enlace en tu navegador:
              </p>
              <p style="margin:0;word-break:break-all;font-size:12px;line-height:1.5;color:{COLOR_PRIMARY};">
                <a href="{safe_href}" style="color:{COLOR_PRIMARY};text-decoration:underline;font-weight:600;">{escape(raw_link_for_display)}</a>
              </p>
              <p style="margin:28px 0 0;padding-top:24px;border-top:1px solid #f1f5f9;color:#94a3b8;font-size:12px;line-height:1.5;">
                {footer_hint}
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def verification_logo_url(frontend_origin: str) -> str:
    """Misma marca que el front (`public/favicon-5coin.svg`). URL absoluta pública."""
    return f"{frontend_origin.rstrip('/')}/favicon-5coin.svg"


def verification_verify_link(frontend_origin: str, token: str) -> str:
    base = frontend_origin.rstrip("/")
    return f"{base}/verify-email?{urlencode({'token': token})}"


def password_reset_link(frontend_origin: str, token: str) -> str:
    base = frontend_origin.rstrip("/")
    return f"{base}/reset-password?{urlencode({'token': token})}"


def build_verification_email_html(*, verify_link: str, logo_url: str, validity_hours: int) -> str:
    safe_href = escape(verify_link, quote=True)
    h = validity_hours

    inner = f"""
          <tr>
            <td style="padding:36px 32px 24px;">
              <p style="margin:0 0 8px;color:{COLOR_SLATE_TEXT};font-size:18px;font-weight:700;">
                ¡Bienvenido!
              </p>
              <p style="margin:0;color:{COLOR_SLATE_MUTED};font-size:15px;line-height:1.6;">
                Estás a un paso de activar tu cuenta. Pulsa el botón para verificar tu correo y entrar automáticamente a la aplicación (enlace válido <strong>{h} horas</strong>).
              </p>
            </td>
          </tr>
"""
    footer = (
        '<span style="color:#64748b;">Si no registraste esta cuenta en 5Coin, ignora este mensaje.</span>'
    )
    return (
        _brand_header_html(logo_url, "Verifica tu correo — 5Coin")
        + inner
        + _email_cta_and_footer_html(
            cta_label="Ingresar",
            safe_href=safe_href,
            raw_link_for_display=verify_link,
            footer_hint=footer,
        )
    )


def build_verification_email_plain(*, verify_link: str, validity_hours: int) -> str:
    h = validity_hours
    return (
        f"Hola,\n\n"
        f"Bienvenido a 5Coin.\n\n"
        f"Para activar tu cuenta y entrar automáticamente tras verificar tu correo, abre este enlace "
        f"(válido {h} horas):\n\n"
        f"{verify_link}\n\n"
        f"Si no creaste esta cuenta, ignora este mensaje.\n"
    )


def build_verification_email(*, frontend_origin: str, token: str, validity_hours: int) -> tuple[str, str]:
    link = verification_verify_link(frontend_origin, token)
    logo = verification_logo_url(frontend_origin)
    plain = build_verification_email_plain(verify_link=link, validity_hours=validity_hours)
    html = build_verification_email_html(verify_link=link, logo_url=logo, validity_hours=validity_hours)
    return plain, html


def build_password_reset_email_html(*, reset_link: str, logo_url: str, validity_hours: int) -> str:
    safe_href = escape(reset_link, quote=True)
    h = validity_hours
    inner = f"""
          <tr>
            <td style="padding:36px 32px 24px;">
              <p style="margin:0 0 8px;color:{COLOR_SLATE_TEXT};font-size:18px;font-weight:700;">
                Restablecer contraseña
              </p>
              <p style="margin:0;color:{COLOR_SLATE_MUTED};font-size:15px;line-height:1.6;">
                Hemos recibido una solicitud para crear una nueva contraseña en <strong style="color:{COLOR_SLATE_TEXT};">5Coin</strong>.
                Este enlace es válido durante <strong>{h} horas</strong>; si caduca, puedes solicitar otro desde la app.
              </p>
            </td>
          </tr>
"""
    footer = (
        '<span style="color:#64748b;">Si no solicitaste restablecer la contraseña, puedes ignorar este correo '
        'y tu cuenta seguirá igual.</span>'
    )
    return (
        _brand_header_html(logo_url, "Restablecer contraseña — 5Coin")
        + inner
        + _email_cta_and_footer_html(
            cta_label="Restablecer contraseña",
            safe_href=safe_href,
            raw_link_for_display=reset_link,
            footer_hint=footer,
        )
    )


def build_password_reset_email_plain(*, reset_link: str, validity_hours: int) -> str:
    h = validity_hours
    return (
        f"Hola,\n\n"
        f"Para restablecer tu contraseña en 5Coin, abre este enlace (válido {h} horas):\n\n"
        f"{reset_link}\n\n"
        f"Si no solicitaste el cambio, ignora este mensaje.\n"
    )


def build_password_reset_email(*, frontend_origin: str, token: str, validity_hours: int) -> tuple[str, str]:
    link = password_reset_link(frontend_origin, token)
    logo = verification_logo_url(frontend_origin)
    plain = build_password_reset_email_plain(reset_link=link, validity_hours=validity_hours)
    html = build_password_reset_email_html(reset_link=link, logo_url=logo, validity_hours=validity_hours)
    return plain, html


def _brand_shell_close_html() -> str:
    return """
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _alert_preview_card_html(*, title: str, accent: str, inner_html: str) -> str:
    title_esc = escape(title)
    return f"""
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin-bottom:14px;border-radius:16px;border:1px solid #e2e8f0;overflow:hidden;">
                <tr>
                  <td style="padding:16px 18px;background:#f8fafc;border-left:5px solid {accent};">
                    <p style="margin:0;color:{accent};font-size:11px;font-weight:900;letter-spacing:0.08em;text-transform:uppercase;">{title_esc}</p>
                    {inner_html}
                  </td>
                </tr>
              </table>"""


_MONTHS_ES = ("ene.", "feb.", "mar.", "abr.", "may.", "jun.", "jul.", "ago.", "sep.", "oct.", "nov.", "dic.")


def _iso_display_plain(iso: str) -> str:
    parts = (iso or "").strip()[:10].split("-")
    if len(parts) != 3:
        return iso
    try:
        y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
        lbl = _MONTHS_ES[m - 1] if 1 <= m <= 12 else parts[1]
        return f"{d} {lbl} {y}"
    except (ValueError, IndexError):
        return iso


def _escape_iso_cell(iso: str) -> str:
    return escape(_iso_display_plain(iso))


def _days_until_due_caption(days: int | None) -> str:
    if days is None:
        return "fecha no válida"
    if days > 1:
        return f"faltan {days} días"
    if days == 1:
        return "falta 1 día (mañana)"
    if days == 0:
        return "vence hoy"
    return f"vencido (hace {abs(days)} días)"


def _payments_block_html(snapshot: AlertsPreviewSnapshot, payment_days_before: int) -> str:
    cfg = (
        f"Tu configuración envía este tipo de alerta <strong style=\"color:{COLOR_SLATE_TEXT}\">{payment_days_before} día(s) antes</strong> "
        "de la fecha de vencimiento que figura abajo para cada pago activo."
    )
    if not snapshot.payments:
        return f"""
              <p style="margin:10px 0 0;line-height:1.55;color:{COLOR_SLATE_MUTED};font-size:14px;">{cfg}</p>
              <p style="margin:8px 0 0;line-height:1.5;color:{COLOR_SLATE_MUTED};font-size:13px;"><em>No hay pagos activos en el planificador.</em></p>"""

    rows_inner = "".join(
        f"""
                      <tr>
                        <td style="padding:8px 6px;font-size:12px;font-weight:700;color:{COLOR_SLATE_TEXT};border-bottom:1px solid #e2e8f0;">
                          {escape(r.title)}
                        </td>
                        <td style="padding:8px 6px;font-size:12px;color:{COLOR_SLATE_MUTED};border-bottom:1px solid #e2e8f0;">{_escape_iso_cell(r.due_date)}</td>
                        <td style="padding:8px 6px;font-size:12px;color:{COLOR_SLATE_MUTED};border-bottom:1px solid #e2e8f0;">{escape(_days_until_due_caption(r.days_until_due))}</td>
                        <td align="right" style="padding:8px 6px;font-size:12px;font-weight:800;color:{COLOR_SLATE_TEXT};border-bottom:1px solid #e2e8f0;">
                          {escape(format_currency_es_plain(r.amount))}
                        </td>
                        <td style="padding:8px 6px;font-size:11px;font-weight:700;color:{COLOR_SLATE_MUTED};border-bottom:1px solid #e2e8f0;">{escape(r.status_label)}</td>
                      </tr>"""
        for r in snapshot.payments
    )
    return f"""
              <p style="margin:10px 0 0;line-height:1.55;color:{COLOR_SLATE_MUTED};font-size:13px;">{cfg}</p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-top:12px;border-collapse:collapse;">
                <tr>
                  <th align="left" style="padding:6px;border-bottom:2px solid #cbd5e1;font-size:10px;font-weight:900;color:{COLOR_SLATE_TEXT};letter-spacing:0.06em;text-transform:uppercase;">Pago</th>
                  <th align="left" style="padding:6px;border-bottom:2px solid #cbd5e1;font-size:10px;font-weight:900;color:{COLOR_SLATE_TEXT};letter-spacing:0.06em;text-transform:uppercase;">Vence</th>
                  <th align="left" style="padding:6px;border-bottom:2px solid #cbd5e1;font-size:10px;font-weight:900;color:{COLOR_SLATE_TEXT};letter-spacing:0.06em;text-transform:uppercase;">Plazo</th>
                  <th align="right" style="padding:6px;border-bottom:2px solid #cbd5e1;font-size:10px;font-weight:900;color:{COLOR_SLATE_TEXT};letter-spacing:0.06em;text-transform:uppercase;">Monto</th>
                  <th align="left" style="padding:6px;border-bottom:2px solid #cbd5e1;font-size:10px;font-weight:900;color:{COLOR_SLATE_TEXT};letter-spacing:0.06em;text-transform:uppercase;">Estado</th>
                </tr>
                {rows_inner}
              </table>"""


def _days_until_pay_caption(days: int | None) -> str:
    if days is None:
        return "sin proyección"
    if days > 1:
        return f"faltan {days} días hasta esa fecha"
    if days == 1:
        return "falta 1 día"
    if days == 0:
        return "fecha estimada: hoy"
    return f"fecha estimada hace {-days} día(s)"


def _salaries_block_html(snapshot: AlertsPreviewSnapshot, salary_days_before: int) -> str:
    cfg = (
        f"Tu configuración indica recordar <strong style=\"color:{COLOR_SLATE_TEXT}\">{salary_days_before} día(s) antes</strong> "
        "de cada fecha estimada de cobro (la siguiente fila muestra ese día «de aviso»)."
    )
    if not snapshot.salaries:
        return f"""
              <p style="margin:10px 0 0;line-height:1.55;color:{COLOR_SLATE_MUTED};font-size:14px;">{cfg}</p>
              <p style="margin:8px 0 0;line-height:1.5;color:{COLOR_SLATE_MUTED};font-size:13px;"><em>No tienes perfiles de sueldo en el planificador.</em></p>"""

    blocks = []
    for r in snapshot.salaries:
        reminder_iso = ""
        if r.next_date_iso:
            try:
                y, mo, dd = [int(x) for x in r.next_date_iso[:10].split("-")]
                reminder_d = date(y, mo, dd) - timedelta(days=salary_days_before)
                reminder_iso = reminder_d.isoformat()
            except (ValueError, TypeError, IndexError):
                reminder_iso = ""

        if r.next_date_iso:
            cap_plain = (
                f"Siguiente cobro estimado: {_iso_display_plain(r.next_date_iso)} "
                f"({_days_until_pay_caption(r.days_until_pay)}); "
                f"día configurado para el aviso (~{salary_days_before} d antes): {_iso_display_plain(reminder_iso) if reminder_iso else '—'}."
            )
        else:
            cap_plain = "No pudimos proyectar fecha (completa día de cobro, ciclo y si aplica la última fecha de cobro)."
        blocks.append(
            f"""
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom:10px;border-radius:10px;background:#ffffff;border:1px solid #e2e8f0;">
                <tr>
                  <td style="padding:10px 12px;">
                    <p style="margin:0;font-size:13px;font-weight:800;color:{COLOR_SLATE_TEXT};">{escape(r.name)}</p>
                    <p style="margin:6px 0 0;font-size:12px;line-height:1.5;color:{COLOR_SLATE_MUTED};">{escape(f"Neto: {format_currency_es_plain(r.net_amount)} · Ciclo: {r.cycle_label}")}</p>
                    <p style="margin:6px 0 0;font-size:12px;line-height:1.55;color:{COLOR_SLATE_MUTED};">{escape(cap_plain)}</p>
                  </td>
                </tr>
              </table>"""
        )
    head = f'<p style="margin:10px 0 0;line-height:1.55;color:{COLOR_SLATE_MUTED};font-size:13px;">{cfg}</p>'
    return head + "".join(blocks)


def _budget_block_html(snapshot: AlertsPreviewSnapshot) -> str:
    b = snapshot.budget
    head = (
        "<p style=\"margin:10px 0 0;line-height:1.55;color:#64748b;font-size:13px;\">"
        f"Vista rápida con tus movimientos del <strong style=\"color:{COLOR_SLATE_TEXT};\">mes calendario actual</strong>.</p>"
    )

    if b.monthly_income_ref <= 0.009:
        return (
            head
            + """
              <p style="margin:10px 0 0;line-height:1.55;color:#64748b;font-size:13px;">
                Aún no hay un <strong>ingreso mensual de referencia</strong> claro en tu presupuesto (o está en cero).
                Los avisos de límite se basan porcentualmente cuando exista ese valor.
              </p>"""
        )

    income_lbl = escape(format_currency_es_plain(b.monthly_income_ref))
    exp_lbl = escape(format_currency_es_plain(b.month_expenses_total))
    util_esc = escape(f"{b.utilization_pct}%" if b.utilization_pct is not None else "—")
    thr = int(b.threshold_pct)

    if b.points_to_threshold_pct is None:
        margin_esc = escape("")
    elif b.points_to_threshold_pct <= 0:
        margin_esc = escape(
            " Con tus números actuales ya alcanzaste o superaste el umbral habitual para este tipo de alerta.",
        )
    else:
        margin_esc = escape(
            f" Aún quedan aproximadamente {round(b.points_to_threshold_pct, 1)} puntos porcentuales antes de ese umbral ({thr}% sobre el referencia).",
        )

    body = f"""
              <ul style="margin:10px 0 0;padding-left:18px;color:{COLOR_SLATE_MUTED};font-size:13px;line-height:1.6;">
                <li>Ingreso de referencia (presupuesto): <strong style="color:{COLOR_SLATE_TEXT};">{income_lbl}</strong></li>
                <li>Gastos del mes actual (acumulado): <strong style="color:{COLOR_SLATE_TEXT};">{exp_lbl}</strong></li>
                <li>Uso sobre el referencia: <strong style="color:{COLOR_SLATE_TEXT};">{util_esc}</strong></li>
                <li>Umbral configurado para el aviso: <strong style="color:{COLOR_SLATE_TEXT};">{escape(str(thr))}%</strong>{margin_esc}</li>
              </ul>"""

    return head + body


def _ant_block_html(snapshot: AlertsPreviewSnapshot, ant_expense_alert: bool) -> str:
    a = snapshot.ant
    estado = escape("Activado" if ant_expense_alert else "Desactivado")
    head = f'<p style="margin:10px 0 0;line-height:1.55;color:#64748b;font-size:13px;">Estado en tu cuenta: <strong style="color:{COLOR_SLATE_TEXT};">{estado}</strong>.</p>'

    cnt = escape(str(a.count_month))
    tot = escape(format_currency_es_plain(a.total_month))
    sub = (
        f'<p style="margin:8px 0 0;color:{COLOR_SLATE_MUTED};font-size:13px;">'
        f"Este mes: <strong style=\"color:{COLOR_SLATE_TEXT};\">{cnt}</strong> gasto(s) hormiga registrado(s); "
        f"total <strong style=\"color:{COLOR_SLATE_TEXT};\">{tot}</strong>.</p>"
    )

    if not a.recent:
        return head + sub + f'<p style="margin:6px 0 0;color:{COLOR_SLATE_MUTED};font-size:13px;"><em>No hay hormiga en este mes para listar.</em></p>'

    items = "".join(
        f'<li style="margin:6px 0;font-size:12px;line-height:1.45;"><span style="font-weight:700;color:{COLOR_SLATE_TEXT};">{escape(c)}</span> — {escape(format_currency_es_plain(am))}</li>'
        for c, am in a.recent
    )
    return head + sub + "<p style=\"margin:10px 0 6px;color:#475569;font-size:11px;font-weight:900;text-transform:uppercase;letter-spacing:0.06em;\">Ejemplos recientes</p><ul style=\"margin:0;padding-left:18px;color:#475569;font-size:12px;line-height:1.5;\">" + items + "</ul>"


def _format_days_before_es(n: int) -> str:
    if n <= 0:
        return "0 días (mismo día de referencia)"
    if n == 1:
        return "1 día antes"
    return f"{n} días antes"


def build_alerts_preview_email_plain(
    *,
    user_name: str,
    snapshot: AlertsPreviewSnapshot,
    payment_days_before: int,
    salary_days_before: int,
    budget_threshold: int,
    ant_expense_alert: bool,
) -> str:
    greeting = user_name.strip() if user_name and user_name.strip() else ""
    lines = [
        f"Hola{f', {greeting}' if greeting else ''},",
        "",
        "Este es un correo de prueba que combina tus ajustes de alertas y un extracto REAL de tus datos en 5Coin.",
        "",
        f"━━ Aviso de Pagos (config: {_format_days_before_es(payment_days_before)} antes del vencimiento) ━━",
    ]
    if not snapshot.payments:
        lines.append("(No tienes pagos activos listados para recordatorios.)")
    else:
        for r in snapshot.payments:
            lines.append(
                f" • {r.title} | vence {r.due_date} | {_days_until_due_caption(r.days_until_due)} | "
                f"{format_currency_es_plain(r.amount)} | {r.status_label}"
            )

    lines += [
        "",
        f"━━ Aviso antes de nómina (config: {_format_days_before_es(salary_days_before)} antes) ━━",
    ]
    if not snapshot.salaries:
        lines.append("(Sin perfiles de sueldo.)")
    else:
        for s in snapshot.salaries:
            if s.next_date_iso:
                reminder_iso = ""
                try:
                    y, mo, dd = [int(x) for x in s.next_date_iso[:10].split("-")]
                    rd = date(y, mo, dd) - timedelta(days=salary_days_before)
                    reminder_iso = rd.isoformat()
                except (ValueError, TypeError, IndexError):
                    reminder_iso = ""
                lines.append(
                    f" • {s.name} | neto {format_currency_es_plain(s.net_amount)} | ciclo {s.cycle_label} | "
                    f"próxima fecha estimada {s.next_date_iso} ({_days_until_pay_caption(s.days_until_pay)}) | "
                    f"aviso ≈ día {reminder_iso or '—'}"
                )
            else:
                lines.append(f" • {s.name} | neto {format_currency_es_plain(s.net_amount)} | sin fecha proyectada")

    lines += ["", "━━ Límite de presupuesto ━━"]
    bd = snapshot.budget
    if bd.monthly_income_ref <= 0.009:
        lines.append("Referencia de ingreso mensual no disponible o en cero; no se puede calcular el % sobre referencia.")
    else:
        lines.append(f"Referencia: {format_currency_es_plain(bd.monthly_income_ref)}")
        lines.append(f"Gastos del mes actual: {format_currency_es_plain(bd.month_expenses_total)}")
        if bd.utilization_pct is not None:
            lines.append(f"Uso respecto al referencia: {bd.utilization_pct}% · Umbral de aviso configurado: {budget_threshold}%")
            if bd.points_to_threshold_pct is not None:
                if bd.points_to_threshold_pct <= 0:
                    lines.append("Interpretación rápida: ya estás en o por encima del umbral habitual.")
                else:
                    lines.append(
                        f"Todavía quedan ~{round(bd.points_to_threshold_pct, 1)} puntos porcentuales antes de ese umbral."
                    )

    lines += [
        "",
        "━━ Gastos hormiga ━━",
        f"Alerta {'activada' if ant_expense_alert else 'desactivada'} en tu cuenta.",
        f"Este mes: {snapshot.ant.count_month} movimiento(s); total {format_currency_es_plain(snapshot.ant.total_month)}.",
    ]
    for desc, amt in snapshot.ant.recent:
        lines.append(f" • {desc} — {format_currency_es_plain(amt)}")
    lines += ["", "Correo de prueba generado desde Configuración. No respondas a este mensaje."]
    return "\n".join(lines)


def build_alerts_preview_email_html(
    *,
    logo_url: str,
    app_url: str,
    user_name: str,
    snapshot: AlertsPreviewSnapshot,
    payment_days_before: int,
    salary_days_before: int,
    ant_expense_alert: bool,
) -> str:
    greet = escape(user_name.strip() or "allí")
    safe_app = escape(app_url.rstrip("/"), quote=True)
    display_url = escape(app_url.rstrip("/"))

    cards = "".join(
        [
            _alert_preview_card_html(
                title="Aviso de Pagos",
                accent=COLOR_PRIMARY,
                inner_html=_payments_block_html(snapshot, payment_days_before),
            ),
            _alert_preview_card_html(
                title="Aviso antes de nómina",
                accent="#7c3aed",
                inner_html=_salaries_block_html(snapshot, salary_days_before),
            ),
            _alert_preview_card_html(
                title="Límite de Presupuesto",
                accent="#e11d48",
                inner_html=_budget_block_html(snapshot),
            ),
            _alert_preview_card_html(
                title="Control de Gastos Hormiga",
                accent="#d97706",
                inner_html=_ant_block_html(snapshot, ant_expense_alert),
            ),
        ]
    )

    intro = f"""
          <tr>
            <td style="padding:32px 32px 16px;">
              <p style="margin:0 0 12px;color:{COLOR_SLATE_TEXT};font-size:18px;font-weight:800;">
                Correo de prueba — tus alertas
              </p>
              <p style="margin:0;color:{COLOR_SLATE_MUTED};font-size:15px;line-height:1.6;">
                Hola <strong style="color:{COLOR_SLATE_TEXT};">{greet}</strong>, combinamos tu <strong>configuración de alertas</strong> con <strong>cifras tomadas en este momento</strong> de tus pagos planificados, sueldos (estimados), gastos del mes y movimientos hormiga.
              </p>
            </td>
          </tr>
          <tr>
            <td style="padding:0 28px 8px;">
{cards}
            </td>
          </tr>
          <tr>
            <td style="padding:8px 32px 28px;text-align:center;">
              <table role="presentation" cellspacing="0" cellpadding="0" border="0" align="center">
                <tr>
                  <td align="center" style="border-radius:14px;background:{COLOR_PRIMARY};">
                    <a href="{safe_app}" target="_blank" rel="noopener noreferrer"
                       style="display:inline-block;padding:14px 32px;font-size:13px;font-weight:800;color:#ffffff;text-decoration:none;letter-spacing:0.06em;text-transform:uppercase;border-radius:14px;">
                      Abrir 5Coin
                    </a>
                  </td>
                </tr>
              </table>
              <p style="margin:20px 0 0;font-size:11px;line-height:1.5;color:#94a3b8;">
                Si no puedes usar el botón, entra desde: <a href="{safe_app}" style="color:{COLOR_PRIMARY};font-weight:700;">{display_url}</a>
              </p>
              <p style="margin:16px 0 0;padding-top:18px;border-top:1px solid #f1f5f9;font-size:11px;line-height:1.5;color:#94a3b8;">
                Mensaje generado desde tu cuenta solo para comprobar el diseño. No respondas.
              </p>
            </td>
          </tr>"""

    return _brand_header_html(logo_url, "Prueba de alertas — 5Coin") + intro + _brand_shell_close_html()


def build_alerts_preview_email(
    *,
    frontend_origin: str,
    user_name: str,
    snapshot: AlertsPreviewSnapshot,
    payment_days_before: int,
    salary_days_before: int,
    budget_threshold: int,
    ant_expense_alert: bool,
) -> tuple[str, str]:
    logo = verification_logo_url(frontend_origin)
    app = frontend_origin.rstrip("/")
    plain = build_alerts_preview_email_plain(
        user_name=user_name,
        snapshot=snapshot,
        payment_days_before=payment_days_before,
        salary_days_before=salary_days_before,
        budget_threshold=budget_threshold,
        ant_expense_alert=ant_expense_alert,
    )
    html = build_alerts_preview_email_html(
        logo_url=logo,
        app_url=app,
        user_name=user_name,
        snapshot=snapshot,
        payment_days_before=payment_days_before,
        salary_days_before=salary_days_before,
        ant_expense_alert=ant_expense_alert,
    )
    return plain, html
