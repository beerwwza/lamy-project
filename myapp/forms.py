import base64
import binascii
import io
from decimal import Decimal

from PIL import Image
from django import forms
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Q
from django.forms import inlineformset_factory
from .models import employee  # เรียกใช้ Model ที่เราสร้างไว้
from .models import BoilerOperationLog, ChengchenLog, TakumaLog, YoshimineLog, Banpong1Log,  Banpong2Log, MaintenanceLog, KPIMetric, RepairDocument
from .models import MillReport, BoilerDailyKPI
from .models import Equipment, EquipmentBOM, EquipmentLink, CBMVisualTest, CBMVibration, CBMThermoscan, CBMOilAnalysis, CBMAcoustic
from .models import PMSchedule, PMPlan, PMPlanItem, WorkOrder
from .models import TrainingSkill, EmployeeSkillLevel, TrainingCourse, TrainingRecord
from .models import TrainingCourseMaterial, TrainingQuizQuestion, TrainingQuizChoice, CareerLadderStep
from .models import (
    Manual, ManualSafetyItem, ManualPartItem, ManualPrecheckItem, ManualOperatingStep,
    ManualMaintenanceDailyItem, ManualMaintenancePeriodicItem, ManualTroubleshootItem,
    ManualSpecItem,
)
from .models import MachineTask, MachineTaskVibration
from .models import WaterCIPTest, WaterCIPPhReading, SteamLeakTest, SteamLeakCheckItem
from .models import FlushingTest, FlushingRound
from .models import (TractorUnit, TractorWorkStart, TractorWorkEnd, TractorShiftSwap,
                     TractorRefuel, TractorCleaning, TRACTOR_CLEANING_CHECKS)
from .models import Vehicle, VehicleBooking
from .models import ElectricityMeter, ElectricityReading
from .models import ProcessCategory
from .models import LatheJob, LATHE_JOB_TYPE_CHOICES
from .models import (GearTrialRun, GEAR_STATUS_DONE, GEAR_RUN_PHASES, GEAR_RUN_TEMP_KEYS, GEAR_VIB_POINTS, GEAR_VIB_FIELDS, GEAR_PRE_ITEMS, GEAR_POST_ITEMS,
                     GEAR_ROTATION_CHOICES, GEAR_ROTATION_ITEM_NO, GEAR_RANGE_TEMP_C, GEAR_RANGE_VOLT, GEAR_RANGE_VIB,
                     GEAR_RANGE_LOAD_PCT, GEAR_AMP_MAX_FLA_MULTIPLE)
from .models import MEInspection, ME_ISO_FIT_POINTS, ME_RUNOUT_FIELDS, ME_ALIGN_FIELDS, ME_VIB_FIELDS, ME_TEMP_FIELDS

class EmployeeForm(forms.ModelForm):
    class Meta:
        model = employee
        fields = ['first_name', 'last_name', 'employeeID', 'tell', 'group', 'department', 'is_active', 'photo']

        labels = {
            'first_name': 'ชื่อ',
            'last_name': 'นามสกุล',
            'employeeID': 'รหัสพนักงาน',
            'tell': 'เบอร์โทรศัพท์',
            'group': 'กลุ่มงาน',
            'department': 'แผนก',
            'is_active': 'ยังทำงานอยู่ (ไม่ติ๊ก = ลาออก)',
            'photo': 'รูปภาพพนักงาน',
        }

        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'กรุณากรอกชื่อ'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'กรุณากรอกนามสกุล'}),
            'employeeID': forms.TextInput(attrs={'class': 'form-control'}),
            'tell': forms.TextInput(attrs={'class': 'form-control'}),
            'group': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น ช่างเทคนิค L1'}),
            'department': forms.Select(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'photo': forms.FileInput(attrs={'accept': 'image/*'}),
        }
class BoilerOperationForm(forms.ModelForm):
    class Meta:
        model = BoilerOperationLog
        fields = '__all__'
        widgets = {
            'jt_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'jt_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super(BoilerOperationForm, self).__init__(*args, **kwargs)
        # Loop ใส่ class ให้ทุก field ที่เหลือ (ที่เป็นตัวเลข)
        for field in self.fields:
            if field not in ['jt_date', 'jt_time', 'jt_problem_cause']:
                self.fields[field].widget.attrs.update({
                    'class': 'w-full p-2 border border-slate-300 rounded-md focus:ring-indigo-500 focus:border-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                    'step': '0.01', # ให้กรอกทศนิยมได้
                    'placeholder': '-'
                })

                # ... BoilerOperationForm code ...

class YoshimineForm(forms.ModelForm):
    class Meta:
        model = YoshimineLog
        fields = '__all__'
        widgets = {
            'yos_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'yos_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
        }


    def __init__(self, *args, **kwargs):
        super(YoshimineForm, self).__init__(*args, **kwargs)
        # Loop ใส่ class ให้ทุก field
        for field in self.fields:
            if field not in ['yos_date', 'yos_time', 'yos_remark']:
                self.fields[field].widget.attrs.update({
                    'class': 'w-full p-2 border border-slate-300 rounded-md focus:ring-indigo-500 focus:border-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                    'step': '0.01',
                    'placeholder': '-'
                })

class Banpong1Form(forms.ModelForm):
    class Meta:
        model = Banpong1Log
        fields = '__all__'
        widgets = {
            'bp1_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'bp1_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super(Banpong1Form, self).__init__(*args, **kwargs)
        # วนลูปเพื่อใส่ CSS Class ให้ทุกช่อง (Styling)
        for field in self.fields:
            if field not in ['bp1_date', 'bp1_time', 'bp1_remark']:
                self.fields[field].widget.attrs.update({
                    'class': 'w-full p-2 border border-slate-300 rounded-md focus:ring-indigo-500 focus:border-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                    'step': '0.01',      # รองรับทศนิยม
                    'placeholder': '-'   # แสดงขีดเมื่อยังไม่กรอก
                })

class ChengchenForm(forms.ModelForm):
    class Meta:
        model = ChengchenLog
        fields = '__all__'
        widgets = {
            'ch_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'ch_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'ch_remark': forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}),
        }
        

    def __init__(self, *args, **kwargs):
        super(ChengchenForm, self).__init__(*args, **kwargs)
        for field in self.fields:
            if field not in ['ch_date', 'ch_time', 'ch_remark']:
                self.fields[field].widget.attrs.update({
                    'class': 'w-full p-2 border border-slate-300 rounded-md focus:ring-indigo-500 focus:border-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                    'step': '0.01',
                    'placeholder': '-'
                })

