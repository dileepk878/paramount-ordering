import json
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings

from .models import Item, Order, Table


@override_settings(UPI_ID="shop@bank")
class OrderTests(TestCase):
    def setUp(self):
        call_command("seed", tables=2, verbosity=0, stdout=open("/dev/null", "w"))
        self.table = Table.objects.get(number=1)
        self.item = Item.objects.get(name="Kuzhi Mandhi")
        self.half = self.item.variants.get(label="Half")

    def send(self, ref="r1", **line):
        row = {"item": self.item.id, "variant": self.half.id, "qty": 2, "options": [], **line}
        return self.client.post(f"/t/{self.table.token}/order/", json.dumps({"ref": ref, "method": "upi", "lines": [row]}),
                                content_type="application/json")

    def test_price_comes_from_server(self):
        r = self.send(price=1)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["total"], self.half.price * 2)
        self.assertIn("pa=shop@bank", r.json()["upi"])

    def test_double_submit_makes_one_order(self):
        self.send(), self.send()
        self.assertEqual(Order.objects.count(), 1)

    def test_bad_input_rejected(self):
        self.assertEqual(self.send(qty=500).status_code, 400)
        self.assertEqual(self.send(options=[99999]).status_code, 400)
        Item.objects.filter(pk=self.item.pk).update(available=False)
        self.assertEqual(self.send().status_code, 400)

    def test_guest_claim_is_not_paid_until_staff_confirm(self):
        o = self.send().json()
        self.assertEqual(self.client.post(f"/o/{o['key']}/paid/").json()["payment"], "claimed")
        self.assertEqual(self.client.post(f"/staff/orders/{o['id']}/", {"action": "paid"}).status_code, 302)
        self.client.force_login(User.objects.create_user("w", is_staff=True))
        self.assertEqual(self.client.post(f"/staff/orders/{o['id']}/", {"action": "paid"}).json()["payment"], "paid")

    def test_admin_photo_upload(self):
        import io
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        from .admin import ItemForm
        out = io.BytesIO()
        Image.new("RGB", (800, 500), "red").save(out, "PNG")
        data = {"category": self.item.category_id, "section": self.item.section, "name": self.item.name}
        form = ItemForm(data, {"upload": SimpleUploadedFile("a.png", out.getvalue())}, instance=self.item)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertEqual(self.client.get(f"/photo/{self.item.pk}/")["Content-Type"], "image/jpeg")

    def test_home_is_view_only(self):
        r = self.client.get("/")
        self.assertContains(r, "ORDERING=false")
        self.assertNotContains(r, self.table.token)

    def test_staff_pages_need_login(self):
        for url in ("/staff/", "/staff/orders/", "/staff/qr/"):
            self.assertEqual(self.client.get(url).status_code, 302)
