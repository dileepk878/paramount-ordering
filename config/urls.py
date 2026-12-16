from django.contrib import admin
from django.urls import path
from menu import views



urlpatterns = [
    path("", views.home),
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