class TakumaForm(forms.ModelForm):
    class Meta:
        model = TakumaLog
        fields = '__all__'
        widgets = {
            'tk_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'tk_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'tk_remark': forms.Textarea(attrs={'rows': 3, 'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super(TakumaForm, self).__init__(*args, **kwargs)
        for field in self.fields:
            if field not in ['tk_date', 'tk_time', 'tk_remark']:
                self.fields[field].widget.attrs.update({
                    'class': 'w-full p-2 border border-slate-300 rounded-md focus:ring-indigo-500 focus:border-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                    'step': '0.01',
                    'placeholder': '-'
                })

class Banpong2Form(forms.ModelForm):
    class Meta:
        model = Banpong2Log
        fields = '__all__'
        widgets = {
            'bp2_date': forms.DateInput(attrs={'type': 'date'}),
            'bp2_time': forms.TimeInput(attrs={'type': 'time'}),
            'bp2_remark': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super(Banpong2Form, self).__init__(*args, **kwargs)
        for field in self.fields:
            if field not in ['bp2_date', 'bp2_time', 'bp2_remark']:
                self.fields[field].widget.attrs.update({
                    'class': 'w-full p-2 border border-slate-300 rounded-md focus:ring-indigo-500 focus:border-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                    'step': '0.01',
                    'placeholder': '-'
                })

class BoilerDailyKPIForm(forms.ModelForm):
    class Meta:
        model = BoilerDailyKPI
        fields = '__all__'
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super(BoilerDailyKPIForm, self).__init__(*args, **kwargs)
        for field in self.fields:
            # ใส่ Styling Tailwind ให้ทุกช่อง
            self.fields[field].widget.attrs.update({
                'class': 'w-full p-2.5 bg-slate-50 border border-slate-300 text-slate-900 text-sm rounded-lg focus:ring-blue-500 focus:border-blue-500 block dark:bg-slate-700 dark:border-slate-600 dark:placeholder-slate-400 dark:text-white dark:focus:ring-blue-500 dark:focus:border-blue-500',
                'placeholder': '0.00',
                'step': '0.01'
            })
            # ยกเว้นช่อง Date ไม่ต้องใส่ step
            if field == 'date':
                self.fields[field].widget.attrs.pop('step', None)

class MillReportForm(forms.ModelForm):
    class Meta:
        model = MillReport
        fields = '__all__'
        # fields ที่เราจะใช้รับค่าทั้งหมด (ไม่ต้องระบุทีละตัวเพราะ HTML name ตรงกับ model แล้ว)

class MaintenanceLogForm(forms.ModelForm):
    class Meta:
        model = MaintenanceLog
        exclude = ['equipment_fk']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'machine': forms.TextInput(attrs={
                'list': 'equipment-datalist',
                'autocomplete': 'off',
                'placeholder': 'พิมพ์ชื่อหรือรหัสเครื่องจักร...',
            }),
            'problem': forms.Textarea(attrs={'rows': 3}),
            'cause': forms.Textarea(attrs={'rows': 3}),
            'solution': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super(MaintenanceLogForm, self).__init__(*args, **kwargs)
        for field in self.fields:
            if field != 'is_leak':
                self.fields[field].widget.attrs.update({
                    'class': 'w-full p-2 border border-slate-300 rounded-md focus:ring-indigo-500 focus:border-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white'
                })

class KPIMetricForm(forms.ModelForm):
    class Meta:
        model = KPIMetric
        fields = '__all__'
        
    def __init__(self, *args, **kwargs):
        super(KPIMetricForm, self).__init__(*args, **kwargs)
        for field in self.fields:
            self.fields[field].widget.attrs.update({
                'class': 'w-full p-2 border border-slate-300 rounded-md focus:ring-indigo-500 focus:border-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white'
            })

class EquipmentForm(forms.ModelForm):
    LEGACY_KEEP_VALUE = '__keep_current_process__'
    # กระบวนการ (process) ยังไม่นิ่ง จึงเปิดให้พิมพ์เป็นข้อความอิสระแทน Dropdown ไปก่อน
    # เมื่อรายชื่อกระบวนการนิ่งแล้วในอนาคต ให้เปลี่ยนกลับเป็น True เพื่อใช้ระบบ Dropdown (ProcessCategory) ที่เก็บไว้ด้านล่างนี้
    USE_PROCESS_DROPDOWN = False

    class Meta:
        model = Equipment
        exclude = ['motor', 'panel', 'starter', 'breaker', 'drive_type', 'updated_by']

    def __init__(self, *args, **kwargs):
        super(EquipmentForm, self).__init__(*args, **kwargs)

        self._legacy_process_value = None
        if self.USE_PROCESS_DROPDOWN:
            active_names = list(
                ProcessCategory.objects.filter(is_active=True).order_by('name').values_list('name', flat=True)
            )
            process_choices = [('', '-- เลือกกระบวนการ --')] + [(name, name) for name in active_names]

            if self.instance and self.instance.pk:
                current = self.instance.process
                if not current or current not in active_names:
                    self._legacy_process_value = current or ''
                    legacy_label = (
                        f'{current} (ค่าเดิม — ไม่อยู่ในรายการปัจจุบัน)'
                        if current else '(ว่าง / ไม่ระบุ — ค่าเดิม)'
                    )
                    process_choices.append((self.LEGACY_KEEP_VALUE, legacy_label))

            self.fields['process'] = forms.ChoiceField(
                choices=process_choices,
                required=True,
                label=self.fields['process'].label,
            )
            if self._legacy_process_value is not None:
                self.initial['process'] = self.LEGACY_KEEP_VALUE

        for fname in ['mtbf', 'mttr', 'acc_cost']:
            if fname in self.fields:
                self.fields[fname].required = False
        for field in self.fields:
            if field != 'image' and field != 'is_active':
                self.fields[field].widget.attrs.update({
                    'class': 'form-control',
                    'placeholder': '-'
                })

    def clean_process(self):
        value = self.cleaned_data.get('process')
        if self.USE_PROCESS_DROPDOWN and value == self.LEGACY_KEEP_VALUE:
            return self._legacy_process_value
        return value

class EquipmentBOMForm(forms.ModelForm):
    class Meta:
        model = EquipmentBOM
        fields = ['material', 'part_no', 'part_name', 'qty', 'location', 'stock_qty']
        widgets = {'material': forms.HiddenInput()}

    def __init__(self, *args, **kwargs):
        super(EquipmentBOMForm, self).__init__(*args, **kwargs)
        # part_no/part_name เติมจาก Material Master อัตโนมัติเมื่อเลือก material — บังคับกรอกเองใน clean() เมื่อไม่ได้เลือก
        self.fields['part_no'].required = False
        self.fields['part_name'].required = False
        for field in self.fields:
            if field != 'qty' and field != 'stock_qty':
                self.fields[field].widget.attrs.update({
                    'class': 'form-control',
                    'placeholder': '-'
                })
            elif field == 'qty' or field == 'stock_qty':
                self.fields[field].widget.attrs.update({
                    'class': 'form-control',
                    'min': '0'
                })

    def clean_material(self):
        material = self.cleaned_data.get('material')
        current = self.instance.material_id if self.instance and self.instance.pk else None
        if material and material.status != 'active' and material.pk != current:
            raise forms.ValidationError('Material นี้เลิกใช้แล้ว เลือกผูกใหม่ไม่ได้')
        return material

    def clean(self):
        cleaned = super().clean()
        material = cleaned.get('material')
        if material:
            cleaned['part_no'] = material.material_id
            cleaned['part_name'] = material.short_desc
        else:
            if not (cleaned.get('part_no') or '').strip():
                self.add_error('part_no', 'กรุณากรอกรหัสอะไหล่ หรือค้นหาเลือกจาก Material Master')
            if not (cleaned.get('part_name') or '').strip():
                self.add_error('part_name', 'กรุณากรอกชื่ออะไหล่')
        return cleaned

class EquipmentLinkForm(forms.ModelForm):
    class Meta:
        model = EquipmentLink
        fields = ['label', 'linked_equipment_id', 'order']
        widgets = {
            'label': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น Pump, Utility Fan'}),
            'linked_equipment_id': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'รหัสเครื่องจักร'}),
            'order': forms.NumberInput(attrs={'class': 'form-control'}),
        }


class CBMVisualTestForm(forms.ModelForm):
    class Meta:
        model = CBMVisualTest
        exclude = ('equipment',)
        widgets = {
            'inspection_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'inspector': forms.TextInput(attrs={'class': 'form-control'}),
            'overall_condition': forms.Select(attrs={'class': 'form-select'}),
            'remark': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'image_file_id': forms.HiddenInput(),
        }

_TW_VIBRATION = ('w-full p-2 border border-slate-300 rounded-lg text-sm '
                  'focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 '
                  'dark:bg-slate-800 dark:border-slate-700 dark:text-white')


class CBMVibrationForm(forms.ModelForm):
    class Meta:
        model = CBMVibration
        exclude = ('equipment', 'status')
        widgets = {
            'inspection_date': forms.DateInput(attrs={'type': 'date', 'class': _TW_VIBRATION}),
            'inspector': forms.TextInput(attrs={'class': _TW_VIBRATION}),
            'measurement_point': forms.TextInput(attrs={'class': _TW_VIBRATION}),
            'amp': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'de_ge': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'de_v': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'de_h': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'de_a': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'de_m': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'nde_ge': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'nde_v': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'nde_h': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'nde_a': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'nde_m': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'temp_de': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'temp_frame': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'temp_nde': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
        }

class CBMThermoscanForm(forms.ModelForm):
    class Meta:
        model = CBMThermoscan
        exclude = ('equipment',)
        widgets = {
            'inspection_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'inspector': forms.TextInput(attrs={'class': 'form-control'}),
            'location_target': forms.TextInput(attrs={'class': 'form-control'}),
            'max_temp': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
            'ambient_temp': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
            'delta_t': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
            'image_file_id': forms.HiddenInput(),
        }

class CBMOilAnalysisForm(forms.ModelForm):
    class Meta:
        model = CBMOilAnalysis
        exclude = ('equipment',)
        widgets = {
            'collection_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'inspector': forms.TextInput(attrs={'class': 'form-control'}),
            'oil_type': forms.TextInput(attrs={'class': 'form-control'}),
            'viscosity': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
            'water_content': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'wear_particle': forms.TextInput(attrs={'class': 'form-control'}),
            'oil_remark': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'ระบุสถานะปัจจุบันของน้ำมัน เช่น สีเปลี่ยน, กลิ่นไหม้, มีตะกอน ฯลฯ'}),
            'lab_report_file_id': forms.HiddenInput(),
        }

class CBMAcousticForm(forms.ModelForm):
    class Meta:
        model = CBMAcoustic
        exclude = ('equipment',)
        widgets = {
            'inspection_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'inspector': forms.TextInput(attrs={'class': 'form-control'}),
            'inspection_point': forms.TextInput(attrs={'class': 'form-control'}),
            'decibel': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
            'sound_pattern': forms.Select(attrs={'class': 'form-select'}),
            'audio_file_id': forms.HiddenInput(),
        }

class RepairDocumentForm(forms.ModelForm):
    class Meta:
        model  = RepairDocument
        fields = [
            'title', 'equipment', 'department', 'doc_type',
            'po_number', 'budget_year', 'budget_amount', 'description',
        ]
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'เช่น รายงานซ่อมปั๊มน้ำหม้อไอน้ำ JT',
            }),
            'equipment': forms.Select(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'department': forms.Select(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'doc_type': forms.Select(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'po_number': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'เช่น PO-2568-0001',
            }),
            'budget_year': forms.NumberInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'min': 2560, 'max': 2580,
            }),
            'budget_amount': forms.NumberInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'step': '0.01', 'placeholder': '0.00',
            }),
            'description': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'คำอธิบายเพิ่มเติม (ถ้ามี)',
            }),
        }
        labels = {
            'title':         'ชื่อเอกสาร',
            'equipment':     'เครื่องจักร',
            'department':    'แผนก',
            'doc_type':      'ประเภทเอกสาร',
            'po_number':     'เลข PO / Budget Code',
            'budget_year':   'ปีงบประมาณ',
            'budget_amount': 'งบประมาณ (บาท)',
            'description':   'คำอธิบาย',
        }


_TW = ('w-full p-2 border border-slate-300 rounded-lg text-sm '
       'focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 '
       'dark:bg-slate-800 dark:border-slate-700 dark:text-white')


class PMScheduleForm(forms.ModelForm):
    class Meta:
        model  = PMSchedule
        fields = ['task_name', 'frequency_type', 'frequency_value',
                  'last_completed_date', 'next_due_date',
                  'assigned_to', 'instructions', 'estimated_hours', 'is_active']
        widgets = {
            'task_name':            forms.TextInput(attrs={'class': _TW, 'placeholder': 'เช่น เปลี่ยนน้ำมันหล่อลื่น'}),
            'frequency_type':       forms.Select(attrs={'class': _TW}),
            'frequency_value':      forms.NumberInput(attrs={'class': _TW, 'min': 1}),
            'last_completed_date':  forms.DateInput(attrs={'class': _TW, 'type': 'date'}),
            'next_due_date':        forms.DateInput(attrs={'class': _TW, 'type': 'date'}),
            'assigned_to':          forms.TextInput(attrs={'class': _TW, 'placeholder': 'ชื่อช่างหรือทีม'}),
            'instructions':         forms.Textarea(attrs={'class': _TW, 'rows': 3}),
            'estimated_hours':      forms.NumberInput(attrs={'class': _TW, 'min': 0.5, 'step': 0.5}),
        }
        labels = {
            'task_name':            'งาน PM',
            'frequency_type':       'ความถี่',
            'frequency_value':      'ค่าความถี่ (ทุก N ครั้ง)',
            'last_completed_date':  'ทำ PM ล่าสุด',
            'next_due_date':        'ครั้งต่อไป',
            'assigned_to':          'ผู้รับผิดชอบ',
            'instructions':         'คำแนะนำ / ขั้นตอน',
            'estimated_hours':      'เวลาที่ใช้ (ชม.)',
            'is_active':            'เปิดใช้งาน',
        }


class PMPlanForm(forms.ModelForm):
    class Meta:
        model = PMPlan
        fields = ['pm_code', 'title', 'interval_value', 'interval_unit', 'time_of_day', 'start_date', 'assigned_team', 'is_active']
        widgets = {
            'pm_code': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น PM-A02-M1'}),
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น PM 1 เดือน (ตรวจสอบทั่วไป & อัดจาระบี)'}),
            'interval_value': forms.NumberInput(attrs={'class': 'form-control', 'min': '1'}),
            'interval_unit': forms.Select(attrs={'class': 'form-control'}),
            'time_of_day': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'assigned_team': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น ทีมช่างกล A02'}),
        }


