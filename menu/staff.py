"""Staff pages: kitchen board, bills, table PINs, reports and dish order."""
import io
import secrets
import json
from datetime import date, timedelta
from functools import wraps

import qrcode
import qrcode.image.svg
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from . import security
from .models import Bill, Item, Line, Order, Settings, Table, Variant
from .views import open_bill


def is_floor(user):
    return user.is_staff or user.groups.filter(name="Waiter").exists()


def allow(test):
    def wrap(view):
        @wraps(view)
        @login_required
        def inner(request, *args, **kwargs):
            if not test(request.user):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return inner
    return wrap


floor = allow(is_floor)                       # waiters and managers
manager = allow(lambda user: user.is_staff)   # managers only


def note(bill, request, what):
    bill.changes.create(user=request.user.get_username(), what=what[:200])


@floor
@ensure_csrf_cookie
def board(request):
    return render(request, "staff/board.html")


@floor
def board_data(request):
    orders = (Order.objects.filter(status__in=["new", "preparing"]).select_related("bill__table")
              .prefetch_related("lines").order_by("created"))
    return JsonResponse({
        "claims": Bill.objects.filter(closed=None, payment="claimed").count(),
        "orders": [{"id": o.pk, "bill": o.bill_id, "status": o.status,
                    "where": str(o.bill.table) if o.bill.table else f"Parcel {o.bill.customer}",
                    "parcel": o.parcel, "time": timezone.localtime(o.created).strftime("%I:%M %p"),
                    "lines": [{"name": l.name, "portion": l.portion, "choices": l.choices, "qty": l.qty}
                              for l in o.lines.all()]} for o in orders if o.lines.all()]})


@floor
@require_POST
def board_update(request, pk):
    order = get_object_or_404(Order.objects.select_related("bill"), pk=pk)
    action = request.POST.get("action")
    if action not in ("preparing", "served", "cancelled") or order.status in ("served", "cancelled"):
        return JsonResponse({"error": "Not possible"}, status=400)
    if action == "cancelled" and not order.bill.open:
        return JsonResponse({"error": "This bill is already closed."}, status=400)
    order.status = action
    order.save(update_fields=["status"])
    if action == "cancelled":
        note(order.bill, request, f"Rejected order {order.pk}")
    return JsonResponse({"ok": True})


@floor
def bills(request):
    open_ = Bill.objects.filter(closed=None).select_related("table").prefetch_related("orders__lines").order_by("created")
    recent = (Bill.objects.filter(closed__gte=timezone.now() - timedelta(hours=24)).select_related("table")
              .prefetch_related("orders__lines").order_by("-closed")[:40])
    return render(request, "staff/bills.html", {"open": [(b, b.totals()) for b in open_],
                                                "recent": [(b, b.totals()) for b in recent]})


@floor
@require_POST
def new_parcel(request):
    s = Settings.load()
    bill = Bill.objects.create(customer=request.POST.get("customer", "").strip()[:60],
                               phone=request.POST.get("phone", "").strip()[:20],
                               gst_percent=s.gst_percent, gst_included=s.gst_included)
    return redirect("bill", pk=bill.pk)


@floor
@require_POST
def table_bill(request):
    """Start (or reopen the view of) a table's bill, for guests who order with the waiter."""
    table = get_object_or_404(Table, pk=request.POST.get("table") or 0, active=True)
    with transaction.atomic():
        bill = open_bill(table)
    return redirect("bill", pk=bill.pk)


def change_bill(request, bill):
    """Apply one staff edit. Returns an error message, or None."""
    post, action = request.POST, request.POST.get("action")
    if not bill.open:
        return "This bill is closed and cannot be changed."
    if action == "add":
        v = Variant.objects.select_related("item").filter(pk=post.get("variant") or 0).first()
        qty = int(post.get("qty") or 0)
        if not v or not 1 <= qty <= 100:
            return "Choose a dish and a quantity from 1 to 100."
        order = Order.objects.create(bill=bill, client_ref=f"staff-{secrets.token_hex(12)}",
                                     parcel=bill.table is None)
        order.lines.create(item=v.item, name=v.item.name, portion=v.label, qty=qty, unit_price=v.price,
                           choices=post.get("note", "").strip()[:400])
        note(bill, request, f"Added {qty} × {v.item.name} ({v.label})")
    elif action in ("update", "remove"):
        line = get_object_or_404(Line, pk=post.get("line") or 0, order__bill=bill)
        if action == "remove":
            note(bill, request, f"Removed {line.qty} × {line.name}")
            line.delete()
        else:
            qty, price = int(post.get("qty") or 0), post.get("price", "").strip()
            price = int(price) if price else None
            if not 1 <= qty <= 100 or (price is not None and not 0 <= price <= 100000):
                return "Check the quantity and price."
            if (qty, price) != (line.qty, line.unit_price):
                note(bill, request, f"{line.name}: qty {line.qty}→{qty}, price {line.unit_price}→{price}")
                line.qty, line.unit_price = qty, price
                line.save()
    elif action == "pay":
        t, method = bill.totals(), post.get("method")
        if t["unpriced"]:
            return "Enter the price of every dish first."
        if not bill.lines() or method not in ("cash", "upi", "card"):
            return "There is nothing to pay, or no payment type chosen."
        if str(t["due"]) != post.get("due"):
            return "The bill changed. Check the new total and try again."
        bill.payment, bill.method, bill.closed = "paid", method, timezone.now()
        bill.save()
        note(bill, request, f"Marked paid ₹{t['due']} by {method}")
    elif action == "void":
        if bill.lines():
            return "Remove the dishes or reject the orders before voiding."
        bill.payment, bill.closed = "void", timezone.now()
        bill.save()
        note(bill, request, "Voided empty bill")
    elif action == "notpaid":
        bill.payment = "unpaid"
        bill.save(update_fields=["payment"])
        note(bill, request, "UPI payment not received")
    else:
        return "Unknown action."


