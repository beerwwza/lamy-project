import json
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from .models import MaterialMaster

# หน้าเพจหลักที่ไม่ต้อง login — ต้องไม่ error 500 แม้ยังไม่มี session
# (บั๊กจริงที่เจอ: login.html มี {% url 'register' %} แต่ path ถูก comment
#  ออกจาก urls.py ทำให้ NoReverseMatch ตอน render หน้าแรกของเว็บ)
PUBLIC_URL_NAMES = [
    'login',
    'register',
]

# หน้าเพจหลักหลัง login — ใช้ GET เฉย ๆ ไม่ต้องมี query param/object เฉพาะ
AUTHENTICATED_URL_NAMES = [
    'dashboard',
    'dashboard_api',
    'boiler',
    'operation_dashboard',
    'maintenance_dashboard',
    'mill',
    'lathe_list',
    'lathe_add',
    'equipment_data',
    'equipment_list',
    'equipment_form',
    'equipment_bom',
    'doc_repository',
    'inventory_dashboard',
    'inventory_list',
    'inventory_dept_summary',
    'inventory_tx_list',
    'inventory_readiness_list',
    'tools_dashboard',
    'tools_type_list',
    'tools_overdue_list',
    'training_overview',
    'training_employees',
    'training_exam',
    'training_matrix',
    'training_progress',
    'training_courses',
    'training_career',
    'training_gap',
    'manual_list',
    'machine_task_list',
    'me_inspection_list',
    'me_inspection_add',
    'me_inspection_dashboard',
    'gear_trial_run_list',
    'gear_trial_run_add',
]


class SmokeTestPagesLoad(TestCase):
    """
    เช็คว่าหน้าเพจหลักของระบบ render ได้โดยไม่ error 500
    (จับ NoReverseMatch / TemplateSyntaxError / view crash ก่อนขึ้น production)

    รันก่อน deploy ทุกครั้งด้วย: python manage.py test myapp
    """

    @classmethod
    def setUpTestData(cls):
        cls.superuser = User.objects.create_superuser(
            username='smoketest_admin', password='smoketest-pass-12345',
            email='smoketest@example.com',
        )

    def test_public_pages_do_not_500(self):
        client = Client()
        for name in PUBLIC_URL_NAMES:
            with self.subTest(url_name=name):
                response = client.get(reverse(name))
                self.assertLess(
                    response.status_code, 500,
                    f"หน้า '{name}' error {response.status_code} (ไม่ควร 500)",
                )

    def test_authenticated_pages_do_not_500(self):
        client = Client()
        client.force_login(self.superuser)
        for name in AUTHENTICATED_URL_NAMES:
            with self.subTest(url_name=name):
                response = client.get(reverse(name))
                self.assertLess(
                    response.status_code, 500,
                    f"หน้า '{name}' error {response.status_code} (ไม่ควร 500)",
                )


class LatheModuleTests(TestCase):
    """Lathe: สิทธิ์ (module_required('general') / superuser) และ flow add-edit-status-delete-import-export"""

    @classmethod
    def setUpTestData(cls):
        from .models import LatheJob
        cls.LatheJob = LatheJob
        cls.superuser = User.objects.create_superuser('lathe_admin', 'a@example.com', 'pass-12345-x')
        cls.writer = User.objects.create_user('lathe_writer', password='pass-12345-x', is_staff=True)
        cls.writer.user_permissions.add(Permission.objects.get(codename='write_general'))
        cls.staff_no_perm = User.objects.create_user('lathe_staff', password='pass-12345-x', is_staff=True)
        cls.reader = User.objects.create_user('lathe_reader', password='pass-12345-x')
        cls.job = LatheJob.objects.create(job_no='JOB-T-001', topic='กลึงเพลา', status='Pending', hours=1, pieces=2)

    def _client(self, user):
        c = Client()
        c.force_login(user)
        return c

    def _payload(self, **extra):
        data = {'date': '2026-10-08', 'requester': 'สมชาย', 'machine': 'กลึง1', 'topic': 'ทดสอบ',
                'job_type': ['ทำใหม่', 'ซ่อมแซม'], 'priority': 'Normal', 'status': 'Pending',
                'material_cost': '10.50', 'hours': '2', 'pieces': '3'}
        data.update(extra)
        return data

    def test_read_pages_open_to_any_logged_in_user(self):
        c = self._client(self.reader)
        for name in ('lathe_list', 'lathe_export'):
            self.assertEqual(c.get(reverse(name)).status_code, 200, name)
        self.assertEqual(c.get(reverse('lathe_print', args=[self.job.id])).status_code, 200)

    def test_write_requires_general_permission(self):
        for user in (self.reader, self.staff_no_perm):
            c = self._client(user)
            self.assertEqual(c.get(reverse('lathe_add')).status_code, 403)
            self.assertEqual(c.post(reverse('lathe_add'), self._payload()).status_code, 403)
            self.assertEqual(c.post(reverse('lathe_status_update', args=[self.job.id]), {'status': 'Done'}).status_code, 403)
        self.assertEqual(self.LatheJob.objects.count(), 1)

    def test_add_edit_status_flow(self):
        c = self._client(self.writer)
        self.assertNotContains(c.get(reverse('lathe_add')), 'name="job_no"')
        resp = c.post(reverse('lathe_add'), self._payload(job_no='HACK-1'))
        self.assertEqual(resp.status_code, 302)
        job = self.LatheJob.objects.exclude(pk=self.job.pk).get()
        self.assertRegex(job.job_no, r'^JOB-\d{4}-\d{3}$')
        self.assertEqual(job.job_type, 'ทำใหม่,ซ่อมแซม')
        self.assertEqual(job.updated_by, 'lathe_writer')

        resp = c.post(reverse('lathe_edit', args=[job.id]), self._payload(topic='แก้ไขแล้ว', job_no='IGNORED'))
        self.assertEqual(resp.status_code, 302)
        job.refresh_from_db()
        self.assertEqual(job.topic, 'แก้ไขแล้ว')
        self.assertNotEqual(job.job_no, 'IGNORED')

        c.post(reverse('lathe_status_update', args=[job.id]), {'status': 'Done'})
        job.refresh_from_db()
        self.assertEqual(job.status, 'Done')
        c.post(reverse('lathe_status_update', args=[job.id]), {'status': 'bogus'})
        job.refresh_from_db()
        self.assertEqual(job.status, 'Done')

    def test_negative_numbers_rejected(self):
        c = self._client(self.writer)
        resp = c.post(reverse('lathe_add'), self._payload(hours='-1'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.LatheJob.objects.count(), 1)

    def test_delete_superuser_only_and_post_only(self):
        url = reverse('lathe_delete', args=[self.job.id])
        self.assertEqual(self._client(self.writer).post(url).status_code, 403)
        self.assertEqual(self._client(self.superuser).get(url).status_code, 405)
        self.assertEqual(self._client(self.superuser).post(url).status_code, 302)
        self.assertFalse(self.LatheJob.objects.filter(pk=self.job.pk).exists())

    def test_export_and_import_roundtrip(self):
        c = self._client(self.writer)
        data = json.loads(c.get(reverse('lathe_export'), {'format': 'json'}).content)
        self.assertEqual(data['jobs'][0]['job_no'], 'JOB-T-001')
        csv_resp = c.get(reverse('lathe_export'))
        self.assertIn('JOB-T-001', csv_resp.content.decode('utf-8-sig'))

        payload = {'jobs': [{'job_no': 'JOB-IMP-1', 'topic': 'นำเข้า', 'status': 'Done', 'job_type': 'ทำใหม่',
                             'hours': '1.5', 'job_value': '250', 'attachment': 'DRIVEID123', 'attachment_name': 'a.pdf'},
                            {'job_no': 'JOB-IMP-2', 'status': 'not-a-status'}]}
        upload = SimpleUploadedFile('x.json', json.dumps(payload).encode(), content_type='application/json')
        self.assertEqual(c.post(reverse('lathe_import'), {'file': upload}).status_code, 302)
        imported = self.LatheJob.objects.get(job_no='JOB-IMP-1')
        self.assertEqual(imported.job_value, Decimal('250'))
        self.assertEqual((imported.attachment, imported.attachment_name), ('DRIVEID123', 'a.pdf'))
        self.assertFalse(self.LatheJob.objects.filter(job_no='JOB-IMP-2').exists())

    def test_import_requires_permission(self):
        upload = SimpleUploadedFile('x.csv', b'job_no\nJOB-X\n')
        self.assertEqual(self._client(self.staff_no_perm).post(reverse('lathe_import'), {'file': upload}).status_code, 403)

    def test_invalid_date_filter_does_not_500(self):
        resp = self._client(self.reader).get(reverse('lathe_list'), {'date_from': 'not-a-date'})
        self.assertEqual(resp.status_code, 302)

    # ── ฟอร์ม: เครื่องจักร / มูลค่า / ไฟล์แนบ ───────────────────────────────

    def test_form_has_no_checkbox_fields_and_machine_is_free_text(self):
        c = self._client(self.writer)
        html = c.get(reverse('lathe_add')).content.decode()
        for gone in ('has_drawing', 'has_sample', 'has_material', 'name="attachment"'):
            self.assertNotIn(gone, html)
        self.assertIn('name="attachment_file"', html)
        self.assertIn('<input type="text" name="machine"', html)
        c.post(reverse('lathe_add'), self._payload(machine='เครื่องกลึง CNC พิเศษ'))
        self.assertTrue(self.LatheJob.objects.filter(machine='เครื่องกลึง CNC พิเศษ').exists())

    def test_job_value_sums_factors_or_uses_manual_value(self):
        c = self._client(self.writer)
        c.post(reverse('lathe_add'), self._payload(
            topic='A', job_value='999', labor_cost='100', material_cost='50.5', machine_cost='20', service_cost='10'))
        a = self.LatheJob.objects.get(topic='A')
        self.assertEqual(a.job_value, Decimal('180.50'))
        c.post(reverse('lathe_add'), self._payload(
            topic='B', job_value='300', labor_cost='0', material_cost='0', machine_cost='0', service_cost='0'))
        self.assertEqual(self.LatheJob.objects.get(topic='B').job_value, Decimal('300'))
        resp = c.post(reverse('lathe_add'), self._payload(topic='C', labor_cost='-5'))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(self.LatheJob.objects.filter(topic='C').exists())

    def test_upload_success_stores_drive_id_and_folder_path(self):
        c = self._client(self.writer)
        upload = SimpleUploadedFile('drawing.pdf', b'%PDF-1.4 test', content_type='application/pdf')
        with mock.patch('myapp.views._upload_to_drive', return_value='FILEID1') as up:
            resp = c.post(reverse('lathe_add'), self._payload(topic='UP', attachment_file=upload))
        self.assertEqual(resp.status_code, 302)
        job = self.LatheJob.objects.get(topic='UP')
        self.assertEqual((job.attachment, job.attachment_name), ('FILEID1', 'drawing.pdf'))
        self.assertEqual(job.attachment_url, 'https://drive.google.com/file/d/FILEID1/view')
        folder = up.call_args[0][2]
        self.assertRegex(folder, r'^LAMY/Lathe/\d{4}/' + job.job_no + '$')

    def test_upload_failure_saves_nothing(self):
        c = self._client(self.writer)
        upload = SimpleUploadedFile('x.pdf', b'data', content_type='application/pdf')
        with mock.patch('myapp.views._upload_to_drive', return_value=None):
            resp = c.post(reverse('lathe_add'), self._payload(topic='FAIL', attachment_file=upload))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'อัปโหลดไฟล์ไป Google Drive ไม่สำเร็จ')
        self.assertFalse(self.LatheJob.objects.filter(topic='FAIL').exists())

    def test_upload_failure_on_edit_keeps_old_data(self):
        c = self._client(self.writer)
        upload = SimpleUploadedFile('x.pdf', b'data', content_type='application/pdf')
        with mock.patch('myapp.views._upload_to_drive', return_value=None):
            resp = c.post(reverse('lathe_edit', args=[self.job.id]), self._payload(topic='CHANGED', attachment_file=upload))
        self.assertEqual(resp.status_code, 200)
        self.job.refresh_from_db()
        self.assertEqual(self.job.topic, 'กลึงเพลา')

    def test_upload_rejects_bad_extension(self):
        c = self._client(self.writer)
        upload = SimpleUploadedFile('virus.exe', b'MZ', content_type='application/octet-stream')
        with mock.patch('myapp.views._upload_to_drive', return_value='X') as up:
            resp = c.post(reverse('lathe_add'), self._payload(topic='EXE', attachment_file=upload))
        self.assertEqual(resp.status_code, 200)
        up.assert_not_called()
        self.assertFalse(self.LatheJob.objects.filter(topic='EXE').exists())

    def test_remove_attachment(self):
        self.job.attachment, self.job.attachment_name = 'OLD', 'old.pdf'
        self.job.save()
        c = self._client(self.writer)
        c.post(reverse('lathe_edit', args=[self.job.id]), self._payload(remove_attachment='on'))
        self.job.refresh_from_db()
        self.assertIsNone(self.job.attachment)
        self.assertIsNone(self.job.attachment_name)

    def test_print_page_shows_value_breakdown(self):
        self.job.job_value, self.job.labor_cost = Decimal('100'), Decimal('100')
        self.job.save()
        html = self._client(self.reader).get(reverse('lathe_print', args=[self.job.id])).content.decode()
        self.assertIn('มูลค่าชิ้นงาน', html)
        self.assertNotIn('มีแบบ Drawing', html)

    def test_maker_ranking_orders_by_pieces_with_ties_and_skips_blank(self):
        mk = lambda n, m, p: self.LatheJob.objects.create(job_no=n, maker=m, pieces=Decimal(p), hours=Decimal('1'))
        mk('R1', 'สมชาย', '10'); mk('R2', 'สมชาย', '5'); mk('R3', 'วิภา', '15')
        mk('R4', 'ประเสริฐ', '2'); mk('R5', 'นภา', '2'); mk('R6', '  ', '99')
        resp = self._client(self.reader).get(reverse('lathe_list'))
        ranking = [(r['rank'], r['name'], r['pieces']) for r in resp.context['maker_ranking']]
        self.assertEqual(ranking[:2], [(1, 'สมชาย', Decimal('15')), (1, 'วิภา', Decimal('15'))])  # เสมอกัน: ชั่วโมงมากกว่าขึ้นก่อน
        self.assertEqual([r[0] for r in ranking[2:]], [3, 3])
        self.assertNotIn('', [r[1].strip() for r in ranking])
        self.assertContains(resp, 'อันดับการผลิตชิ้นงาน')

    def test_maker_ranking_follows_list_filters(self):
        self.LatheJob.objects.create(job_no='F1', maker='สมชาย', pieces=Decimal('7'), machine='M1')
        self.LatheJob.objects.create(job_no='F2', maker='วิภา', pieces=Decimal('3'), machine='M2')
        resp = self._client(self.reader).get(reverse('lathe_list'), {'machine': 'M2'})
        self.assertEqual([r['name'] for r in resp.context['maker_ranking']], ['วิภา'])


class METoleranceTests(TestCase):
    """ME Inspection: เกณฑ์ผ่าน/เฝ้าระวัง/ไม่ผ่าน ต้องตรงกับฟอร์ม ME เดิม (JS) ที่ขอบทุกเกณฑ์"""

    def test_runout_limit_is_inclusive_and_symmetric(self):
        from .models import me_runout_status
        self.assertEqual(me_runout_status(Decimal('0.05')), 'pass')
        self.assertEqual(me_runout_status('-0.05'), 'pass')
        self.assertEqual(me_runout_status(0.0501), 'fail')
        self.assertIsNone(me_runout_status(None))
        self.assertIsNone(me_runout_status(''))

    def test_alignment_limit(self):
        from .models import me_alignment_status
        self.assertEqual(me_alignment_status(Decimal('-0.06')), 'pass')
        self.assertEqual(me_alignment_status(Decimal('0.061')), 'fail')

    def test_vibration_limits_depend_on_motor_kw(self):
        from .models import me_vibration_status
        # มอเตอร์ไม่เกิน 15 kW (หรือไม่ระบุ): 1.8 / 2.8
        self.assertEqual(me_vibration_status('1.8', Decimal('15')), 'pass')
        self.assertEqual(me_vibration_status('2.8', Decimal('15')), 'warn')
        self.assertEqual(me_vibration_status('2.81', Decimal('15')), 'fail')
        self.assertEqual(me_vibration_status('2.0', None), 'warn')
        # มอเตอร์เกิน 15 kW: 2.8 / 4.5
        self.assertEqual(me_vibration_status('2.8', Decimal('15.01')), 'pass')
        self.assertEqual(me_vibration_status('4.5', Decimal('15.01')), 'warn')
        self.assertEqual(me_vibration_status('4.51', Decimal('15.01')), 'fail')

    def test_temperature_limits(self):
        from .models import me_temp_status
        self.assertEqual(me_temp_status(70), 'pass')
        self.assertEqual(me_temp_status(70.01), 'warn')
        self.assertEqual(me_temp_status(85), 'warn')
        self.assertEqual(me_temp_status(85.01), 'fail')

    def test_iso_tolerance_band_boundaries(self):
        from .models import me_iso_tolerance_um
        self.assertEqual(me_iso_tolerance_um(18, 'K7'), (-12, 6))
        self.assertEqual(me_iso_tolerance_um(18.001, 'K7'), (-15, 6))
        self.assertEqual(me_iso_tolerance_um(18, 'k7'), (1, 19))  # ตัวพิมพ์ต่างกัน = คนละพิกัด
        self.assertEqual(me_iso_tolerance_um(500, 'h7'), (-57, 0))  # เกิน 400 ใช้ช่วงสุดท้าย
        self.assertIsNone(me_iso_tolerance_um(0, 'H7'))
        self.assertIsNone(me_iso_tolerance_um(None, 'H7'))
        self.assertIsNone(me_iso_tolerance_um(50, 'X9'))

    def test_iso_fit_evaluates_readings_with_slack(self):
        from .models import me_iso_fit
        # 50 h7 → 49.975 – 50.000 (เผื่อ 0.0001)
        res = me_iso_fit(Decimal('50'), Decimal('49.975'), Decimal('50.000'), 'h7')
        self.assertAlmostEqual(res['min_mm'], 49.975)
        self.assertAlmostEqual(res['max_mm'], 50.0)
        self.assertEqual(res['status'], 'pass')
        self.assertAlmostEqual(res['average'], 49.9875)
        self.assertAlmostEqual(res['ovality'], 0.025)
        self.assertEqual(me_iso_fit(50, 50.0001, None, 'h7')['status'], 'pass')
        self.assertEqual(me_iso_fit(50, 50.0002, None, 'h7')['status'], 'fail')
        self.assertIsNone(me_iso_fit(50, 50.0002, None, 'h7')['ovality'])
        self.assertIsNone(me_iso_fit(50, None, None, 'h7')['status'])
        self.assertIsNone(me_iso_fit(None, 50, 50, 'h7'))

    def test_worst_status_ignores_blanks(self):
        from .models import me_worst_status
        self.assertEqual(me_worst_status(['pass', None, 'warn']), 'warn')
        self.assertEqual(me_worst_status(['warn', 'fail', 'pass']), 'fail')
        self.assertIsNone(me_worst_status([None, '']))



