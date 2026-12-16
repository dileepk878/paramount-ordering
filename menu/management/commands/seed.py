import json
from pathlib import Path
from django.core.management.base import BaseCommand
from django.db import transaction
from menu import ml
from menu.models import Category, CustomizationGroup, Item, Table


class Command(BaseCommand):
    help = "Load the menu and create tables (skips the menu if it already exists)."

    def add_arguments(self, parser):
        parser.add_argument("--tables", type=int, default=10)

    @transaction.atomic
    def handle(self, *args, tables, **kwargs):
        if not Item.objects.exists():
            data = json.loads((Path(__file__).parents[2] / "seed.json").read_text())
            cats = {c["id"]: Category.objects.create(name=c["name"], slug=c["id"], order=n)
                    for n, c in enumerate(data["cats"])}
            groups = {}
            for key, g in data["groups"].items():
                groups[key] = CustomizationGroup.objects.create(name=g["name"], multiple=g["multi"])
                for o in g["options"]:
                    groups[key].options.create(**o)
            for i in data["items"]:
                item = Item.objects.create(category=cats[i["cat"]], section=i["sub"], name=i["name"], veg=i["veg"])
                for v in i["variants"]:
                    item.variants.create(**v)
                item.groups.set([groups[k] for k in i["groups"]])
        ml.fill(Category, Item)
        if not Table.objects.exists():
            Table.objects.bulk_create([Table(number=n) for n in range(1, tables + 1)])
        self.stdout.write(f"{Item.objects.count()} dishes, {Table.objects.count()} tables")
