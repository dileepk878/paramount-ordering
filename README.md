# Paramount table ordering

## Run it on your computer
    pip install -r requirements.txt
    export DEBUG=1 UPI_ID=yourmerchant@bank     # leave UPI_ID unset to offer counter payment only
    python manage.py migrate
    python manage.py seed --tables 10
    python manage.py createsuperuser
    python manage.py runserver

(Windows PowerShell: use `$env:DEBUG="1"` instead of `export`.)

| Page | Address |
|---|---|
| Menu, items, prices, customizations, tables | /admin/ |
| Kitchen and waiter screen | /staff/ |
| Printable table QR codes | /staff/qr/ |
| Guest menu | /t/<table token>/ (from the QR) |

## Test on phones over the same Wi-Fi
    export SITE_URL=http://192.168.1.5:8000 ALLOWED_HOSTS=192.168.1.5,localhost,127.0.0.1
    python manage.py runserver 0.0.0.0:8000
Use your computer's own address. Print the final QR codes only after the site is on its real address.

## Deploy on Vercel
1. Push this folder to a GitHub repository.
2. In Vercel: Add New, Project, then import the repository.
3. In the project's Storage tab, add a Postgres database (for example Neon). It should set `DATABASE_URL`.
4. Add these environment variables, then deploy (redeploy if the first build ran without them):

| Name | Value |
|---|---|
| SECRET_KEY | a long random string |
| SITE_URL | https://your-project.vercel.app |
| CSRF_TRUSTED_ORIGINS | same as SITE_URL |
| UPI_ID | the restaurant's merchant UPI ID (optional) |
| DJANGO_SUPERUSER_USERNAME | your admin login |
| DJANGO_SUPERUSER_EMAIL | your email |
| DJANGO_SUPERUSER_PASSWORD | a strong password |

The build creates the database tables, loads the menu, 10 tables and your admin login.
For a custom domain, also add `ALLOWED_HOSTS=yourdomain.com` and update SITE_URL.
Use a Vercel plan that permits commercial use if the restaurant will rely on it.

## Payments
UPI opens the guest's payment app with the amount filled in. The site is NOT told whether money arrived.
Staff must check the restaurant's UPI app or bank before pressing "Mark paid".
For automatic confirmation, add a payment gateway with webhooks (for example Razorpay).
Use a merchant UPI ID: apps may block link payments to personal IDs. Try a real small payment on Android and iPhone.

## Good to know
- Anyone who has a photo of a table's QR code can send an order, so staff should check before accepting.
  To replace a code, change that table's token in admin and reprint.
- Imported prices were read from small photos. Check them in admin (filter by "price checked").
- Size-priced fish dishes show "As per size" and can only be paid at the counter.
- Run tests with `DEBUG=1 python manage.py test menu`.
