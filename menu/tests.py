import io
import json

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from PIL import Image

from . import security
from .admin import ItemForm
from .models import Bill, Item, Order, Settings, Table


@override_settings(UPI_ID="shop@bank")
class Base(TestCase):
    def setUp(self):
        call_command("seed", tables=2, stdout=io.StringIO())
        self.table = Table.objects.get(number=1)
        self.item = Item.objects.get(name="Kuzhi Mandhi")
        self.half = self.item.variants.get(label="Half")
        self.waiter = User.objects.create_user("w", password="waiter-pass-1")
        self.waiter.groups.add(Group.objects.get(name="Waiter"))
        self.boss = User.objects.create_superuser("boss", "b@x.co", "boss-pass-1")

    def send(self, ref="r1", pin=None, **line):
        row = {"item": self.item.id, "variant": self.half.id, "qty": 2, "options": [], **line}
        body = {"ref": ref, "pin": security.table_pin(self.table) if pin is None else pin, "lines": [row]}
        return self.client.post(f"/t/{self.table.token}/order/", json.dumps(body), content_type="application/json")

    def act(self, bill, **data):
        return self.client.post(f"/staff/bills/{bill.pk}/", data)


class GuestTests(Base):
    def test_orders_from_one_table_share_a_bill(self):
        self.send("a", price=1), self.send("b"), self.send("b")
        self.assertEqual((Bill.objects.count(), Order.objects.count()), (1, 2))
        self.assertEqual(Bill.objects.get().totals()["due"], self.half.price * 4)

    def test_pin_is_required_and_guessing_is_blocked(self):
        wrong = "0000" if security.table_pin(self.table) != "0000" else "1111"
        for n in range(5):
            self.assertEqual(self.send(f"w{n}", pin=wrong).status_code, 403)
        self.assertEqual(self.send("right").status_code, 429)
        self.assertEqual(Order.objects.count(), 0)

    def test_pin_can_be_switched_off(self):
        Settings.objects.create(pk=1, require_pin=False)
        self.assertEqual(self.send(pin="").status_code, 201)

    def test_bad_input_rejected(self):
        self.assertEqual(self.send("a", qty=500).status_code, 400)
        self.assertEqual(self.send("b", options=[99999]).status_code, 400)

    def test_claim_is_not_payment(self):
        key = self.send().json()["key"]
        self.assertEqual(self.client.post(f"/b/{key}/paid/").json()["payment"], "claimed")
        self.assertTrue(Bill.objects.get().open)

    def test_home_is_view_only(self):
        r = self.client.get("/")
        self.assertContains(r, "ORDERING=false")
        self.assertNotContains(r, self.table.token)


class StaffTests(Base):
    def test_waiter_access(self):
        self.assertEqual(self.client.get("/staff/bills/").status_code, 302)
        self.client.force_login(self.waiter)
        for url in ("/staff/", "/staff/bills/", "/staff/tables/", "/staff/orders/", "/staff/qr/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        for url in ("/staff/reports/", "/staff/reorder/"):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertEqual(self.client.get("/admin/menu/item/").status_code, 302)
        self.client.force_login(User.objects.create_user("stranger"))
        self.assertEqual(self.client.get("/staff/bills/").status_code, 403)

    def test_edit_price_pay_and_report(self):
        fish = Item.objects.get(name="Fish Fry").variants.get()
        self.send()
        bill = Bill.objects.get()
        old_pin = security.table_pin(self.table)
        self.client.force_login(self.waiter)
        self.act(bill, action="add", variant=fish.pk, qty=1)
        line = bill.orders.last().lines.get()
        due = self.half.price * 2
        self.assertEqual(self.act(bill, action="pay", method="cash", due=due).status_code, 400)  # no fish price yet
        self.act(bill, action="update", line=line.pk, qty=1, price=250)
        self.assertEqual(self.act(bill, action="pay", method="cash", due=due).status_code, 400)  # stale total
        self.assertEqual(self.act(bill, action="pay", method="cash", due=due + 250).status_code, 302)
        bill.refresh_from_db()
        self.assertEqual(bill.payment, "paid")
        self.assertEqual(self.act(bill, action="remove", line=line.pk).status_code, 400)  # closed bills are locked
        self.assertNotEqual(security.table_pin(self.table), old_pin)
        self.assertEqual(bill.changes.count(), 3)
        self.assertContains(self.client.get(f"/staff/bills/{bill.pk}/receipt/"), "PAID by Cash")
        self.client.force_login(self.boss)
        r = self.client.get("/staff/reports/")
        self.assertEqual(r.context["total"], due + 250)
        self.assertEqual(r.context["best"][0]["name"], "Kuzhi Mandhi")
        self.assertTrue(next(i for i in self.client.get("/").context["items"] if i["id"] == self.item.pk)["popular"])

    def test_gst(self):
        Settings.objects.create(pk=1, gst_percent=5, gst_included=False)
        self.send()
        t = Bill.objects.get().totals()
        self.assertEqual((str(t["tax"]), t["due"]), ("34.00", 714))
        Bill.objects.update(gst_included=True)
        t = Bill.objects.get().totals()
        self.assertEqual((str(t["tax"]), t["due"], str(t["cgst"] + t["sgst"])), ("32.38", 680, "32.38"))

    def test_parcel(self):
        self.client.force_login(self.waiter)
        self.client.post("/staff/bills/parcel/", {"customer": "Anu", "phone": "1"})
        bill = Bill.objects.get()
        self.act(bill, action="add", variant=self.half.pk, qty=1)
        self.assertTrue(bill.orders.get().parcel)

    def test_reorder(self):
        self.client.force_login(self.boss)
        ids = list(Item.objects.filter(section="Mandhi").values_list("pk", flat=True))[::-1]
        r = self.client.post("/staff/reorder/", json.dumps({"ids": ids}), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(list(Item.objects.filter(section="Mandhi").values_list("pk", flat=True)), ids)

    def test_login_is_limited(self):
        for _ in range(5):
            self.client.post("/staff/login/", {"username": "boss", "password": "no"})
        for url in ("/staff/login/", "/admin/login/"):
            r = self.client.post(url, {"username": "boss", "password": "boss-pass-1"})
            self.assertEqual(r.status_code, 429)

    def test_every_dish_has_a_malayalam_name(self):
        self.assertFalse(Item.objects.filter(name_ml=""))

    def test_admin_photo_upload(self):
        out = io.BytesIO()
        Image.new("RGB", (800, 500), "red").save(out, "PNG")
        data = {"category": self.item.category_id, "section": self.item.section, "name": self.item.name}
        form = ItemForm(data, {"upload": SimpleUploadedFile("a.png", out.getvalue())}, instance=self.item)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertEqual(self.client.get(f"/photo/{self.item.pk}/")["Content-Type"], "image/jpeg")