class MEInspectionModuleTests(TestCase):
    """ME Inspection: สิทธิ์ (write_maintenance / write_cbm / superuser), สร้าง-แก้ใบงาน และ API ค้นหาเครื่องจักร"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, MEInspection
        cls.MEInspection = MEInspection
        cls.superuser = User.objects.create_superuser('me_admin', 'me@example.com', 'pass-12345-x')
        cls.tech = User.objects.create_user('me_tech', password='pass-12345-x', is_staff=True)
        cls.tech.user_permissions.add(Permission.objects.get(codename='write_maintenance'))
        cls.cbm = User.objects.create_user('me_cbm', password='pass-12345-x', is_staff=True)
        cls.cbm.user_permissions.add(Permission.objects.get(codename='write_cbm'))
        cls.staff_no_perm = User.objects.create_user('me_staff', password='pass-12345-x', is_staff=True)
        cls.reader = User.objects.create_user('me_reader', password='pass-12345-x')
        cls.pump = Equipment.objects.create(
            equipment_id='P-101', name='ปั๊มน้ำดิบ', process='ระบบน้ำ', manufacturer='Grundfos',
            model='NK 80', capacity='120', head_size='35 m', power_kw=Decimal('22'), rpm='2950')
        Equipment.objects.create(equipment_id='P-102', name='ปั๊มสำรอง (ปลดระวาง)', process='ระบบน้ำ', is_active=False)
        cls.inspection = MEInspection.objects.create(equipment=cls.pump, created_by='me_tech')

    def _client(self, user):
        c = Client()
        c.force_login(user)
        return c

    def _payload(self, **extra):
        data = {'equipment': 'P-101', 'record_date': '2026-11-03', 'repair_group': 'G2',
                'department': 'ระบบน้ำ', 'brand': 'Grundfos', 'model_no': 'NK 80',
                'flow_m3h': '120', 'head_m': '35', 'motor_kw': '22', 'rpm': '2950', 'remark': 'เปลี่ยนลูกปืน'}
        data.update(extra)
        return data

    def test_writers_can_create_and_are_redirected_to_edit(self):
        for user in (self.tech, self.cbm, self.superuser):
            with self.subTest(user=user.username):
                resp = self._client(user).post(reverse('me_inspection_add'), self._payload())
                created = self.MEInspection.objects.latest('id')
                self.assertRedirects(resp, reverse('me_inspection_edit', args=[created.pk]))
                self.assertEqual(created.created_by, user.username)
                self.assertEqual(created.updated_by, user.username)
                self.assertEqual(created.status, 'repairing')
                self.assertEqual(created.motor_kw, Decimal('22'))

    def test_users_without_write_permission_cannot_create_or_edit(self):
        for user in (self.reader, self.staff_no_perm):
            with self.subTest(user=user.username):
                c = self._client(user)
                self.assertEqual(c.post(reverse('me_inspection_add'), self._payload()).status_code, 403)
                self.assertEqual(c.get(reverse('me_inspection_add')).status_code, 403)
                resp = c.post(reverse('me_inspection_edit', args=[self.inspection.pk]), self._payload(remark='แอบแก้'))
                self.assertEqual(resp.status_code, 403)
        self.inspection.refresh_from_db()
        self.assertIsNone(self.inspection.remark)

    def test_any_logged_in_user_can_view_list_and_inspection_read_only(self):
        c = self._client(self.reader)
        self.assertContains(c.get(reverse('me_inspection_list')), f'ME-{self.inspection.pk}')
        resp = c.get(reverse('me_inspection_edit', args=[self.inspection.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.context['can_edit'])
        self.assertEqual(Client().get(reverse('me_inspection_list')).status_code, 302)  # ต้อง login

    def test_edit_updates_record_and_updated_by(self):
        resp = self._client(self.cbm).post(reverse('me_inspection_edit', args=[self.inspection.pk]), self._payload(remark='ตรวจซ้ำ'))
        self.assertRedirects(resp, reverse('me_inspection_edit', args=[self.inspection.pk]))
        self.inspection.refresh_from_db()
        self.assertEqual(self.inspection.remark, 'ตรวจซ้ำ')
        self.assertEqual(self.inspection.updated_by, 'me_cbm')
        self.assertEqual(self.inspection.created_by, 'me_tech')

    def test_missing_or_unknown_equipment_is_a_form_error(self):
        c = self._client(self.tech)
        before = self.MEInspection.objects.count()
        for value in ('', 'NOPE-999'):
            with self.subTest(equipment=value):
                resp = c.post(reverse('me_inspection_add'), self._payload(equipment=value))
                self.assertEqual(resp.status_code, 200)
                self.assertTrue(resp.context['form'].errors['equipment'])
        self.assertEqual(self.MEInspection.objects.count(), before)

    def test_add_prefills_snapshot_from_equipment(self):
        resp = self._client(self.tech).get(reverse('me_inspection_add'), {'equipment': 'P-101'})
        initial = resp.context['form'].initial
        self.assertEqual(initial['brand'], 'Grundfos')
        self.assertEqual(initial['flow_m3h'], Decimal('120'))
        self.assertIsNone(initial['head_m'])  # '35 m' แปลงเป็นตัวเลขไม่ได้ ปล่อยว่างให้ช่างกรอก
        self.assertEqual(initial['rpm'], Decimal('2950'))

    def test_record_date_defaults_to_thai_local_date(self):
        from datetime import datetime, timezone as dt_timezone
        from django.utils import timezone
        # 17:30 UTC = 00:30 ของวันถัดไปตามเวลาไทย
        utc_now = datetime(2026, 11, 2, 17, 30, tzinfo=dt_timezone.utc)
        with mock.patch.object(timezone, 'now', return_value=utc_now):
            resp = self._client(self.tech).get(reverse('me_inspection_add'))
            obj = self.MEInspection.objects.create(equipment=self.pump)
        self.assertEqual(str(resp.context['form'].initial['record_date']), '2026-11-03')
        self.assertEqual(str(obj.record_date), '2026-11-03')

    def test_equipment_search_returns_active_matches_only(self):
        c = self._client(self.reader)
        data = c.get(reverse('me_equipment_search_api'), {'q': 'ปั๊ม'}).json()['data']
        self.assertEqual([d['id'] for d in data], ['P-101'])
        self.assertEqual(data[0]['kw'], '22.00')
        self.assertEqual(data[0]['department'], 'ระบบน้ำ')
        self.assertEqual(c.get(reverse('me_equipment_search_api'), {'process': 'ลูกหีบ'}).json()['data'], [])

    def test_equipment_search_is_limited(self):
        from .models import Equipment
        Equipment.objects.bulk_create([Equipment(equipment_id=f'X-{i:03d}', name=f'เกียร์ {i}') for i in range(40)])
        data = self._client(self.reader).get(reverse('me_equipment_search_api'), {'q': 'เกียร์'}).json()['data']
        self.assertEqual(len(data), 30)


class MEInspectionPartsAndMemoryTests(TestCase):
    """ME Inspection ticket 03: ช่องอะไหล่, รูปก่อน/หลัง และ smart memory API"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, MEInspection
        cls.MEInspection = MEInspection
        cls.tech = User.objects.create_user('me3_tech', password='pass-12345-x', is_staff=True)
        cls.tech.user_permissions.add(Permission.objects.get(codename='write_maintenance'))
        cls.reader = User.objects.create_user('me3_reader', password='pass-12345-x')
        cls.pump = Equipment.objects.create(equipment_id='P-201', name='ปั๊มป้อนหม้อน้ำ', process='หม้อน้ำ 20 Bar')
        cls.other = Equipment.objects.create(equipment_id='P/202', name='ปั๊มรหัสมีทับ', process='หม้อน้ำ 20 Bar')
        cls.older = MEInspection.objects.create(
            equipment=cls.pump, record_date='2026-09-01', repair_group='G1', bearing_de_no='6205')
        cls.latest = MEInspection.objects.create(
            equipment=cls.pump, record_date='2026-10-15', repair_group='G3',
            bearing_de_no='6306-2RS', bearing_de_action='replace', oil_seal_nde_action='replace',
            seal_device_type='mech_seal', seal_device_action='replace',
            sleeve_od_mm=Decimal('45.000'), shaft_de_nominal=Decimal('30.000'), impeller_action='keep')
        MEInspection.objects.create(equipment=cls.other, record_date='2026-12-01', bearing_de_no='9999')

    def setUp(self):
        import shutil, tempfile
        from django.test import override_settings
        self._media = tempfile.mkdtemp()
        self._override = override_settings(MEDIA_ROOT=self._media)
        self._override.enable()
        self.addCleanup(self._override.disable)
        self.addCleanup(shutil.rmtree, self._media, ignore_errors=True)

    def _client(self, user):
        c = Client()
        c.force_login(user)
        return c

    def _api(self, eq_id, **params):
        return self._client(self.reader).get(reverse('me_inspection_last_api', args=[eq_id]), params)

    def test_last_api_returns_latest_inspection_of_that_machine(self):
        data = self._api('P-201').json()['data']
        self.assertEqual(data['inspection_id'], self.latest.pk)
        self.assertEqual(data['record_date'], '2026-10-15')
        self.assertEqual(data['repair_group'], 'G3')
        self.assertEqual(data['fields']['bearing_de_no'], '6306-2RS')
        self.assertEqual(data['fields']['sleeve_od_mm'], '45.000')
        self.assertEqual(data['fields']['shaft_de_nominal'], '30.000')
        self.assertNotIn('bearing_de_action', data['fields'])  # ไม่ดึงผลการเปลี่ยน มาเฉพาะสเปค
        self.assertNotIn('lube_grade', data['fields'])  # ช่องว่างไม่ส่ง
        self.assertEqual(data['replaced'], ['ลูกปืน DE', 'ออยซีล', 'แมคซีล'])

    def test_last_api_exclude_and_empty_and_slash_ids(self):
        self.assertEqual(self._api('P-201', exclude=self.latest.pk).json()['data']['inspection_id'], self.older.pk)
        self.assertIsNone(self._api('NO-SUCH').json()['data'])
        self.assertEqual(self._api('P/202').json()['data']['fields']['bearing_de_no'], '9999')

    def test_last_api_requires_login(self):
        self.assertEqual(Client().get(reverse('me_inspection_last_api', args=['P-201'])).status_code, 302)

    def _png_bytes(self):
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.new('RGB', (20, 10), 'red').save(buf, format='PNG')
        return buf.getvalue()

    def _payload(self, **extra):
        data = {'equipment': 'P-201', 'record_date': '2026-11-03', 'bearing_de_no': '6306',
                'bearing_de_action': 'replace', 'impeller_action': 'keep', 'impeller_reason': '',
                'sleeve_od_mm': '45.125', 'coupling_type': 'jaw', 'sight_glass_action': 'none'}
        data.update(extra)
        return data

    def test_create_saves_parts_and_photos(self):
        photo = SimpleUploadedFile('before.png', self._png_bytes(), content_type='image/png')
        resp = self._client(self.tech).post(reverse('me_inspection_add'), self._payload(photo_before=photo))
        created = self.MEInspection.objects.latest('id')
        self.assertRedirects(resp, reverse('me_inspection_edit', args=[created.pk]))
        self.assertEqual(created.bearing_de_action, 'replace')
        self.assertEqual(created.sleeve_od_mm, Decimal('45.125'))
        self.assertEqual(created.coupling_type, 'jaw')
        self.assertEqual(created.sight_glass_action, 'none')
        self.assertTrue(created.photo_before.name.startswith('me_inspection/photos/'))
        self.assertFalse(created.photo_after)

    def test_edit_without_new_photo_keeps_existing(self):
        photo = SimpleUploadedFile('after.png', self._png_bytes(), content_type='image/png')
        self._client(self.tech).post(reverse('me_inspection_edit', args=[self.latest.pk]), self._payload(photo_after=photo))
        self.latest.refresh_from_db()
        saved = self.latest.photo_after.name
        self.assertTrue(saved)
        self._client(self.tech).post(reverse('me_inspection_edit', args=[self.latest.pk]), self._payload(remark='แก้ข้อความ'))
        self.latest.refresh_from_db()
        self.assertEqual(self.latest.photo_after.name, saved)

    def test_non_image_or_oversized_photo_is_form_error(self):
        c = self._client(self.tech)
        before = self.MEInspection.objects.count()
        fake = SimpleUploadedFile('x.jpg', b'not an image', content_type='image/jpeg')
        resp = c.post(reverse('me_inspection_add'), self._payload(photo_before=fake))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context['form'].errors['photo_before'])
        with mock.patch('myapp.forms.ME_PHOTO_MAX_BYTES', 10):
            big = SimpleUploadedFile('big.png', self._png_bytes(), content_type='image/png')
            resp = c.post(reverse('me_inspection_add'), self._payload(photo_after=big))
        self.assertIn('ไฟล์รูปใหญ่เกิน 5 MB', resp.context['form'].errors['photo_after'])
        self.assertEqual(self.MEInspection.objects.count(), before)

    def test_invalid_part_choice_is_form_error(self):
        resp = self._client(self.tech).post(reverse('me_inspection_add'), self._payload(bearing_de_action='เปลี่ยน'))
        self.assertTrue(resp.context['form'].errors['bearing_de_action'])

    def test_new_form_defaults_parts_to_keep(self):
        form = self._client(self.tech).get(reverse('me_inspection_add')).context['form']
        self.assertEqual(form.initial['bearing_de_action'], 'keep')
        self.assertEqual(form.initial['shaft_action'], 'keep')
        self.assertNotIn('seal_device_type', form.initial)