class PMPlanItemForm(forms.ModelForm):
    class Meta:
        model = PMPlanItem
        fields = ['description', 'order']
        widgets = {
            'description': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น ตรวจสอบระดับน้ำมัน'}),
            'order': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        }


class WorkOrderForm(forms.ModelForm):
    class Meta:
        model = WorkOrder
        fields = ['problem_title', 'description', 'reporter', 'reporter_dept', 'report_date']
        widgets = {
            'problem_title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น ซีลปั๊มรั่ว มีน้ำไหลซึม'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'รายละเอียดเพิ่มเติม'}),
            'reporter': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'ชื่อผู้แจ้ง'}),
            'reporter_dept': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'แผนก'}),
            'report_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }


class WorkOrderStatusForm(forms.ModelForm):
    class Meta:
        model = WorkOrder
        fields = ['status', 'current_action', 'progress_percent', 'mechanic', 'completed_date']
        widgets = {
            'status': forms.Select(attrs={'class': 'form-control'}),
            'current_action': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น กำลังเบิกอะไหล่'}),
            'progress_percent': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'max': '100'}),
            'mechanic': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'ชื่อช่างซ่อม'}),
            'completed_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }


# ===== Training / Knowledge Center Module =====

class TrainingSkillForm(forms.ModelForm):
    class Meta:
        model = TrainingSkill
        fields = ['name', 'description', 'display_order']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น Bolt&nut'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'display_order': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        }


class EmployeeSkillLevelForm(forms.ModelForm):
    class Meta:
        model = EmployeeSkillLevel
        fields = ['employee', 'skill', 'level']
        widgets = {
            'employee': forms.Select(attrs={'class': 'form-control'}),
            'skill': forms.Select(attrs={'class': 'form-control'}),
            'level': forms.Select(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['employee'].queryset = employee.objects.filter(is_active=True)


class TrainingCourseForm(forms.ModelForm):
    class Meta:
        model = TrainingCourse
        fields = ['name', 'skill', 'description', 'duration_days', 'cost_per_person', 'expiry_months', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น การขัน Bolt & Nut ที่ถูกวิธี'}),
            'skill': forms.Select(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'duration_days': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.5', 'min': '0.5'}),
            'cost_per_person': forms.NumberInput(attrs={'class': 'form-control', 'step': '100', 'min': '0'}),
            'expiry_months': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'placeholder': 'เว้นว่างถ้าไม่มีวันหมดอายุ'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class TrainingRecordForm(forms.ModelForm):
    class Meta:
        model = TrainingRecord
        fields = ['employee', 'course', 'date', 'training_type', 'score', 'status', 'notes']
        widgets = {
            'employee': forms.Select(attrs={'class': 'form-control'}),
            'course': forms.Select(attrs={'class': 'form-control'}),
            'date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'training_type': forms.Select(attrs={'class': 'form-control'}),
            'score': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'max': '100'}),
            'status': forms.Select(attrs={'class': 'form-control'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['employee'].queryset = employee.objects.filter(is_active=True)


class TrainingCourseMaterialForm(forms.ModelForm):
    class Meta:
        model = TrainingCourseMaterial
        fields = ['material_type', 'title', 'file', 'display_order']
        widgets = {
            'material_type': forms.Select(attrs={'class': 'form-control'}),
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น คู่มือการขัน Bolt & Nut'}),
            'file': forms.FileInput(attrs={'class': 'form-control'}),
            'display_order': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
        }


class TrainingQuizQuestionForm(forms.ModelForm):
    class Meta:
        model = TrainingQuizQuestion
        fields = ['question_text']
        widgets = {
            'question_text': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }


class TrainingQuizChoiceForm(forms.ModelForm):
    class Meta:
        model = TrainingQuizChoice
        fields = ['choice_text']
        widgets = {
            'choice_text': forms.TextInput(attrs={'class': 'form-control'}),
        }


TrainingQuizChoiceFormSet = inlineformset_factory(
    TrainingQuizQuestion, TrainingQuizChoice,
    form=TrainingQuizChoiceForm, extra=4, can_delete=True,
)


class CareerLadderStepForm(forms.ModelForm):
    class Meta:
        model = CareerLadderStep
        fields = ['name', 'display_order', 'position_duty', 'scope', 'benefits', 'notes']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'เช่น ช่างเทคนิค L1'}),
            'display_order': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
            'position_duty': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'scope': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'benefits': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }


# ==========================================
# Manual Library Module (คู่มือปฏิบัติงานเครื่องจักร)
# ==========================================

class ManualForm(forms.ModelForm):
    class Meta:
        model = Manual
        fields = ['machine_name', 'model_number', 'department', 'prepared_by', 'doc_no', 'revision', 'doc_date']
        widgets = {
            'machine_name': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'เช่น เครื่องหีบอ้อยหมายเลข 1',
            }),
            'model_number': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'department': forms.Select(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'prepared_by': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'doc_no': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'revision': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'doc_date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
        }
        labels = {
            'machine_name': 'ชื่อเครื่องจักร',
            'model_number': 'รุ่น/Model',
            'department':   'แผนก',
            'prepared_by':  'ผู้จัดทำ',
            'doc_no':       'เลขที่เอกสาร',
            'revision':     'ฉบับแก้ไข (Rev.)',
            'doc_date':     'วันที่จัดทำ',
        }


class ManualSafetyItemForm(forms.ModelForm):
    class Meta:
        model = ManualSafetyItem
        fields = ['task', 'hazard', 'measure']
        widgets = {
            'task': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'ขั้นตอนการปฏิบัติงาน',
            }),
            'hazard': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'อันตรายที่อาจเกิดขึ้น',
            }),
            'measure': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'มาตรการป้องกันอันตราย',
            }),
        }

ManualSafetyItemFormSet = inlineformset_factory(
    Manual, ManualSafetyItem, form=ManualSafetyItemForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


class ManualPartItemForm(forms.ModelForm):
    class Meta:
        model = ManualPartItem
        fields = ['label_th', 'label_en']
        widgets = {
            'label_th': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'ชื่อชิ้นส่วน (ไทย)',
            }),
            'label_en': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'Part name (English)',
            }),
        }

ManualPartItemFormSet = inlineformset_factory(
    Manual, ManualPartItem, form=ManualPartItemForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


class ManualPrecheckItemForm(forms.ModelForm):
    class Meta:
        model = ManualPrecheckItem
        fields = ['point', 'detail', 'fix', 'note']
        widgets = {
            'point': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'จุดตรวจสอบ',
            }),
            'detail': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'รายละเอียดการตรวจสอบ',
            }),
            'fix': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'การแก้ไข',
            }),
            'note': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'หมายเหตุ',
            }),
        }

ManualPrecheckItemFormSet = inlineformset_factory(
    Manual, ManualPrecheckItem, form=ManualPrecheckItemForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


class ManualOperatingStepForm(forms.ModelForm):
    class Meta:
        model = ManualOperatingStep
        fields = ['title', 'description']
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'หัวข้อขั้นตอน',
            }),
            'description': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'รายละเอียดขั้นตอน',
            }),
        }

ManualOperatingStepFormSet = inlineformset_factory(
    Manual, ManualOperatingStep, form=ManualOperatingStepForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


class ManualMaintenanceDailyItemForm(forms.ModelForm):
    class Meta:
        model = ManualMaintenanceDailyItem
        fields = ['point', 'detail', 'fix']
        widgets = {
            'point': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'จุดตรวจสอบ',
            }),
            'detail': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'รายละเอียดการตรวจ',
            }),
            'fix': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'การแก้ไข',
            }),
        }

ManualMaintenanceDailyItemFormSet = inlineformset_factory(
    Manual, ManualMaintenanceDailyItem, form=ManualMaintenanceDailyItemForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


class ManualMaintenancePeriodicItemForm(forms.ModelForm):
    class Meta:
        model = ManualMaintenancePeriodicItem
        fields = ['item', 'interval']
        widgets = {
            'item': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'รายการ',
            }),
            'interval': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'รอบเวลา',
            }),
        }

ManualMaintenancePeriodicItemFormSet = inlineformset_factory(
    Manual, ManualMaintenancePeriodicItem, form=ManualMaintenancePeriodicItemForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


class ManualTroubleshootItemForm(forms.ModelForm):
    class Meta:
        model = ManualTroubleshootItem
        fields = ['problem', 'cause', 'solution']
        widgets = {
            'problem': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'ปัญหา',
            }),
            'cause': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'สาเหตุ',
            }),
            'solution': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 2, 'placeholder': 'วิธีแก้ไข',
            }),
        }

ManualTroubleshootItemFormSet = inlineformset_factory(
    Manual, ManualTroubleshootItem, form=ManualTroubleshootItemForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


class ManualSpecItemForm(forms.ModelForm):
    class Meta:
        model = ManualSpecItem
        fields = ['label', 'value']
        widgets = {
            'label': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'รายการ',
            }),
            'value': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'ค่า',
            }),
        }

ManualSpecItemFormSet = inlineformset_factory(
    Manual, ManualSpecItem, form=ManualSpecItemForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


# ===== Task Manager Module =====

class MachineTaskForm(forms.ModelForm):
    class Meta:
        model = MachineTask
        fields = ['equipment', 'title', 'assignee', 'status', 'note',
                  'start_test_date', 'actual_current',
                  'rotation_direction_ok', 'control_local_ok', 'control_dcs_ok', 'control_remote_ok',
                  'participant_motor', 'participant_electrical', 'participant_control',
                  'participant_maintenance', 'participant_user']
        widgets = {
            'equipment': forms.Select(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'title': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'เช่น เตรียมความพร้อมก่อนสตาร์ทฤดูหีบ',
            }),
            'assignee': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'ชื่อผู้รับผิดชอบ',
            }),
            'status': forms.Select(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'note': forms.Textarea(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'rows': 3, 'placeholder': 'บันทึกปัญหาที่พบ (ถ้ามี)',
            }),
            'start_test_date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
            }),
            'actual_current': forms.NumberInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'step': '0.01', 'placeholder': 'A',
            }),
            'participant_motor': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'ชื่อผู้ร่วมทดสอบ',
            }),
            'participant_electrical': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'ชื่อผู้ร่วมทดสอบ',
            }),
            'participant_control': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'ชื่อผู้ร่วมทดสอบ',
            }),
            'participant_maintenance': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'ชื่อผู้ร่วมทดสอบ',
            }),
            'participant_user': forms.TextInput(attrs={
                'class': 'w-full p-2.5 border border-slate-300 rounded-lg text-sm '
                         'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white',
                'placeholder': 'ชื่อผู้ร่วมทดสอบ',
            }),
        }


