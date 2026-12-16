import base64
import io

from django import forms
from django.contrib import admin
from PIL import Image, ImageOps
from .models import Category, CustomizationGroup, Item, Line, Option, Order, Table, Variant


class VariantInline(admin.TabularInline):
    model = Variant
    extra = 0
    min_num = 1
    validate_min = True


class ItemForm(forms.ModelForm):
    upload = forms.ImageField(label="Photo", required=False)
    remove_photo = forms.BooleanField(required=False)

    class Meta:
        model = Item
        fields = "__all__"

    def save(self, commit=True):
        if self.cleaned_data.get("remove_photo"):
            self.instance.photo = ""
        if self.cleaned_data.get("upload"):
            upload = self.cleaned_data["upload"]
            upload.seek(0)
            image = ImageOps.exif_transpose(Image.open(upload)).convert("RGB")
            out = io.BytesIO()
            ImageOps.fit(image, (360, 360)).save(out, "JPEG", quality=75)
            self.instance.photo = base64.b64encode(out.getvalue()).decode()
        return super().save(commit)


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    form = ItemForm
    list_display = ["name", "category", "section", "available", "price_checked"]
    list_editable = ["available", "price_checked"]
    list_filter = ["category", "price_checked", "available"]
    search_fields = ["name"]
    filter_horizontal = ["groups"]
    inlines = [VariantInline]


class OptionInline(admin.TabularInline):
    model = Option
    extra = 1


@admin.register(CustomizationGroup)
class GroupAdmin(admin.ModelAdmin):
    inlines = [OptionInline]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "order"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Table)
class TableAdmin(admin.ModelAdmin):
    list_display = ["number", "active", "token"]


class LineInline(admin.TabularInline):
    model = Line
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["id", "table", "status", "method", "payment", "total", "created"]
    list_filter = ["status", "payment", "method", "created"]
    inlines = [LineInline]
