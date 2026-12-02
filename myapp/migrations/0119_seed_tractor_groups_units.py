from django.db import migrations


def seed_tractor(apps, schema_editor):
    """สร้าง Group 'Tractor Staff' (พนักงานภายใน) และ 'Tractor External' (ผู้ใช้ภายนอก)
       ผูก permission write_tractor และ seed แทรกเตอร์เบอร์ 1-13
       ไม่เพิ่ม staff เดิมเข้ากลุ่ม (ต่างจาก 0097/0109) — โมดูลนี้ให้สิทธิ์รายบุคคลโดยแอดมิน"""
    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')
    ContentType = apps.get_model('contenttypes', 'ContentType')
    TractorUnit = apps.get_model('myapp', 'TractorUnit')

    profile_ct, _ = ContentType.objects.get_or_create(app_label='myapp', model='profile')
    perm, _ = Permission.objects.get_or_create(
        content_type=profile_ct,
        codename='write_tractor',
        defaults={'name': 'เขียนข้อมูล: แทรกเตอร์ดันเชื้อเพลิง (Tractor)'},
    )
    for name in ('Tractor Staff', 'Tractor External'):
        group, _ = Group.objects.get_or_create(name=name)
        group.permissions.add(perm)

    for number in range(1, 14):
        TractorUnit.objects.get_or_create(number=number)


class Migration(migrations.Migration):

    dependencies = [
        ('myapp', '0118_tractor_module'),
    ]

    operations = [
        migrations.RunPython(seed_tractor, migrations.RunPython.noop),
    ]
