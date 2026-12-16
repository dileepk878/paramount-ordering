"""Guest-facing pages: the menu, placing an order and paying the bill."""
import base64
import json
import zlib
from datetime import timedelta
from urllib.parse import quote, urlencode

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from . import security
from .models import Bill, Item, Line, Order, Settings, Table


def popular_ids():
    rows = (Line.objects.filter(item__available=True, order__created__gte=timezone.now() - timedelta(days=30),
                                order__bill__payment="paid").exclude(order__status="cancelled")
            .values("item").annotate(n=Sum("qty")).order_by("-n", "item")[:8])
    return [r["item"] for r in rows]


def menu_data():
    items = Item.objects.select_related("category").prefetch_related("variants", "groups__options").order_by(
        "category__order", "category_id", "position", "id")
    popular = set(popular_ids())
    return [{
        "id": i.id, "name": i.name, "ml": i.name_ml, "cat": i.category.slug, "catName": i.category.name,
        "catMl": i.category.name_ml, "sub": i.section, "desc": i.description, "veg": i.veg,
        "available": i.available, "special": i.special, "popular": i.id in popular,
        "img": f"/photo/{i.id}/?v={zlib.crc32(i.photo.encode())}" if i.photo else "",
        "variants": [{"id": v.id, "label": v.label, "price": v.price} for v in i.variants.all()],
        "groups": [{"id": g.id, "name": g.name, "multi": g.multiple,
                    "options": [{"id": o.id, "label": o.label, "price": o.price} for o in g.options.all()]}
                   for g in i.groups.all()],
    } for i in items]


def photo(request, pk):
    item = get_object_or_404(Item.objects.exclude(photo=""), pk=pk)
    response = HttpResponse(base64.b64decode(item.photo), content_type="image/jpeg")
    response["Cache-Control"] = "public, max-age=31536000"
    return response


def home(request):
    """View-only menu. Ordering is only possible through a table's QR link."""
    return render(request, "menu.html", {"table": None, "items": menu_data()})


@ensure_csrf_cookie
def table_menu(request, token):
    table = get_object_or_404(Table, token=token, active=True)
    return render(request, "menu.html", {"table": table, "items": menu_data(),
                                         "need_pin": Settings.load().require_pin})


def build_lines(raw):
    """Turn the guest's cart into order lines. Prices always come from the database."""
    if not isinstance(raw, list) or not 1 <= len(raw) <= 30:
        raise ValueError("Your cart is empty or too large.")
    lines = []
    for row in raw:
        item = Item.objects.filter(pk=int(row["item"]), available=True).first()
        if not item:
            raise ValueError("A dish in your cart is no longer available.")
        variant = item.variants.filter(pk=int(row["variant"])).first()
        qty = int(row["qty"])
        if not variant or not 1 <= qty <= 20:
            raise ValueError(f"Please add {item.name} again.")
        wanted = {int(x) for x in row.get("options", [])}
        chosen = []
        for group in item.groups.prefetch_related("options"):
            picked = [o for o in group.options.all() if o.id in wanted]
            if not group.multiple and len(picked) > 1:
                raise ValueError(f"Pick one {group.name} for {item.name}.")
            chosen += picked
        if len(chosen) != len(wanted):
            raise ValueError(f"The choices for {item.name} changed. Please add it again.")
        price = None if variant.price is None else variant.price + sum(o.price for o in chosen)
        notes = [o.label for o in chosen] + [str(row.get("note", "")).strip()[:120]]
        lines.append({"item": item, "name": item.name, "portion": variant.label, "qty": qty, "unit_price": price,
                      "choices": ", ".join(n for n in notes if n)[:400]})
    return lines


def open_bill(table):
    """The table's running bill, created if needed. Call inside a transaction."""
    Table.objects.select_for_update().get(pk=table.pk)  # two phones at one table must share a bill
    bill = Bill.objects.filter(table=table, closed=None).first()
    if not bill:
        s = Settings.load()
        bill = Bill.objects.create(table=table, gst_percent=s.gst_percent, gst_included=s.gst_included)
    return bill


def bill_json(bill):
    t = bill.totals()
    data = {"key": bill.key, "id": bill.pk, "payment": bill.payment, "due": t["due"], "tax": str(t["tax"]),
            "unpriced": t["unpriced"], "open": bill.open,
            "orders": [{"status": o.status, "parcel": o.parcel,
                        "lines": [{"name": l.name, "portion": l.portion, "qty": l.qty,
                                   "price": l.unit_price} for l in o.lines.all()]} for o in bill.orders.all()]}
    if bill.open and settings.UPI_ID and not t["unpriced"] and t["due"]:
        data["upi"] = "upi://pay?" + urlencode({"pa": settings.UPI_ID, "pn": settings.UPI_NAME,
                                                "am": f"{t['due']}.00", "cu": "INR", "tn": f"Bill {bill.pk}"},
                                               quote_via=quote, safe="@")
        data["upiId"] = settings.UPI_ID
    return data


@require_POST
def place_order(request, token):
    table = get_object_or_404(Table, token=token, active=True)
    try:
        body = json.loads(request.body)
        ref = str(body["ref"])[:40]
        existing = Order.objects.filter(client_ref=ref, bill__table=table).first()
        if existing:  # same cart submitted twice
            return JsonResponse(bill_json(existing.bill))
        if Settings.load().require_pin:
            keys = [(f"pin:{table.pk}:{security.client_ip(request)}", 5), (f"pin-table:{table.pk}", 30)]
            if any(security.blocked(k, n) for k, n in keys):
                return JsonResponse({"error": "Too many wrong PINs. Please call a waiter.", "pin": True}, status=429)
            if str(body.get("pin", "")) != security.table_pin(table):
                for key, _ in keys:
                    security.fail(key)
                return JsonResponse({"error": "Enter the table PIN. Your waiter has it.", "pin": True}, status=403)
        recent = Order.objects.filter(bill__table=table, created__gte=timezone.now() - timedelta(minutes=1)).count()
        if recent >= 5:
            return JsonResponse({"error": "Too many orders just now. Please call a waiter."}, status=429)
        lines = build_lines(body["lines"])
        with transaction.atomic():
            bill = open_bill(table)
            order = Order.objects.create(bill=bill, client_ref=ref, parcel=body.get("parcel") is True)
            for line in lines:
                order.lines.create(**line)
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
        return JsonResponse({"error": "The order could not be read."}, status=400)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)
    except IntegrityError:
        return JsonResponse({"error": "Please try again."}, status=409)
    return JsonResponse(bill_json(bill), status=201)


def bill_status(request, key):
    return JsonResponse(bill_json(get_object_or_404(Bill, key=key)))


@require_POST
def claim_paid(request, key):
    bill = get_object_or_404(Bill, key=key, closed=None)
    due = bill.totals()["due"]
    if due:
        Bill.objects.filter(pk=bill.pk, closed=None).update(payment="claimed", claimed_amount=due)
        bill.refresh_from_db()
    return JsonResponse(bill_json(bill))
