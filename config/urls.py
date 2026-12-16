from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path

from menu import staff, views

urlpatterns = [
    path("", views.home),
    path("admin/", admin.site.urls),
    path("photo/<int:pk>/", views.photo),
    path("t/<str:token>/", views.table_menu, name="table"),
    path("t/<str:token>/order/", views.place_order),
    path("b/<str:key>/", views.bill_status),
    path("b/<str:key>/paid/", views.claim_paid),
    path("staff/login/", auth.LoginView.as_view(template_name="staff/login.html", next_page=None), name="login"),
    path("staff/logout/", auth.LogoutView.as_view(next_page="/staff/login/"), name="logout"),
    path("staff/", staff.board),
    path("staff/orders/", staff.board_data),
    path("staff/orders/<int:pk>/", staff.board_update),
    path("staff/bills/", staff.bills),
    path("staff/bills/parcel/", staff.new_parcel),
    path("staff/bills/table/", staff.table_bill),
    path("staff/bills/<int:pk>/", staff.bill_page, name="bill"),
    path("staff/bills/<int:pk>/receipt/", staff.receipt),
    path("staff/tables/", staff.tables),
    path("staff/reports/", staff.reports),
    path("staff/reorder/", staff.reorder),
    path("staff/qr/", staff.qr_sheet),
]
