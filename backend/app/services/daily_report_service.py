"""End-of-day detailed cafe business summary builder & HTML email dispatcher."""

from __future__ import annotations

import html
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import AuthPrincipal
from app.core.config import Settings, get_settings
from app.database.session import tenant_scoped_session
from app.integrations.telegram_dispatch import (
    format_daily_report_telegram_text,
    is_bot_push_configured,
    resolve_owner_telegram_chat_ids,
    send_telegram_text,
)
from app.models.customers import Customer, CustomerFeedback, LoyaltyTransaction
from app.models.identity import User
from app.models.inventory import InventoryItem
from app.models.operations import Order, OrderItem, Reservation
from app.models.tenant import Organization
from app.models.vision import VisionAlertReview, VisionEvent
from app.models.workforce_equipment import AttendanceRecord, WorkforceShift
from app.schemas.phase7 import (
    DailyCafeReportResponse,
    DailyReportLowStockItem,
    DailyReportTopProduct,
)
from app.services.audit_service import record_audit_event
from app.services.cafe_hours import get_cafe_hours_status
from app.services.email_service import EmailDeliveryStatus, send_custom_html_email


async def build_daily_cafe_report(
    db: AsyncSession,
    org: Organization,
    *,
    report_date: date | None = None,
    recipient_email: str | None = None,
) -> DailyCafeReportResponse:
    """Compile a comprehensive, verified daily operational & financial summary inside RLS."""
    now = datetime.now(UTC)
    hours_st = get_cafe_hours_status(org.opening_hours, org.timezone, now)
    target_date = report_date or hours_st.local_now.date()
    tz = hours_st.local_now.tzinfo or UTC
    day_start = datetime.combine(target_date, time.min, tzinfo=tz).astimezone(UTC)
    day_end = day_start + timedelta(days=1)

    orders = list(
        (
            await db.execute(
                select(Order).where(Order.created_at >= day_start, Order.created_at < day_end)
            )
        )
        .scalars()
        .all()
    )
    active_orders = [o for o in orders if o.status != "cancelled"]
    cancelled_orders = [o for o in orders if o.status == "cancelled"]
    paid_orders = [o for o in active_orders if o.payment_status == "paid"]
    total_rev = sum((Decimal(o.total_amount) for o in paid_orders), Decimal("0.00"))
    avg_ticket = (
        (total_rev / Decimal(len(paid_orders))).quantize(Decimal("0.01"))
        if paid_orders
        else Decimal("0.00")
    )
    qr_orders = sum(1 for o in active_orders if o.source == "qr_menu")
    pos_orders = len(active_orders) - qr_orders

    order_ids = [o.id for o in active_orders]
    top_products: list[DailyReportTopProduct] = []
    if order_ids:
        items = list(
            (await db.execute(select(OrderItem).where(OrderItem.order_id.in_(order_ids))))
            .scalars()
            .all()
        )
        agg: dict[str, tuple[int, Decimal]] = {}
        for it in items:
            prev_q, prev_rev = agg.get(it.product_name_snapshot, (0, Decimal("0.00")))
            agg[it.product_name_snapshot] = (
                prev_q + int(it.quantity),
                prev_rev + Decimal(it.line_total),
            )
        ranked = sorted(agg.items(), key=lambda kv: (kv[1][1], kv[1][0]), reverse=True)[:5]
        top_products = [
            DailyReportTopProduct(name=name, quantity=q, revenue=f"{rev:.2f}")
            for name, (q, rev) in ranked
        ]

    # Reservations
    reservations = list(
        (
            await db.execute(
                select(Reservation).where(
                    Reservation.reserved_for >= day_start,
                    Reservation.reserved_for < day_end,
                )
            )
        )
        .scalars()
        .all()
    )
    res_seated = sum(1 for r in reservations if r.status in {"seated", "completed"})
    res_noshow = sum(1 for r in reservations if r.status == "no_show")
    res_waitlist = sum(1 for r in reservations if r.is_waitlist or r.status == "waitlist")

    # Vision telemetry
    vis_events = list(
        (
            await db.execute(
                select(VisionEvent).where(
                    VisionEvent.captured_at >= day_start,
                    VisionEvent.captured_at < day_end,
                )
            )
        )
        .scalars()
        .all()
    )
    people_in = sum(int(e.people_in or 0) for e in vis_events if e.event_type == "people_count")
    peak_occ = max(
        (int(e.occupancy_count or 0) for e in vis_events if e.event_type == "occupancy_snapshot"),
        default=0,
    )
    waits = [
        int(e.avg_wait_seconds)
        for e in vis_events
        if e.event_type == "counter_eye" and e.avg_wait_seconds is not None
    ]
    avg_wait = round(sum(waits) / len(waits)) if waits else 0
    pending_reviews = len(
        list(
            (
                await db.execute(
                    select(VisionAlertReview.id).where(
                        VisionAlertReview.status == "pending_human_review"
                    )
                )
            )
            .scalars()
            .all()
        )
    )

    # Stock alerts
    inv_items = list(
        (await db.execute(select(InventoryItem).where(InventoryItem.is_active.is_(True))))
        .scalars()
        .all()
    )
    low_items = [
        i for i in inv_items if Decimal(i.current_quantity) <= Decimal(i.min_stock_level)
    ]
    crit_items = [i for i in inv_items if Decimal(i.current_quantity) <= Decimal("0")]
    low_stock_rows = [
        DailyReportLowStockItem(
            name=i.name,
            current_quantity=f"{Decimal(i.current_quantity):.2f}",
            min_stock_level=f"{Decimal(i.min_stock_level):.2f}",
            unit=i.unit,
        )
        for i in low_items[:6]
    ]

    # Workforce shifts & punctuality
    shifts = list(
        (await db.execute(select(WorkforceShift).where(WorkforceShift.shift_date == target_date)))
        .scalars()
        .all()
    )
    att_rows = list(
        (
            await db.execute(
                select(AttendanceRecord).where(
                    AttendanceRecord.clock_in_at >= day_start - timedelta(hours=2),
                    AttendanceRecord.clock_in_at < day_end,
                )
            )
        )
        .scalars()
        .all()
    )
    att_by_emp: dict[uuid.UUID, AttendanceRecord] = {a.employee_profile_id: a for a in att_rows}
    staff_on_time = 0
    staff_late = 0
    for sh in shifts:
        att = att_by_emp.get(sh.employee_profile_id)
        if att is None:
            staff_late += 1
        else:
            sched_dt = datetime.combine(target_date, sh.start_time, tzinfo=tz).astimezone(UTC)
            att_dt = (
                att.clock_in_at
                if att.clock_in_at.tzinfo is not None
                else att.clock_in_at.replace(tzinfo=UTC)
            )
            if (att_dt - sched_dt).total_seconds() > 600:
                staff_late += 1
            else:
                staff_on_time += 1

    # Customers, Loyalty & Feedback
    new_custs = len(
        list(
            (
                await db.execute(
                    select(Customer.id).where(
                        Customer.created_at >= day_start, Customer.created_at < day_end
                    )
                )
            )
            .scalars()
            .all()
        )
    )
    loy_txs = list(
        (
            await db.execute(
                select(LoyaltyTransaction).where(
                    LoyaltyTransaction.created_at >= day_start,
                    LoyaltyTransaction.created_at < day_end,
                    LoyaltyTransaction.points_delta > 0,
                )
            )
        )
        .scalars()
        .all()
    )
    points_awarded = sum(int(tx.points_delta) for tx in loy_txs)

    fb_today = list(
        (
            await db.execute(
                select(CustomerFeedback).where(
                    CustomerFeedback.created_at >= day_start,
                    CustomerFeedback.created_at < day_end,
                )
            )
        )
        .scalars()
        .all()
    )
    avg_rating = (
        f"{sum(f.rating for f in fb_today) / len(fb_today):.2f}" if fb_today else None
    )
    open_complaints = len(
        list(
            (
                await db.execute(
                    select(CustomerFeedback.id).where(
                        CustomerFeedback.status != "resolved",
                        CustomerFeedback.rating <= 2,
                    )
                )
            )
            .scalars()
            .all()
        )
    )

    # Actionable French recommendations
    recs: list[str] = []
    if low_items:
        names = ", ".join(i.name for i in low_items[:3])
        recs.append(
            f"Réapprovisionnement prioritaire : {len(low_items)} article(s) sous le seuil "
            f"minimum ({names}). Préparez vos bons de commande dès l'ouverture."
        )
    if top_products:
        recs.append(
            f"Produit star du jour : {top_products[0].name} ({top_products[0].quantity} ventes · "
            f"{top_products[0].revenue} {org.currency}). Mettez-le en avant sur votre menu QR."
        )
    if staff_late > 0:
        recs.append(
            f"Ponctualité équipe : {staff_late} retard(s) ou pointage(s) manquant(s) aujourd'hui "
            "— faites un point rapide sur les horaires dans /workforce."
        )
    if open_complaints > 0:
        recs.append(
            f"Expérience client : {open_complaints} réclamation(s) ouverte(s) — utilisez "
            "l'assistant de réponse IA dans /customers pour fidéliser ces clients."
        )
    if pending_reviews > 0:
        recs.append(
            f"Contrôle caisse : {pending_reviews} vérification(s) humaine(s) en attente dans "
            "/vision."
        )
    if not recs:
        recs.append(
            "Excellente journée fluide ! Aucune rupture de stock ni anomalie critique détectée."
        )

    prefs = org.business_preferences if isinstance(org.business_preferences, dict) else {}
    raw_logo = prefs.get("logo_data_url")
    logo_url = raw_logo if isinstance(raw_logo, str) and raw_logo.strip() else None

    return DailyCafeReportResponse(
        cafe_name=org.name,
        cafe_city=org.city,
        cafe_logo_url=logo_url,
        report_date=target_date.isoformat(),
        opening_hours_label=hours_st.today_label_fr,
        currency=org.currency,
        total_revenue=f"{total_rev:.2f}",
        orders_count=len(active_orders),
        average_ticket=f"{avg_ticket:.2f}",
        qr_orders_count=qr_orders,
        pos_orders_count=pos_orders,
        cancelled_orders_count=len(cancelled_orders),
        top_products=top_products,
        reservations_total=len(reservations),
        reservations_seated=res_seated,
        reservations_no_show=res_noshow,
        reservations_waitlist=res_waitlist,
        people_entries_today=people_in,
        peak_occupancy=peak_occ,
        avg_counter_wait_seconds=avg_wait,
        pending_till_reviews=pending_reviews,
        low_stock_count=len(low_items),
        critical_stock_count=len(crit_items),
        low_stock_items=low_stock_rows,
        shifts_scheduled=len(shifts),
        staff_on_time=staff_on_time,
        staff_late_or_missing=staff_late,
        new_customers_today=new_custs,
        loyalty_points_awarded=points_awarded,
        reviews_today=len(fb_today),
        average_rating_today=avg_rating,
        open_complaints_count=open_complaints,
        recommendations_fr=recs,
        recipient_email=recipient_email,
    )