class MEInspectionMeasurementTests(TestCase):
    """ME Inspection ticket 04: ค่าวัด Tab 2–5 — server คำนวณผลเองและไม่เชื่อค่าที่ client ส่งมา"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, MEInspection
        cls.MEInspection = MEInspection
        cls.cbm = User.objects.create_user('me4_cbm', password='pass-12345-x', is_staff=True)
        cls.cbm.user_permissions.add(Permission.objects.get(codename='write_cbm'))
        cls.pump = Equipment.objects.create(equipment_id='P-301', name='ปั๊มน้ำเย็น')

    def _post(self, **fields):
        data = {'equipment': 'P-301', 'record_date': '2026-11-03', **fields}
        c = Client()
        c.force_login(self.cbm)
        resp = c.post(reverse('me_inspection_add'), data)
        self.assertEqual(resp.status_code, 302, getattr(resp, 'context', None) and resp.context['form'].errors)
        return self.MEInspection.objects.latest('id')

    def test_iso_fit_results_are_computed_and_spoofed_values_ignored(self):
        obj = self._post(
            # 50 K7 → 49.982 – 50.007: ผ่าน
            housing_de_nominal='50', housing_de_m1='49.990', housing_de_m2='50.000',
            # 30 k7 → 30.002 – 30.023: 30.030 ไม่ผ่าน
            shaft_de_nominal='30', shaft_de_m1='30.010', shaft_de_m2='30.030',
            housing_de_result='fail', shaft_de_result='pass')  # ค่าปลอมจาก client
        self.assertEqual(obj.housing_de_result, 'pass')
        self.assertEqual(obj.shaft_de_result, 'fail')
        self.assertIsNone(obj.housing_nde_result)  # ไม่กรอก = ไม่ประเมิน

    def test_shaft_key_result_is_overridden_only_when_both_readings_present(self):
        auto = self._post(shaft_key_nominal='40', shaft_key_m1='39.990', shaft_key_m2='40.000', shaft_key_result='fail')
        self.assertEqual(auto.shaft_key_result, 'pass')  # 40 h7 → 39.975 – 40.000
        manual = self._post(shaft_key_nominal='40', shaft_key_m1='39.990', shaft_key_result='fail')
        self.assertEqual(manual.shaft_key_result, 'fail')  # วัดไม่ครบ ใช้ผลที่ผู้ตรวจเลือก

    def test_runout_result_is_worst_point(self):
        ok = self._post(runout_0_p1='0.02', runout_90_p4='-0.05', runout_result='fail')
        self.assertEqual(ok.runout_result, 'pass')
        bad = self._post(runout_0_p1='0.02', runout_270_p3='0.051')
        self.assertEqual(bad.runout_result, 'fail')
        self.assertIsNone(self._post().runout_result)

    def test_alignment_results_per_reading(self):
        obj = self._post(align_before_v_offset='0.12', align_after_v_offset='-0.06', align_after_h_angle='0.061',
                         align_after_v_offset_result='fail')
        self.assertEqual(obj.align_before_v_offset_result, 'fail')
        self.assertEqual(obj.align_after_v_offset_result, 'pass')
        self.assertEqual(obj.align_after_h_angle_result, 'fail')
        self.assertIsNone(obj.align_before_h_angle_result)

    def test_vibration_result_depends_on_motor_kw_and_includes_temperature(self):
        small = self._post(motor_kw='11', vib_onload_pump_de_h='2.5')
        self.assertEqual(small.vib_result, 'warn')  # ≤15 kW: 1.8 / 2.8
        large = self._post(motor_kw='22', vib_onload_pump_de_h='2.5')
        self.assertEqual(large.vib_result, 'pass')  # >15 kW: 2.8 / 4.5
        hot = self._post(motor_kw='22', vib_onload_pump_de_h='2.5', vib_onload_pump_nde_temp='86', vib_result='pass')
        self.assertEqual(hot.vib_result, 'fail')

    def test_manual_results_and_section_metadata_are_saved(self):
        obj = self._post(bore_result='fail', bore_reason='รูหลวม', pressure_2_result='pass',
                         vib_inspector='สมชาย', vib_date='2026-11-02', vib_onload_current='35.5',
                         key_h='8', bore_type='pulley')
        self.assertEqual(obj.bore_result, 'fail')
        self.assertEqual(obj.pressure_2_result, 'pass')
        self.assertEqual(obj.vib_inspector, 'สมชาย')
        self.assertEqual(str(obj.vib_date), '2026-11-02')
        self.assertEqual(obj.vib_onload_current, Decimal('35.50'))
        self.assertEqual(obj.key_h, Decimal('8.000'))
        self.assertEqual(obj.bore_type, 'pulley')

    def test_edit_recomputes_results(self):
        obj = self._post(align_after_h_offset='0.10')
        self.assertEqual(obj.align_after_h_offset_result, 'fail')
        c = Client()
        c.force_login(self.cbm)
        c.post(reverse('me_inspection_edit', args=[obj.pk]),
               {'equipment': 'P-301', 'record_date': '2026-11-03', 'align_after_h_offset': '0.03'})
        obj.refresh_from_db()
        self.assertEqual(obj.align_after_h_offset_result, 'pass')

    def test_form_page_renders_all_measurement_tabs(self):
        c = Client()
        c.force_login(self.cbm)
        html = c.get(reverse('me_inspection_add')).content.decode()
        for marker in ('id="me-tab-2"', 'id="me-tab-5"', 'name="runout_270_p4"', 'name="vib_onload_pump_nde_temp"',
                       'data-me-tol="align"', 'id="me-fit-hint-shaft_key"', '"K7": [-12, 6]'):
            self.assertIn(marker, html)
        self.assertNotIn('name="housing_de_result"', html)  # ช่องผลที่ระบบคำนวณไม่ให้กรอก

    def test_edit_succeeds_when_existing_photo_file_is_missing_on_disk(self):
        # ไฟล์รูปเดิมหายจากดิสก์ (เช่น ย้ายเซิร์ฟเวอร์) ต้องยังแก้ใบงานได้ ไม่ใช่ error 500
        obj = self._post()
        self.MEInspection.objects.filter(pk=obj.pk).update(photo_before='me_inspection/photos/missing.jpg')
        c = Client()
        c.force_login(self.cbm)
        resp = c.post(reverse('me_inspection_edit', args=[obj.pk]),
                      {'equipment': 'P-301', 'record_date': '2026-11-03', 'remark': 'แก้ไข'})
        self.assertEqual(resp.status_code, 302)
        obj.refresh_from_db()
        self.assertEqual(obj.photo_before.name, 'me_inspection/photos/missing.jpg')


class MEInspectionWorkflowTests(TestCase):
    """ME Inspection ticket 06: ลายเซ็น, ขั้นตอนอนุมัติ (สิทธิ์ตามสถานะ), การล็อก, เปิดกลับ และการลบ"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, MEInspection
        cls.MEInspection = MEInspection
        cls.su = User.objects.create_superuser('me6_head', 'h@example.com', 'pass-12345-x')
        cls.tech = User.objects.create_user('me6_tech', password='pass-12345-x', is_staff=True)
        cls.tech.user_permissions.add(Permission.objects.get(codename='write_maintenance'))
        cls.cbm = User.objects.create_user('me6_cbm', password='pass-12345-x', is_staff=True)
        cls.cbm.user_permissions.add(Permission.objects.get(codename='write_cbm'))
        cls.reader = User.objects.create_user('me6_reader', password='pass-12345-x')
        cls.pump = Equipment.objects.create(equipment_id='P-601', name='ปั๊มน้ำมันเตา')

    def setUp(self):
        import shutil, tempfile
        from django.test import override_settings
        media = tempfile.mkdtemp()
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)

    def _signature(self, size=(40, 20)):
        import base64, io
        from PIL import Image
        buf = io.BytesIO()
        Image.new('RGB', size, 'white').save(buf, format='PNG')
        return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()

    def _make(self, status='repairing', **sigs):
        obj = self.MEInspection.objects.create(equipment=self.pump, status=status, **sigs)
        return obj

    def _post(self, user, obj, action='save', **extra):
        c = Client()
        c.force_login(user)
        data = {'equipment': 'P-601', 'record_date': '2026-11-03', 'action': action, **extra}
        return c.post(reverse('me_inspection_edit', args=[obj.pk]), data)

    def _status_after(self, user, status, action, sigs=None, **extra):
        obj = self._make(status, **(sigs or {}))
        resp = self._post(user, obj, action, **extra)
        obj.refresh_from_db()
        return resp.status_code, obj.status

    def test_allowed_transitions(self):
        sig = {'tech_signature': 'me_inspection/signatures/t.png', 'cbm_signature': 'me_inspection/signatures/c.png',
               'head_signature': 'me_inspection/signatures/h.png'}
        cases = [
            (self.tech, 'repairing', 'forward', 'wait_cbm'),
            (self.cbm, 'wait_cbm', 'forward', 'wait_approval'),
            (self.cbm, 'wait_cbm', 'back', 'repairing'),
            (self.su, 'wait_approval', 'forward', 'approved'),
            (self.su, 'wait_approval', 'back', 'wait_cbm'),
            (self.su, 'approved', 'reopen', 'wait_approval'),
            (self.su, 'repairing', 'forward', 'wait_cbm'),
        ]
        for user, start, action, expected in cases:
            with self.subTest(user=user.username, start=start, action=action):
                code, status = self._status_after(user, start, action, sig)
                self.assertEqual(code, 302)
                self.assertEqual(status, expected)

    def test_disallowed_transitions_do_not_change_status(self):
        sig = {'tech_signature': 'me_inspection/signatures/t.png', 'cbm_signature': 'me_inspection/signatures/c.png'}
        cases = [
            # (ผู้ใช้, สถานะเริ่ม, ปุ่ม, status code ที่คาด)
            (self.cbm, 'repairing', 'forward', 200),      # แก้ได้ แต่ส่งต่อได้เฉพาะ write_maintenance
            (self.tech, 'repairing', 'back', 200),        # ไม่มี transition นี้
            (self.tech, 'repairing', 'approve', 200),     # ปุ่มที่ไม่มีอยู่จริง
            (self.tech, 'wait_cbm', 'forward', 403),      # ช่างแก้ใบที่รอ CBM ไม่ได้
            (self.cbm, 'wait_approval', 'forward', 403),  # อนุมัติได้เฉพาะ superuser
            (self.reader, 'repairing', 'forward', 403),
        ]
        for user, start, action, expected_code in cases:
            with self.subTest(user=user.username, start=start, action=action):
                code, status = self._status_after(user, start, action, sig)
                self.assertEqual(code, expected_code)
                self.assertEqual(status, start)

    def test_forward_requires_signature_of_that_stage(self):
        for user, start in ((self.tech, 'repairing'), (self.cbm, 'wait_cbm'), (self.su, 'wait_approval')):
            with self.subTest(start=start):
                obj = self._make(start)
                resp = self._post(user, obj, 'forward')
                self.assertEqual(resp.status_code, 200)
                self.assertTrue(resp.context['form'].non_field_errors())
                obj.refresh_from_db()
                self.assertEqual(obj.status, start)
                self.assertFalse(obj.tech_signature)

    def test_sign_and_forward_in_one_submit(self):
        obj = self._make()
        resp = self._post(self.tech, obj, 'forward', tech_name='สมชาย', tech_signature_data=self._signature())
        self.assertEqual(resp.status_code, 302)
        obj.refresh_from_db()
        self.assertEqual(obj.status, 'wait_cbm')
        self.assertEqual(obj.tech_name, 'สมชาย')
        self.assertTrue(obj.tech_signature.name.startswith('me_inspection/signatures/'))

    def test_signature_blank_keeps_clear_removes_and_wrong_stage_ignored(self):
        obj = self._make()
        self._post(self.tech, obj, tech_signature_data=self._signature())
        obj.refresh_from_db()
        saved = obj.tech_signature.name
        self._post(self.tech, obj, tech_signature_data='')
        obj.refresh_from_db()
        self.assertEqual(obj.tech_signature.name, saved)
        # ช่างเซ็นแทนหัวหน้าไม่ได้ (ไม่ใช่ขั้นของตัวเอง) — ระบบไม่นำไปใช้
        self._post(self.tech, obj, head_signature_data=self._signature())
        obj.refresh_from_db()
        self.assertFalse(obj.head_signature)
        self._post(self.tech, obj, tech_signature_clear='True')
        obj.refresh_from_db()
        self.assertFalse(obj.tech_signature)

    def test_cbm_cannot_sign_as_technician(self):
        # write_cbm แก้ใบสถานะ "กำลังซ่อม" ได้ แต่ลายเซ็นช่องช่างต้องเป็นผู้มี write_maintenance
        obj = self._make()
        resp = self._post(self.cbm, obj, tech_signature_data=self._signature())
        self.assertEqual(resp.status_code, 302)
        obj.refresh_from_db()
        self.assertFalse(obj.tech_signature)
        c = Client()
        c.force_login(self.cbm)
        cards = c.get(reverse('me_inspection_edit', args=[obj.pk])).context['signature_cards']
        self.assertFalse(any(signable for *_, signable in cards))

    def test_invalid_signature_is_form_error(self):
        import base64
        bad_cases = [
            'data:image/jpeg;base64,AAAA',
            'data:image/png;base64,@@not-base64@@',
            'data:image/png;base64,' + base64.b64encode(b'not a png').decode(),
        ]
        obj = self._make()
        for data in bad_cases:
            with self.subTest(data=data[:30]):
                resp = self._post(self.tech, obj, tech_signature_data=data)
                self.assertEqual(resp.status_code, 200)
                self.assertTrue(resp.context['form'].errors['tech_signature_data'])
        with mock.patch('myapp.forms.ME_SIGNATURE_MAX_BYTES', 10):
            resp = self._post(self.tech, obj, tech_signature_data=self._signature())
        self.assertIn('ไฟล์ลายเซ็นใหญ่เกิน 500 KB', resp.context['form'].errors['tech_signature_data'])

    def test_approve_sets_approved_at_and_reopen_clears_it(self):
        obj = self._make('wait_approval')
        self._post(self.su, obj, 'forward', head_signature_data=self._signature())
        obj.refresh_from_db()
        self.assertEqual(obj.status, 'approved')
        self.assertIsNotNone(obj.approved_at)
        self._post(self.su, obj, 'reopen')
        obj.refresh_from_db()
        self.assertEqual(obj.status, 'wait_approval')
        self.assertIsNone(obj.approved_at)

    def test_approved_is_locked_for_non_superusers(self):
        obj = self._make('approved')
        for user in (self.tech, self.cbm):
            with self.subTest(user=user.username):
                self.assertEqual(self._post(user, obj, remark='แอบแก้').status_code, 403)
                c = Client()
                c.force_login(user)
                ctx = c.get(reverse('me_inspection_edit', args=[obj.pk])).context
                self.assertFalse(ctx['can_edit'])
                self.assertEqual(ctx['workflow_actions'], [])
        obj.refresh_from_db()
        self.assertIsNone(obj.remark)
        self.assertEqual(self._post(self.su, obj, remark='แก้โดยหัวหน้า').status_code, 302)

    def test_buttons_follow_permissions(self):
        obj = self._make('wait_cbm')
        c = Client()
        c.force_login(self.cbm)
        actions = [a for a, _, _ in c.get(reverse('me_inspection_edit', args=[obj.pk])).context['workflow_actions']]
        self.assertEqual(sorted(actions), ['back', 'forward'])
        c.force_login(self.tech)
        self.assertEqual(c.get(reverse('me_inspection_edit', args=[obj.pk])).context['workflow_actions'], [])

    def test_create_and_forward_from_add_page(self):
        c = Client()
        c.force_login(self.tech)
        resp = c.post(reverse('me_inspection_add'), {'equipment': 'P-601', 'record_date': '2026-11-03',
                                                     'action': 'forward', 'tech_signature_data': self._signature()})
        created = self.MEInspection.objects.latest('id')
        self.assertRedirects(resp, reverse('me_inspection_edit', args=[created.pk]))
        self.assertEqual(created.status, 'wait_cbm')
        self.assertEqual(created.created_by, 'me6_tech')

    def test_delete_is_superuser_only_and_post_only(self):
        obj = self._make()
        url = reverse('me_inspection_delete', args=[obj.pk])
        for user in (self.tech, self.cbm):
            c = Client()
            c.force_login(user)
            self.assertEqual(c.post(url).status_code, 403)
        c = Client()
        c.force_login(self.su)
        self.assertEqual(c.get(url).status_code, 405)
        self.assertRedirects(c.post(url), reverse('me_inspection_list'))
        self.assertFalse(self.MEInspection.objects.filter(pk=obj.pk).exists())