class MachineTaskVibrationForm(forms.ModelForm):
    class Meta:
        model = MachineTaskVibration
        exclude = ('task', 'phase')
        widgets = {
            'inspection_date': forms.DateInput(attrs={'type': 'date', 'class': _TW_VIBRATION}),
            'inspector': forms.TextInput(attrs={'class': _TW_VIBRATION}),
            'amp': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'de_ge': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'de_v': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'de_h': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'de_a': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'de_m': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'nde_ge': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'nde_v': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'nde_h': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'nde_a': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'nde_m': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'temp_de': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'temp_frame': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'temp_nde': forms.NumberInput(attrs={'class': _TW_VIBRATION, 'step': '0.01'}),
            'status': forms.Select(attrs={'class': _TW_VIBRATION}),
        }


_TW_TASK = ('w-full p-2.5 border border-slate-300 rounded-lg text-sm '
            'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white')
# <select> keeps its native OS "menulist" box height even with identical padding to <input> —
# appearance-none strips that chrome so it matches; pr-8 leaves room for the chevron icon the
# template draws on top (see CLAUDE.md "one Tailwind input class per form" for why this exists).
_TW_TASK_SELECT = _TW_TASK + ' appearance-none pr-8'


class WaterCIPTestForm(forms.ModelForm):
    class Meta:
        model = WaterCIPTest
        fields = ['start_equipment', 'end_equipment', 'title', 'assignee', 'status', 'note',
                  'test_date', 'start_time', 'end_time']
        widgets = {
            'start_equipment': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'end_equipment': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'title': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'เช่น ทดสอบ CIP สถานีน้ำอ้อย'}),
            'assignee': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'ชื่อผู้รับผิดชอบ'}),
            'status': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'note': forms.Textarea(attrs={'class': _TW_TASK, 'rows': 3, 'placeholder': 'บันทึกปัญหาที่พบ (ถ้ามี)'}),
            'test_date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TASK}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': _TW_TASK}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': _TW_TASK}),
        }


class WaterCIPPhReadingForm(forms.ModelForm):
    class Meta:
        model = WaterCIPPhReading
        fields = ['reading_time', 'ph_value', 'point_label']
        widgets = {
            'reading_time': forms.TimeInput(attrs={'type': 'time', 'class': _TW_TASK}),
            'ph_value': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01', 'placeholder': 'pH'}),
            'point_label': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'จุดที่วัด (ถ้ามี)'}),
        }

WaterCIPPhReadingFormSet = inlineformset_factory(
    WaterCIPTest, WaterCIPPhReading, form=WaterCIPPhReadingForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


class SteamLeakTestForm(forms.ModelForm):
    class Meta:
        model = SteamLeakTest
        fields = ['equipment', 'title', 'assignee', 'status', 'note', 'inspection_date']
        widgets = {
            'equipment': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'title': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'เช่น ตรวจรอยรั่วไอน้ำ หม้อต้ม #1'}),
            'assignee': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'ชื่อผู้รับผิดชอบ'}),
            'status': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'note': forms.Textarea(attrs={'class': _TW_TASK, 'rows': 3, 'placeholder': 'บันทึกปัญหาที่พบ (ถ้ามี)'}),
            'inspection_date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TASK}),
        }


class SteamLeakCheckItemForm(forms.ModelForm):
    class Meta:
        model = SteamLeakCheckItem
        fields = ['check_topic', 'check_item', 'standard', 'result', 'cause', 'corrective_action', 'fix_due_date']
        widgets = {
            'check_topic': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'หัวข้อตรวจสอบ'}),
            'check_item': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'รายการตรวจสอบ'}),
            'standard': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'มาตรฐานการตรวจสอบ'}),
            'result': forms.Select(attrs={'class': _TW_TASK_SELECT, 'onchange': 'toggleSteamLeakAbnormalFields(this)'}),
            'cause': forms.Textarea(attrs={'class': _TW_TASK, 'rows': 2, 'placeholder': 'สาเหตุ (หากผิดปกติ)'}),
            'corrective_action': forms.Textarea(attrs={'class': _TW_TASK, 'rows': 2, 'placeholder': 'วิธีการแก้ไข'}),
            'fix_due_date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TASK}),
        }

SteamLeakCheckItemFormSet = inlineformset_factory(
    SteamLeakTest, SteamLeakCheckItem, form=SteamLeakCheckItemForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


class FlushingTestForm(forms.ModelForm):
    class Meta:
        model = FlushingTest
        fields = ['equipment', 'title', 'assignee', 'status', 'note', 'test_date', 'pipe_surface_temp_c']
        widgets = {
            'equipment': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'title': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'เช่น เป่าแป๊ปไอน้ำ Header เส้น A'}),
            'assignee': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'ชื่อผู้รับผิดชอบ'}),
            'status': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'note': forms.Textarea(attrs={'class': _TW_TASK, 'rows': 3, 'placeholder': 'บันทึกปัญหาที่พบ (ถ้ามี)'}),
            'test_date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TASK}),
            'pipe_surface_temp_c': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.1', 'placeholder': 'เป้าหมาย 200 °C'}),
        }


class FlushingRoundForm(forms.ModelForm):
    class Meta:
        model = FlushingRound
        fields = ['round_no', 'has_copper_plate', 'start_time', 'end_time',
                  'blow_pressure_bar', 'oversized_spot_count', 'note']
        widgets = {
            'round_no': forms.NumberInput(attrs={'class': _TW_TASK, 'placeholder': 'ครั้งที่'}),
            'has_copper_plate': forms.CheckboxInput(attrs={
                'class': 'rounded text-indigo-600 focus:ring-indigo-500',
                'onchange': 'toggleFlushingPlateField(this)'}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': _TW_TASK}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': _TW_TASK}),
            'blow_pressure_bar': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01', 'placeholder': 'bar'}),
            'oversized_spot_count': forms.NumberInput(attrs={'class': _TW_TASK, 'placeholder': 'จุด (>0.3mm)'}),
            'note': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'หมายเหตุ (ถ้ามี)'}),
        }

FlushingRoundFormSet = inlineformset_factory(
    FlushingTest, FlushingRound, form=FlushingRoundForm,
    extra=1, can_delete=True, max_num=100, validate_max=True,
)


# ==========================================
# 8. Vehicle Service Booking Forms (ระบบจองรถบริการ)
# ==========================================

_TW_VEHICLE = ('w-full p-2.5 border border-slate-300 rounded-lg text-sm '
               'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white')


