# Paramount table ordering

## Run it on your computer
    pip install -r requirements.txt
    export DEBUG=1 UPI_ID=yourmerchant@bank     # leave UPI_ID unset to offer counter payment only
    python manage.py migrate
    python manage.py seed --tables 10
    python manage.py createsuperuser
    python manage.py runserver

(Windows PowerShell: use `$env:DEBUG="1"` instead of `export`.)

| Page | Address | Who |
|---|---|---|
| Kitchen board | /staff/ | waiters, managers |
| Bills: edit, set fish prices, parcel orders, payment, receipt | /staff/bills/ | waiters, managers |
| Today's table PINs | /staff/tables/ | waiters, managers |
| Table QR codes | /staff/qr/ | waiters, managers |
| Sales and best sellers | /staff/reports/ | managers |
| Drag dishes into order | /staff/reorder/ | managers |
| Menu, today's special, Malayalam names, GST, PIN switch, accounts | /admin/ | managers |
| Guest menu | /t/<table token>/ (from the QR) | guests |

## Staff accounts
- Waiter: in /admin/ add a user and put them in the **Waiter** group. Leave "staff status" off.
- Manager: your superuser. (Another user with "staff status" also sees reports and dish order.)
- After 5 wrong passwords, that login is blocked for 15 minutes.

## Daily use
- Guests need their table's PIN to order. It changes daily and after each bill is paid.
- One table has one open bill. Marking it paid closes it.
- A paid bill cannot be edited. Edits to open bills are recorded under "Change history".
- GST is off until you set the rate under Settings in admin. Confirm the rate and receipt format with an accountant.
- Malayalam names were machine-written: have someone check them. Staff pages and customization choices are in English.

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
- Imported prices were read from small photos. Check them in admin (filter by "price checked").
- Parcel orders are placed by a guest at a table ("Pack as parcel") or by staff for phone and counter orders.
  There is no public online takeaway page.
- Run tests with `DEBUG=1 python manage.py test menu`.