def render_daily_report_html(
    report: DailyCafeReportResponse, *, dashboard_url: str
) -> str:
    """Render a luxury mahogany-and-gold executive daily report email."""
    e = html.escape
    top_rows = (
        "".join(
            f"<tr>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #eadfd2;font-size:13px;'>"
            f"{e(p.name)}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #eadfd2;text-align:center;"
            f"font-family:monospace;font-size:13px;'>{p.quantity}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #eadfd2;text-align:right;"
            f"font-family:monospace;font-weight:700;font-size:13px;color:#6E3A1E;'>"
            f"{e(p.revenue)} {e(report.currency)}</td>"
            f"</tr>"
            for p in report.top_products
        )
        or "<tr><td colspan='3' style='padding:10px;font-size:12px;color:#7a6a5e;'>"
        "Aucune vente enregistrée sur cette journée.</td></tr>"
    )

    stock_rows = (
        "".join(
            f"<li style='margin-bottom:4px;font-size:13px;color:#7c2d12;'>"
            f"<strong>{e(s.name)}</strong> : {e(s.current_quantity)} {e(s.unit)} "
            f"(seuil min : {e(s.min_stock_level)} {e(s.unit)})</li>"
            for s in report.low_stock_items
        )
        or "<li style='font-size:13px;color:#2f6846;'>Tous vos stocks sont au-dessus du seuil "
        "minimum.</li>"
    )

    rec_rows = "".join(
        f"<li style='margin-bottom:6px;font-size:13px;line-height:1.5;color:#2b1d14;'>"
        f"{e(r)}</li>"
        for r in report.recommendations_fr
    )

    body_style = (
        "margin:0;padding:24px;background:#f7f1e7;"
        "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;"
        "color:#1f1510;"
    )
    shell_style = (
        "max-width:660px;margin:0 auto;background:#ffffff;"
        "border-radius:20px;overflow:hidden;border:1px solid #e4d5c1;"
    )
    hero_style = (
        "background:linear-gradient(135deg,#231109,#3e2011);"
        "padding:28px 30px;color:#f7f1e7;"
    )
    eyebrow_style = (
        "margin:0;font-size:11px;letter-spacing:2px;"
        "text-transform:uppercase;color:#e5c17b;font-family:monospace;"
    )
    kpi_box = (
        "padding:12px;background:#fcf8f2;"
        "border:1px solid #eadfd2;border-radius:12px;"
    )
    kpi_lbl = "font-size:11px;text-transform:uppercase;color:#7a6a5e;"
    kpi_val = (
        "font-size:24px;font-weight:800;color:#231109;"
        "margin-top:4px;font-family:monospace;"
    )
    green_box = (
        "padding:12px;background:#f8fbf9;"
        "border:1px solid #d5e6dc;border-radius:12px;"
    )
    warm_box = (
        "padding:12px;background:#fcf9f4;"
        "border:1px solid #eadfd2;border-radius:12px;"
    )
    tbl_style = (
        "border-collapse:collapse;margin-bottom:20px;"
        "border:1px solid #eadfd2;border-radius:10px;"
    )
    th_style = (
        "padding:8px 10px;font-size:11px;"
        "text-transform:uppercase;color:#6e5e52;"
    )
    rec_box = (
        "background:#faf4ea;border-left:4px solid #c8924c;"
        "padding:14px 16px;border-radius:10px;margin-bottom:22px;"
    )
    cta_style = (
        "display:inline-block;background:#c8924c;color:#1a0d07;"
        "text-decoration:none;font-weight:700;font-size:13px;"
        "padding:12px 24px;border-radius:999px;"
    )
    avg_rating_str = e(report.average_rating_today or "-")

    return f"""<!DOCTYPE html>
<html lang="fr">
<head><meta charset="utf-8" /><title>Bilan Journalier - {e(report.cafe_name)}</title></head>
<body style="{body_style}">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="{shell_style}">
    <tr>
      <td style="{hero_style}">
        <p style="{eyebrow_style}">
          CAFFÉA · BILAN JOURNALIER EXÉCUTIF
        </p>
        <h1 style="margin:8px 0 4px;font-size:26px;font-weight:700;color:#ffffff;">
          {e(report.cafe_name)}
        </h1>
        <p style="margin:0;font-size:13px;color:#e7dac8;">
          Journée du <strong>{e(report.report_date)}</strong> · {e(report.opening_hours_label)}
        </p>
      </td>
    </tr>
    <tr>
      <td style="padding:24px 28px;">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
               style="margin-bottom:20px;">
          <tr>
            <td width="50%" style="{kpi_box}">
              <div style="{kpi_lbl}">Chiffre d'affaires TTC</div>
              <div style="{kpi_val}">
                {e(report.total_revenue)} {e(report.currency)}
              </div>
              <div style="font-size:12px;color:#6e5e52;margin-top:2px;">
                Panier moyen : {e(report.average_ticket)} {e(report.currency)}
              </div>
            </td>
            <td width="12"></td>
            <td width="50%" style="{kpi_box}">
              <div style="{kpi_lbl}">Commandes traitées</div>
              <div style="{kpi_val}">
                {report.orders_count}
              </div>
              <div style="font-size:12px;color:#6e5e52;margin-top:2px;">
                QR Table : {report.qr_orders_count} · POS Comptoir : {report.pos_orders_count}
              </div>
            </td>
          </tr>
        </table>

        <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
               style="margin-bottom:22px;">
          <tr>
            <td width="50%" style="{green_box}">
              <div style="font-size:11px;text-transform:uppercase;color:#3f6a4f;">
                Affluence &amp; Réservations
              </div>
              <div style="font-size:14px;font-weight:700;color:#1f1510;margin-top:4px;">
                {report.people_entries_today} entrées · Pic : {report.peak_occupancy} pers.
              </div>
              <div style="font-size:12px;color:#4a5e52;margin-top:2px;">
                Réservations : {report.reservations_total} ({report.reservations_seated}
                installées, {report.reservations_no_show} absents)
              </div>
            </td>
            <td width="12"></td>
            <td width="50%" style="{warm_box}">
              <div style="font-size:11px;text-transform:uppercase;color:#8a5b20;">
                Équipe, Fidélité &amp; Avis
              </div>
              <div style="font-size:14px;font-weight:700;color:#1f1510;margin-top:4px;">
                Équipe : {report.staff_on_time}/{report.shifts_scheduled} à l'heure
              </div>
              <div style="font-size:12px;color:#6e5e52;margin-top:2px;">
                +{report.loyalty_points_awarded} pts fidélité · Note : {avg_rating_str}/5
              </div>
            </td>
          </tr>
        </table>

        <h2 style="margin:0 0 8px;font-size:15px;color:#231109;">Top Produits du Jour</h2>
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
               style="{tbl_style}">
          <tr style="background:#f5ede2;">
            <th align="left" style="{th_style}">Produit</th>
            <th align="center" style="{th_style}">Qté</th>
            <th align="right" style="{th_style}">CA</th>
          </tr>
          {top_rows}
        </table>

        <h2 style="margin:0 0 8px;font-size:15px;color:#231109;">
          Stocks à surveiller ({report.low_stock_count})
        </h2>
        <ul style="margin:0 0 20px;padding-left:18px;">{stock_rows}</ul>

        <div style="{rec_box}">
          <h2 style="margin:0 0 8px;font-size:14px;color:#231109;">
            Plan d'action recommandé pour demain
          </h2>
          <ul style="margin:0;padding-left:18px;">{rec_rows}</ul>
        </div>

        <div style="text-align:center;">
          <a href="{e(dashboard_url)}" style="{cta_style}">
            Ouvrir mon tableau de bord CAFFÉA
          </a>
        </div>
      </td>
    </tr>
  </table>
</body>
</html>"""


