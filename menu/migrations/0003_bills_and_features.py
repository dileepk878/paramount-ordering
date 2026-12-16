from django.db import migrations, models
import django.db.models.deletion

import menu.models


def forwards(apps, schema_editor):
    Bill, Order, Item, Category, Line = (apps.get_model("menu", n) for n in ("Bill", "Order", "Item", "Category", "Line"))
    for o in Order.objects.all():
        paid, cancelled = o.payment == "paid", o.status == "cancelled"
        bill = Bill.objects.create(
            table=o.table, key=o.key, payment="void" if cancelled else o.payment,
            method="upi" if o.method == "upi" else ("cash" if paid else ""),
            closed=o.created if paid or cancelled else None)
        Bill.objects.filter(pk=bill.pk).update(created=o.created)
        o.bill = bill
        o.save(update_fields=["bill"])
    items = {i.name: i.pk for i in Item.objects.all()}
    for line in Line.objects.all():
        line.item_id = items.get(line.name)
        line.save(update_fields=["item"])
    from menu import ml
    ml.fill(Category, Item)


def F(model, name, field):
    return migrations.AddField(model, name, field)


class Migration(migrations.Migration):
    atomic = False  # Postgres cannot alter a table that has pending foreign-key checks
    dependencies = [("menu", "0002_alter_item_photo")]
    operations = [
        migrations.CreateModel("Bill", [
            ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True, verbose_name="ID")),
            ("key", models.CharField(default=menu.models.make_token, max_length=20, unique=True)),
            ("customer", models.CharField(blank=True, max_length=60)),
            ("phone", models.CharField(blank=True, max_length=20)),
            ("payment", models.CharField(choices=[("unpaid", "Unpaid"), ("claimed", "Guest says paid"), ("paid", "Paid"), ("void", "Void")], default="unpaid", max_length=10)),
            ("method", models.CharField(blank=True, choices=[("cash", "Cash"), ("upi", "UPI"), ("card", "Card")], max_length=10)),
            ("claimed_amount", models.PositiveIntegerField(blank=True, null=True)),
            ("gst_percent", models.DecimalField(decimal_places=2, default=0, max_digits=4)),
            ("gst_included", models.BooleanField(default=True)),
            ("created", models.DateTimeField(auto_now_add=True)),
            ("closed", models.DateTimeField(blank=True, null=True)),
            ("table", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to="menu.table")),
        ]),
        F("order", "bill", models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, related_name="orders", to="menu.bill")),
        F("order", "parcel", models.BooleanField(default=False)),
        F("line", "item", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="menu.item")),
        F("category", "name_ml", models.CharField(blank=True, max_length=80, verbose_name="Malayalam name")),
        F("item", "name_ml", models.CharField(blank=True, max_length=150, verbose_name="Malayalam name")),
        F("item", "special", models.BooleanField(default=False, verbose_name="today's special")),
        F("item", "position", models.PositiveIntegerField(default=0, editable=False)),
        migrations.RunPython(forwards, migrations.RunPython.noop, atomic=True),
    ]