class MEInspectionReadinessTests(TestCase):
    """ME Inspection ticket 05: ความพร้อมเครื่องจักร 10 ข้อ (radio)"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, MEInspection
        cls.MEInspection = MEInspection
        cls.tech = User.objects.create_user('me5_tech', password='pass-12345-x', is_staff=True)
        cls.tech.user_permissions.add(Permission.objects.get(codename='write_maintenance'))
        cls.pump = Equipment.objects.create(equipment_id='P-501', name='ปั๊มน้ำทิ้ง')

    def _client(self):
        c = Client()
        c.force_login(self.tech)
        return c

    def _post(self, **fields):
        return self._client().post(reverse('me_inspection_add'),
                                   {'equipment': 'P-501', 'record_date': '2026-11-03', **fields})

    def test_valid_readiness_values_are_saved(self):
        values = {
            'ready_adjust_bolt_pump': 'wrong', 'ready_adjust_bolt_motor': 'none', 'ready_base': 'damaged',
            'ready_bolt_mark': 'no', 'ready_rotation_mark': 'yes', 'ready_coupling_guard': 'not_installed',
            'ready_air_breather': 'pink', 'ready_oil_seal': 'leak', 'ready_oil_level_gauge': 'grease',
            'ready_oil_level': 'abnormal',
        }
        self.assertEqual(self._post(**values).status_code, 302)
        obj = self.MEInspection.objects.latest('id')
        for name, value in values.items():
            self.assertEqual(getattr(obj, name), value, name)

    def test_unanswered_items_stay_empty(self):
        self.assertEqual(self._post(ready_base='ok').status_code, 302)
        obj = self.MEInspection.objects.latest('id')
        self.assertEqual(obj.ready_base, 'ok')
        self.assertIsNone(obj.ready_oil_seal)

    def test_value_outside_choices_is_form_error(self):
        before = self.MEInspection.objects.count()
        for name, value in (('ready_air_breather', 'green'), ('ready_oil_seal', 'ไม่รั่ว')):
            with self.subTest(field=name):
                resp = self._post(**{name: value})
                self.assertEqual(resp.status_code, 200)
                self.assertTrue(resp.context['form'].errors[name])
        self.assertEqual(self.MEInspection.objects.count(), before)

    def test_page_renders_ten_radio_groups_with_normal_values(self):
        resp = self._client().get(reverse('me_inspection_add'))
        cards = resp.context['readiness_cards']
        self.assertEqual(len(cards), 10)
        self.assertEqual([normal for _, _, _, normal in cards],
                         ['ok', 'ok', 'ok', 'yes', 'yes', 'yes', 'blue', 'no_leak', 'yes', 'ok'])
        html = resp.content.decode()
        self.assertIn('type="radio" name="ready_coupling_guard" value="not_installed"', html)
        self.assertNotIn('name="ready_base" value=""', html)  # ไม่มีตัวเลือกว่าง "---------"
        self.assertIn('id="meReadyAllNormal"', html)


class MEInspectionHistoryPrintTests(TestCase):
    """ME Inspection ticket 07: ตัวกรองหน้าประวัติ และหน้าพิมพ์ A4"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, MEInspection
        cls.reader = User.objects.create_user('me7_reader', password='pass-12345-x')
        pump = Equipment.objects.create(equipment_id='P-701', name='ปั๊มน้ำอ้อย')
        gear = Equipment.objects.create(equipment_id='G-702', name='เกียร์ลูกหีบ')
        cls.a = MEInspection.objects.create(equipment=pump, record_date='2026-10-01', department='ลูกหีบ',
                                            repair_group='G1', status='repairing', tech_name='สมชาย')
        cls.b = MEInspection.objects.create(equipment=gear, record_date='2026-10-15', department='หม้อต้ม',
                                            repair_group='G2', status='wait_cbm', remark='เปลี่ยนซีล')
        cls.c = MEInspection.objects.create(equipment=pump, record_date='2026-11-01', department='ลูกหีบ',
                                            repair_group='G2', status='approved',
                                            bearing_de_no='6306', bearing_de_action='replace',
                                            shaft_de_nominal=Decimal('30.000'), shaft_de_m1=Decimal('30.010'),
                                            shaft_de_result='pass', runout_0_p1=Decimal('0.020'),
                                            vib_onload_pump_de_h=Decimal('2.50'), ready_oil_seal='leak')

    def _ids(self, **params):
        c = Client()
        c.force_login(self.reader)
        resp = c.get(reverse('me_inspection_list'), params)
        self.assertEqual(resp.status_code, 200)
        return {obj.pk for obj in resp.context['page_obj']}, resp

    def test_each_filter(self):
        a, b, c = self.a.pk, self.b.pk, self.c.pk
        self.assertEqual(self._ids()[0], {a, b, c})
        self.assertEqual(self._ids(q='เกียร์')[0], {b})
        self.assertEqual(self._ids(q='P-701')[0], {a, c})
        self.assertEqual(self._ids(q='สมชาย')[0], {a})
        self.assertEqual(self._ids(q='ซีล')[0], {b})
        self.assertEqual(self._ids(process='ลูกหีบ')[0], {a, c})
        self.assertEqual(self._ids(group='G2')[0], {b, c})
        self.assertEqual(self._ids(status='approved')[0], {c})
        self.assertEqual(self._ids(date_from='2026-10-15')[0], {b, c})
        self.assertEqual(self._ids(date_to='2026-10-15')[0], {a, b})

    def test_filters_combine_and_keep_querystring(self):
        ids, resp = self._ids(process='ลูกหีบ', group='G2', date_from='2026-10-01', date_to='2026-11-30')
        self.assertEqual(ids, {self.c.pk})
        self.assertIn('process=', resp.context['querystring'])
        self.assertEqual(resp.context['process_choices'], ['ลูกหีบ', 'หม้อต้ม'])

    def test_bad_dates_are_ignored_with_message(self):
        for bad in ('2026-13-01', '2026-02-30', 'abc'):
            with self.subTest(date=bad):
                ids, resp = self._ids(date_from=bad)
                self.assertEqual(ids, {self.a.pk, self.b.pk, self.c.pk})
                self.assertIn('รูปแบบวันที่', ' '.join(str(m) for m in resp.context['messages']))

    def test_print_page_shows_values_with_thai_labels(self):
        c = Client()
        c.force_login(self.reader)
        resp = c.get(reverse('me_inspection_print', args=[self.c.pk]))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        for text in ('ME-%d' % self.c.pk, 'เสร็จสมบูรณ์ (อนุมัติแล้ว)', '6306', 'เปลี่ยน', 'ปั๊มน้ำอ้อย',
                     'ขนาด 30 · 0°–180° 30.01', '0.02', '2.5', 'รั่ว', 'ผ่าน'):
            self.assertIn(text, html)

    def test_print_page_without_photos_or_signatures(self):
        c = Client()
        c.force_login(self.reader)
        resp = c.get(reverse('me_inspection_print', args=[self.a.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn('รูปถ่ายหน้างาน', resp.content.decode())
        self.assertEqual(Client().get(reverse('me_inspection_print', args=[self.a.pk])).status_code, 302)

    def test_print_page_with_photo_and_signature(self):
        import shutil, tempfile
        from django.test import override_settings
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        with override_settings(MEDIA_ROOT=media):
            self.b.photo_after = SimpleUploadedFile('a.png', b'x', content_type='image/png')
            self.b.tech_signature = SimpleUploadedFile('t.png', b'x', content_type='image/png')
            self.b.save()
            c = Client()
            c.force_login(self.reader)
            html = c.get(reverse('me_inspection_print', args=[self.b.pk])).content.decode()
        self.assertIn('รูปถ่ายหน้างาน', html)
        self.assertIn(self.b.photo_after.url, html)
        self.assertIn(self.b.tech_signature.url, html)



class MEInspectionDashboardTests(TestCase):
    """ME Inspection ticket 08: KPI, ข้อมูลกราฟ และกรองช่วงวันที่"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, MEInspection
        cls.reader = User.objects.create_user('me8_reader', password='pass-12345-x')
        cls.pump = Equipment.objects.create(equipment_id='P-801', name='ปั๊ม A')
        cls.gear = Equipment.objects.create(equipment_id='G-802', name='เกียร์ B')
        Equipment.objects.create(equipment_id='X-803', name='ยังไม่เคยตรวจ')
        Equipment.objects.create(equipment_id='X-804', name='ปลดระวาง', is_active=False)
        mk = MEInspection.objects.create
        mk(equipment=cls.pump, record_date='2026-09-01', department='ลูกหีบ', repair_group='G1', status='approved',
           bearing_de_action='replace', vib_onload_pump_de_h=Decimal('2.10'), vib_onload_motor_nde_a=Decimal('1.20'))
        mk(equipment=cls.pump, record_date='2026-10-01', department='ลูกหีบ', repair_group='G1',
           oil_seal_nde_action='replace', seal_device_action='replace', runout_result='fail',
           vib_onload_pump_nde_v=Decimal('3.40'))
        mk(equipment=cls.gear, record_date='2026-10-20', department='หม้อต้ม', repair_group='G3',
           align_after_h_angle_result='fail', align_before_v_offset_result='fail', bearing_de_action='keep')
        mk(equipment=cls.gear, record_date='2026-11-02', align_before_v_offset_result='fail')  # alignment "ก่อน" ไม่นับ alert

    def _ctx(self, **params):
        c = Client()
        c.force_login(self.reader)
        resp = c.get(reverse('me_inspection_dashboard'), params)
        self.assertEqual(resp.status_code, 200)
        return resp.context

    def test_kpis(self):
        k = self._ctx()['kpis']
        self.assertEqual(k['total'], 4)
        self.assertEqual((k['inspected_equipment'], k['active_equipment']), (2, 3))
        self.assertEqual(k['coverage'], 66.7)
        self.assertEqual(k['approved'], 1)
        self.assertEqual(k['replaced'], 2)
        self.assertEqual(k['cbm_alert'], 2)  # runout fail + alignment หลัง fail

    def test_chart_rows(self):
        charts = {chart_id: dict(rows) for chart_id, _, rows in self._ctx()['bar_charts']}
        self.assertEqual(charts['meDeptChart'], {'ลูกหีบ': 2, 'หม้อต้ม': 1, 'ไม่ระบุ': 1})
        self.assertEqual(charts['meGroupChart']['G1'], 2)
        self.assertEqual(charts['meGroupChart']['G3'], 1)
        self.assertEqual(charts['meGroupChart']['ไม่ระบุ'], 1)
        self.assertEqual(charts['meSpareChart'],
                         {'ลูกปืน DE/NDE': 1, 'ออยซีล DE/NDE': 1, 'แมคซีล/ปะเก็น': 1, 'ปลอกเพลา': 0, 'ใบพัดปั๊ม': 0, 'เพลา': 0})

    def test_date_range_filters_everything(self):
        ctx = self._ctx(date_from='2026-10-01', date_to='2026-10-31')
        self.assertEqual(ctx['kpis']['total'], 2)
        self.assertEqual(ctx['kpis']['approved'], 0)
        self.assertEqual(dict(ctx['bar_charts'][0][2]), {'ลูกหีบ': 1, 'หม้อต้ม': 1})

    def test_vibration_trend_uses_max_onload_value_per_inspection(self):
        ctx = self._ctx(equipment='P-801')
        rows = [(str(day), motor, pump) for day, motor, pump in ctx['trend_rows']]
        self.assertEqual(rows, [('2026-09-01', Decimal('1.20'), Decimal('2.10')), ('2026-10-01', None, Decimal('3.40'))])
        self.assertEqual(self._ctx(equipment='G-802')['trend_rows'], [])
        self.assertIsNone(self._ctx(equipment='NOPE')['trend_equipment'])

    def test_coverage_ignores_inactive_equipment_and_replaced_counts_any_part(self):
        from .models import Equipment, MEInspection
        retired = Equipment.objects.get(pk='X-804')
        MEInspection.objects.create(equipment=retired, record_date='2026-10-05', lube_action='replace')
        MEInspection.objects.create(equipment=self.gear, record_date='2026-10-06', cover_action='replace')
        k = self._ctx()['kpis']
        self.assertEqual((k['inspected_equipment'], k['active_equipment']), (2, 3))  # เครื่องปลดระวางไม่นับ
        self.assertLessEqual(k['coverage'], 100)
        self.assertEqual(k['replaced'], 4)  # + สารหล่อลื่น + ฝาชน (นอก 6 กลุ่มในกราฟ)

    def test_empty_data_and_no_active_equipment(self):
        from .models import Equipment, MEInspection
        MEInspection.objects.all().delete()
        Equipment.objects.update(is_active=False)
        c = Client()
        c.force_login(self.reader)
        resp = c.get(reverse('me_inspection_dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['kpis']['total'], 0)
        self.assertIsNone(resp.context['kpis']['coverage'])
        self.assertNotIn('chart.js@', resp.content.decode())  # ไม่มีข้อมูล = ไม่โหลดไลบรารีกราฟ
        self.assertContains(resp, 'ยังไม่มีใบตรวจเช็คในช่วงที่เลือก')



class MaterialMasterImportTests(TestCase):
    """Step 1 ของ Material Master — model + command นำเข้าจาก Excel"""

    HEADERS = ['Material', 'Plant', 'Material Type', 'Base Unit of Measure', 'Material Group',
               'Purchasing Group', 'Material Description', 'PO Text EN', 'Last Change']

    def _make_xlsx(self, rows, sheet_title='All Materials'):
        import os
        import tempfile
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = sheet_title
        ws.append(self.HEADERS)
        for r in rows:
            ws.append(r)
        fd, path = tempfile.mkstemp(suffix='.xlsx')
        os.close(fd)
        wb.save(path)
        self.addCleanup(os.remove, path)
        return path

    def _run(self, path, *extra):
        from io import StringIO
        from django.core.management import call_command
        out = StringIO()
        call_command('import_material_master', path, *extra, stdout=out)
        return out.getvalue()

    ROWS = [
        ['000123', '1010', 'ZSP', 'EA', 'G01', 'P01', 'BEARING 6205', 'Bearing deep groove 6205', '05/01/2026'],
        ['4000999', '1010', 'ZOS', 'KG', 'G02', 'P02', 'GREASE EP2', 'Grease EP2 18kg', '31/12/2025'],
    ]

    def test_import_creates_rows_and_keeps_leading_zero(self):
        self._run(self._make_xlsx(self.ROWS))
        self.assertEqual(MaterialMaster.objects.count(), 2)
        m = MaterialMaster.objects.get(material_id='000123')
        self.assertEqual(m.short_desc, 'BEARING 6205')
        self.assertEqual(m.sap_last_change.isoformat(), '2026-01-05')
        self.assertEqual(m.source, 'sap_import')
        self.assertEqual(m.status, 'active')

    def test_import_is_idempotent_and_updates(self):
        path = self._make_xlsx(self.ROWS)
        self._run(path)
        self._run(path)
        self.assertEqual(MaterialMaster.objects.count(), 2)
        changed = [list(self.ROWS[0]), list(self.ROWS[1])]
        changed[0][6] = 'BEARING 6205 2RS'
        self._run(self._make_xlsx(changed))
        self.assertEqual(MaterialMaster.objects.get(material_id='000123').short_desc, 'BEARING 6205 2RS')
        self.assertEqual(MaterialMaster.objects.count(), 2)

    def test_dry_run_writes_nothing(self):
        self._run(self._make_xlsx(self.ROWS), '--dry-run')
        self.assertEqual(MaterialMaster.objects.count(), 0)

    def test_import_skips_blank_and_duplicate_ids(self):
        rows = self.ROWS + [list(self.ROWS[0]), ['', '1010', 'ZSP', 'EA', '', '', 'NO ID', '', '']]
        self._run(self._make_xlsx(rows))
        self.assertEqual(MaterialMaster.objects.count(), 2)

    def test_reimport_keeps_inactive_status_and_manual_rows(self):
        path = self._make_xlsx(self.ROWS)
        self._run(path)
        MaterialMaster.objects.filter(material_id='000123').update(status='inactive')
        MaterialMaster.objects.filter(material_id='4000999').update(
            source='lamy_form', short_desc='แก้ด้วยมือ')
        out = self._run(path)
        self.assertEqual(MaterialMaster.objects.get(material_id='000123').status, 'inactive')
        m = MaterialMaster.objects.get(material_id='4000999')
        self.assertEqual(m.short_desc, 'แก้ด้วยมือ')
        self.assertEqual(m.source, 'lamy_form')
        self.assertIn("'preserved_manual': 1", out)

    def test_materials_permission_and_group_exist(self):
        from django.contrib.auth.models import Group
        group = Group.objects.get(name='Materials Staff')
        self.assertTrue(group.permissions.filter(codename='write_materials').exists())


class MaterialMasterReadPagesTests(TestCase):
    """Step 2 — หน้า list / detail / search API"""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user('reader', password='pw')
        for i in range(55):
            MaterialMaster.objects.create(
                material_id=f'4000{i:04d}', short_desc=f'BEARING {i}' if i % 2 == 0 else f'GREASE {i}',
                material_type='ZSP' if i % 2 == 0 else 'ZOS', uom='EA', material_group='G1')
        MaterialMaster.objects.create(material_id='9999', short_desc='OLD BEARING', status='inactive')

    def setUp(self):
        self.client.login(username='reader', password='pw')

    def test_login_required(self):
        self.client.logout()
        for url in (reverse('material_list'), reverse('api_material_search')):
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_list_paginates_20(self):
        r = self.client.get(reverse('material_list'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.context['page']), 20)
        self.assertEqual(r.context['page'].paginator.num_pages, 3)
        self.assertEqual(r.context['total'], 56)

    def test_list_search_and_filters(self):
        r = self.client.get(reverse('material_list'), {'q': 'grease', 'type': 'ZOS'})
        self.assertEqual(r.context['total'], 27)
        r = self.client.get(reverse('material_list'), {'status': 'inactive'})
        self.assertEqual(r.context['total'], 1)

    def test_detail_page(self):
        m = MaterialMaster.objects.get(material_id='40000001')
        r = self.client.get(reverse('material_detail', args=[m.pk]))
        self.assertContains(r, '40000001')
        self.assertEqual(self.client.get(reverse('material_detail', args=[999999])).status_code, 404)

    def test_search_api_json(self):
        r = self.client.get(reverse('api_material_search'), {'q': 'bearing'})
        data = r.json()['data']
        self.assertEqual(len(data), 20)
        self.assertEqual(set(data[0]), {'id', 'material_id', 'short_desc', 'po_text', 'uom', 'material_type'})
        self.assertNotIn('9999', [d['material_id'] for d in data])  # inactive ถูกซ่อน
        self.assertEqual(self.client.get(reverse('api_material_search'), {'q': 'b'}).json(), {'data': []})


class MaterialMasterFormTests(TestCase):
    """Step 3 — ฟอร์มเพิ่ม/แก้ Material, เลขซ้ำ, เตือนชื่อคล้าย, สิทธิ์"""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        cls.writer = User.objects.create_user('writer', password='pw', is_staff=True)
        cls.writer.groups.add(Group.objects.get(name='Materials Staff'))
        cls.plain_staff = User.objects.create_user('plain', password='pw', is_staff=True)
        cls.reader = User.objects.create_user('reader2', password='pw')
        cls.existing = MaterialMaster.objects.create(
            material_id='40001177', short_desc='Bearing 6205 ZZ', material_type='ZSP', uom='EA')

    def _login(self, name):
        self.client.login(username=name, password='pw')

    def _payload(self, **over):
        data = {'material_id': '40009999', 'material_type': 'ZSP', 'uom': 'EA', 'material_group': '',
                'purchasing_group': '', 'plant': '1010', 'short_desc': 'Hydraulic hose 1/2 inch',
                'po_text': '', 'status': 'active'}
        data.update(over)
        return data

    def test_permission_required(self):
        url = reverse('material_add')
        self.assertEqual(self.client.get(url).status_code, 302)  # ยังไม่ login
        self._login('reader2')
        self.assertEqual(self.client.get(url).status_code, 403)
        self._login('plain')
        self.assertEqual(self.client.get(url).status_code, 403)
        self._login('writer')
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_add_new_material(self):
        self._login('writer')
        r = self.client.post(reverse('material_add'), self._payload())
        m = MaterialMaster.objects.get(material_id='40009999')
        self.assertRedirects(r, reverse('material_detail', args=[m.pk]))
        self.assertEqual(m.source, 'lamy_form')
        self.assertEqual(m.created_by, self.writer)
        self.assertEqual(m.updated_by, self.writer)

    def test_duplicate_or_blank_id_rejected(self):
        self._login('writer')
        r = self.client.post(reverse('material_add'), self._payload(material_id='40001177'))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context['form'].errors['material_id'])
        r = self.client.post(reverse('material_add'), self._payload(material_id='  '))
        self.assertTrue(r.context['form'].errors['material_id'])
        self.assertEqual(MaterialMaster.objects.count(), 1)

    def test_similar_name_warns_then_confirms(self):
        self._login('writer')
        data = self._payload(material_id='40008888', short_desc='BEARING 6205 ZZ.')
        r = self.client.post(reverse('material_add'), data)
        self.assertEqual(r.status_code, 200)
        self.assertEqual([m.material_id for m in r.context['similar']], ['40001177'])
        self.assertFalse(MaterialMaster.objects.filter(material_id='40008888').exists())
        data['confirm_similar'] = '1'
        r = self.client.post(reverse('material_add'), data)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(MaterialMaster.objects.filter(material_id='40008888').exists())

    def test_edit_and_deactivate(self):
        self._login('writer')
        url = reverse('material_edit', args=[self.existing.pk])
        r = self.client.post(url, self._payload(material_id='40001177', short_desc='Bearing 6205 ZZ', status='inactive'))
        self.assertEqual(r.status_code, 302)  # ชื่อไม่เปลี่ยน -> ไม่เตือนตัวเอง
        self.existing.refresh_from_db()
        self.assertEqual(self.existing.status, 'inactive')
        self.assertEqual(self.existing.updated_by, self.writer)

    def test_similar_api(self):
        self._login('reader2')
        r = self.client.get(reverse('api_material_similar'), {'desc': 'bearing 6205 zz'})
        self.assertEqual([d['material_id'] for d in r.json()['data']], ['40001177'])
        r = self.client.get(reverse('api_material_similar'), {'desc': 'bearing 6205 zz', 'exclude': self.existing.pk})
        self.assertEqual(r.json()['data'], [])
        self.assertEqual(self.client.get(reverse('api_material_similar')).json(), {'data': []})


class MaterialMasterBOMTests(TestCase):
    """Step 4 — ผูก BOM กับ Material Master, ใช้ที่ไหน, command ผูกย้อนหลัง"""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from .models import Equipment, EquipmentBOM
        cls.EquipmentBOM = EquipmentBOM
        cls.user = User.objects.create_user('eqstaff', password='pw', is_staff=True)
        cls.user.groups.add(Group.objects.get(name='Equipment Staff'))
        cls.eq = Equipment.objects.create(equipment_id='EQ-001', name='ปั๊มทดสอบ')
        cls.mat = MaterialMaster.objects.create(material_id='40001177', short_desc='BEARING 6205', uom='EA')
        cls.inactive = MaterialMaster.objects.create(material_id='40000001', short_desc='OLD PART', status='inactive')

    def setUp(self):
        self.client.login(username='eqstaff', password='pw')

    def _add(self, **data):
        base = {'qty': 2, 'location': 'Store A', 'stock_qty': 0}
        base.update(data)
        return self.client.post(reverse('bom_add', args=['EQ-001']), base)

    def test_add_bom_with_material_fills_part_fields(self):
        self._add(material=self.mat.pk)
        bom = self.EquipmentBOM.objects.get()
        self.assertEqual(bom.material, self.mat)
        self.assertEqual(bom.part_no, '40001177')
        self.assertEqual(bom.part_name, 'BEARING 6205')

    def test_add_bom_manual_still_works_and_requires_fields(self):
        self._add(part_no='X-1', part_name='ของเดิม')
        self.assertEqual(self.EquipmentBOM.objects.get().material, None)
        self._add(part_no='', part_name='')
        self.assertEqual(self.EquipmentBOM.objects.count(), 1)  # ไม่เลือก material และไม่กรอก -> ไม่บันทึก

    def test_inactive_material_cannot_be_newly_linked(self):
        self._add(material=self.inactive.pk)
        self.assertEqual(self.EquipmentBOM.objects.count(), 0)

    def test_edit_bom_relink_overrides_free_text(self):
        bom = self.EquipmentBOM.objects.create(equipment=self.eq, part_no='old', part_name='old name')
        self.client.post(reverse('bom_edit', args=[bom.pk]),
                         {'material': self.mat.pk, 'part_no': 'old', 'part_name': 'old name', 'qty': 1, 'stock_qty': 0})
        bom.refresh_from_db()
        self.assertEqual((bom.material, bom.part_no), (self.mat, '40001177'))

    def test_protect_blocks_material_delete(self):
        from django.db.models import ProtectedError
        self.EquipmentBOM.objects.create(equipment=self.eq, part_no='40001177', part_name='x', material=self.mat)
        with self.assertRaises(ProtectedError):
            self.mat.delete()

    def test_detail_shows_where_used(self):
        self.EquipmentBOM.objects.create(equipment=self.eq, part_no='40001177', part_name='x', material=self.mat)
        r = self.client.get(reverse('material_detail', args=[self.mat.pk]))
        self.assertContains(r, 'EQ-001')
        self.assertEqual(len(r.context['bom_lines']), 1)

    def test_link_command_matches_trimmed_exact_only(self):
        from io import StringIO
        from django.core.management import call_command
        a = self.EquipmentBOM.objects.create(equipment=self.eq, part_no=' 40001177 ', part_name='a')
        b = self.EquipmentBOM.objects.create(equipment=self.eq, part_no='40001177X', part_name='b')
        out = StringIO()
        call_command('link_material_master', '--dry-run', stdout=out)
        a.refresh_from_db()
        self.assertIsNone(a.material)
        call_command('link_material_master', stdout=out)
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual(a.material, self.mat)
        self.assertIsNone(b.material)
        self.assertIn('40001177X', out.getvalue())

    def test_equipment_page_renders_material_picker(self):
        self.EquipmentBOM.objects.create(equipment=self.eq, part_no='40001177', part_name='x', material=self.mat)
        r = self.client.get(reverse('equipment_data_detail', args=['EQ-001']))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'relative" data-material-picker>', count=2)  # ฟอร์มแก้ไข 1 แถว + ฟอร์มเพิ่ม
        self.assertContains(r, reverse('material_detail', args=[self.mat.pk]))


class MaterialMasterInventoryTests(TestCase):
    """Step 5 — ผูก Inventory/เครื่องมือกับ Material Master (1 Material = 1 รายการคลัง)"""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from .models import InventoryItem
        cls.InventoryItem = InventoryItem
        cls.inv_user = User.objects.create_user('invstaff', password='pw', is_staff=True)
        cls.inv_user.groups.add(Group.objects.get(name='Inventory Staff'))
        cls.tool_user = User.objects.create_user('toolstaff', password='pw', is_staff=True)
        cls.tool_user.groups.add(Group.objects.get(name='Tools Staff'))
        cls.zsp = MaterialMaster.objects.create(material_id='40001177', short_desc='BEARING 6205', uom='EA', material_type='ZSP')
        cls.zos = MaterialMaster.objects.create(material_id='40001180', short_desc='GREASE EP2', uom='KG', material_type='ZOS')
        cls.old = MaterialMaster.objects.create(material_id='40000001', short_desc='OLD', status='inactive')

    def _post(self, name, url_name, payload, args=()):
        self.client.login(username=name, password='pw')
        return self.client.post(reverse(url_name, args=args), json.dumps(payload), content_type='application/json')

    def test_add_item_with_material_fills_code_name_unit_category(self):
        r = self._post('invstaff', 'api_inventory_add_item', {'material': self.zsp.pk})
        self.assertTrue(r.json()['success'])
        item = self.InventoryItem.objects.get()
        self.assertEqual((item.code, item.name, item.unit, item.category, item.material),
                         ('40001177', 'BEARING 6205', 'EA', 'spares', self.zsp))
        self._post('invstaff', 'api_inventory_add_item', {'material': self.zos.pk})
        self.assertEqual(self.InventoryItem.objects.get(material=self.zos).category, 'consumables')

    def test_code_forced_to_material_id_even_if_client_sends_other(self):
        self._post('invstaff', 'api_inventory_add_item', {'material': self.zsp.pk, 'code': 'WRONG', 'name': 'ชื่อเอง', 'unit': 'ตัว'})
        item = self.InventoryItem.objects.get()
        self.assertEqual((item.code, item.name, item.unit), ('40001177', 'ชื่อเอง', 'ตัว'))

    def test_one_material_one_item(self):
        self._post('invstaff', 'api_inventory_add_item', {'material': self.zsp.pk})
        r = self._post('invstaff', 'api_inventory_add_item', {'material': self.zsp.pk})
        self.assertEqual(r.status_code, 400)
        self.assertIn('แผนกนี้มีรายการนี้อยู่แล้ว', r.json()['error'])
        self.assertEqual(self.InventoryItem.objects.count(), 1)

    def test_same_material_other_department_adds_stock_row_not_new_item(self):
        self._post('invstaff', 'api_inventory_add_item', {'material': self.zsp.pk, 'department': 'mill_a'})
        r = self._post('invstaff', 'api_inventory_add_item',
                       {'material': self.zsp.pk, 'department': 'lathe', 'initial_stock': 3, 'min_stock': 1})
        self.assertTrue(r.json()['success'])
        item = self.InventoryItem.objects.get()
        self.assertEqual(sorted(item.stocks.values_list('department', flat=True)), ['lathe', 'mill_a'])
        self.assertEqual(item.stock_in('lathe'), 3)
        self.assertEqual(item.stock_in('mill_a'), 0)

    def test_inactive_or_missing_material_rejected(self):
        self.assertEqual(self._post('invstaff', 'api_inventory_add_item', {'material': self.old.pk}).status_code, 400)
        self.assertEqual(self._post('invstaff', 'api_inventory_add_item', {'material': 999999}).status_code, 400)
        self.assertEqual(self._post('invstaff', 'api_inventory_add_item', {'material': 'abc'}).status_code, 400)

    def test_legacy_add_without_material_unchanged(self):
        r = self._post('invstaff', 'api_inventory_add_item', {'code': 'OLD-1', 'name': 'ของเดิม'})
        self.assertTrue(r.json()['success'])
        self.assertIsNone(self.InventoryItem.objects.get().material)

    def test_update_item_link_keep_and_unlink(self):
        item = self.InventoryItem.objects.create(code='OLD-1', name='ของเดิม')
        url = ('invstaff', 'api_inventory_update_item')
        # ผูก
        self._post(*url, {'material': self.zsp.pk, 'name': 'ของเดิม', 'code': 'OLD-1'}, args=[item.pk])
        item.refresh_from_db()
        self.assertEqual((item.material, item.code), (self.zsp, '40001177'))
        # ไม่ส่ง key material -> คงการผูกและคงรหัสตาม Material ID
        self._post(*url, {'code': 'HACK', 'name': 'แก้ชื่อ'}, args=[item.pk])
        item.refresh_from_db()
        self.assertEqual((item.material, item.code, item.name), (self.zsp, '40001177', 'แก้ชื่อ'))
        # ส่งค่าว่าง -> ล้างการผูก
        self._post(*url, {'material': '', 'code': '40001177', 'name': 'แก้ชื่อ'}, args=[item.pk])
        item.refresh_from_db()
        self.assertIsNone(item.material)

    def test_tools_type_add_with_material(self):
        r = self._post('toolstaff', 'api_tools_type_add', {'material': self.zsp.pk, 'department': 'lathe'})
        self.assertTrue(r.json()['success'])
        item = self.InventoryItem.objects.get()
        self.assertEqual((item.category, item.code, item.material, item.department), ('tools', '40001177', self.zsp, 'lathe'))

    def test_protect_blocks_material_delete(self):
        from django.db.models import ProtectedError
        self.InventoryItem.objects.create(code='40001177', name='x', material=self.zsp)
        with self.assertRaises(ProtectedError):
            self.zsp.delete()

    def test_detail_shows_inventory_and_pages_render(self):
        item = self.InventoryItem.objects.create(code='40001177', name='BEARING 6205', material=self.zsp)
        self.client.login(username='invstaff', password='pw')
        self.assertContains(self.client.get(reverse('material_detail', args=[self.zsp.pk])), 'BEARING 6205')
        r = self.client.get(reverse('inventory_stock_card', args=[item.pk]))
        self.assertContains(r, 'id="ei_material" value="%d"' % self.zsp.pk)
        self.assertContains(self.client.get(reverse('inventory_dashboard')), 'id="ai_msearch"')
        self.client.login(username='toolstaff', password='pw')
        self.assertContains(self.client.get(reverse('tools_type_list')), 'id="at_msearch"')

    def test_link_command_covers_inventory(self):
        from io import StringIO
        from django.core.management import call_command
        a = self.InventoryItem.objects.create(code=' 40001177 ', name='a')
        b = self.InventoryItem.objects.create(code='NOPE', name='b')
        out = StringIO()
        call_command('link_material_master', '--dry-run', stdout=out)
        a.refresh_from_db()
        self.assertIsNone(a.material)
        call_command('link_material_master', stdout=out)
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual(a.material, self.zsp)
        self.assertIsNone(b.material)
        self.assertIn('NOPE', out.getvalue())


class InventoryStockPerDepartmentTests(TestCase):
    """สต็อกแยกตามแผนก — 1 รายการ หลายแผนก แต่ละแผนกถือยอดของตัวเอง"""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from .models import InventoryItem, InventoryStock, InventoryTransaction
        cls.Item, cls.Stock, cls.Tx = InventoryItem, InventoryStock, InventoryTransaction
        cls.user = User.objects.create_user('invstaff2', password='pw', is_staff=True)
        cls.user.groups.add(Group.objects.get(name='Inventory Staff'))

    def setUp(self):
        self.client.login(username='invstaff2', password='pw')
        self.item = self.Item.objects.create(code='P-1', name='ตลับลูกปืน', category='spares', department='mill_a')

    def _post(self, url_name, payload, args=()):
        return self.client.post(reverse(url_name, args=args), json.dumps(payload), content_type='application/json')

    def _receive(self, dept, qty):
        r = self._post('api_inventory_receive', {'item_id': self.item.pk, 'dept': dept, 'quantity': qty, 'po_number': 'PO1'})
        self.assertTrue(r.json()['success'], r.content)
        return r.json()['new_stock']

    def test_receive_and_issue_are_isolated_per_department(self):
        self.assertEqual(self._receive('mill_a', 5), 5)
        self.assertEqual(self._receive('lathe', 2), 2)  # แผนกใหม่: สร้างแถวอัตโนมัติ
        r = self._post('api_inventory_checkout', {'item_id': self.item.pk, 'dept': 'lathe', 'quantity': 3, 'employee': 'ก', 'note': 'เปลี่ยนอะไหล่'})
        self.assertEqual(r.status_code, 400)  # lathe มีแค่ 2 แม้รวมทุกแผนกจะมี 7
        r = self._post('api_inventory_checkout', {'item_id': self.item.pk, 'dept': 'lathe', 'quantity': 2, 'employee': 'ก', 'note': 'เปลี่ยนอะไหล่'})
        self.assertEqual(r.json()['new_stock'], 0)
        self.item.refresh_from_db()
        self.assertEqual((self.item.stock_in('mill_a'), self.item.stock_in('lathe'), self.item.stock), (5, 0, 5))

    def test_low_stock_is_per_department(self):
        self.Stock.objects.create(item=self.item, department='mill_a', stock=5, min_stock=2)
        self.Stock.objects.create(item=self.item, department='lathe', stock=1, min_stock=2)
        by_dept = {s.department: s.is_low_stock for s in self.item.stocks.all()}
        self.assertEqual(by_dept, {'mill_a': False, 'lathe': True})
        r = self.client.get(reverse('inventory_dashboard'))
        self.assertEqual(r.context['low_stock_count'], 1)

    def test_return_limited_to_that_departments_issued(self):
        self._receive('mill_a', 5)
        self._receive('lathe', 5)
        self._post('api_inventory_checkout', {'item_id': self.item.pk, 'dept': 'mill_a', 'quantity': 2, 'employee': 'ก', 'note': 'เปลี่ยนอะไหล่'})
        r = self._post('api_inventory_checkout', {'item_id': self.item.pk, 'dept': 'lathe', 'type': 'return', 'quantity': 1, 'employee': 'ก'})
        self.assertEqual(r.status_code, 400)  # lathe ไม่เคยเบิก จึงคืนไม่ได้
        r = self._post('api_inventory_checkout', {'item_id': self.item.pk, 'dept': 'mill_a', 'type': 'return', 'quantity': 2, 'employee': 'ก'})
        self.assertEqual(r.json()['new_stock'], 5)

    def test_loan_uses_owner_department_stock(self):
        self._receive('mill_a', 4)
        self._receive('lathe', 1)
        base = {'item_id': self.item.pk, 'to_department': 'boiler_20', 'employee': 'ก'}
        r = self._post('api_inventory_loan', {**base, 'from_department': 'lathe', 'quantity': 2})
        self.assertEqual(r.status_code, 400)  # lathe มี 1
        r = self._post('api_inventory_loan', {**base, 'from_department': 'mill_a', 'quantity': 3})
        self.assertEqual(r.json()['new_stock'], 1)
        # ยอดค้างคืนนับต่อเจ้าของ: lathe ไม่ได้ให้ยืม จึงรับคืนในนามของ lathe ไม่ได้
        r = self._post('api_inventory_loan', {**base, 'type': 'loan_return', 'from_department': 'lathe', 'quantity': 1})
        self.assertEqual(r.status_code, 400)
        r = self._post('api_inventory_loan', {**base, 'type': 'loan_return', 'from_department': 'mill_a', 'quantity': 4})
        self.assertEqual(r.status_code, 400)  # เกินที่ยืม
        r = self._post('api_inventory_loan', {**base, 'type': 'loan_return', 'from_department': 'mill_a', 'quantity': 3})
        self.assertEqual(r.json()['new_stock'], 4)

    def test_pages_render_item_in_two_departments(self):
        self._receive('mill_a', 5)
        self._receive('lathe', 2)
        r = self.client.get(reverse('inventory_list'))
        self.assertEqual(len(r.context['items']), 2)  # 1 รายการ × 2 แผนก = 2 แถว
        self.assertEqual({row.department: row.stock for row in r.context['items']}, {'mill_a': 5, 'lathe': 2})
        self.assertEqual(len(self.client.get(reverse('inventory_list'), {'dept': 'lathe'}).context['items']), 1)
        self.assertEqual(len(self.client.get(reverse('inventory_list'), {'status': 'out'}).context['items']), 0)
        r = self.client.get(reverse('inventory_stock_card', args=[self.item.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.context['stocks']), 2)
        self.assertContains(r, 'ยอดรวมทุกแผนก')
        self.assertEqual(self.client.get(reverse('inventory_dept_detail', args=['lathe'])).status_code, 200)
        self.assertEqual(self.client.get(reverse('inventory_dept_summary')).status_code, 200)

    def test_update_item_sets_min_max_for_one_department_only(self):
        self._receive('mill_a', 5)
        self._receive('lathe', 2)
        r = self._post('api_inventory_update_item', {'name': 'ตลับลูกปืน', 'code': 'P-1', 'dept': 'lathe',
                                                    'min_stock': 4, 'max_stock': 9, 'location': 'B2'}, args=[self.item.pk])
        self.assertTrue(r.json()['success'], r.content)
        lathe, mill = self.item.stocks.get(department='lathe'), self.item.stocks.get(department='mill_a')
        self.assertEqual((lathe.min_stock, lathe.max_stock, lathe.location), (4, 9, 'B2'))
        self.assertEqual((mill.min_stock, mill.location), (0, ''))
        self.assertTrue(lathe.is_low_stock)  # 2 <= 4

    # ---------- เบิกต้องมีเครื่องจักรหรือเหตุผล ----------
    def test_issue_requires_equipment_or_reason(self):
        self._receive('mill_a', 5)
        base = {'item_id': self.item.pk, 'dept': 'mill_a', 'quantity': 1, 'employee': 'ก'}
        r = self._post('api_inventory_checkout', base)
        self.assertEqual(r.status_code, 400)
        self.assertIn('เครื่องจักร', r.json()['error'])
        self.assertEqual(self._post('api_inventory_checkout', {**base, 'note': '   '}).status_code, 400)
        self.assertTrue(self._post('api_inventory_checkout', {**base, 'note': 'เครื่องยังไม่อยู่ในระบบ'}).json()['success'])
        from .models import Equipment
        Equipment.objects.create(equipment_id='P-901', name='ปั๊มทดสอบ')
        self.assertTrue(self._post('api_inventory_checkout', {**base, 'equipment_id': 'P-901'}).json()['success'])
        self.assertEqual(self.item.stock_in('mill_a'), 3)

    def test_return_does_not_require_reason(self):
        self._receive('mill_a', 5)
        self._post('api_inventory_checkout', {'item_id': self.item.pk, 'dept': 'mill_a', 'quantity': 2, 'employee': 'ก', 'note': 'x'})
        r = self._post('api_inventory_checkout', {'item_id': self.item.pk, 'dept': 'mill_a', 'type': 'return', 'quantity': 1, 'employee': 'ก'})
        self.assertTrue(r.json()['success'])

    # ---------- นับ/ปรับยอด ----------
    def _adjust(self, dept, counted, reason='count_diff', note='', item=None):
        return self._post('api_inventory_adjust', {
            'dept': dept, 'reason': reason, 'note': note,
            'entries': [{'item_id': (item or self.item).pk, 'counted': counted}]})

    def test_adjust_up_down_and_match(self):
        self._receive('mill_a', 5)
        self._receive('lathe', 2)
        r = self._adjust('mill_a', 3)
        self.assertEqual((r.json()['adjusted'], r.json()['matched']), (1, 0))
        tx = self.Tx.objects.filter(tx_type='adjust').get()
        self.assertEqual((tx.quantity, tx.qty_before, tx.reason, tx.signed_quantity), (-2, 5, 'count_diff', -2))
        self.assertEqual((self.item.stock_in('mill_a'), self.item.stock_in('lathe')), (3, 2))  # แผนกอื่นไม่กระทบ
        self.assertEqual(self._adjust('mill_a', 7).json()['adjusted'], 1)
        r = self._adjust('mill_a', 7)  # ตรงกับระบบ ไม่สร้างรายการ
        self.assertEqual((r.json()['adjusted'], r.json()['matched']), (0, 1))
        self.assertEqual(self.Tx.objects.filter(tx_type='adjust').count(), 2)
        self.item.refresh_from_db()
        self.assertEqual(self.item.stock, 9)  # 7 + 2

    def test_adjust_needs_reason_and_note_for_other(self):
        self._receive('mill_a', 5)
        r = self._adjust('mill_a', 4, reason='')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self._adjust('mill_a', 4, reason='other').status_code, 400)
        self.assertEqual(self._adjust('mill_a', 4, reason='bogus').status_code, 400)
        self.assertEqual(self._adjust('mill_a', -1).status_code, 400)
        self.assertEqual(self.item.stock_in('mill_a'), 5)  # ไม่มีอะไรถูกบันทึก
        self.assertTrue(self._adjust('mill_a', 4, reason='other', note='ของแตกระหว่างขนย้าย').json()['success'])

    def test_adjust_is_all_or_nothing(self):
        other = self.Item.objects.create(code='P-2', name='สายพาน', category='spares', department='mill_a')
        self.Tx.objects.create(item=other, tx_type='receive', quantity=4, department='mill_a')
        self._receive('mill_a', 5)
        r = self._post('api_inventory_adjust', {'dept': 'mill_a', 'reason': '', 'entries': [
            {'item_id': self.item.pk, 'counted': 5},      # ตรง
            {'item_id': other.pk, 'counted': 1}]})        # มีส่วนต่างแต่ไม่มีเหตุผล
        self.assertEqual(r.status_code, 400)
        self.assertEqual(other.stock_in('mill_a'), 4)
        self.assertFalse(self.Tx.objects.filter(tx_type='adjust').exists())

    def test_adjust_requires_inventory_permission(self):
        self._receive('mill_a', 5)
        User.objects.create_user('nogroup', password='pw', is_staff=True)
        self.client.login(username='nogroup', password='pw')
        self.assertEqual(self._adjust('mill_a', 1).status_code, 403)
        self.assertEqual(self.item.stock_in('mill_a'), 5)

    def test_count_page_and_adjust_display(self):
        self._receive('mill_a', 5)
        self._receive('lathe', 2)
        r = self.client.get(reverse('inventory_count'), {'dept': 'lathe'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([row.department for row in r.context['rows']], ['lathe'])
        self._adjust('lathe', 1)
        tx = self.Tx.objects.filter(tx_type='adjust').get()
        self.assertEqual(tx.signed_quantity, -1)
        card = self.client.get(reverse('inventory_stock_card', args=[self.item.pk]))
        self.assertContains(card, 'นับสต็อกพบส่วนต่าง')
        self.assertContains(card, 'ระบบ 2 → นับได้ 1')
        self.assertContains(self.client.get(reverse('inventory_tx_list')), '-1')

    # ---------- ยืมข้ามแผนก: ยอดอยู่ที่ผู้ยืม ----------
    def test_stock_card_shows_quantity_on_loan(self):
        self._receive('mill_a', 5)
        base = {'item_id': self.item.pk, 'from_department': 'mill_a', 'to_department': 'lathe', 'employee': 'ก'}
        self._post('api_inventory_loan', {**base, 'quantity': 3})
        r = self.client.get(reverse('inventory_stock_card', args=[self.item.pk]))
        self.assertEqual(r.context['loaned_total'], 3)
        self.assertContains(r, 'ถูกยืมอยู่ 3')
        self._post('api_inventory_loan', {**base, 'type': 'loan_return', 'quantity': 3})
        self.assertEqual(self.client.get(reverse('inventory_stock_card', args=[self.item.pk])).context['loaned_total'], 0)

    # ---------- เครื่องมือแยกจากสมุดสต็อก ----------
    def _tool_setup(self):
        from django.contrib.auth.models import Group
        from .models import ToolUnit
        tool_user = User.objects.create_user('toolstaff2', password='pw', is_staff=True)
        tool_user.groups.add(Group.objects.get(name='Tools Staff'))
        tool = self.Item.objects.create(code='T-1', name='ประแจ', category='tools', department='maintenance')
        unit = ToolUnit.objects.create(item=tool, unit_code='T-1-001', department='maintenance')
        return tool, unit, tool_user

    def test_tool_checkout_return_do_not_touch_inventory_ledger(self):
        tool, unit, tool_user = self._tool_setup()
        self.client.login(username='toolstaff2', password='pw')
        r = self._post('api_tools_checkout', {'tool_unit_id': unit.pk, 'borrower': 'สมชาย', 'department': 'lathe',
                                              'checkout_date': '2026-11-16'})
        self.assertTrue(r.json()['success'], r.content)
        unit.refresh_from_db()
        self.assertEqual(unit.status, 'checked_out')
        self.assertEqual(unit.checkouts.get().department, 'lathe')
        r = self._post('api_tools_return', {'tool_unit_id': unit.pk})
        self.assertTrue(r.json()['success'], r.content)
        unit.refresh_from_db()
        self.assertEqual(unit.status, 'available')
        self.assertFalse(self.Tx.objects.filter(item=tool).exists())
        self.assertFalse(self.Stock.objects.filter(item=tool).exists())

    def test_tool_type_add_creates_no_stock_row(self):
        from django.contrib.auth.models import Group
        tool_user = User.objects.create_user('toolstaff3', password='pw', is_staff=True)
        tool_user.groups.add(Group.objects.get(name='Tools Staff'))
        self.client.login(username='toolstaff3', password='pw')
        r = self._post('api_tools_type_add', {'code': 'T-9', 'name': 'คีม', 'department': 'lathe'})
        self.assertTrue(r.json()['success'], r.content)
        self.assertFalse(self.Stock.objects.filter(item__code='T-9').exists())

    def test_inventory_apis_reject_tools(self):
        tool, unit, _ = self._tool_setup()
        for url_name, payload in [
            ('api_inventory_checkout', {'quantity': 1, 'employee': 'ก', 'note': 'x', 'dept': 'maintenance'}),
            ('api_inventory_receive', {'quantity': 1, 'po_number': 'PO', 'dept': 'maintenance'}),
            ('api_inventory_loan', {'quantity': 1, 'employee': 'ก', 'to_department': 'lathe'}),
        ]:
            r = self._post(url_name, {'item_id': tool.pk, **payload})
            self.assertEqual(r.status_code, 400, url_name)
            self.assertIn('เครื่องมือ', r.json()['error'])
        r = self._post('api_inventory_adjust', {'dept': 'maintenance', 'reason': 'lost',
                                                'entries': [{'item_id': tool.pk, 'counted': 0}]})
        self.assertEqual(r.status_code, 400)
        self.assertFalse(self.Tx.objects.filter(item=tool).exists())

    def test_cannot_move_item_in_or_out_of_tools_category(self):
        tool, unit, _ = self._tool_setup()
        r = self._post('api_inventory_update_item', {'name': 'ประแจ', 'code': 'T-1', 'category': 'spares'}, args=[tool.pk])
        self.assertEqual(r.status_code, 400)
        r = self._post('api_inventory_update_item', {'name': 'x', 'code': 'P-1', 'category': 'tools'}, args=[self.item.pk])
        self.assertEqual(r.status_code, 400)

    def test_legacy_tool_transactions_are_kept_but_hidden_from_inventory(self):
        tool, unit, _ = self._tool_setup()
        self.Tx.objects.create(item=tool, tx_type='issue', quantity=1, department='lathe', tool_unit=unit)
        self.assertEqual(self.Stock.objects.filter(item=tool).count(), 0)  # tx เก่าไม่แตะยอดแล้ว
        self.assertEqual(self.Tx.objects.filter(item=tool).count(), 1)     # ประวัติยังอยู่
        self._receive('mill_a', 2)
        r = self.client.get(reverse('inventory_dashboard'))
        self.assertEqual(r.context['tx_total'], 1)
        self.assertTrue(all(tx.item.category != 'tools' for tx in r.context['recent_txs']))
        r = self.client.get(reverse('inventory_tx_list'))
        self.assertEqual([tx.item.code for tx in r.context['transactions']], ['P-1'])
        r = self.client.get(reverse('inventory_dept_detail', args=['lathe']))
        self.assertEqual(r.context['issued'], 0)
        r = self.client.get(reverse('inventory_stock_card', args=[tool.pk]))
        self.assertRedirects(r, reverse('tools_type_detail', args=[tool.pk]), fetch_redirect_response=False)

    def test_backfill_migration_creates_one_row_per_item(self):
        import importlib
        from django.apps import apps as django_apps
        legacy = self.Item.objects.create(code='L-1', name='เดิม', department='lathe', stock=7,
                                          min_stock=2, max_stock=9, location='A1')
        self.Stock.objects.filter(item=legacy).delete()
        mod = importlib.import_module('myapp.migrations.0116_backfill_inventorystock')
        mod.backfill_inventory_stock(django_apps, None)
        row = self.Stock.objects.get(item=legacy)
        self.assertEqual((row.department, row.stock, row.min_stock, row.max_stock, row.location),
                         ('lathe', 7, 2, 9, 'A1'))


class SidebarStockGroupTests(TestCase):
    """Sidebar — Inventory / เครื่องมือ / Material Master รวมเป็นกลุ่ม 'คลัง & วัสดุ'"""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        cls.inv = User.objects.create_user('navinv', password='pw', is_staff=True)
        cls.inv.groups.add(Group.objects.get(name='Inventory Staff'))
        cls.boiler = User.objects.create_user('navboiler', password='pw', is_staff=True)
        cls.boiler.groups.add(Group.objects.get(name='Boiler Staff'))
        cls.plain = User.objects.create_user('navplain', password='pw')

    def _get(self, user, name, *args):
        self.client.login(username=user, password='pw')
        return self.client.get(reverse(name, args=args)).content.decode()

    def test_group_contains_children_for_inventory_user(self):
        html = self._get('navinv', 'dashboard')
        self.assertEqual(html.count('<details class="group"'), 1)
        group = html[html.index('<details class="group"'):html.index('</details>')]
        self.assertIn(reverse('inventory_dashboard'), group)
        self.assertIn(reverse('material_list'), group)
        self.assertNotIn(reverse('tools_dashboard'), group)  # ไม่มีสิทธิ์ tools
        self.assertNotIn(' open>', group.split('</summary>')[0])  # หน้า dashboard -> พับอยู่

    def test_group_hidden_without_any_stock_permission(self):
        html = self._get('navboiler', 'dashboard')
        self.assertNotIn('<details class="group"', html)
        self.assertNotIn(reverse('material_list'), html)

    def test_group_open_on_child_pages_only(self):
        self.assertIn('group" open>', self._get('navinv', 'material_list'))
        self.assertIn('group" open>', self._get('navinv', 'inventory_list'))
        self.assertNotIn('group" open>', self._get('navinv', 'dashboard'))


class GearTrialRunModelTests(TestCase):
    """ใบตรวจสอบ Gear Box: เกณฑ์ประเมิน (ค่าขอบ), ค่าสูงสุด, วันที่ default เวลาไทย, PROTECT"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, GearTrialRun
        cls.GearTrialRun = GearTrialRun
        cls.eq = Equipment.objects.create(equipment_id='GB-201', name='เกียร์ลูกหีบ 1', process='Mill')

    def test_temp_thresholds(self):
        from .models import gear_eval_temp
        cases = [(74.9, 'pass'), (75, 'pass'), (75.1, 'warn'), (85, 'warn'), (85.1, 'fail'), (None, None), ('', None)]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(gear_eval_temp(value), expected)

    def test_amp_thresholds_relative_to_fla(self):
        from .models import gear_eval_amp
        cases = [(94, 'pass'), (95, 'pass'), (95.1, 'warn'), (100, 'warn'), (100.1, 'fail')]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(gear_eval_amp(value, 100), expected)
        for fla in (None, '', 0):
            with self.subTest(fla=fla):
                self.assertIsNone(gear_eval_amp(50, fla))
        self.assertIsNone(gear_eval_amp(None, 100))

    def test_vib_thresholds_use_highest_axis(self):
        from .models import gear_eval_vib
        # ไม่ทราบขนาดมอเตอร์ → เกณฑ์ตามใบต้นฉบับ 2.8 / 4.5
        self.assertEqual(gear_eval_vib(2.8, 1, 1), 'pass')
        self.assertEqual(gear_eval_vib(2.81, 1, 1), 'warn')
        self.assertEqual(gear_eval_vib(1, 4.5, None), 'warn')
        self.assertEqual(gear_eval_vib(1, 1, 4.51), 'fail')
        self.assertIsNone(gear_eval_vib(None, '', None))

    def test_vib_limits_depend_on_motor_size(self):
        from .models import gear_eval_vib, gear_vib_limits
        self.assertEqual(gear_vib_limits(None), (2.8, 4.5))
        self.assertEqual(gear_vib_limits(15), (1.8, 2.8))      # <= 15 kW ชุดเล็ก (ตรงกับ ME)
        self.assertEqual(gear_vib_limits('15.01'), (2.8, 4.5))  # > 15 kW ชุดใหญ่
        self.assertEqual(gear_vib_limits(Decimal('55')), (2.8, 4.5))
        self.assertEqual(gear_vib_limits(300), (2.8, 4.5))       # 300 kW พอดียังเป็นชุดกลาง
        # ชุดที่สามปิดไว้ (GEAR_VIB_XL_ENABLED=False): > 300 kW ใช้ชุดกลาง
        self.assertEqual(gear_vib_limits('300.01'), (2.8, 4.5))
        self.assertEqual(gear_vib_limits(Decimal('450')), (2.8, 4.5))
        with mock.patch('myapp.models.GEAR_VIB_XL_ENABLED', True):
            self.assertEqual(gear_vib_limits(300), (2.8, 4.5))
            self.assertEqual(gear_vib_limits('300.01'), (4.5, 7.1))  # > 300 kW ชุดใหญ่มาก (ISO 10816-3 กลุ่ม 1)
            self.assertEqual(gear_vib_limits(Decimal('450')), (4.5, 7.1))
        cases = [(1.8, 'pass'), (1.81, 'warn'), (2.8, 'warn'), (2.81, 'fail')]
        for value, expected in cases:
            with self.subTest(small=value):
                self.assertEqual(gear_eval_vib(value, motor_kw=7.5), expected)
        # ค่าเดียวกันให้ผลต่างกันตามขนาดเครื่อง
        self.assertEqual(gear_eval_vib(3.0, motor_kw=7.5), 'fail')
        self.assertEqual(gear_eval_vib(3.0, motor_kw=75), 'warn')
        self.assertEqual(gear_eval_vib(3.0, motor_kw=450), 'warn')  # ชุดที่สามปิดอยู่ -> ชุดกลาง
        xl_cases = [(4.5, 'pass'), (4.51, 'warn'), (7.1, 'warn'), (7.11, 'fail')]
        with mock.patch('myapp.models.GEAR_VIB_XL_ENABLED', True):
            self.assertEqual(gear_eval_vib(3.0, motor_kw=450), 'pass')
            for value, expected in xl_cases:
                with self.subTest(xl=value):
                    self.assertEqual(gear_eval_vib(value, motor_kw=450), expected)

    def test_max_vibration_and_sump(self):
        run = self.GearTrialRun.objects.create(
            equipment=self.eq, vib_m_de_v=Decimal('1.20'), vib_gb_out_a=Decimal('3.40'),
            nl_15m_sump=Decimal('60'), ld_30m_sump=Decimal('71.5'))
        self.assertEqual(run.max_vibration(), 3.4)
        self.assertEqual(run.max_sump_temp(), 71.5)
        empty = self.GearTrialRun.objects.create(equipment=self.eq)
        self.assertIsNone(empty.max_vibration())
        self.assertIsNone(empty.max_sump_temp())

    def test_default_test_date_uses_thai_local_date(self):
        import datetime as dt
        # 2026-11-05 20:30 UTC = 2026-11-06 03:30 เวลาไทย — ต้องได้วันที่ 6 ไม่ใช่ 5
        fake_now = dt.datetime(2026, 11, 5, 20, 30, tzinfo=dt.timezone.utc)
        with mock.patch('django.utils.timezone.now', return_value=fake_now):
            run = self.GearTrialRun.objects.create(equipment=self.eq)
        self.assertEqual(run.test_date.isoformat(), '2026-11-06')

    def test_equipment_with_trial_run_cannot_be_deleted(self):
        from django.db.models import ProtectedError
        self.GearTrialRun.objects.create(equipment=self.eq)
        with self.assertRaises(ProtectedError):
            self.eq.delete()


class GearTrialRunViewTests(TestCase):
    """ใบตรวจสอบ Gear Box: สิทธิ์ (write_maintenance / write_cbm / superuser), add/edit, validation และ list filter"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, GearTrialRun
        cls.GearTrialRun = GearTrialRun
        cls.superuser = User.objects.create_superuser('gt_admin', 'gt@example.com', 'pass-12345-x')
        cls.tech = User.objects.create_user('gt_tech', password='pass-12345-x', is_staff=True)
        cls.tech.user_permissions.add(Permission.objects.get(codename='write_maintenance'))
        cls.cbm = User.objects.create_user('gt_cbm', password='pass-12345-x', is_staff=True)
        cls.cbm.user_permissions.add(Permission.objects.get(codename='write_cbm'))
        cls.staff_no_perm = User.objects.create_user('gt_staff', password='pass-12345-x', is_staff=True)
        cls.reader = User.objects.create_user('gt_reader', password='pass-12345-x')
        cls.gb = Equipment.objects.create(equipment_id='GB-301', name='เกียร์ลูกหีบ 3', process='Mill',
                                          manufacturer='SEW', model='K77', power_kw=Decimal('55'))
        cls.trial = GearTrialRun.objects.create(equipment=cls.gb, department='Mill', work_order_no='WO-9001',
                                                test_date='2026-11-01', created_by=cls.tech)

    def _client(self, user):
        c = Client()
        c.force_login(user)
        return c

    def _payload(self, **extra):
        data = {'equipment': 'GB-301', 'test_date': '2026-11-03', 'status': 'testing', 'department': 'Mill',
                'purpose': 'overhaul', 'motor_fla': '100', 'motor_voltage': '380',
                'ld_15m_amp': '95.5', 'vib_m_de_v': '1.5'}
        data.update(extra)
        return data

    def test_anonymous_redirected_to_login(self):
        for name, args in (('gear_trial_run_list', ()), ('gear_trial_run_add', ()),
                           ('gear_trial_run_edit', (self.trial.pk,))):
            with self.subTest(view=name):
                resp = Client().get(reverse(name, args=args))
                self.assertEqual(resp.status_code, 302)
                self.assertIn('/', resp.url)

    def test_writers_can_create_and_are_redirected_to_edit(self):
        for user in (self.tech, self.cbm, self.superuser):
            with self.subTest(user=user.username):
                resp = self._client(user).post(reverse('gear_trial_run_add'), self._payload())
                created = self.GearTrialRun.objects.latest('id')
                self.assertRedirects(resp, reverse('gear_trial_run_edit', args=[created.pk]))
                self.assertEqual(created.created_by, user)
                self.assertEqual(created.equipment_id, 'GB-301')

    def test_load_pct_is_entered_by_operator_not_derived_from_current(self):
        # ต้นฉบับ: "โหลด (%)" คือ % โหลดของเครื่องที่ขับ ช่างกรอกเอง ไม่ใช่กระแสต่อ FLA
        self._client(self.tech).post(reverse('gear_trial_run_add'), self._payload(ld_15m_pct='50', ld_30m_pct='75'))
        created = self.GearTrialRun.objects.latest('id')
        self.assertEqual(created.ld_15m_pct, Decimal('50.00'))
        self.assertEqual(created.ld_30m_pct, Decimal('75.00'))
        self.assertEqual(created.ld_15m_amp, Decimal('95.50'))

    def test_users_without_write_permission_are_forbidden(self):
        for user in (self.staff_no_perm, self.reader):
            with self.subTest(user=user.username):
                c = self._client(user)
                self.assertEqual(c.get(reverse('gear_trial_run_add')).status_code, 403)
                self.assertEqual(c.post(reverse('gear_trial_run_add'), self._payload()).status_code, 403)
                self.assertEqual(c.post(reverse('gear_trial_run_edit', args=[self.trial.pk]), self._payload()).status_code, 403)

    def test_readers_can_view_list_and_edit_page_read_only(self):
        c = self._client(self.reader)
        self.assertEqual(c.get(reverse('gear_trial_run_list')).status_code, 200)
        resp = c.get(reverse('gear_trial_run_edit', args=[self.trial.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'ดูใบนี้ได้อย่างเดียว')
        self.assertNotContains(resp, 'สร้างใบตรวจสอบ Gear Box</a>')

    def test_testing_status_requires_only_equipment_and_date(self):
        c = self._client(self.tech)
        before = self.GearTrialRun.objects.count()
        resp = c.post(reverse('gear_trial_run_add'), {'equipment': 'GB-301', 'test_date': '2026-11-03', 'status': 'testing'})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.GearTrialRun.objects.count(), before + 1)
        resp = c.post(reverse('gear_trial_run_add'), {'status': 'testing', 'test_date': '2026-11-03'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'กรุณาเลือกเครื่องจักร')
        self.assertEqual(self.GearTrialRun.objects.count(), before + 1)

    def test_done_status_requires_closing_fields(self):
        before = self.GearTrialRun.objects.count()
        resp = self._client(self.tech).post(reverse('gear_trial_run_add'), {
            'equipment': 'GB-301', 'test_date': '2026-11-03', 'status': 'done'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'จำเป็นต้องกรอกก่อนปิดใบ')
        self.assertEqual(self.GearTrialRun.objects.count(), before)
        resp = self._client(self.tech).post(reverse('gear_trial_run_add'), self._payload(
            status='done', final_result='approved'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.GearTrialRun.objects.latest('id').status, 'done')

    def test_edit_updates_record(self):
        resp = self._client(self.tech).post(reverse('gear_trial_run_edit', args=[self.trial.pk]),
                                            self._payload(remarks='เปลี่ยนน้ำมันแล้ว'))
        self.assertRedirects(resp, reverse('gear_trial_run_edit', args=[self.trial.pk]))
        self.trial.refresh_from_db()
        self.assertEqual(self.trial.remarks, 'เปลี่ยนน้ำมันแล้ว')

    def test_add_prefills_from_equipment_and_thai_today(self):
        resp = self._client(self.tech).get(reverse('gear_trial_run_add') + '?equipment=GB-301')
        form = resp.context['form']
        self.assertEqual(form.initial['gb_brand'], 'SEW')
        self.assertEqual(form.initial['gb_model'], 'K77')
        self.assertEqual(form.initial['motor_kw'], Decimal('55'))
        self.assertEqual(form.initial['motor_voltage'], Decimal('380'))

    def test_list_search_and_filters(self):
        from .models import Equipment
        other = Equipment.objects.create(equipment_id='GB-302', name='เกียร์ลำเลียง', process='Boiler')
        self.GearTrialRun.objects.create(equipment=other, department='Boiler', test_date='2026-10-01',
                                         status='done', final_result='rejected', work_order_no='WO-9002')
        c = self._client(self.reader)
        url = reverse('gear_trial_run_list')

        def ids(**params):
            return {t.equipment_id for t in c.get(url, params).context['page_obj']}
        self.assertEqual(ids(), {'GB-301', 'GB-302'})
        self.assertEqual(ids(q='WO-9002'), {'GB-302'})
        self.assertEqual(ids(q='ลูกหีบ'), {'GB-301'})
        self.assertEqual(ids(department='Boiler'), {'GB-302'})
        self.assertEqual(ids(result='rejected'), {'GB-302'})
        self.assertEqual(ids(status='testing'), {'GB-301'})
        self.assertEqual(ids(date_from='2026-10-15'), {'GB-301'})
        self.assertEqual(ids(date_to='2026-10-15'), {'GB-302'})

    def test_list_warns_on_invalid_date_filter(self):
        resp = self._client(self.reader).get(reverse('gear_trial_run_list'), {'date_from': '2026-02-30'})
        self.assertContains(resp, 'รูปแบบวันที่ในตัวกรองไม่ถูกต้อง')
        self.assertEqual(len(resp.context['page_obj']), 1)


class GearTrialRunMemoryAndThresholdTests(TestCase):
    """ใบตรวจสอบ Gear Box: API ค่าเนมเพลทล่าสุด และเกณฑ์สีที่ส่งให้ JS ตรงกับค่าคงที่ใน models"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, GearTrialRun
        cls.user = User.objects.create_user('gtm_reader', password='pass-12345-x')
        cls.gb = Equipment.objects.create(equipment_id='GB-401', name='เกียร์ทดสอบ')
        cls.old = GearTrialRun.objects.create(equipment=cls.gb, test_date='2026-09-01', gb_brand='SEW', motor_fla=Decimal('88.5'))
        cls.new = GearTrialRun.objects.create(equipment=cls.gb, test_date='2026-10-01', gb_brand='Flender',
                                              gb_ratio='25:1', motor_kw=Decimal('75'))

    def _get(self, url):
        c = Client()
        c.force_login(self.user)
        return c.get(url)

    def test_last_api_returns_latest_trial_nameplate(self):
        data = self._get(reverse('gear_trial_run_last_api', args=['GB-401'])).json()['data']
        self.assertEqual(data['trial_id'], self.new.pk)
        self.assertEqual(data['fields']['gb_brand'], 'Flender')
        self.assertEqual(data['fields']['gb_ratio'], '25:1')
        self.assertNotIn('motor_fla', data['fields'])

    def test_last_api_can_exclude_current_trial(self):
        url = reverse('gear_trial_run_last_api', args=['GB-401']) + f'?exclude={self.new.pk}'
        data = self._get(url).json()['data']
        self.assertEqual(data['trial_id'], self.old.pk)
        self.assertEqual(data['fields']['motor_fla'], '88.50')

    def test_last_api_null_when_no_history_and_requires_login(self):
        from .models import Equipment
        Equipment.objects.create(equipment_id='GB-402', name='ไม่มีประวัติ')
        self.assertIsNone(self._get(reverse('gear_trial_run_last_api', args=['GB-402'])).json()['data'])
        self.assertEqual(Client().get(reverse('gear_trial_run_last_api', args=['GB-401'])).status_code, 302)

    def test_form_renders_thresholds_from_model_constants(self):
        from .models import GEAR_TEMP_WARN, GEAR_TEMP_FAIL, GEAR_VIB_WARN, GEAR_VIB_FAIL, GEAR_AMP_WARN_RATIO
        c = Client()
        c.force_login(User.objects.create_superuser('gtm_admin', 'a@example.com', 'pass-12345-x'))
        html = c.get(reverse('gear_trial_run_add')).content.decode()
        self.assertIn(f'temp: [{GEAR_TEMP_WARN}, {GEAR_TEMP_FAIL}]', html)
        self.assertIn(f'vibLarge: [{GEAR_VIB_WARN}, {GEAR_VIB_FAIL}]', html)
        self.assertIn('vibSmall: [1.8, 2.8]', html)
        self.assertIn('vibKwCutoff: 15', html)
        self.assertIn('vibXl: [4.5, 7.1]', html)
        self.assertIn('vibKwCutoffXl: 300', html)
        self.assertIn('vibXlEnabled: false', html)
        self.assertIn(f'ampWarn: {GEAR_AMP_WARN_RATIO}', html)
        self.assertIn('data-gt-eval="amp"', html)
        self.assertIn('data-gt-eval="temp"', html)
        self.assertIn('data-gt-vib="m_de"', html)


class GearTrialRunDashboardTests(TestCase):
    """Dashboard ใบตรวจสอบ Gear Box: นับเฉพาะใบเสร็จสิ้น, ตัวกรอง, ค่าสูงสุดและระดับเตือน"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, GearTrialRun
        cls.user = User.objects.create_user('gtd_reader', password='pass-12345-x')
        a = Equipment.objects.create(equipment_id='GB-501', name='เกียร์ A', process='Mill')
        b = Equipment.objects.create(equipment_id='GB-502', name='เกียร์ B', process='Boiler')
        cls.t1 = GearTrialRun.objects.create(equipment=a, department='Mill', status='done', final_result='approved',
                                             test_date='2026-10-01', vib_m_de_v=Decimal('1.0'), nl_15m_sump=Decimal('60'))
        cls.t2 = GearTrialRun.objects.create(equipment=a, department='Mill', status='done', final_result='rejected',
                                             test_date='2026-11-01', vib_gb_out_a=Decimal('4.6'), ld_30m_sump=Decimal('86'))
        cls.t3 = GearTrialRun.objects.create(equipment=b, department='Boiler', status='done', final_result='conditional',
                                             test_date='2026-11-02')
        GearTrialRun.objects.create(equipment=b, department='Boiler', status='testing', final_result='approved',
                                    test_date='2026-11-03')

    def _get(self, params=None):
        c = Client()
        c.force_login(self.user)
        return c.get(reverse('gear_trial_run_dashboard'), params or {})

    def test_requires_login(self):
        self.assertEqual(Client().get(reverse('gear_trial_run_dashboard')).status_code, 302)

    def test_counts_only_completed_trials(self):
        kpis = self._get().context['kpis']
        self.assertEqual(kpis, {'total': 3, 'approved': 1, 'conditional': 1, 'rejected': 1})

    def test_filters_apply(self):
        self.assertEqual(self._get({'department': 'Boiler'}).context['kpis']['total'], 1)
        self.assertEqual(self._get({'date_from': '2026-10-15'}).context['kpis']['total'], 2)
        self.assertEqual(self._get({'date_to': '2026-10-15'}).context['kpis']['total'], 1)
        resp = self._get({'date_from': '2026-02-30'})
        self.assertContains(resp, 'รูปแบบวันที่ในตัวกรองไม่ถูกต้อง')

    def test_table_rows_have_max_values_and_levels(self):
        rows = {r['trial'].pk: r for r in self._get().context['table_rows']}
        self.assertEqual(rows[self.t1.pk]['max_vib'], 1.0)
        self.assertEqual(rows[self.t1.pk]['vib_level'], 'pass')
        self.assertEqual(rows[self.t2.pk]['max_vib'], 4.6)
        self.assertEqual(rows[self.t2.pk]['vib_level'], 'fail')
        self.assertEqual(rows[self.t2.pk]['max_sump'], 86.0)
        self.assertEqual(rows[self.t2.pk]['sump_level'], 'fail')
        self.assertIsNone(rows[self.t3.pk]['max_vib'])
        self.assertIsNone(rows[self.t3.pk]['vib_level'])

    def test_empty_state(self):
        resp = self._get({'department': 'ไม่มีแผนกนี้'})
        self.assertContains(resp, 'ยังไม่มีใบตรวจสอบ Gear Boxที่เสร็จสิ้น')


class GearTrialRunPrintDeleteTests(TestCase):
    """ใบตรวจสอบ Gear Box: หน้าพิมพ์ และการลบ (POST เท่านั้น, เฉพาะ superuser)"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, GearTrialRun
        cls.GearTrialRun = GearTrialRun
        cls.superuser = User.objects.create_superuser('gtp_admin', 'p@example.com', 'pass-12345-x')
        cls.tech = User.objects.create_user('gtp_tech', password='pass-12345-x', is_staff=True)
        cls.tech.user_permissions.add(Permission.objects.get(codename='write_maintenance'))
        cls.reader = User.objects.create_user('gtp_reader', password='pass-12345-x')
        eq = Equipment.objects.create(equipment_id='GB-601', name='เกียร์พิมพ์')
        cls.trial = GearTrialRun.objects.create(
            equipment=eq, test_date='2026-11-01', motor_fla=Decimal('100'), ld_15m_amp=Decimal('101'),
            nl_0m_sump=Decimal('80'), vib_gb_in_h=Decimal('3.0'), tester_name='สมชาย', final_result='approved')

    def _client(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_print_requires_login_and_opens_for_readers(self):
        url = reverse('gear_trial_run_print', args=[self.trial.pk])
        self.assertEqual(Client().get(url).status_code, 302)
        resp = self._client(self.reader).get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'FM-MM-GB-2026')
        self.assertContains(resp, 'สมชาย')
        self.assertContains(resp, 'ผู้ทดสอบ')
        self.assertContains(resp, 'ผู้ตรวจสอบ')
        self.assertContains(resp, 'ผู้อนุมัติ')

    def test_print_marks_levels(self):
        resp = self._client(self.reader).get(reverse('gear_trial_run_print', args=[self.trial.pk]))
        html = resp.content.decode()
        self.assertIn('lv-fail', html)   # กระแส 101 > 100% FLA
        self.assertIn('lv-warn', html)   # sump 80°C และ vibration 3.0 mm/s
        self.assertIn('เฝ้าระวัง', html)

    def test_delete_requires_post(self):
        url = reverse('gear_trial_run_delete', args=[self.trial.pk])
        self.assertEqual(self._client(self.superuser).get(url).status_code, 405)
        self.assertTrue(self.GearTrialRun.objects.filter(pk=self.trial.pk).exists())

    def test_only_superuser_can_delete(self):
        url = reverse('gear_trial_run_delete', args=[self.trial.pk])
        for user in (self.tech, self.reader):
            with self.subTest(user=user.username):
                self.assertEqual(self._client(user).post(url).status_code, 403)
        self.assertTrue(self.GearTrialRun.objects.filter(pk=self.trial.pk).exists())
        resp = self._client(self.superuser).post(url)
        self.assertRedirects(resp, reverse('gear_trial_run_list'))
        self.assertFalse(self.GearTrialRun.objects.filter(pk=self.trial.pk).exists())

    def test_delete_button_visible_only_to_superuser(self):
        url = reverse('gear_trial_run_list')
        self.assertContains(self._client(self.superuser).get(url), reverse('gear_trial_run_delete', args=[self.trial.pk]))
        self.assertNotContains(self._client(self.tech).get(url), reverse('gear_trial_run_delete', args=[self.trial.pk]))


class GearTrialRunAccessibilityTests(TestCase):
    """ช่องกรอกในตารางลองเดิน/Vibration/ก่อนเดิน/หลังหยุดต้องมีชื่อ (aria-label) สำหรับ screen reader"""

    def test_table_inputs_have_aria_labels(self):
        from .forms import GearTrialRunForm
        form = GearTrialRunForm()
        for name in ('nl_0m_volt', 'ld_30m_sump', 'ld_15m_status', 'ld_15m_pct', 'vib_m_de_v', 'vib_gb_out_ge'):
            with self.subTest(field=name):
                self.assertEqual(form.fields[name].widget.attrs.get('aria-label'), form.fields[name].label)
                self.assertIn('aria-label=', str(form[name]))
        self.assertIn('No-Load 0 นาที', form.fields['nl_0m_volt'].label)
        # ข้อก่อนเดิน/หลังหยุดใช้ชื่อรายการจริงจากใบต้นฉบับ
        self.assertEqual(form.fields['pre_2_3_value'].widget.attrs['aria-label'],
                         'จุกอุดระบายอากาศ (Breather Plug) ค่า/ผลตรวจ')
        self.assertEqual(form.fields['post_4_3_status'].widget.attrs['aria-label'],
                         'การกวดขันโบลท์ซ้ำ (Hot/Post-Run Re-Torque) สถานะ')


class TaskManagerHubInspectionCardsTests(TestCase):
    """ME และใบตรวจสอบ Gear Box อยู่ใน Task Manager (เฉพาะผู้มีสิทธิ์เขียน) และไม่อยู่ใน sidebar โดยตรงแล้ว"""

    @classmethod
    def setUpTestData(cls):
        cls.tech = User.objects.create_user('tm_tech', password='pass-12345-x', is_staff=True)
        cls.tech.user_permissions.add(Permission.objects.get(codename='write_maintenance'))
        cls.reader = User.objects.create_user('tm_reader', password='pass-12345-x')

    def _hub(self, user):
        c = Client()
        c.force_login(user)
        return c.get(reverse('task_manager_hub'))

    def test_writers_see_both_cards_with_new_names(self):
        resp = self._hub(self.tech)
        self.assertContains(resp, reverse('me_inspection_list'))
        self.assertContains(resp, reverse('gear_trial_run_list'))
        self.assertContains(resp, 'ใบตรวจสอบซ่อมบำรุงเครื่องจักรหมุน')
        self.assertContains(resp, 'ใบตรวจสอบ Gear Box')

    def test_readers_do_not_see_the_cards(self):
        resp = self._hub(self.reader)
        self.assertNotContains(resp, reverse('me_inspection_list'))
        self.assertNotContains(resp, reverse('gear_trial_run_list'))

    def test_maintenance_user_still_has_task_manager_nav_without_old_direct_links(self):
        html = self._hub(self.tech).content.decode()
        self.assertIn(reverse('task_manager_hub'), html)
        self.assertNotIn('ใบตรวจเช็คซ่อม (ME)', html)
        self.assertNotIn('ใบลองเครื่องเกียร์', html)


class GearTrialRunSourceFidelityTests(TestCase):
    """ความตรงกับใบต้นฉบับ FM-MM-GB-2026: รายการตรวจ เกณฑ์มาตรฐาน ค่าเริ่มต้น และผลประเมิน vibration ต่อจุด"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, GearTrialRun
        cls.admin = User.objects.create_superuser('gtf_admin', 'f@example.com', 'pass-12345-x')
        cls.eq = Equipment.objects.create(equipment_id='GB-701', name='เกียร์ต้นฉบับ')
        cls.trial = GearTrialRun.objects.create(
            equipment=cls.eq, test_date='2026-11-01', purpose='overhaul', motor_fla=Decimal('100'),
            ld_30m_amp=Decimal('90'), final_result='conditional', status='done', vib_m_de_h=Decimal('3.5'))

    def _get(self, name, *args):
        c = Client()
        c.force_login(self.admin)
        return c.get(reverse(name, args=args))

    def test_new_form_uses_source_defaults(self):
        initial = self._get('gear_trial_run_add').context['form'].initial
        self.assertEqual(initial['pre_2_2_value'], 'แห้งสนิท ไม่พบรอยซึม')
        self.assertEqual(initial['post_4_3_value'], 'ทวนความแน่นครบทุกจุดแล้ว')
        self.assertEqual(initial['approver_name'], 'จักรกฤษณ์ ตันเจริญ')
        self.assertEqual(initial['pre_2_1_status'], 'pass')
        self.assertEqual(initial['nl_0m_status'], 'normal')
        # ไม่ตั้งผลสรุป/วัตถุประสงค์ล่วงหน้า กันใบที่ยังทดสอบไม่เสร็จถูกอนุมัติโดยไม่ได้ตั้งใจ
        self.assertNotIn('final_result', initial)
        self.assertNotIn('purpose', initial)

    def test_form_shows_item_titles_standards_and_rotation_select(self):
        html = self._get('gear_trial_run_add').content.decode()
        self.assertIn('จุกอุดระบายอากาศ (Breather Plug)', html)
        self.assertIn('Offset ≤ 0.05 mm', html)
        self.assertIn('เศษโลหะที่ปลั๊กแม่เหล็ก (Magnetic Plug)', html)
        form = self._get('gear_trial_run_add').context['form']
        self.assertEqual(form.fields['pre_2_7_value'].widget.__class__.__name__, 'Select')
        self.assertIn('ตามเข็ม (CW) - ตรงลูกศร', str(form['pre_2_7_value']))

    def test_vibration_result_is_per_measurement_point(self):
        html = self._get('gear_trial_run_edit', self.trial.pk).content.decode()
        for point in ('m_nde', 'm_de', 'gb_in', 'gb_int', 'gb_out'):
            self.assertIn(f'data-gt-vib-result="{point}"', html)
        self.assertIn('data-gt-vib="m_de"', html)

    def test_print_shows_standards_and_manual_load_pct_row(self):
        html = self._get('gear_trial_run_print', self.trial.pk).content.decode()
        self.assertIn('เกณฑ์มาตรฐาน', html)
        self.assertIn('ระดับและชนิดน้ำมันเกียร์', html)
        self.assertIn('โหลด (%)', html)

    def test_dashboard_table_shows_purpose_and_load_current_over_fla(self):
        resp = self._get('gear_trial_run_dashboard')
        self.assertContains(resp, 'ซ่อมบำรุงใหญ่ (Overhaul)')
        self.assertContains(resp, '90 / 100')

    def test_result_labels_match_source_wording(self):
        from .models import GEAR_RESULT_CHOICES
        labels = dict(GEAR_RESULT_CHOICES)
        self.assertIn('Approved for Operation', labels['approved'])
        self.assertIn('Conditional Pass', labels['conditional'])
        self.assertIn('Rejected', labels['rejected'])


class GearTrialRunLockAfterCloseTests(TestCase):
    """ใบที่ปิดเป็น "เสร็จสิ้น" ถูกล็อก: ผู้มีสิทธิ์เขียนทั่วไปแก้ไม่ได้ เฉพาะ superuser แก้ได้ (เปิดกลับเป็นกำลังทดสอบได้)"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, GearTrialRun
        cls.GearTrialRun = GearTrialRun
        cls.superuser = User.objects.create_superuser('gtl_admin', 'l@example.com', 'pass-12345-x')
        cls.tech = User.objects.create_user('gtl_tech', password='pass-12345-x', is_staff=True)
        cls.tech.user_permissions.add(Permission.objects.get(codename='write_maintenance'))
        eq = Equipment.objects.create(equipment_id='GB-801', name='เกียร์ล็อก')
        cls.open_trial = GearTrialRun.objects.create(equipment=eq, test_date='2026-11-01', remarks='เดิม')
        cls.done_trial = GearTrialRun.objects.create(
            equipment=eq, test_date='2026-11-02', status='done', purpose='annual', motor_fla=Decimal('10'),
            final_result='approved', remarks='เดิม')

    def _post(self, user, trial, **extra):
        c = Client()
        c.force_login(user)
        data = {'equipment': 'GB-801', 'test_date': '2026-11-02', 'status': trial.status, 'purpose': 'annual',
                'motor_fla': '10', 'final_result': 'approved', 'remarks': 'แก้แล้ว'}
        data.update(extra)
        return c.post(reverse('gear_trial_run_edit', args=[trial.pk]), data)

    def test_writer_can_still_edit_open_trial(self):
        resp = self._post(self.tech, self.open_trial, status='testing', purpose='', final_result='')
        self.assertEqual(resp.status_code, 302)
        self.open_trial.refresh_from_db()
        self.assertEqual(self.open_trial.remarks, 'แก้แล้ว')

    def test_writer_cannot_edit_closed_trial(self):
        resp = self._post(self.tech, self.done_trial)
        self.assertEqual(resp.status_code, 403)
        self.done_trial.refresh_from_db()
        self.assertEqual(self.done_trial.remarks, 'เดิม')

    def test_writer_cannot_reopen_closed_trial_by_changing_status(self):
        resp = self._post(self.tech, self.done_trial, status='testing')
        self.assertEqual(resp.status_code, 403)
        self.done_trial.refresh_from_db()
        self.assertEqual(self.done_trial.status, 'done')

    def test_superuser_can_edit_and_reopen_closed_trial(self):
        resp = self._post(self.superuser, self.done_trial, status='testing')
        self.assertEqual(resp.status_code, 302)
        self.done_trial.refresh_from_db()
        self.assertEqual(self.done_trial.status, 'testing')
        self.assertEqual(self.done_trial.remarks, 'แก้แล้ว')

    def test_locked_page_is_read_only_with_notice_for_writer_only(self):
        c = Client()
        c.force_login(self.tech)
        resp = c.get(reverse('gear_trial_run_edit', args=[self.done_trial.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'ถูกล็อก')
        self.assertTrue(resp.context['locked'])
        self.assertNotContains(resp, '<i data-lucide="save"')
        c.force_login(self.superuser)
        resp = c.get(reverse('gear_trial_run_edit', args=[self.done_trial.pk]))
        self.assertNotContains(resp, 'ถูกล็อก')
        self.assertContains(resp, '<i data-lucide="save"')


class GearTrialRunRangeValidationTests(TestCase):
    """กันพิมพ์ผิด: ค่านอกช่วงที่เป็นไปได้ทางกายภาพต้องไม่ถูกบันทึกและมีข้อความภาษาไทย (ขอบช่วงยังรับได้)"""

    @classmethod
    def setUpTestData(cls):
        from .models import Equipment, GearTrialRun
        cls.GearTrialRun = GearTrialRun
        cls.user = User.objects.create_superuser('gtr_admin', 'r@example.com', 'pass-12345-x')
        Equipment.objects.create(equipment_id='GB-901', name='เกียร์ช่วงค่า')

    def _post(self, **extra):
        c = Client()
        c.force_login(self.user)
        data = {'equipment': 'GB-901', 'test_date': '2026-11-03', 'status': 'testing', 'motor_fla': '100'}
        data.update(extra)
        before = self.GearTrialRun.objects.count()
        resp = c.post(reverse('gear_trial_run_add'), data)
        return resp, self.GearTrialRun.objects.count() - before

    def test_boundaries_are_accepted(self):
        resp, created = self._post(**{
            'nl_0m_m_de': '-10', 'nl_0m_sump': '200', 'ambient_temp': '200', 'nl_0m_volt': '0', 'ld_15m_volt': '1000',
            'motor_voltage': '1000', 'vib_m_de_v': '0', 'vib_m_de_h': '100', 'ld_15m_pct': '0', 'ld_30m_pct': '150',
            'nl_0m_amp': '0', 'ld_30m_amp': '1000'})
        self.assertEqual((resp.status_code, created), (302, 1))

    def test_out_of_range_values_are_rejected_with_thai_message(self):
        cases = {
            'nl_0m_m_de': '-10.01', 'nl_15m_sump': '200.01', 'ambient_temp': '9999',
            'nl_0m_volt': '-1', 'ld_15m_volt': '1000.01', 'motor_voltage': '5000',
            'vib_gb_in_h': '100.01', 'vib_m_nde_v': '-0.5',
            'ld_15m_pct': '150.01', 'ld_30m_pct': '-5',
        }
        for name, value in cases.items():
            with self.subTest(field=name, value=value):
                resp, created = self._post(**{name: value})
                self.assertEqual((resp.status_code, created), (200, 0))
                self.assertIn(name, resp.context['form'].errors)
                self.assertContains(resp, 'กรุณาตรวจสอบว่าพิมพ์ถูกต้อง')

    def test_current_must_not_be_negative_nor_over_ten_times_fla(self):
        resp, created = self._post(nl_0m_amp='-5')
        self.assertEqual((resp.status_code, created), (200, 0))
        self.assertContains(resp, 'ติดลบไม่ได้')
        resp, created = self._post(ld_30m_amp='1000.01')
        self.assertEqual((resp.status_code, created), (200, 0))
        self.assertContains(resp, 'เกิน 10 เท่าของ FLA')

    def test_current_upper_bound_skipped_when_fla_missing(self):
        resp, created = self._post(motor_fla='', ld_30m_amp='5000')
        self.assertEqual((resp.status_code, created), (302, 1))

    def test_range_checked_in_testing_status_too(self):
        resp, created = self._post(status='testing', nl_0m_m_de='9999')
        self.assertEqual((resp.status_code, created), (200, 0))

    def test_inputs_carry_min_max_for_instant_browser_feedback(self):
        from .forms import GearTrialRunForm
        form = GearTrialRunForm()
        attrs = form.fields['nl_0m_m_de'].widget.attrs
        self.assertEqual((attrs['min'], attrs['max']), (-10, 200))
        self.assertEqual(form.fields['nl_0m_amp'].widget.attrs['min'], 0)
        self.assertEqual(form.fields['ld_30m_pct'].widget.attrs['max'], 150)


# ==========================================
# Tractor module — สิทธิ์ผู้ใช้ภายนอก, แก้ไข 24 ชม., validation, Excel
# ==========================================
import io
from datetime import timedelta

from django.contrib.auth.models import Group
from django.utils import timezone

from .models import (TractorUnit, TractorWorkStart, TractorWorkEnd, TractorShiftSwap,
                     TractorRefuel, TractorCleaning)


class TractorBase(TestCase):
    def setUp(self):
        # TractorUnit 1-13 และ Group ถูก seed โดย migration 0119
        self.unit1 = TractorUnit.objects.get(number=1)
        self.unit2 = TractorUnit.objects.get(number=2)
        self.ext = User.objects.create_user('driver1', password='pw12345!x')
        self.ext.groups.add(Group.objects.get(name='Tractor External'))
        self.ext2 = User.objects.create_user('driver2', password='pw12345!x')
        self.ext2.groups.add(Group.objects.get(name='Tractor External'))
        self.staff = User.objects.create_user('staff1', password='pw12345!x', is_staff=True)
        self.boss = User.objects.create_superuser('boss', 'b@x.com', 'pw12345!x')

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def start_payload(self, **over):
        data = {'date': timezone.localdate().isoformat(), 'unit': self.unit1.pk, 'driver_name': 'สมชาย ใจดี',
                'start_time': '06:05', 'shift': 'day', 'start_meter': '1200.5'}
        data.update(over)
        return data


class TractorExternalAccessTests(TractorBase):
    def test_external_login_lands_on_tractor_home(self):
        r = Client().post(reverse('login'), {'username': 'driver1', 'password': 'pw12345!x'})
        self.assertRedirects(r, reverse('tractor_home'), fetch_redirect_response=False)

    def test_external_blocked_from_other_modules(self):
        c = self.login(self.ext)
        for name in ('dashboard', 'equipment_list', 'electricity_plant_dashboard', 'material_list',
                     'lathe_list', 'dashboard_api', 'boiler'):
            r = c.get(reverse(name))
            self.assertRedirects(r, reverse('tractor_home'), fetch_redirect_response=False, msg_prefix=name)
        self.assertEqual(c.get('/admin/').status_code, 302)
        self.assertIn('tractor', c.get('/admin/').url)

    def test_external_post_to_other_module_is_403(self):
        c = self.login(self.ext)
        self.assertEqual(c.post(reverse('electricity_reading_add'), {}).status_code, 403)

    def test_external_can_open_tractor_pages(self):
        c = self.login(self.ext)
        for name in ('tractor_dashboard', 'tractor_home', 'tractor_list', 'tractor_export_excel'):
            self.assertEqual(c.get(reverse(name)).status_code, 200, name)
        for kind in ('start', 'end', 'swap', 'refuel', 'cleaning'):
            self.assertEqual(c.get(reverse('tractor_add', args=[kind])).status_code, 200, kind)

    def test_external_sidebar_hides_other_modules(self):
        html = self.login(self.ext).get(reverse('tractor_home')).content.decode()
        self.assertNotIn(reverse('equipment_list'), html)
        self.assertNotIn(reverse('electricity_plant_dashboard'), html)
        self.assertIn(reverse('tractor_dashboard'), html)

    def test_staff_without_permission_cannot_write_but_can_read(self):
        c = self.login(self.staff)
        self.assertEqual(c.get(reverse('tractor_dashboard')).status_code, 200)
        self.assertEqual(c.get(reverse('tractor_add', args=['start'])).status_code, 403)
        self.assertEqual(c.post(reverse('tractor_add', args=['start']), self.start_payload()).status_code, 403)

    def test_no_delete_route_exists(self):
        urls = [str(p.pattern) for p in __import__('myapp.urls', fromlist=['urlpatterns']).urlpatterns]
        self.assertFalse([u for u in urls if u.startswith('tractor') and 'delete' in u])

    def test_unknown_kind_404(self):
        self.assertEqual(self.login(self.ext).get(reverse('tractor_add', args=['nope'])).status_code, 404)


class TractorEntryTests(TractorBase):
    def test_add_start_records_creator(self):
        r = self.login(self.ext).post(reverse('tractor_add', args=['start']), self.start_payload())
        self.assertRedirects(r, reverse('tractor_home'), fetch_redirect_response=False)
        obj = TractorWorkStart.objects.get()
        self.assertEqual(obj.created_by, self.ext)

    def test_future_date_rejected(self):
        future = (timezone.localdate() + timedelta(days=1)).isoformat()
        r = self.login(self.ext).post(reverse('tractor_add', args=['start']), self.start_payload(date=future))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(TractorWorkStart.objects.exists())

    def test_duplicate_rejected(self):
        c = self.login(self.ext)
        c.post(reverse('tractor_add', args=['start']), self.start_payload())
        r = c.post(reverse('tractor_add', args=['start']), self.start_payload())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(TractorWorkStart.objects.count(), 1)

    def test_inactive_unit_not_selectable(self):
        self.unit1.is_active = False
        self.unit1.save()
        r = self.login(self.ext).post(reverse('tractor_add', args=['start']), self.start_payload())
        self.assertEqual(r.status_code, 200)
        self.assertFalse(TractorWorkStart.objects.exists())

    def end_payload(self, **over):
        data = {'date': timezone.localdate().isoformat(), 'unit': self.unit1.pk, 'driver_name': 'สมชาย',
                'end_time': '18:00', 'shift': 'day', 'end_meter': '1212.0',
                'engine_hours': '11.50', 'maintenance_hours': '1.00', 'net_hours': ''}
        data.update(over)
        return data

    def test_end_net_hours_auto_computed(self):
        self.login(self.ext).post(reverse('tractor_add', args=['end']), self.end_payload())
        self.assertEqual(TractorWorkEnd.objects.get().net_hours, Decimal('10.50'))

    def test_end_inconsistent_net_hours_rejected(self):
        r = self.login(self.ext).post(reverse('tractor_add', args=['end']), self.end_payload(net_hours='3'))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(TractorWorkEnd.objects.exists())

    def test_end_maintenance_over_engine_and_over_24h_rejected(self):
        c = self.login(self.ext)
        c.post(reverse('tractor_add', args=['end']), self.end_payload(maintenance_hours='12'))
        c.post(reverse('tractor_add', args=['end']), self.end_payload(engine_hours='30', maintenance_hours='1'))
        self.assertFalse(TractorWorkEnd.objects.exists())

    def test_refuel_liters_bounds(self):
        c = self.login(self.ext)
        base = {'date': timezone.localdate().isoformat(), 'time': '07:00', 'unit': self.unit1.pk,
                'fueler_name': 'สมหมาย', 'period': 'morning'}
        c.post(reverse('tractor_add', args=['refuel']), {**base, 'liters': '0'})
        c.post(reverse('tractor_add', args=['refuel']), {**base, 'liters': '99999'})
        self.assertFalse(TractorRefuel.objects.exists())
        c.post(reverse('tractor_add', args=['refuel']), {**base, 'liters': '120.5'})
        self.assertEqual(TractorRefuel.objects.get().liters, Decimal('120.50'))

    def test_swap_same_unit_rejected(self):
        r = self.login(self.ext).post(reverse('tractor_add', args=['swap']), {
            'date': timezone.localdate().isoformat(), 'unit': self.unit1.pk, 'replaced_unit': self.unit1.pk,
            'driver_name': 'x', 'shift': 'day', 'swap_time': '10:00'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(TractorShiftSwap.objects.exists())

    def test_cleaning_requires_ready_answer_and_checks_optional(self):
        c = self.login(self.ext)
        base = {'date': timezone.localdate().isoformat(), 'unit': self.unit1.pk, 'driver_name': 'x',
                'time': '17:00', 'shift': 'day'}
        c.post(reverse('tractor_add', args=['cleaning']), base)
        self.assertFalse(TractorCleaning.objects.exists())
        c.post(reverse('tractor_add', args=['cleaning']), {**base, 'is_ready': 'False', 'clean_radiator': 'on'})
        obj = TractorCleaning.objects.get()
        self.assertFalse(obj.is_ready)
        self.assertEqual(obj.checks_done(), 1)

    def test_default_date_uses_bangkok_for_night_shift_after_midnight(self):
        # 01:30 เวลาไทย = 18:30 UTC ของวันก่อนหน้า → กะดึกที่เริ่มเมื่อคืน ต้องเป็นวันที่ "เมื่อวาน" ตามเวลาไทย
        from .views import _tractor_default_shift_and_date
        fake_now = timezone.make_aware(timezone.datetime(2026, 12, 2, 1, 30), timezone.get_current_timezone())
        with mock.patch('myapp.views.timezone.localtime', return_value=fake_now):
            shift, d = _tractor_default_shift_and_date()
        self.assertEqual(shift, 'night')
        self.assertEqual(str(d), '2026-12-01')


class TractorEditWindowTests(TractorBase):
    def make(self, user, age_hours=1):
        obj = TractorWorkStart.objects.create(
            date=timezone.localdate(), unit=self.unit1, driver_name='a', start_time='06:00',
            shift='day', created_by=user)
        TractorWorkStart.objects.filter(pk=obj.pk).update(created_at=timezone.now() - timedelta(hours=age_hours))
        return obj

    def test_owner_can_edit_within_window(self):
        obj = self.make(self.ext, 1)
        c = self.login(self.ext)
        url = reverse('tractor_edit', args=['start', obj.pk])
        self.assertEqual(c.get(url).status_code, 200)
        c.post(url, self.start_payload(driver_name='แก้ไขแล้ว', start_time='06:00'))
        obj.refresh_from_db()
        self.assertEqual(obj.driver_name, 'แก้ไขแล้ว')

    def test_owner_cannot_edit_after_window(self):
        obj = self.make(self.ext, 25)
        self.assertEqual(self.login(self.ext).get(reverse('tractor_edit', args=['start', obj.pk])).status_code, 403)

    def test_other_external_user_cannot_edit(self):
        obj = self.make(self.ext, 1)
        self.assertEqual(self.login(self.ext2).get(reverse('tractor_edit', args=['start', obj.pk])).status_code, 403)

    def test_superuser_can_edit_old_entry(self):
        obj = self.make(self.ext, 100)
        self.assertEqual(self.login(self.boss).get(reverse('tractor_edit', args=['start', obj.pk])).status_code, 200)

    def test_edit_does_not_flag_self_as_duplicate(self):
        obj = self.make(self.ext, 1)
        r = self.login(self.ext).post(reverse('tractor_edit', args=['start', obj.pk]),
                                      self.start_payload(start_time='06:00', driver_name='เดิม'))
        self.assertEqual(r.status_code, 302)


class TractorDashboardExportTests(TractorBase):
    def seed(self):
        today = timezone.localdate()
        TractorWorkEnd.objects.create(date=today, unit=self.unit1, driver_name='a', end_time='18:00', shift='day',
                                      engine_hours=Decimal('11'), maintenance_hours=Decimal('1'), net_hours=Decimal('10'))
        TractorRefuel.objects.create(date=today, time='07:00', unit=self.unit1, fueler_name='b', period='morning', liters=Decimal('200'))
        TractorCleaning.objects.create(date=today, time='17:00', unit=self.unit2, driver_name='c', shift='day', is_ready=False)
        TractorWorkStart.objects.create(date=today, unit=self.unit2, driver_name='d', start_time='06:00', shift='day')

    def test_dashboard_numbers(self):
        self.seed()
        r = self.login(self.ext).get(reverse('tractor_dashboard'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['total_net'], 10.0)
        self.assertEqual(r.context['total_liters'], 200.0)
        self.assertEqual(r.context['fleet_lph'], 20.0)
        self.assertEqual(r.context['not_ready_count'], 1)
        self.assertEqual(len(r.context['open_shifts']), 1)   # เบอร์ 2 เริ่มงานแต่ยังไม่เลิก

    def test_dashboard_unit_and_bad_params_do_not_crash(self):
        self.seed()
        c = self.login(self.ext)
        self.assertEqual(c.get(reverse('tractor_dashboard'), {'unit': 'abc', 'shift': 'zzz', 'days': 'x'}).status_code, 200)
        r = c.get(reverse('tractor_dashboard'), {'unit': self.unit2.pk})
        self.assertEqual(r.context['total_net'], 0.0)

    def test_list_shows_edit_only_for_own_recent_rows(self):
        TractorWorkStart.objects.create(date=timezone.localdate(), unit=self.unit1, driver_name='a',
                                        start_time='06:00', shift='day', created_by=self.ext)
        TractorWorkStart.objects.create(date=timezone.localdate(), unit=self.unit2, driver_name='b',
                                        start_time='06:00', shift='day', created_by=self.ext2)
        rows = self.login(self.ext).get(reverse('tractor_list'), {'kind': 'start'}).context['rows']
        self.assertEqual(sorted(r['can_edit'] for r in rows), [False, True])

    def test_export_excel_sheets_and_formula_injection(self):
        from openpyxl import load_workbook
        self.seed()
        TractorRefuel.objects.create(date=timezone.localdate(), time='08:00', unit=self.unit1, fueler_name='=HYPERLINK("x")',
                                     period='morning', liters=Decimal('10'))
        r = self.login(self.ext).get(reverse('tractor_export_excel'), {'days': 30})
        self.assertEqual(r.status_code, 200)
        self.assertIn('spreadsheetml', r['Content-Type'])
        wb = load_workbook(io.BytesIO(r.content))
        self.assertEqual(len(wb.sheetnames), 6)
        refuel_ws = wb['เติมน้ำมัน']
        names = [row[3].value for row in refuel_ws.iter_rows(min_row=2)]
        self.assertIn("'=HYPERLINK(\"x\")", names)
        self.assertNotIn('=HYPERLINK("x")', names)


class TractorTimeWidget24hTests(TractorBase):
    def test_forms_render_24h_selects_not_native_time_input(self):
        c = self.login(self.ext)
        for kind in ('start', 'end', 'swap', 'refuel', 'cleaning'):
            html = c.get(reverse('tractor_add', args=[kind])).content.decode()
            self.assertNotIn('type="time"', html, kind)
            self.assertIn('value="23"', html, kind)       # ชั่วโมงมี 00-23
            self.assertNotIn('PM', html, kind)

    def test_hour_choices_are_00_to_23_only(self):
        from .forms import TractorTimeWidget
        hour_values = [v for v, _ in TractorTimeWidget().widgets[0].choices if v]
        self.assertEqual(hour_values[0], '00')
        self.assertEqual(hour_values[-1], '23')
        self.assertEqual(len(hour_values), 24)

    def test_post_split_hour_minute(self):
        payload = self.start_payload()
        del payload['start_time']
        payload.update({'start_time_0': '18', 'start_time_1': '07'})
        self.login(self.ext).post(reverse('tractor_add', args=['start']), payload)
        self.assertEqual(TractorWorkStart.objects.get().start_time.strftime('%H:%M'), '18:07')

    def test_half_selected_time_rejected_and_keeps_chosen_hour(self):
        payload = self.start_payload()
        del payload['start_time']
        payload.update({'start_time_0': '18', 'start_time_1': ''})
        r = self.login(self.ext).post(reverse('tractor_add', args=['start']), payload)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(TractorWorkStart.objects.exists())
        self.assertIn('value="18" selected', r.content.decode())

    def test_edit_form_preselects_saved_time(self):
        obj = TractorWorkStart.objects.create(date=timezone.localdate(), unit=self.unit1, driver_name='a',
                                              start_time='05:09', shift='day', created_by=self.ext)
        html = self.login(self.ext).get(reverse('tractor_edit', args=['start', obj.pk])).content.decode()
        self.assertIn('value="05" selected', html)
        self.assertIn('value="09" selected', html)

    def test_optional_return_time_can_stay_empty(self):
        r = self.login(self.ext).post(reverse('tractor_add', args=['cleaning']), {
            'date': timezone.localdate().isoformat(), 'unit': self.unit1.pk, 'driver_name': 'x',
            'time_0': '17', 'time_1': '00', 'shift': 'day', 'is_ready': 'True',
            'return_time_0': '', 'return_time_1': ''})
        self.assertEqual(r.status_code, 302)
        self.assertIsNone(TractorCleaning.objects.get().return_time)

    def test_cleaning_notes_saved_and_optional(self):
        base = {'date': timezone.localdate().isoformat(), 'unit': self.unit1.pk, 'driver_name': 'x',
                'time_0': '17', 'time_1': '00', 'shift': 'day', 'is_ready': 'True',
                'return_time_0': '', 'return_time_1': ''}
        c = self.login(self.ext)
        self.assertEqual(c.post(reverse('tractor_add', args=['cleaning']), base).status_code, 302)
        self.assertEqual(c.post(reverse('tractor_add', args=['cleaning']),
                                {**base, 'time_1': '30', 'notes': 'น้ำมันไฮดรอลิกซึม'}).status_code, 302)
        self.assertEqual(TractorCleaning.objects.get(time='17:30').notes, 'น้ำมันไฮดรอลิกซึม')
        self.assertFalse(TractorCleaning.objects.get(time='17:00').notes)

    def test_cleaning_notes_over_500_chars_rejected(self):
        r = self.login(self.ext).post(reverse('tractor_add', args=['cleaning']), {
            'date': timezone.localdate().isoformat(), 'unit': self.unit1.pk, 'driver_name': 'x',
            'time_0': '17', 'time_1': '00', 'shift': 'day', 'is_ready': 'True', 'notes': 'ก' * 501})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(TractorCleaning.objects.exists())


class TractorHoursDisplayTests(TractorBase):
    """ชั่วโมงทศนิยม -> ชม./นาที ต้องตรงกันทุกที่ (12.5 = 12 ชม. 30 นาที ไม่ใช่ 12 ชม. 50 นาที)"""

    def test_hours_to_hm_conversion(self):
        from myapp.templatetags.tractor_extras import hours_to_hm
        self.assertEqual(hours_to_hm(12.5), '12 ชม. 30 นาที')
        self.assertEqual(hours_to_hm(Decimal('12.8')), '12 ชม. 48 นาที')
        self.assertEqual(hours_to_hm(Decimal('12.75')), '12 ชม. 45 นาที')
        self.assertEqual(hours_to_hm(12), '12 ชม.')
        self.assertEqual(hours_to_hm(0.5), '30 นาที')
        self.assertEqual(hours_to_hm(0), '0 ชม.')
        self.assertEqual(hours_to_hm(None), '')
        self.assertEqual(hours_to_hm(Decimal('11.999')), '12 ชม.')

    def test_end_form_explains_decimal_hours(self):
        html = self.login(self.ext).get(reverse('tractor_add', args=['end'])).content.decode()
        self.assertIn('12.5 = 12 ชม. 30 นาที', html)
        self.assertEqual(html.count('data-hours="1"'), 3)

    def test_dashboard_and_list_show_hm(self):
        TractorWorkEnd.objects.create(date=timezone.localdate(), unit=self.unit1, driver_name='a', end_time='18:00',
                                      shift='day', end_meter=1, engine_hours=Decimal('12.5'),
                                      maintenance_hours=0, net_hours=Decimal('12.5'), created_by=self.ext)
        c = self.login(self.ext)
        self.assertIn('12 ชม. 30 นาที', c.get(reverse('tractor_dashboard')).content.decode())
        self.assertIn('12 ชม. 30 นาที', c.get(reverse('tractor_list') + '?kind=end').content.decode())

    def test_list_shows_hm_only_and_excel_keeps_decimal(self):
        import io
        from openpyxl import load_workbook
        TractorWorkEnd.objects.create(date=timezone.localdate(), unit=self.unit1, driver_name='a', end_time='18:00',
                                      shift='day', end_meter=1, engine_hours=Decimal('13.8'),
                                      maintenance_hours=0, net_hours=Decimal('13.8'), created_by=self.ext)
        c = self.login(self.ext)
        html = c.get(reverse('tractor_list') + '?kind=end').content.decode()
        self.assertIn('13 ชม. 48 นาที', html)
        self.assertNotIn('(ทศนิยม)', html)
        wb = load_workbook(io.BytesIO(c.get(reverse('tractor_export_excel')).content))
        ws = wb['เลิกทำงาน']
        headers = [cell.value for cell in ws[1]]
        row = [cell.value for cell in ws[2]]
        self.assertEqual(row[headers.index('ชม.จากมิเตอร์')], '13 ชม. 48 นาที')
        self.assertEqual(row[headers.index('ชม.จากมิเตอร์ (ทศนิยม)')], 13.8)