def render_daily_report_text(report: DailyCafeReportResponse, *, dashboard_url: str) -> str:
    top_lines = "\n".join(
        f"  - {p.name} : {p.quantity} ventes ({p.revenue} {report.currency})"
        for p in report.top_products
    ) or "  - Aucune vente enregistrée"
    rec_lines = "\n".join(f"  * {r}" for r in report.recommendations_fr)
    return (
        f"CAFFÉA - Bilan Journalier de {report.cafe_name} ({report.report_date})\n"
        f"{report.opening_hours_label}\n\n"
        f"- Chiffre d'affaires TTC : {report.total_revenue} {report.currency}\n"
        f"- Commandes : {report.orders_count} (QR : {report.qr_orders_count}, "
        f"POS : {report.pos_orders_count})\n"
        f"- Panier moyen : {report.average_ticket} {report.currency}\n"
        f"- Affluence : {report.people_entries_today} entrées (Pic : {report.peak_occupancy})\n"
        f"- Réservations : {report.reservations_total} ({report.reservations_seated} installées)\n"
        f"- Stocks sous seuil : {report.low_stock_count} "
        f"(critiques : {report.critical_stock_count})\n"
        f"- Équipe : {report.staff_on_time}/{report.shifts_scheduled} à l'heure\n"
        f"- Fidélité : +{report.loyalty_points_awarded} pts · Note moyenne : "
        f"{report.average_rating_today or '-'}/5\n\n"
        f"Top Produits :\n{top_lines}\n\n"
        f"Recommandations :\n{rec_lines}\n\n"
        f"Tableau de bord : {dashboard_url}\n"
    )


