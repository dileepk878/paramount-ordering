from django.contrib import admin
from django.http import HttpResponse
from django.urls import path
from menu import views

def home(request):
    return HttpResponse('<meta name="viewport" content="width=device-width,initial-scale=1">'
                        '<h1>Paramount</h1><p>Scan the QR code on your table to order.</p>'
                        '<p><a href="/staff/">Staff login</a></p>')

urlpatterns = [
    path("", home),
    path("admin/", admin.site.urls),
    path("t/<str:token>/", views.table_menu, name="table"),
    path("t/<str:token>/order/", views.place_order),
    path("o/<str:key>/", views.order_status),
    path("o/<str:key>/paid/", views.claim_paid),
    path("staff/", views.board),
    path("staff/orders/", views.board_data),
    path("staff/orders/<int:pk>/", views.board_update),
    path("staff/qr/", views.qr_sheet),
    path("photo/<int:pk>/", views.photo),
]