@floor
def bill_page(request, pk):
    error = None
    if request.method == "POST":
        with transaction.atomic():
            bill = get_object_or_404(Bill.objects.select_for_update(), pk=pk)
            try:
                error = change_bill(request, bill)
            except ValueError:
                error = "Please enter whole numbers."
        if not error:
            return redirect("bill", pk=pk)
    bill = get_object_or_404(Bill.objects.select_related("table").prefetch_related("orders__lines"), pk=pk)
    variants = Variant.objects.select_related("item").filter(item__available=True).order_by("item__name", "id")
    return render(request, "staff/bill.html", {"bill": bill, "t": bill.totals(), "variants": variants,
                                               "error": error}, status=400 if error else 200)


@floor
def receipt(request, pk):
    bill = get_object_or_404(Bill.objects.select_related("table").prefetch_related("orders__lines"), pk=pk)
    lines = [(l, None if l.unit_price is None else l.unit_price * l.qty) for l in bill.lines()]
    return render(request, "staff/receipt.html", {"bill": bill, "t": bill.totals(), "lines": lines,
                                                  "gstin": Settings.load().gstin,
                                                  "half": bill.gst_percent / 2})


@floor
def tables(request):
    rows = [(t, security.table_pin(t)) for t in Table.objects.filter(active=True)]
    return render(request, "staff/tables.html", {"rows": rows, "need_pin": Settings.load().require_pin})


def parse_day(text, default):
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return default


@manager
def reports(request):
    today = timezone.localdate()
    start = parse_day(request.GET.get("from"), today - timedelta(days=6))
    end = parse_day(request.GET.get("to"), today)
    paid = (Bill.objects.filter(payment="paid", closed__date__gte=start, closed__date__lte=end)
            .prefetch_related("orders__lines"))
    days, methods, kinds, total, count = {}, {}, {}, 0, 0
    for bill in paid:
        due = bill.totals()["due"]
        day = timezone.localtime(bill.closed).date()
        days[day] = days.get(day, 0) + due
        method = bill.get_method_display() or "Other"
        methods[method] = methods.get(method, 0) + due
        kind = "Dine in" if bill.table_id else "Parcel"
        kinds[kind] = kinds.get(kind, 0) + due
        total, count = total + due, count + 1
    best = (Line.objects.filter(order__bill__in=paid).exclude(order__status="cancelled").values("name")
            .annotate(sold=Sum("qty"), value=Sum(F("qty") * F("unit_price"))).order_by("-sold", "name")[:20])
    return render(request, "staff/reports.html", {
        "start": start, "end": end, "total": total, "count": count, "average": round(total / count) if count else 0,
        "days": sorted(days.items()), "methods": methods.items(), "kinds": kinds.items(), "best": best})


@manager
@ensure_csrf_cookie
def reorder(request):
    if request.method == "POST":
        try:
            ids = [int(x) for x in json.loads(request.body)["ids"]]
        except (ValueError, KeyError, TypeError):
            return JsonResponse({"error": "Bad request"}, status=400)
        items = list(Item.objects.filter(pk__in=ids))
        if not items or len({(i.category_id, i.section) for i in items}) != 1:
            return JsonResponse({"error": "Reorder one section at a time."}, status=400)
        for item in items:
            item.position = ids.index(item.pk)
        Item.objects.bulk_update(items, ["position"])
        return JsonResponse({"ok": True})
    groups = {}
    for item in Item.objects.select_related("category").order_by("category__order", "category_id", "position", "id"):
        groups.setdefault((item.category.name, item.section), []).append(item)
    return render(request, "staff/reorder.html", {"groups": groups.items()})


@floor
def qr_sheet(request):
    codes = []
    for table in Table.objects.filter(active=True):
        url = f"{settings.SITE_URL}/t/{table.token}/"
        out = io.BytesIO()
        qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, border=2).save(out)
        codes.append({"table": table, "url": url, "svg": mark_safe(out.getvalue().decode().split("?>", 1)[-1])})
    return render(request, "qr.html", {"codes": codes})