class VehicleForm(forms.ModelForm):
    class Meta:
        model = Vehicle
        fields = ['code', 'vehicle_type', 'readiness_status', 'not_ready_reason', 'is_active', 'notes']
        widgets = {
            'code': forms.TextInput(attrs={'class': _TW_VEHICLE, 'placeholder': 'เช่น CR-25-01'}),
            'vehicle_type': forms.Select(attrs={'class': _TW_VEHICLE}),
            'readiness_status': forms.Select(attrs={'class': _TW_VEHICLE, 'id': 'id_readiness_status'}),
            'not_ready_reason': forms.TextInput(attrs={'class': _TW_VEHICLE, 'placeholder': 'เช่น รถเสีย, ซ่อมบำรุง'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'}),
            'notes': forms.Textarea(attrs={'class': _TW_VEHICLE, 'rows': 2}),
        }

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('readiness_status') == 'not_ready' and not (cleaned_data.get('not_ready_reason') or '').strip():
            self.add_error('not_ready_reason', 'กรุณาระบุเหตุผลที่ไม่พร้อมทำงาน')
        return cleaned_data


class VehicleBookingForm(forms.ModelForm):
    class Meta:
        model = VehicleBooking
        fields = ['booking_type', 'division', 'department', 'requester_name',
                  'date_needed', 'start_time', 'end_time', 'vehicle_type', 'vehicle',
                  'job_description', 'location', 'contact_number', 'notes']
        widgets = {
            'booking_type': forms.Select(attrs={'class': _TW_VEHICLE}),
            'division': forms.Select(attrs={'class': _TW_VEHICLE}),
            'department': forms.TextInput(attrs={'class': _TW_VEHICLE, 'placeholder': 'เช่น แผนกลูกหีบ'}),
            'requester_name': forms.TextInput(attrs={'class': _TW_VEHICLE, 'placeholder': 'ชื่อ-นามสกุลผู้ขอใช้'}),
            'date_needed': forms.DateInput(attrs={'type': 'date', 'class': _TW_VEHICLE}),
            'start_time': forms.TimeInput(attrs={'type': 'time', 'class': _TW_VEHICLE}),
            'end_time': forms.TimeInput(attrs={'type': 'time', 'class': _TW_VEHICLE}),
            'vehicle_type': forms.Select(attrs={'class': _TW_VEHICLE}),
            'vehicle': forms.Select(attrs={'class': _TW_VEHICLE}),
            'job_description': forms.TextInput(attrs={'class': _TW_VEHICLE, 'maxlength': 100, 'id': 'id_job_description', 'placeholder': 'ลักษณะงาน (ไม่เกิน 100 ตัวอักษร)'}),
            'location': forms.TextInput(attrs={'class': _TW_VEHICLE}),
            'contact_number': forms.TextInput(attrs={'class': _TW_VEHICLE}),
            'notes': forms.Textarea(attrs={'class': _TW_VEHICLE, 'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['vehicle'].queryset = Vehicle.objects.order_by('vehicle_type', 'code')
        self.fields['vehicle'].empty_label = '-- ไม่ระบุคันรถ (ตามประเภทเท่านั้น) --'
        self.fields['vehicle'].required = False

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get('start_time')
        end = cleaned_data.get('end_time')
        date_needed = cleaned_data.get('date_needed')
        vtype = cleaned_data.get('vehicle_type')
        vehicle = cleaned_data.get('vehicle')

        if start and end and start >= end:
            self.add_error('end_time', 'เวลาเสร็จต้องอยู่หลังเวลาเริ่ม')
            return cleaned_data

        if vehicle and vtype and vehicle.vehicle_type != vtype:
            self.add_error('vehicle', 'ประเภทของรถที่เลือกไม่ตรงกับประเภทเครื่องจักรที่ระบุ')
            return cleaned_data

        if date_needed and start and end and vtype:
            capacity = Vehicle.objects.filter(vehicle_type=vtype, is_active=True).count()
            overlapping = VehicleBooking.objects.filter(
                vehicle_type=vtype,
                date_needed=date_needed,
                start_time__lt=end,
                end_time__gt=start,
            )
            if self.instance.pk:
                overlapping = overlapping.exclude(pk=self.instance.pk)
            if overlapping.count() >= capacity:
                self.add_error(None, 'รถประเภทนี้เต็มจำนวนในช่วงเวลาที่เลือก กรุณาเลือกเวลาอื่นหรือประเภทรถอื่น')
        return cleaned_data


# ==========================================
# 9. Energy Tracking Module — Electricity (Phase 1)
# ==========================================

_TW_ENERGY = ('w-full p-2.5 border border-slate-300 rounded-lg text-sm '
              'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white')


class ElectricityMeterForm(forms.ModelForm):
    class Meta:
        model = ElectricityMeter
        fields = ['meter_code', 'name', 'plant', 'location', 'equipment',
                  'assumed_operating_hours', 'target_kwh_override', 'is_active']
        widgets = {
            'meter_code': forms.TextInput(attrs={'class': _TW_ENERGY, 'placeholder': 'เช่น MTR-ESCA-01'}),
            'name': forms.TextInput(attrs={'class': _TW_ENERGY, 'placeholder': 'เช่น มิเตอร์ลูกหีบ A'}),
            'plant': forms.Select(attrs={'class': _TW_ENERGY + ' tw-select'}),
            'location': forms.TextInput(attrs={'class': _TW_ENERGY, 'placeholder': 'เช่น อาคารสถานีลูกหีบ'}),
            'equipment': forms.SelectMultiple(attrs={'class': 'hidden'}),
            'assumed_operating_hours': forms.NumberInput(attrs={'class': _TW_ENERGY, 'step': '0.01'}),
            'target_kwh_override': forms.NumberInput(attrs={'class': _TW_ENERGY, 'step': '0.01',
                                                              'placeholder': 'เว้นว่าง = คำนวณอัตโนมัติจากเครื่องจักรที่ผูก'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'}),
        }


class ElectricityReadingForm(forms.ModelForm):
    class Meta:
        model = ElectricityReading
        fields = ['meter', 'date', 'reading_kwh', 'is_meter_reset', 'note']
        widgets = {
            'meter': forms.Select(attrs={'class': _TW_ENERGY + ' tw-select'}),
            'date': forms.DateInput(attrs={'type': 'date', 'class': _TW_ENERGY}),
            'reading_kwh': forms.NumberInput(attrs={'class': _TW_ENERGY, 'step': '0.01'}),
            'is_meter_reset': forms.CheckboxInput(attrs={'class': 'rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'}),
            'note': forms.TextInput(attrs={'class': _TW_ENERGY, 'placeholder': 'เช่น เหตุผลที่เปลี่ยนมิเตอร์ (ถ้ามี)'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        meter = cleaned_data.get('meter')
        date = cleaned_data.get('date')
        if meter and date:
            dup = ElectricityReading.objects.filter(meter=meter, date=date)
            if self.instance.pk:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                self.add_error('date', 'มีข้อมูลมิเตอร์นี้ของวันนี้แล้ว กรุณาแก้ไขรายการเดิมแทนการเพิ่มใหม่')
        return cleaned_data


LATHE_ATTACHMENT_EXTENSIONS = ('.pdf', '.jpg', '.jpeg', '.png', '.docx', '.xlsx', '.dwg', '.dxf')
LATHE_ATTACHMENT_MAX_BYTES = 100 * 1024 * 1024
LATHE_COST_FACTORS = ('labor_cost', 'material_cost', 'machine_cost', 'service_cost')


class LatheJobForm(forms.ModelForm):
    """ใบสั่งงานโรงกลึง — job_type เก็บเป็นข้อความคั่นด้วยคอมมา (รูปแบบเดิม);
    ไม่มีช่อง job_no (สร้างอัตโนมัติใน view และแก้ไม่ได้);
    ไฟล์แนบอัปโหลดผ่าน attachment_file แล้ว view เป็นคนส่งขึ้น Google Drive;
    ถ้า factor ค่าใช้จ่ายย่อยตัวใดมีค่า > 0 job_value จะเป็นผลรวมของ factor"""
    job_type = forms.MultipleChoiceField(
        choices=LATHE_JOB_TYPE_CHOICES, required=False, label='ประเภทงาน',
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'w-4 h-4'}))
    attachment_file = forms.FileField(
        required=False, label='ไฟล์แนบ',
        widget=forms.ClearableFileInput(attrs={
            'class': _TW_TASK, 'accept': ','.join(LATHE_ATTACHMENT_EXTENSIONS)}))
    remove_attachment = forms.BooleanField(
        required=False, label='ลบไฟล์แนบเดิม', widget=forms.CheckboxInput(attrs={'class': 'w-4 h-4'}))

    class Meta:
        model = LatheJob
        fields = ['date', 'requester', 'dept', 'tel', 'machine', 'cust_machine', 'topic',
                  'job_type', 'priority', 'req_date',
                  'plan_status', 'plan_reject_reason', 'plan_due_date', 'maker',
                  'job_value', 'labor_cost', 'material_cost', 'machine_cost', 'service_cost',
                  'hours', 'pieces', 'qc_result', 'qc_note', 'receiver', 'status']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TASK}),
            'requester': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'ระบุชื่อผู้แจ้ง'}),
            'dept': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'ระบุแผนก'}),
            'tel': forms.TextInput(attrs={'class': _TW_TASK, 'placeholder': 'ระบุเบอร์ติดต่อ'}),
            'machine': forms.TextInput(attrs={'class': _TW_TASK, 'list': 'lathe-machines', 'autocomplete': 'off',
                                              'placeholder': 'พิมพ์ชื่อเครื่องจักร'}),
            'cust_machine': forms.TextInput(attrs={'class': _TW_TASK}),
            'topic': forms.Textarea(attrs={'class': _TW_TASK, 'rows': 3}),
            'priority': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'req_date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TASK}),
            'plan_status': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'plan_reject_reason': forms.TextInput(attrs={'class': _TW_TASK}),
            'plan_due_date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TASK}),
            'maker': forms.TextInput(attrs={'class': _TW_TASK}),
            'job_value': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01', 'min': '0'}),
            'labor_cost': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01', 'min': '0'}),
            'material_cost': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01', 'min': '0'}),
            'machine_cost': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01', 'min': '0'}),
            'service_cost': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01', 'min': '0'}),
            'hours': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01', 'min': '0'}),
            'pieces': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01', 'min': '0'}),
            'qc_result': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'qc_note': forms.TextInput(attrs={'class': _TW_TASK}),
            'receiver': forms.TextInput(attrs={'class': _TW_TASK}),
            'status': forms.Select(attrs={'class': _TW_TASK_SELECT}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('priority', 'plan_status', 'qc_result'):
            self.fields[name].choices = [('', '---------')] + list(LatheJob._meta.get_field(name).choices)
        if self.instance and self.instance.pk:
            self.initial['job_type'] = self.instance.job_type_list
        else:
            self.initial.setdefault('priority', 'Normal')
            self.initial.setdefault('status', 'Pending')

    def clean_job_type(self):
        return ','.join(self.cleaned_data.get('job_type') or [])

    def clean_machine(self):
        return (self.cleaned_data.get('machine') or '').strip() or None

    def clean_attachment_file(self):
        upload = self.cleaned_data.get('attachment_file')
        if not upload:
            return upload
        if not upload.name.lower().endswith(LATHE_ATTACHMENT_EXTENSIONS):
            raise forms.ValidationError('รองรับเฉพาะไฟล์ ' + ', '.join(LATHE_ATTACHMENT_EXTENSIONS))
        if upload.size > LATHE_ATTACHMENT_MAX_BYTES:
            raise forms.ValidationError('ไฟล์ใหญ่เกิน 100 MB')
        return upload

    def _clean_nonneg(self, name):
        value = self.cleaned_data.get(name)
        if value is not None and value < 0:
            raise forms.ValidationError('ค่าต้องไม่ติดลบ')
        return value

    def clean_job_value(self):
        return self._clean_nonneg('job_value')

    def clean_labor_cost(self):
        return self._clean_nonneg('labor_cost')

    def clean_material_cost(self):
        return self._clean_nonneg('material_cost')

    def clean_machine_cost(self):
        return self._clean_nonneg('machine_cost')

    def clean_service_cost(self):
        return self._clean_nonneg('service_cost')

    def clean_hours(self):
        return self._clean_nonneg('hours')

    def clean_pieces(self):
        return self._clean_nonneg('pieces')

    def clean(self):
        cleaned = super().clean()
        factors = [cleaned.get(f) for f in LATHE_COST_FACTORS]
        if any(v is not None and v > 0 for v in factors):
            cleaned['job_value'] = sum((v for v in factors if v is not None), Decimal('0'))
        return cleaned


# ===== ME Inspection — ใบตรวจสอบซ่อมบำรุงเครื่องจักรหมุน =====

ME_SIGNATURE_ROLES = ('tech', 'cbm', 'head')  # ลายเซ็น ช่าง / CBM / หัวหน้า → field <role>_signature
ME_SIGNATURE_PREFIX = 'data:image/png;base64,'
ME_SIGNATURE_MAX_BYTES = 500 * 1024
ME_PHOTO_MAX_BYTES = 5 * 1024 * 1024  # รูปถูกย่อฝั่ง client แล้ว (~ไม่กี่ร้อย KB) กันไฟล์ใหญ่ที่หลุดมาจากเบราว์เซอร์ที่ย่อไม่ได้

# ตาราง B ใน spec — อะไหล่และสภาพชิ้นส่วน (Tab 1)
ME_PART_FIELDS = [
    'bearing_de_no', 'bearing_de_action', 'bearing_nde_no', 'bearing_nde_action',
    'oil_seal_de_no', 'oil_seal_de_action', 'oil_seal_nde_no', 'oil_seal_nde_action',
    'seal_device_type', 'seal_device_model', 'seal_device_action',
    'lube_type', 'lube_grade', 'lube_volume', 'lube_action',
    'sleeve_od_mm', 'sleeve_id_mm', 'sleeve_len_mm', 'sleeve_action',
    'coupling_type', 'coupling_model', 'coupling_action',
    'sight_glass_size', 'sight_glass_action',
    'impeller_action', 'impeller_reason', 'cover_action', 'cover_reason',
    'casing_action', 'casing_reason', 'bearing_housing_action', 'bearing_housing_reason',
    'shaft_action', 'shaft_reason',
]

# ตาราง C–F ใน spec — ค่าวัด (Tab 2–5); ช่องผลที่ระบบคำนวณเอง (*_result ส่วนใหญ่) ไม่อยู่ในฟอร์ม
ME_MEASURE_FIELDS = [
    'fit_inspector', 'fit_date',
    *[f'{prefix}_{part}' for prefix, _ in ME_ISO_FIT_POINTS for part in ('nominal', 'm1', 'm2')],
    'shaft_key_nominal', 'shaft_key_m1', 'shaft_key_m2', 'shaft_key_result', 'shaft_key_reason',
    'key_h', 'key_l', 'key_b', 'key_t1', 'key_b1',
    'bore_type', 'bore_nominal', 'bore_t2', 'bore_b2', 'bore_result', 'bore_reason',
    'runout_inspector', 'runout_date', *ME_RUNOUT_FIELDS,
    'pressure_inspector', 'pressure_date',
    *[f'pressure_{i}_{part}' for i in (1, 2, 3) for part in ('result', 'reason')],
    'align_inspector', 'align_date', *ME_ALIGN_FIELDS,
    'vib_inspector', 'vib_date', *ME_VIB_FIELDS, *ME_TEMP_FIELDS, 'vib_noload_current', 'vib_onload_current',
]

# ตาราง G ใน spec — ความพร้อมเครื่องจักร 10 ข้อ (Tab 6) แสดงเป็นการ์ด radio
ME_READINESS_FIELDS = [
    'ready_adjust_bolt_pump', 'ready_adjust_bolt_motor', 'ready_base', 'ready_bolt_mark', 'ready_rotation_mark',
    'ready_coupling_guard', 'ready_air_breather', 'ready_oil_seal', 'ready_oil_level_gauge', 'ready_oil_level',
]


class MEInspectionForm(forms.ModelForm):
    # เลือกเครื่องจักรผ่านช่องค้นหา (JS) แล้วเก็บรหัสไว้ใน hidden input
    equipment = forms.ModelChoiceField(
        queryset=Equipment.objects.all(), widget=forms.HiddenInput,
        error_messages={'required': 'กรุณาเลือกเครื่องจักร', 'invalid_choice': 'ไม่พบเครื่องจักรที่เลือก'})

    class Meta:
        model = MEInspection
        fields = ['equipment', 'department', 'record_date', 'repair_group',
                  'brand', 'model_no', 'flow_m3h', 'head_m', 'motor_kw', 'rpm', 'remark',
                  *ME_PART_FIELDS, 'photo_before', 'photo_after', *ME_MEASURE_FIELDS,
                  *ME_READINESS_FIELDS, 'tech_name', 'cbm_name', 'head_name']
        widgets = {
            'department': forms.TextInput(attrs={'class': _TW_TASK}),
            'record_date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TASK}, format='%Y-%m-%d'),
            'repair_group': forms.Select(attrs={'class': _TW_TASK_SELECT}),
            'brand': forms.TextInput(attrs={'class': _TW_TASK}),
            'model_no': forms.TextInput(attrs={'class': _TW_TASK}),
            'flow_m3h': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01'}),
            'head_m': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01'}),
            'motor_kw': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01'}),
            'rpm': forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01'}),
            'remark': forms.Textarea(attrs={'class': _TW_TASK, 'rows': 3}),
            'photo_before': forms.FileInput(attrs={'class': _TW_TASK, 'accept': 'image/*', 'data-me-photo': 'before'}),
            'photo_after': forms.FileInput(attrs={'class': _TW_TASK, 'accept': 'image/*', 'data-me-photo': 'after'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # ลายเซ็นจาก canvas มาเป็น data URL (PNG) — ค่าว่าง = คงลายเซ็นเดิม, <role>_signature_clear = ลบลายเซ็น
        for role in ME_SIGNATURE_ROLES:
            self.fields[f'{role}_signature_data'] = forms.CharField(required=False, widget=forms.HiddenInput)
            self.fields[f'{role}_signature_clear'] = forms.BooleanField(required=False, widget=forms.HiddenInput)
            self.fields[f'{role}_name'].widget.attrs['class'] = _TW_TASK
        # radio ไม่ต้องมีตัวเลือก "---------" (ไม่เลือก = ว่าง ตาม null=True)
        for name in ME_READINESS_FIELDS:
            field = self.fields[name]
            field.choices = list(field.choices)[1:]
            field.widget = forms.RadioSelect(choices=field.choices, attrs={'class': 'w-4 h-4 accent-blue-700'})
        self.fields['repair_group'].choices = [('', '-- เลือกกลุ่มซ่อม --')] + list(self.fields['repair_group'].choices)[1:]
        # ช่องอะไหล่และค่าวัดมีกว่าร้อยช่อง ใช้ class ร่วมแบบเดียวกับช่องด้านบน (select ใช้ _TW_TASK_SELECT ให้สูงเท่า input)
        for name in ME_PART_FIELDS + ME_MEASURE_FIELDS:
            field = self.fields[name]
            if isinstance(field.widget, forms.Select):
                field.widget.attrs['class'] = _TW_TASK_SELECT
                field.choices = [('', '--')] + list(field.choices)[1:]
            elif isinstance(field, forms.DecimalField):
                step = '0.001' if field.decimal_places == 3 else '0.01'
                field.widget = forms.NumberInput(attrs={'class': _TW_TASK, 'step': step, 'inputmode': 'decimal'})
            elif isinstance(field, forms.DateField):
                field.widget = forms.DateInput(attrs={'type': 'date', 'class': _TW_TASK}, format='%Y-%m-%d')
            else:
                field.widget.attrs['class'] = _TW_TASK
        # ให้ JS ในหน้าฟอร์มรู้ว่าช่องไหนใช้เกณฑ์ใด (ระบายสีผ่าน/เฝ้าระวัง/ไม่ผ่านทันทีตอนพิมพ์)
        for names, kind in ((ME_RUNOUT_FIELDS, 'runout'), (ME_ALIGN_FIELDS, 'align'),
                            (ME_VIB_FIELDS, 'vib'), (ME_TEMP_FIELDS, 'temp')):
            for name in names:
                self.fields[name].widget.attrs['data-me-tol'] = kind
        for prefix in [p for p, _ in ME_ISO_FIT_POINTS] + ['shaft_key']:
            for part in ('nominal', 'm1', 'm2'):
                self.fields[f'{prefix}_{part}'].widget.attrs['data-me-fit'] = prefix
        self.fields['bore_nominal'].widget.attrs['data-me-fit'] = 'bore'

    def _clean_signature(self, role):
        """แปลง data URL เป็นไฟล์ PNG (ContentFile) หรือ None ถ้าไม่ได้เซ็นใหม่"""
        data = (self.cleaned_data.get(f'{role}_signature_data') or '').strip()
        if not data:
            return None
        if not data.startswith(ME_SIGNATURE_PREFIX):
            raise forms.ValidationError('รูปแบบลายเซ็นไม่ถูกต้อง')
        try:
            raw = base64.b64decode(data[len(ME_SIGNATURE_PREFIX):], validate=True)
        except (binascii.Error, ValueError):
            raise forms.ValidationError('รูปแบบลายเซ็นไม่ถูกต้อง')
        if len(raw) > ME_SIGNATURE_MAX_BYTES:
            raise forms.ValidationError('ไฟล์ลายเซ็นใหญ่เกิน 500 KB')
        try:
            Image.open(io.BytesIO(raw)).verify()
        except Exception:
            raise forms.ValidationError('รูปแบบลายเซ็นไม่ถูกต้อง')
        return ContentFile(raw, name=f'{role}.png')

    def clean_tech_signature_data(self):
        return self._clean_signature('tech')

    def clean_cbm_signature_data(self):
        return self._clean_signature('cbm')

    def clean_head_signature_data(self):
        return self._clean_signature('head')

    def _clean_photo(self, name):
        photo = self.cleaned_data.get(name)
        # ตรวจเฉพาะไฟล์ที่เพิ่งอัปโหลด — รูปเดิมของใบงานไม่ต้องเปิดอ่าน (ไฟล์อาจไม่อยู่บนดิสก์แล้ว)
        if isinstance(photo, UploadedFile) and photo.size > ME_PHOTO_MAX_BYTES:
            raise forms.ValidationError('ไฟล์รูปใหญ่เกิน 5 MB')
        return photo

    def clean_photo_before(self):
        return self._clean_photo('photo_before')

    def clean_photo_after(self):
        return self._clean_photo('photo_after')


# ===== Material Master =====
from .models import MaterialMaster

_TW_MATERIAL = ('w-full p-2.5 border border-slate-300 dark:border-slate-700 rounded-lg text-sm '
                'bg-white dark:bg-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500')
_TW_MATERIAL_SELECT = _TW_MATERIAL + ' appearance-none pr-8'


class MaterialMasterForm(forms.ModelForm):
    """ฟอร์มเพิ่ม/แก้ Material — Material ID ต้องเป็นเลข SAP จริง (ไม่มีระบบออกเลขชั่วคราว)"""

    class Meta:
        model = MaterialMaster
        fields = ['material_id', 'material_type', 'uom', 'material_group', 'purchasing_group',
                  'plant', 'short_desc', 'po_text', 'status']
        widgets = {
            'material_id': forms.TextInput(attrs={'class': _TW_MATERIAL + ' font-mono', 'placeholder': 'เลข SAP เช่น 40001177', 'autocomplete': 'off'}),
            'material_type': forms.Select(attrs={'class': _TW_MATERIAL_SELECT}),
            'uom': forms.TextInput(attrs={'class': _TW_MATERIAL, 'placeholder': 'เช่น EA, KG, L'}),
            'material_group': forms.TextInput(attrs={'class': _TW_MATERIAL}),
            'purchasing_group': forms.TextInput(attrs={'class': _TW_MATERIAL}),
            'plant': forms.TextInput(attrs={'class': _TW_MATERIAL}),
            'short_desc': forms.TextInput(attrs={'class': _TW_MATERIAL, 'placeholder': 'ชื่อย่อ (Material Description)', 'autocomplete': 'off'}),
            'po_text': forms.Textarea(attrs={'class': _TW_MATERIAL, 'rows': 3, 'placeholder': 'ชื่อเต็ม (PO Text)'}),
            'status': forms.Select(attrs={'class': _TW_MATERIAL_SELECT}),
        }

    def clean_material_id(self):
        value = (self.cleaned_data.get('material_id') or '').strip()
        if not value:
            raise forms.ValidationError('กรุณากรอก Material ID')
        return value

    def clean_short_desc(self):
        value = (self.cleaned_data.get('short_desc') or '').strip()
        if not value:
            raise forms.ValidationError('กรุณากรอกชื่อย่อ')
        return value



# ===== Gear Trial Run — ใบตรวจสอบ Gear Box =====

# ฟิลด์ที่ต้องกรอกเมื่อปิดใบเป็น "เสร็จสิ้น" (ขณะ "กำลังทดสอบ" บังคับแค่เครื่องกับวันที่)
GEAR_REQUIRED_WHEN_DONE = ['purpose', 'motor_fla', 'final_result']
GEAR_FORM_EXCLUDE = ['created_by', 'created_at', 'updated_at']


# ช่วงค่าที่เป็นไปได้ของแต่ละกลุ่มช่อง: (รายชื่อ field, (ต่ำสุด, สูงสุด), หน่วย) — กันพิมพ์ผิด เช่น 9999 หรือติดลบ
GEAR_RANGE_RULES = [
    ([f'{p}_{k}' for p, _, _ in GEAR_RUN_PHASES for k, _ in GEAR_RUN_TEMP_KEYS] + ['ambient_temp'],
     GEAR_RANGE_TEMP_C, '°C'),
    ([f'{p}_volt' for p, _, _ in GEAR_RUN_PHASES] + ['motor_voltage'], GEAR_RANGE_VOLT, 'V'),
    ([f'vib_{p}_{ax}' for p, _ in GEAR_VIB_POINTS for ax in 'vha'], GEAR_RANGE_VIB, 'mm/s'),
    ([f'{p}_pct' for p, _, loaded in GEAR_RUN_PHASES if loaded], GEAR_RANGE_LOAD_PCT, '%'),
]


class GearTrialRunForm(forms.ModelForm):
    # เลือกเครื่องจักรผ่านช่องค้นหา (JS) แล้วเก็บรหัสไว้ใน hidden input
    equipment = forms.ModelChoiceField(
        queryset=Equipment.objects.all(), widget=forms.HiddenInput,
        error_messages={'required': 'กรุณาเลือกเครื่องจักร', 'invalid_choice': 'ไม่พบเครื่องจักรที่เลือก'})

    class Meta:
        model = GearTrialRun
        exclude = GEAR_FORM_EXCLUDE

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name == 'equipment':
                continue
            if isinstance(field.widget, forms.Select):
                field.widget.attrs['class'] = _TW_TASK_SELECT
                if name != 'status':
                    field.choices = [('', '--')] + list(field.choices)[1:]
            elif isinstance(field, forms.DecimalField):
                field.widget = forms.NumberInput(attrs={'class': _TW_TASK, 'step': '0.01', 'inputmode': 'decimal'})
            elif isinstance(field, forms.DateField):
                field.widget = forms.DateInput(attrs={'type': 'date', 'class': _TW_TASK}, format='%Y-%m-%d')
            elif isinstance(field.widget, forms.Textarea):
                field.widget.attrs.update({'class': _TW_TASK, 'rows': 3})
            else:
                field.widget.attrs['class'] = _TW_TASK
        # ให้ JS ในหน้าฟอร์มรู้ว่าช่องไหนใช้เกณฑ์ใด (ระบายสีผ่าน/เฝ้าระวัง/เกินทันทีตอนพิมพ์)
        for prefix, _, _ in GEAR_RUN_PHASES:
            self.fields[f'{prefix}_amp'].widget.attrs['data-gt-eval'] = 'amp'
            for key, _ in GEAR_RUN_TEMP_KEYS:
                self.fields[f'{prefix}_{key}'].widget.attrs['data-gt-eval'] = 'temp'
        # vibration ประเมินต่อจุดวัด (ค่าสูงสุดของ V/H/A) ไม่ใช่ต่อช่อง — data-gt-vib บอก JS ว่าจุดไหน
        for point, _ in GEAR_VIB_POINTS:
            for ax in 'vha':
                self.fields[f'vib_{point}_{ax}'].widget.attrs['data-gt-vib'] = point
        # ข้อ 2.7 เลือกทิศทางหมุนจากรายการ ไม่ให้พิมพ์เอง
        self.fields[f'pre_2_{GEAR_ROTATION_ITEM_NO}_value'].widget = forms.Select(
            choices=[('', '--')] + GEAR_ROTATION_CHOICES, attrs={'class': _TW_TASK_SELECT})
        # ช่วงที่ยอมรับ → min/max ให้เบราว์เซอร์เตือนทันที (server ตรวจซ้ำใน _check_ranges)
        for names, (low, high), _ in GEAR_RANGE_RULES:
            for name in names:
                self.fields[name].widget.attrs.update({'min': low, 'max': high})
        for prefix, _, _ in GEAR_RUN_PHASES:
            self.fields[f'{prefix}_amp'].widget.attrs['min'] = 0
        # ช่องในตารางไม่มี <label> ต่อช่อง — ใช้ป้ายเต็มของ field เป็นชื่อสำหรับ screen reader
        table_fields = ([f'pre_2_{i}_{k}' for i in range(1, 9) for k in ('value', 'status')]
                        + [f'post_4_{i}_{k}' for i in range(1, 4) for k in ('value', 'status')]
                        + [f'{prefix}_{key}' for prefix, _, _ in GEAR_RUN_PHASES
                           for key in ('volt', 'amp', 'status', *(k for k, _ in GEAR_RUN_TEMP_KEYS))]
                        + GEAR_VIB_FIELDS + [f'vib_{p}_ge' for p, _ in GEAR_VIB_POINTS]
                        + [f'{prefix}_pct' for prefix, _, loaded in GEAR_RUN_PHASES if loaded])
        for name in table_fields:
            self.fields[name].widget.attrs['aria-label'] = self.fields[name].label
        # ข้อก่อนเดิน/หลังหยุดใช้ชื่อรายการจริงเป็นชื่อช่อง (ละเอียดกว่า "ก่อนเดิน ข้อ 2.1")
        for prefix, items in (('pre_2', GEAR_PRE_ITEMS), ('post_4', GEAR_POST_ITEMS)):
            for i, (title, _, _) in enumerate(items, start=1):
                self.fields[f'{prefix}_{i}_value'].widget.attrs['aria-label'] = f'{title} ค่า/ผลตรวจ'
                self.fields[f'{prefix}_{i}_status'].widget.attrs['aria-label'] = f'{title} สถานะ'
        for prefix, _, loaded in GEAR_RUN_PHASES:
            if loaded:  # % โหลดของเครื่องที่ขับ — ช่างกรอกเอง ไม่ใช่สัดส่วนกระแสต่อ FLA
                self.fields[f'{prefix}_pct'].widget.attrs.update({'placeholder': '% โหลด', 'step': '1'})

    def _check_ranges(self, cleaned):
        for names, (low, high), unit in GEAR_RANGE_RULES:
            for name in names:
                value = cleaned.get(name)
                if value is not None and not low <= value <= high:
                    self.add_error(name, f'ค่า {value:f} {unit} ผิดปกติเกินจริง (ช่วงที่ยอมรับ {low} ถึง {high} {unit}) '
                                         'กรุณาตรวจสอบว่าพิมพ์ถูกต้อง')
        # กระแสต้องไม่ติดลบ และไม่เกิน 10 เท่าของ FLA (ถ้ากรอก FLA แล้ว)
        fla = cleaned.get('motor_fla')
        for prefix, _, _ in GEAR_RUN_PHASES:
            name = f'{prefix}_amp'
            value = cleaned.get(name)
            if value is None:
                continue
            if value < 0:
                self.add_error(name, f'กระแส {value:f} A ติดลบไม่ได้ กรุณาตรวจสอบว่าพิมพ์ถูกต้อง')
            elif fla and fla > 0 and value > fla * GEAR_AMP_MAX_FLA_MULTIPLE:
                self.add_error(name, f'กระแส {value:f} A เกิน {GEAR_AMP_MAX_FLA_MULTIPLE} เท่าของ FLA ({fla:f} A) '
                                     'กรุณาตรวจสอบว่าพิมพ์ถูกต้อง')

    def clean(self):
        cleaned = super().clean()
        self._check_ranges(cleaned)
        if cleaned.get('status') == GEAR_STATUS_DONE:
            for name in GEAR_REQUIRED_WHEN_DONE:
                if cleaned.get(name) in (None, ''):
                    self.add_error(name, 'จำเป็นต้องกรอกก่อนปิดใบเป็น "เสร็จสิ้น"')
        return cleaned



# ==========================================
# 10. Tractor Module — แทรกเตอร์ดันเชื้อเพลิง (ฟอร์มกรอกจากมือถือเป็นหลัก)
# ==========================================

# p-3 + text-base (16px) — ช่องใหญ่พอแตะด้วยนิ้ว และไม่ให้ iOS ซูมหน้าจอเมื่อโฟกัสช่องกรอก
_TW_TRACTOR = ('w-full p-3 border border-slate-300 rounded-lg text-base '
               'focus:ring-2 focus:ring-indigo-500 dark:bg-slate-800 dark:border-slate-700 dark:text-white')
_TW_TRACTOR_SELECT = _TW_TRACTOR + ' appearance-none pr-8'

TRACTOR_MAX_SHIFT_HOURS = Decimal('24')
TRACTOR_MAX_REFUEL_LITERS = Decimal('500')   # เพดานต่อครั้ง กันกรอกผิดหลัก (ปรับได้ตามขนาดถังจริง)
TRACTOR_HOURS_TOLERANCE = Decimal('0.1')


def _tractor_text(placeholder=''):
    return forms.TextInput(attrs={'class': _TW_TRACTOR, 'placeholder': placeholder, 'autocomplete': 'off'})


def _tractor_decimal(step='0.1', placeholder=''):
    return forms.NumberInput(attrs={'class': _TW_TRACTOR, 'step': step, 'min': '0',
                                    'inputmode': 'decimal', 'placeholder': placeholder})


TRACTOR_HOURS_HELP = 'กรอกเป็นชั่วโมงทศนิยม เช่น 12.5 = 12 ชม. 30 นาที (ไม่ใช่ 12 ชม. 50 นาที), 12.75 = 12 ชม. 45 นาที'


def _tractor_hours(placeholder=''):
    """ช่องชั่วโมงทำงาน: ชั่วโมงทศนิยมเหมือนมิเตอร์รถ; data-hours ให้ฟอร์มแสดงตัวอย่างแปลงเป็น ชม./นาที"""
    w = _tractor_decimal('0.01', placeholder)
    w.attrs['data-hours'] = '1'
    return w


class TractorTimeWidget(forms.MultiWidget):
    """เลือกเวลาแบบ 24 ชั่วโมง (ชั่วโมง 00-23 : นาที 00-59)
       <input type="time"> แสดง AM/PM ตามภาษาของเครื่องผู้ใช้ ฝั่งเว็บบังคับ 24 ชม. ไม่ได้ จึงใช้ <select> สองช่องแทน"""
    template_name = 'myapp/widgets/tractor_time.html'

    def __init__(self, attrs=None):
        hours = [('', 'ชม.')] + [(f'{h:02d}', f'{h:02d}') for h in range(24)]
        minutes = [('', 'นาที')] + [(f'{m:02d}', f'{m:02d}') for m in range(60)]
        widgets = [
            forms.Select(choices=hours, attrs={'class': _TW_TRACTOR_SELECT, 'aria-label': 'ชั่วโมง'}),
            forms.Select(choices=minutes, attrs={'class': _TW_TRACTOR_SELECT, 'aria-label': 'นาที'}),
        ]
        super().__init__(widgets, attrs)

    def id_for_label(self, id_):
        return f'{id_}_0' if id_ else ''   # แตะป้ายชื่อแล้วโฟกัสช่องชั่วโมง

    def decompress(self, value):
        if not value:
            return [None, None]
        if isinstance(value, str):   # ค่าที่ส่งกลับมาแสดงซ้ำเมื่อฟอร์มไม่ผ่าน validation
            hh, _, mm = value.partition(':')
            return [hh or None, mm[:2] or None]
        return [f'{value.hour:02d}', f'{value.minute:02d}']

    def value_from_datadict(self, data, files, name):
        # รองรับทั้งช่องแยก name_0/name_1 และค่าเดียว "HH:MM" (เช่นจากสคริปต์/ทดสอบ)
        if name in data:
            return data.get(name) or None
        hh, mm = data.get(f'{name}_0'), data.get(f'{name}_1')
        if not hh and not mm:
            return None
        return f'{hh or ""}:{mm or ""}'


class _TractorFormBase(forms.ModelForm):
    """ฐานของฟอร์มแทรกเตอร์: วันที่ห้ามเป็นอนาคต, กันบันทึกซ้ำ, ตัวเลขห้ามติดลบ"""
    dup_fields = ()          # ฟิลด์ที่ถ้าซ้ำกันทั้งชุดถือว่าบันทึกซ้ำ
    nonneg_fields = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('unit', 'replaced_unit'):
            if name in self.fields:
                qs = TractorUnit.objects.filter(is_active=True)
                current = getattr(self.instance, f'{name}_id', None)
                if current:
                    qs = TractorUnit.objects.filter(Q(is_active=True) | Q(pk=current))
                self.fields[name].queryset = qs.order_by('number')
                self.fields[name].empty_label = '— เลือกเบอร์ —'
        # RadioSelect ของ field ที่มี choices จะมีตัวเลือกว่าง "---------" ให้ตัดออก
        for name in ('shift', 'period'):
            if name in self.fields:
                self.fields[name].choices = [c for c in self.fields[name].choices if c[0] != '']

    def clean_date(self):
        from django.utils import timezone
        value = self.cleaned_data.get('date')
        if value and value > timezone.localdate():
            raise forms.ValidationError('วันที่ต้องไม่เป็นวันในอนาคต')
        return value

    def clean(self):
        cleaned = super().clean()
        for name in self.nonneg_fields:
            value = cleaned.get(name)
            if value is not None and value < 0:
                self.add_error(name, 'ต้องไม่เป็นค่าติดลบ')
        if self.dup_fields and not self.errors:
            lookup = {f: cleaned.get(f) for f in self.dup_fields}
            if all(v is not None for v in lookup.values()):
                dup = self._meta.model.objects.filter(**lookup)
                if self.instance.pk:
                    dup = dup.exclude(pk=self.instance.pk)
                if dup.exists():
                    raise forms.ValidationError('มีรายการนี้ถูกบันทึกไว้แล้ว (รถ วันที่ กะ และเวลาเดียวกัน) กรุณาตรวจสอบประวัติก่อนบันทึกซ้ำ')
        return cleaned


class TractorWorkStartForm(_TractorFormBase):
    dup_fields = ('unit', 'date', 'shift', 'start_time')
    nonneg_fields = ('start_meter',)

    class Meta:
        model = TractorWorkStart
        fields = ['date', 'unit', 'driver_name', 'start_time', 'shift', 'start_meter']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TRACTOR}),
            'unit': forms.Select(attrs={'class': _TW_TRACTOR_SELECT}),
            'driver_name': _tractor_text('ชื่อ-นามสกุลจริง'),
            'start_time': TractorTimeWidget(),
            'shift': forms.RadioSelect(),
            'start_meter': _tractor_decimal(placeholder='เช่น 12345.6'),
        }


class TractorWorkEndForm(_TractorFormBase):
    dup_fields = ('unit', 'date', 'shift', 'end_time')
    nonneg_fields = ('end_meter',)

    class Meta:
        model = TractorWorkEnd
        fields = ['date', 'unit', 'driver_name', 'end_time', 'shift', 'end_meter',
                  'engine_hours', 'maintenance_hours', 'net_hours']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TRACTOR}),
            'unit': forms.Select(attrs={'class': _TW_TRACTOR_SELECT}),
            'driver_name': _tractor_text('ชื่อ-นามสกุลจริง'),
            'end_time': TractorTimeWidget(),
            'shift': forms.RadioSelect(),
            'end_meter': _tractor_decimal(placeholder='เช่น 12357.2'),
            'engine_hours': _tractor_hours('เช่น 11.5'),
            'maintenance_hours': _tractor_hours('ไม่มีให้ใส่ 0'),
            'net_hours': _tractor_hours('เว้นว่าง = คำนวณให้อัตโนมัติ'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('end_meter', 'engine_hours', 'maintenance_hours'):
            self.fields[name].required = True
        for name in ('engine_hours', 'maintenance_hours', 'net_hours'):
            self.fields[name].help_text = TRACTOR_HOURS_HELP

    def clean(self):
        cleaned = super().clean()
        engine = cleaned.get('engine_hours')
        maint = cleaned.get('maintenance_hours')
        net = cleaned.get('net_hours')
        for name in ('engine_hours', 'maintenance_hours', 'net_hours'):
            value = cleaned.get(name)
            if value is not None and (value < 0 or value > TRACTOR_MAX_SHIFT_HOURS):
                self.add_error(name, 'ชั่วโมงต้องอยู่ระหว่าง 0 ถึง 24')
        if self.errors:
            return cleaned
        if engine is not None and maint is not None:
            if maint > engine:
                self.add_error('maintenance_hours', 'ชั่วโมงบำรุงรักษาต้องไม่มากกว่าชั่วโมงทำงานจากมิเตอร์รถ')
            elif net is None:
                cleaned['net_hours'] = engine - maint
            elif abs(net - (engine - maint)) > TRACTOR_HOURS_TOLERANCE:
                self.add_error('net_hours', f'ควรเท่ากับชั่วโมงจากมิเตอร์ − ชั่วโมงบำรุงรักษา = {engine - maint}')
        return cleaned


class TractorShiftSwapForm(_TractorFormBase):
    dup_fields = ('unit', 'replaced_unit', 'date', 'swap_time')

    class Meta:
        model = TractorShiftSwap
        fields = ['date', 'unit', 'replaced_unit', 'driver_name', 'shift', 'swap_time']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TRACTOR}),
            'unit': forms.Select(attrs={'class': _TW_TRACTOR_SELECT}),
            'replaced_unit': forms.Select(attrs={'class': _TW_TRACTOR_SELECT}),
            'driver_name': _tractor_text('ชื่อ-นามสกุลจริง'),
            'shift': forms.RadioSelect(),
            'swap_time': TractorTimeWidget(),
        }

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('unit') and cleaned.get('unit') == cleaned.get('replaced_unit'):
            self.add_error('replaced_unit', 'คันใหม่กับคันที่ไปแทนต้องเป็นคนละเบอร์กัน')
        return cleaned


