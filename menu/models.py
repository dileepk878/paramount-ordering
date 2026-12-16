import secrets
from django.db import models


def make_token():
    return secrets.token_urlsafe(8)


class Category(models.Model):
    name = models.CharField(max_length=60)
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
    description = models.CharField(max_length=200, blank=True)
    veg = models.BooleanField(default=False)
    available = models.BooleanField(default=True)
    price_checked = models.BooleanField(default=False)
    photo = models.TextField(blank=True, editable=False)  # base64 JPEG, so no file storage is needed
    groups = models.ManyToManyField(CustomizationGroup, blank=True)

    class Meta:
        ordering = ["category", "id"]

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


class Order(models.Model):
    STATUS = [(s, s.title()) for s in ("new", "preparing", "served", "cancelled")]
    METHOD = [("counter", "Pay at counter"), ("upi", "UPI")]
    PAYMENT = [("unpaid", "Unpaid"), ("claimed", "Guest says paid"), ("paid", "Paid")]
    table = models.ForeignKey(Table, models.PROTECT)
    key = models.CharField(max_length=20, unique=True, default=make_token)
    client_ref = models.CharField(max_length=40, unique=True)
    status = models.CharField(max_length=10, choices=STATUS, default="new")
    method = models.CharField(max_length=10, choices=METHOD, default="counter")
    payment = models.CharField(max_length=10, choices=PAYMENT, default="unpaid")
    total = models.PositiveIntegerField(default=0)
    unpriced = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Order {self.pk} · {self.table}"


class Line(models.Model):
    order = models.ForeignKey(Order, models.CASCADE, related_name="lines")
    name = models.CharField(max_length=100)
    portion = models.CharField(max_length=30, blank=True)
    choices = models.CharField(max_length=400, blank=True)
    qty = models.PositiveIntegerField()
    unit_price = models.PositiveIntegerField(null=True, blank=True)
