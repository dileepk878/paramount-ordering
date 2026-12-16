import base64
import io
import json
import zlib
from datetime import timedelta
from urllib.parse import quote, urlencode

import qrcode
import qrcode.image.svg
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from .models import Item, Order, Table


def menu_data():
    items = Item.objects.select_related("category").prefetch_related("variants", "groups__options")
    return [{
        "id": i.id, "name": i.name, "cat": i.category.slug, "catName": i.category.name, "sub": i.section,
        "desc": i.description, "veg": i.veg, "available": i.available, "img": f"/photo/{i.id}/?v={zlib.crc32(i.photo.encode())}" if i.photo else "",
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
    return render(request, "menu.html", {"table": table, "items": menu_data(), "upi": bool(settings.UPI_ID)})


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
        lines.append({"name": item.name, "portion": variant.label, "qty": qty, "unit_price": price,
                      "choices": ", ".join(n for n in notes if n)[:400]})
    return lines


def order_json(o):
    data = {"id": o.pk, "key": o.key, "table": o.table.number, "status": o.status, "method": o.method,
            "payment": o.payment, "total": o.total, "unpriced": o.unpriced,
            "time": timezone.localtime(o.created).strftime("%I:%M %p"),
            "lines": [{"name": l.name, "portion": l.portion, "choices": l.choices, "qty": l.qty,
                       "price": l.unit_price} for l in o.lines.all()]}
    if o.method == "upi" and o.payment != "paid" and settings.UPI_ID and not o.unpriced and o.status != "cancelled":
        data["upi"] = "upi://pay?" + urlencode({"pa": settings.UPI_ID, "pn": settings.UPI_NAME,
                                                "am": f"{o.total}.00", "cu": "INR",
                                                "tn": f"Table {o.table.number} order {o.pk}"}, quote_via=quote, safe="@")
        data["upiId"] = settings.UPI_ID
    return data


@require_POST
def place_order(request, token):
    table = get_object_or_404(Table, token=token, active=True)
    try:
        body = json.loads(request.body)
        ref = str(body["ref"])[:40]
        method = "upi" if body.get("method") == "upi" and settings.UPI_ID else "counter"
        existing = Order.objects.filter(client_ref=ref, table=table).first()
        if existing:  # same cart submitted twice
            return JsonResponse(order_json(existing))
        recent = Order.objects.filter(table=table, created__gte=timezone.now() - timedelta(minutes=1)).count()
        if recent >= 5:
            return JsonResponse({"error": "Too many orders just now. Please call a waiter."}, status=429)
        lines = build_lines(body["lines"])
        with transaction.atomic():
            order = Order.objects.create(
                table=table, client_ref=ref, method=method,
                total=sum((l["unit_price"] or 0) * l["qty"] for l in lines),
                unpriced=any(l["unit_price"] is None for l in lines))
            for line in lines:
                order.lines.create(**line)
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
        return JsonResponse({"error": "The order could not be read."}, status=400)
    except ValueError as e:
        return JsonResponse({"error": str(e)}, status=400)
    except IntegrityError:
        return JsonResponse({"error": "Please try again."}, status=409)
    return JsonResponse(order_json(order), status=201)


def order_status(request, key):
    return JsonResponse(order_json(get_object_or_404(Order, key=key)))


@require_POST
def claim_paid(request, key):
    order = get_object_or_404(Order, key=key, method="upi")
    Order.objects.filter(pk=order.pk, payment="unpaid").update(payment="claimed")
    order.refresh_from_db()
    return JsonResponse(order_json(order))


@staff_member_required
@ensure_csrf_cookie
def board(request):
    return render(request, "board.html")


@staff_member_required
def board_data(request):
    """Orders still needing work: not yet served, or served but not paid."""
    orders = (Order.objects.exclude(status="cancelled").exclude(status="served", payment="paid")
              .select_related("table").prefetch_related("lines").order_by("created"))
    return JsonResponse({"orders": [order_json(o) for o in orders]})


@staff_member_required
@require_POST
def board_update(request, pk):
    order = get_object_or_404(Order, pk=pk)
    action = request.POST.get("action")
    if action in ("preparing", "served", "cancelled"):
        order.status = action
    elif action == "paid":
        order.payment = "paid"
    else:
        return JsonResponse({"error": "Unknown action"}, status=400)
    order.save()
    return JsonResponse(order_json(order))


@staff_member_required
def qr_sheet(request):
    codes = []
    for table in Table.objects.filter(active=True):
        url = f"{settings.SITE_URL}/t/{table.token}/"
        out = io.BytesIO()
        qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, border=2).save(out)
        svg = out.getvalue().decode().split("?>", 1)[-1]
        codes.append({"table": table, "url": url, "svg": mark_safe(svg)})
    return render(request, "qr.html", {"codes": codes})