async def preview_daily_report(
    principal: AuthPrincipal, *, report_date: date | None = None
) -> DailyCafeReportResponse:
    """Preview today's detailed end-of-day cafe report + rendered HTML."""
    assert principal.organization_id is not None
    settings = get_settings()
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        user = (await db.execute(select(User).where(User.id == principal.user_id))).scalar_one()
        prefs = org.business_preferences if isinstance(org.business_preferences, dict) else {}
        recipient = str(prefs.get("daily_report_email") or user.email)
        report = await build_daily_cafe_report(
            db, org, report_date=report_date, recipient_email=recipient
        )
        dashboard_url = f"{settings.public_app_url.rstrip('/')}/fr/dashboard"
        report.html_preview = render_daily_report_html(report, dashboard_url=dashboard_url)
        return report


async def send_daily_report_for_org(
    db: AsyncSession,
    org: Organization,
    *,
    recipient_email: str,
    actor_user_id: uuid.UUID | None,
    settings: Settings,
    report_date: date | None = None,
    trigger_source: str = "manual",
) -> tuple[DailyCafeReportResponse, EmailDeliveryStatus]:
    """Build and email the detailed daily cafe report, then record audit + idempotency stamp."""
    report = await build_daily_cafe_report(
        db, org, report_date=report_date, recipient_email=recipient_email
    )
    dashboard_url = f"{settings.public_app_url.rstrip('/')}/fr/dashboard"
    html_body = render_daily_report_html(report, dashboard_url=dashboard_url)
    text_body = render_daily_report_text(report, dashboard_url=dashboard_url)
    subject = (
        f"CAFFÉA — Bilan journalier {org.name} ({report.report_date}) · "
        f"{report.total_revenue} {report.currency}"
    )

    delivery_status = await send_custom_html_email(
        settings=settings,
        to_email=recipient_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        locale=org.reporting_language or "fr",
    )
    report.email_delivery_status = delivery_status
    report.html_preview = html_body

    prefs = dict(org.business_preferences or {})
    tg_enabled = bool(prefs.get("daily_report_telegram_enabled", True))
    tg_status = "disabled"
    if tg_enabled:
        if not is_bot_push_configured(settings):
            tg_status = "not_configured"
        else:
            chat_ids = await resolve_owner_telegram_chat_ids(
                db, organization_id=org.id, org_prefs=prefs
            )
            if not chat_ids:
                tg_status = "not_linked"
            else:
                tg_text = format_daily_report_telegram_text(report, dashboard_url=dashboard_url)
                sent_any = False
                for cid in chat_ids:
                    if await send_telegram_text(settings, cid, tg_text):
                        sent_any = True
                tg_status = "sent" if sent_any else "failed"
    report.telegram_delivery_status = tg_status

    prefs["daily_digest_last_sent_date"] = report.report_date
    org.business_preferences = prefs

    await record_audit_event(
        db,
        action="report.daily_email_sent",
        resource_type="organization",
        resource_id=str(org.id),
        organization_id=org.id,
        actor_user_id=actor_user_id,
        details={
            "report_date": report.report_date,
            "trigger_source": trigger_source,
            "delivery_status": delivery_status,
            "telegram_delivery_status": tg_status,
            "orders_count": report.orders_count,
            "total_revenue": report.total_revenue,
        },
    )
    await db.flush()
    return report, delivery_status


async def send_daily_report_now(
    principal: AuthPrincipal, *, report_date: date | None = None
) -> DailyCafeReportResponse:
    """Owner-triggered immediate dispatch of today's detailed cafe report by email."""
    assert principal.organization_id is not None
    settings = get_settings()
    async with tenant_scoped_session(principal.organization_id, user_id=principal.user_id) as db:
        org = (
            await db.execute(
                select(Organization).where(Organization.id == principal.organization_id)
            )
        ).scalar_one()
        user = (await db.execute(select(User).where(User.id == principal.user_id))).scalar_one()
        prefs = org.business_preferences if isinstance(org.business_preferences, dict) else {}
        recipient = str(prefs.get("daily_report_email") or user.email)
        report, _ = await send_daily_report_for_org(
            db,
            org,
            recipient_email=recipient,
            actor_user_id=principal.user_id,
            settings=settings,
            report_date=report_date,
            trigger_source="manual_owner",
        )
        return report
