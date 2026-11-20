from django.db import migrations


def backfill_inventory_stock(apps, schema_editor):
    """รายการคลังเดิมทุกรายการ: สร้างแถวสต็อกรายแผนก 1 แถว จากแผนก/ยอด/min/max/ที่เก็บ เดิมของรายการ
       (ยอดเดิมอยู่แผนกเดิมของมัน ไม่แตะยอด)"""
    InventoryItem = apps.get_model('myapp', 'InventoryItem')
    InventoryStock = apps.get_model('myapp', 'InventoryStock')
    for item in InventoryItem.objects.all():
        InventoryStock.objects.get_or_create(
            item=item, department=item.department,
            defaults=dict(stock=item.stock, min_stock=item.min_stock,
                          max_stock=item.max_stock, location=item.location),
        )


class Migration(migrations.Migration):

    dependencies = [
        ('myapp', '0115_inventorystock'),
    ]

    operations = [
        migrations.RunPython(backfill_inventory_stock, migrations.RunPython.noop),
    ]
