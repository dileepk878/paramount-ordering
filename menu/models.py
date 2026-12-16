import secrets
from decimal import ROUND_HALF_UP, Decimal

from django.db import models


def make_token():
    return secrets.token_urlsafe(8)


class Category(models.Model):
    name = models.CharField(max_length=60)
    name_ml = models.CharField("Malayalam name", max_length=80, blank=True)
    slug = models.SlugField(unique=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class CustomizationGroup(models.Model):
    name = models.CharField(max_length=60)
    multiple = models.BooleanField("guest can pick several", default=False)

    def __str__(self):
        return self.name


class Option(models.Model):
    group = models.ForeignKey(CustomizationGroup, models.CASCADE, related_name="options")
    label = models.CharField(max_length=60)
    price = models.PositiveIntegerField("extra ₹", default=0)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.label


class Item(models.Model):
    category = models.ForeignKey(Category, models.CASCADE, related_name="items")
    section = models.CharField(max_length=60)
    name = models.CharField(max_length=100)
    name_ml = models.CharField("Malayalam name", max_length=150, blank=True)
    description = models.CharField(max_length=200, blank=True)
    veg = models.BooleanField(default=False)
    available = models.BooleanField(default=True)
    special = models.BooleanField("today's special", default=False)
    position = models.PositiveIntegerField(default=0, editable=False)
    price_checked = models.BooleanField(default=False)
    photo = models.TextField(blank=True, editable=False)  # base64 JPEG, so no file storage is needed
    groups = models.ManyToManyField(CustomizationGroup, blank=True)

    class Meta:
        ordering = ["category", "position", "id"]

    def __str__(self):
        return self.name


class Variant(models.Model):
    item = models.ForeignKey(Item, models.CASCADE, related_name="variants")
    label = models.CharField(max_length=30, default="Regular")
    price = models.PositiveIntegerField("price ₹", null=True, blank=True, help_text="Blank = as per size")

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.item} ({self.label})"


class Table(models.Model):
    number = models.PositiveIntegerField(unique=True)
    token = models.CharField(max_length=20, unique=True, default=make_token)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["number"]

    def __str__(self):
        return f"Table {self.number}"


class Settings(models.Model):
    """One row: choices the owner can change without touching code."""
    require_pin = models.BooleanField("guests need the table PIN to order", default=True)
    gst_percent = models.DecimalField("GST %", max_digits=4, decimal_places=2, default=0,
                                      help_text="0 hides GST. Ask your accountant for the right rate.")
    gst_included = models.BooleanField("menu prices already include GST", default=True)
    gstin = models.CharField("GSTIN", max_length=20, blank=True)

    class Meta:
        verbose_name_plural = "settings"

    def __str__(self):
        return "Restaurant settings"

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]


class Bill(models.Model):
    """Everything one party owes. A table has at most one open bill; parcels get their own."""
    PAYMENT = [("unpaid", "Unpaid"), ("claimed", "Guest says paid"), ("paid", "Paid"), ("void", "Void")]
    METHOD = [("cash", "Cash"), ("upi", "UPI"), ("card", "Card")]
    table = models.ForeignKey(Table, models.PROTECT, null=True, blank=True)  # empty = parcel
    key = models.CharField(max_length=20, unique=True, default=make_token)
    customer = models.CharField(max_length=60, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    payment = models.CharField(max_length=10, choices=PAYMENT, default="unpaid")
    method = models.CharField(max_length=10, choices=METHOD, blank=True)
    claimed_amount = models.PositiveIntegerField(null=True, blank=True)
    gst_percent = models.DecimalField(max_digits=4, decimal_places=2, default=0)
    gst_included = models.BooleanField(default=True)
    created = models.DateTimeField(auto_now_add=True)
    closed = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Bill {self.pk} · {self.table or 'Parcel'}"

    @property
    def open(self):
        return self.closed is None

    def lines(self):
        return [l for o in self.orders.all() if o.status != "cancelled" for l in o.lines.all()]

    def totals(self):
        lines = self.lines()
        subtotal = Decimal(sum((l.unit_price or 0) * l.qty for l in lines))
        rate, cent = Decimal(self.gst_percent), Decimal("0.01")
        if self.gst_included:
            tax = (subtotal * rate / (100 + rate)).quantize(cent, ROUND_HALF_UP)
            taxable, gross = subtotal - tax, subtotal
        else:
            tax = (subtotal * rate / 100).quantize(cent, ROUND_HALF_UP)
            taxable, gross = subtotal, subtotal + tax
        due = int(gross.quantize(Decimal("1"), ROUND_HALF_UP))
        cgst = (tax / 2).quantize(cent, ROUND_HALF_UP)
        return {"subtotal": subtotal, "taxable": taxable, "tax": tax, "cgst": cgst, "sgst": tax - cgst,
                "round_off": due - gross, "due": due, "unpriced": any(l.unit_price is None for l in lines)}


class Order(models.Model):
    """One submission to the kitchen."""
    STATUS = [(s, s.title()) for s in ("new", "preparing", "served", "cancelled")]
    bill = models.ForeignKey(Bill, models.CASCADE, related_name="orders")
    client_ref = models.CharField(max_length=40, unique=True)
    status = models.CharField(max_length=10, choices=STATUS, default="new")
    parcel = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"Order {self.pk}"


class Line(models.Model):
    order = models.ForeignKey(Order, models.CASCADE, related_name="lines")
    item = models.ForeignKey(Item, models.SET_NULL, null=True, blank=True)
    name = models.CharField(max_length=100)
    portion = models.CharField(max_length=30, blank=True)
    choices = models.CharField(max_length=400, blank=True)
    qty = models.PositiveIntegerField()
    unit_price = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["id"]


class Change(models.Model):
    """Who altered a bill, so edits can be checked later."""
    bill = models.ForeignKey(Bill, models.CASCADE, related_name="changes")
    user = models.CharField(max_length=150)
    what = models.CharField(max_length=200)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Throttle(models.Model):
    """Failed PIN and password attempts. Kept in the database because serverless has no shared memory."""
    key = models.CharField(max_length=200, unique=True)
    count = models.PositiveIntegerField(default=0)
    since = models.DateTimeField()