class TractorRefuelForm(_TractorFormBase):
    dup_fields = ('unit', 'date', 'time')

    class Meta:
        model = TractorRefuel
        fields = ['date', 'time', 'unit', 'fueler_name', 'period', 'liters']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TRACTOR}),
            'time': TractorTimeWidget(),
            'unit': forms.Select(attrs={'class': _TW_TRACTOR_SELECT}),
            'fueler_name': _tractor_text('ชื่อพนักงานเติมน้ำมัน'),
            'period': forms.RadioSelect(),
            'liters': _tractor_decimal('0.01', 'จำนวนลิตร'),
        }

    def clean_liters(self):
        value = self.cleaned_data.get('liters')
        if value is not None and not (0 < value <= TRACTOR_MAX_REFUEL_LITERS):
            raise forms.ValidationError(f'จำนวนลิตรต้องมากกว่า 0 และไม่เกิน {TRACTOR_MAX_REFUEL_LITERS} ลิตรต่อครั้ง')
        return value


class TractorCleaningForm(_TractorFormBase):
    dup_fields = ('unit', 'date', 'shift', 'time')

    class Meta:
        model = TractorCleaning
        fields = (['date', 'unit', 'driver_name', 'time', 'shift']
                  + [f for f, _ in TRACTOR_CLEANING_CHECKS]
                  + ['is_ready', 'return_time', 'notes'])
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': _TW_TRACTOR}),
            'unit': forms.Select(attrs={'class': _TW_TRACTOR_SELECT}),
            'driver_name': _tractor_text('ชื่อ-นามสกุลจริง'),
            'time': TractorTimeWidget(),
            'shift': forms.RadioSelect(),
            'is_ready': forms.RadioSelect(),
            'return_time': TractorTimeWidget(),
            'notes': forms.Textarea(attrs={'class': _TW_TRACTOR, 'rows': 3, 'maxlength': 500,
                                           'placeholder': 'บันทึกเพิ่มเติม เช่น อาการผิดปกติ ชิ้นส่วนที่ต้องซ่อม (ไม่บังคับ)'}),
            **{f: forms.CheckboxInput(attrs={'class': 'w-6 h-6 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'})
               for f, _ in TRACTOR_CLEANING_CHECKS},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['is_ready'].choices = [c for c in self.fields['is_ready'].choices if c[0] != '']
        self.fields['is_ready'].required = True
