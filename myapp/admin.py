from django.contrib import admin
from .models import *

# จำกัด Django Admin (/admin/) ให้ Superuser เท่านั้น — is_staff เฉยๆ เข้าไม่ได้
def _superuser_only_has_permission(self, request):
    return request.user.is_active and request.user.is_superuser

admin.site.has_permission = _superuser_only_has_permission.__get__(admin.site)
from .models import (
    Job, employee, Profile,
    BoilerOperationLog, YoshimineLog, Banpong1Log, ChengchenLog, TakumaLog, Banpong2Log,
    MaintenanceLog, KPIMetric, BoilerDailyKPI
)
from .models import MillReport

admin.site.register(Job)
admin.site.register(Profile)

@admin.register(LatheJob)
class LatheJobAdmin(admin.ModelAdmin):
    list_display = ['job_no', 'date', 'requester', 'dept', 'machine', 'priority', 'status', 'hours', 'pieces']
    list_filter = ['status', 'priority', 'machine', 'date']
    search_fields = ['job_no', 'requester', 'dept', 'topic']

@admin.register(employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ['employeeID', 'full_name', 'department', 'group', 'is_active']
    list_filter = ['department', 'group', 'is_active']
    search_fields = ['first_name', 'last_name', 'employeeID']

@admin.register(CareerLadderStep)
class CareerLadderStepAdmin(admin.ModelAdmin):
    list_display = ['display_order', 'name']
    ordering = ['display_order']

@admin.register(BoilerOperationLog)
class BoilerOperationLogAdmin(admin.ModelAdmin):
    list_display = ('jt_date', 'jt_time', 'jt_steam_pressure', 'jt_steam_flow', 'jt_temp_steam', 'jt_o2_gas', 'jt_feeder_speed' , 'jt_feed_water_flow', 'jt_temp_deaerator', 'jt_temp_gas_stack', 'jt_ph_boiler')
    list_filter = ('jt_date',)
    search_fields = ('jt_problem_cause',)
    ordering = ('-jt_date', '-jt_time')

# 2.Chengchen Log
@admin.register(ChengchenLog)
class ChengchenLogAdmin(admin.ModelAdmin):
    list_display = ('ch_date', 'ch_time', 'ch_steam_pressure', 'ch_steam_flow', 'ch_steam_temp', 'ch_feed_water_flow', 'ch_dea_temp', 'ch_stack_temp', 'ch_ph_water')
    list_filter = ('ch_date',)
    search_fields = ('ch_remark',)
    ordering = ('-ch_date', '-ch_time')

@admin.register(TakumaLog)
class TakumaLogAdmin(admin.ModelAdmin):
    list_display = ('tk_date', 'tk_time', 'tk_steam_pressure', 'tk_steam_flow', 'tk_steam_temp', 'tk_feed_water_flow', 'tk_dea_temp', 'tk_stack_temp' ,'tk_ph_water' )
    list_filter = ('tk_date',)
    search_fields = ('tk_remark',)
    ordering = ('-tk_date', '-tk_time')

# 4. Yoshimine Log ,bagasse_moisture ตัวแปรของ ph boiler
@admin.register(YoshimineLog)
class YoshimineLogAdmin(admin.ModelAdmin):
    list_display = ('yos_date', 'yos_time', 'yos_main_steam_pressure', 'yos_main_steam_flow', 'yos_main_steam_temp', 'yos_feed_water_flow', 'yos_feed_water_in_temp', 'yos_dc_gas_out_temp', 'yos_blowdown_flow' ) 
    list_filter = ('yos_date',)
    search_fields = ('yos_remark',)
    ordering = ('-yos_date', '-yos_time')

# 5. Banpong 1 Log (เพิ่มใหม่)
@admin.register(Banpong1Log)
class Banpong1LogAdmin(admin.ModelAdmin):
    list_display = ('bp1_date', 'bp1_time', 'bp1_main_steam_pressure', 'bp1_main_steam_flow',
                     'bp1_main_steam_temp', 'bp1_desuperheat_valve', 'bp1_desuperheat_in_temp', 
                     'bp1_desuperheat_out_temp', 'bp1_drum_level', 'bp1_drum_pressure', 'bp1_feed_water_flow', 'bp1_feed_water_pressure', 'bp1_feed_water_in_temp', 'bp1_eco_out_temp', 'bp1_eco_out_pressure', 'bp1_bd_flow', 'bp1_cbd_valve', 'bp1_ins_air_pressure', 'bp1_main_feeder', 'bp1_bd_ah1_in_temp', 'bp1_bd_ah1_in_press', 'bp1_bd_ah1_out_temp', 'bp1_bd_ah1_out_press', 'bp1_ah1_air_out_press', 'bp1_ah1_air_out_temp', 'bp1_ah2_air_out_temp', 'bp1_under_grate_air_temp', 'bp1_under_grate_air_press', 'bp1_furnace_pressure', 'bp1_gas_exit_temp', 'bp1_gas_exit_pressure', 'bp1_eco_out_gas_temp', 'bp1_eco_out_gas_press', 'bp1_ah2_gas_out_temp', 'bp1_ah2_gas_out_press', 'bp1_dc_gas_out_temp', 'bp1_dc_gas_out_press', 'bp1_esp_gas_in_temp', 'bp1_esp_gas_out_temp', 'bp1_esp_gas_out_press', 'bp1_ah1_gas_out_temp', 'bp1_ah1_gas_out_press', 'bp1_fdf_damper', 'bp1_faf_damper', 'bp1_faf_air_press','bp1_fdf2_damper', 'bp1_fdf2_air_press', 'bp1_under_gate_damper', 'bp1_idf_damper', 'bp1_esp_c1_volt', 'bp1_esp_c1_curr', 'bp1_esp_c2_volt', 'bp1_esp_c2_curr', 'bp1_esp_c3_volt', 'bp1_esp_c3_curr', 'bp1_steam_sum', 'bp1_feed_water_sum', 'bp1_blowdown_sum', 'bp1_cem_so2', 'bp1_cem_no2', 'bp1_cem_nox','bp1_cem_co', 'bp1_cem_tsp', 'bp1_cem_o2',)
    list_filter = ('bp1_date',)
    search_fields = ('bp1_remark',)
    ordering = ('-bp1_date', '-bp1_time')

# 6. Banpong 2 Log (เพิ่มใหม่)
@admin.register(Banpong2Log)
class Banpong2LogAdmin(admin.ModelAdmin):
    list_display = ('bp2_date', 'bp2_time', 'bp2_main_steam_pressure', 'bp2_main_steam_flow', 'bp2_main_steam_temp', 'bp2_feed_water_flow', 'bp2_feed_water_in_temp', 'bp2_ah1_gas_out_temp')
    list_filter = ('bp2_date',)
    search_fields = ('bp2_remark',)
    ordering = ('-bp2_date', '-bp2_time')

@admin.register(BoilerDailyKPI)
class BoilerDailyKPIAdmin(admin.ModelAdmin):
    list_display = ('date', 'pressure_20bar', 'pressure_40bar', 'total_steam_20bar', 'total_steam_40bar', 'shredder_consumption')
    list_filter = ('date',)
    ordering = ('-date',)

@admin.register(MaintenanceLog)
class MaintenanceLogAdmin(admin.ModelAdmin):
    list_display = ('date', 'machine', 'dept', 'problem', 'downtime_stop', 'reporter')
    list_filter = ('date', 'dept', 'category', 'is_leak')
    search_fields = ('machine', 'problem', 'reporter')
    ordering = ('-date',)

@admin.register(KPIMetric)
class KPIMetricAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'target', 'actual', 'score', 'weight')
    list_editable = ('actual', 'score') # ให้แก้คะแนนจากหน้า list ได้เลย
    list_filter = ('category',)

@admin.register(MillReport)
class MillReportAdmin(admin.ModelAdmin):
    list_display = ('date', 'line', 'cane_weight', 'target_crushing', 'first_mill_extraction', 'reduced_pol_extraction', 'cane_preparation_index', 'purity_drop', 'bagasse_moisture', 'pol_bagasse', 'imbibition_cane', 'imbibition_fiber', 'loss_bagasse', 'ccs', 'created_at' ) #เอา tash ออก 26/1/69
    list_filter = ('date', 'line' )
    search_fields = ('date',)
    ordering = ('-date', 'line')

@admin.register(Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    list_display = ('equipment_id', 'name', 'location', 'priority_level', 'is_active')
    search_fields = ('equipment_id', 'name')
    list_filter = ('priority_level', 'is_active')

@admin.register(EquipmentBOM)
class EquipmentBOMAdmin(admin.ModelAdmin):
    list_display = ('part_no', 'part_name', 'equipment', 'qty', 'stock_qty')
    search_fields = ('part_no', 'part_name', 'equipment__equipment_id')

@admin.register(EquipmentLink)
class EquipmentLinkAdmin(admin.ModelAdmin):
    list_display = ('equipment', 'label', 'linked_equipment_id', 'order')
    list_filter = ('equipment',)
    search_fields = ('label', 'linked_equipment_id')

@admin.register(RepairDocument)
class RepairDocumentAdmin(admin.ModelAdmin):
    list_display = ['title', 'equipment', 'doc_type', 'department', 'budget_year', 'uploaded_by', 'created_at']
    list_filter = ['doc_type', 'department', 'budget_year']
    search_fields = ['title', 'equipment__equipment_id', 'po_number']

@admin.register(PMPlan)
class PMPlanAdmin(admin.ModelAdmin):
    list_display = ('pm_code', 'title', 'equipment', 'interval_value', 'interval_unit', 'last_completed_date', 'is_active')
    list_filter = ('interval_unit', 'is_active')
    search_fields = ('pm_code', 'title', 'equipment__equipment_id')

@admin.register(PMPlanItem)
class PMPlanItemAdmin(admin.ModelAdmin):
    list_display = ('description', 'plan', 'order')

@admin.register(WorkOrder)
class WorkOrderAdmin(admin.ModelAdmin):
    list_display = ('wo_no', 'equipment', 'problem_title', 'status', 'reporter', 'report_date', 'mechanic')
    list_filter = ('status', 'report_date')
    search_fields = ('wo_no', 'problem_title', 'equipment__equipment_id', 'reporter')

@admin.register(PMPlanCompletion)
class PMPlanCompletionAdmin(admin.ModelAdmin):
    list_display = ('plan', 'completed_date', 'completed_by')
    list_filter = ('completed_date',)
    search_fields = ('plan__pm_code', 'completed_by')

@admin.register(CBMVisualTest)
class CBMVisualTestAdmin(admin.ModelAdmin):
    list_display = ('equipment', 'inspection_date', 'overall_condition')
    list_filter = ('overall_condition', 'inspection_date')

@admin.register(CBMVibration)
class CBMVibrationAdmin(admin.ModelAdmin):
    list_display = ('equipment', 'inspection_date', 'status')
    list_filter = ('status', 'inspection_date')

@admin.register(CBMThermoscan)
class CBMThermoscanAdmin(admin.ModelAdmin):
    list_display = ('equipment', 'inspection_date')
    list_filter = ('inspection_date',)

@admin.register(CBMOilAnalysis)
class CBMOilAnalysisAdmin(admin.ModelAdmin):
    list_display = ('equipment', 'collection_date')
    list_filter = ('collection_date',)

@admin.register(CBMAcoustic)
class CBMAcousticAdmin(admin.ModelAdmin):
    list_display = ('equipment', 'inspection_date', 'sound_pattern')
    list_filter = ('sound_pattern', 'inspection_date')

class InventoryStockInline(admin.TabularInline):
    model = InventoryStock
    extra = 0

@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    # stock = ยอดรวมแคชของทุกแผนก (ยอดจริงรายแผนกอยู่ใน inline ด้านล่าง — แก้ยอดผ่าน transaction เท่านั้น)
    list_display  = ['code', 'name', 'category', 'department', 'stock', 'is_low_stock']
    list_filter   = ['category', 'department', 'is_active']
    search_fields = ['code', 'name']
    inlines       = [InventoryStockInline]

@admin.register(InventoryStock)
class InventoryStockAdmin(admin.ModelAdmin):
    list_display  = ['item', 'department', 'stock', 'min_stock', 'max_stock', 'location']
    list_filter   = ['department']
    search_fields = ['item__code', 'item__name']

@admin.register(InventoryTransaction)
class InventoryTransactionAdmin(admin.ModelAdmin):
    list_display = ['created_at', 'item', 'tx_type', 'quantity', 'department', 'to_department', 'due_date', 'work_group', 'equipment', 'employee_name', 'po_number']
    list_filter  = ['tx_type', 'department', 'to_department']
    search_fields = ['item__code', 'item__name', 'po_number', 'work_group', 'equipment__equipment_id', 'equipment__name']

@admin.register(ToolReadinessCheck)
class ToolReadinessCheckAdmin(admin.ModelAdmin):
    list_display  = ['item', 'tool_unit', 'check_date', 'inspector', 'overall_status', 'created_at']
    list_filter   = ['overall_status', 'check_date']
    search_fields = ['item__code', 'item__name', 'tool_unit__unit_code', 'inspector']

@admin.register(ToolUnit)
class ToolUnitAdmin(admin.ModelAdmin):
    list_display  = ['unit_code', 'item', 'department', 'status', 'location', 'next_maintenance_due', 'updated_at']
    list_filter   = ['status', 'department', 'item']
    search_fields = ['unit_code', 'item__code', 'item__name']

@admin.register(ToolCheckout)
class ToolCheckoutAdmin(admin.ModelAdmin):
    list_display  = ['tool_unit', 'borrower_name', 'department', 'checkout_date', 'due_date', 'return_date']
    list_filter   = ['department', 'return_date']
    search_fields = ['tool_unit__unit_code', 'borrower_name']

@admin.register(ToolMaintenanceLog)
class ToolMaintenanceLogAdmin(admin.ModelAdmin):
    list_display  = ['tool_unit', 'maintenance_type', 'date', 'technician', 'cost', 'next_due_date']
    list_filter   = ['maintenance_type', 'date']
    search_fields = ['tool_unit__unit_code', 'technician', 'description']

# ===== Training / Knowledge Center Module =====

@admin.register(TrainingSkill)
class TrainingSkillAdmin(admin.ModelAdmin):
    list_display = ['name', 'display_order']
    ordering = ['display_order']

@admin.register(EmployeeSkillLevel)
class EmployeeSkillLevelAdmin(admin.ModelAdmin):
    list_display = ['employee', 'skill', 'level', 'updated_at']
    list_filter = ['skill', 'level']
    search_fields = ['employee__first_name', 'employee__last_name', 'employee__employeeID']

@admin.register(TrainingCourse)
class TrainingCourseAdmin(admin.ModelAdmin):
    list_display = ['name', 'skill', 'duration_days', 'cost_per_person', 'expiry_months', 'is_active']
    list_filter = ['skill', 'is_active']
    search_fields = ['name']

@admin.register(TrainingRecord)
class TrainingRecordAdmin(admin.ModelAdmin):
    list_display = ['employee', 'course', 'date', 'training_type', 'score', 'status', 'video_completed_at']
    list_filter = ['status', 'training_type', 'date']
    search_fields = ['employee__first_name', 'employee__last_name', 'employee__employeeID', 'course__name']

@admin.register(TrainingExamScore)
class TrainingExamScoreAdmin(admin.ModelAdmin):
    list_display = ['employee', 'course', 'attempt_no', 'score', 'exam_date']
    list_filter = ['exam_date', 'course']
    search_fields = ['employee__first_name', 'employee__last_name', 'employee__employeeID']

@admin.register(TrainingCourseMaterial)
class TrainingCourseMaterialAdmin(admin.ModelAdmin):
    list_display = ['course', 'material_type', 'title', 'display_order', 'uploaded_at']
    list_filter = ['material_type', 'course']
    search_fields = ['title', 'course__name']

class TrainingQuizChoiceInline(admin.TabularInline):
    model = TrainingQuizChoice
    extra = 2

@admin.register(TrainingQuizQuestion)
class TrainingQuizQuestionAdmin(admin.ModelAdmin):
    list_display = ['course', 'question_text', 'display_order', 'is_active']
    list_filter = ['course', 'is_active']
    inlines = [TrainingQuizChoiceInline]

class TrainingCourseExamAnswerInline(admin.TabularInline):
    model = TrainingCourseExamAnswer
    extra = 0
    readonly_fields = ['question', 'selected_choices', 'question_score', 'is_fully_correct']

@admin.register(TrainingCourseExamAttempt)
class TrainingCourseExamAttemptAdmin(admin.ModelAdmin):
    list_display = ['employee', 'course', 'attempt_no', 'score', 'passed', 'submitted_at']
    list_filter = ['passed', 'course']
    search_fields = ['employee__first_name', 'employee__last_name', 'employee__employeeID', 'course__name']
    inlines = [TrainingCourseExamAnswerInline]


# ==========================================
# Manual Library Module (คู่มือปฏิบัติงานเครื่องจักร)
# ==========================================

class ManualSafetyItemInline(admin.TabularInline):
    model = ManualSafetyItem
    extra = 0

class ManualPartItemInline(admin.TabularInline):
    model = ManualPartItem
    extra = 0

class ManualPrecheckItemInline(admin.TabularInline):
    model = ManualPrecheckItem
    extra = 0

class ManualOperatingStepInline(admin.TabularInline):
    model = ManualOperatingStep
    extra = 0

class ManualMaintenanceDailyItemInline(admin.TabularInline):
    model = ManualMaintenanceDailyItem
    extra = 0

class ManualMaintenancePeriodicItemInline(admin.TabularInline):
    model = ManualMaintenancePeriodicItem
    extra = 0

class ManualTroubleshootItemInline(admin.TabularInline):
    model = ManualTroubleshootItem
    extra = 0

class ManualSpecItemInline(admin.TabularInline):
    model = ManualSpecItem
    extra = 0

@admin.register(Manual)
class ManualAdmin(admin.ModelAdmin):
    list_display = ['machine_name', 'department', 'doc_no', 'revision', 'prepared_by', 'created_by', 'updated_at']
    list_filter = ['department']
    search_fields = ['machine_name', 'doc_no', 'prepared_by']
    inlines = [
        ManualSafetyItemInline, ManualPartItemInline, ManualPrecheckItemInline,
        ManualOperatingStepInline, ManualMaintenanceDailyItemInline, ManualMaintenancePeriodicItemInline,
        ManualTroubleshootItemInline, ManualSpecItemInline,
    ]


# ===== Task Manager Module =====

@admin.register(MachineTask)
class MachineTaskAdmin(admin.ModelAdmin):
    list_display = ['title', 'equipment', 'status', 'assignee', 'created_at']
    list_filter = ['status']
    search_fields = ['title', 'equipment__equipment_id', 'equipment__name', 'assignee']

@admin.register(MachineTaskVibration)
class MachineTaskVibrationAdmin(admin.ModelAdmin):
    list_display = ['task', 'phase', 'inspection_date', 'status']
    list_filter = ['phase', 'status']
    search_fields = ['task__title', 'task__equipment__equipment_id']


# ===== Process Category (Master Data) =====

@admin.register(ProcessCategory)
class ProcessCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_active']
    list_filter = ['is_active']
    search_fields = ['name']


# ===== Water CIP Test (ทดสอบระบบน้ำ) =====

class WaterCIPPhReadingInline(admin.TabularInline):
    model = WaterCIPPhReading
    extra = 0

@admin.register(WaterCIPTest)
class WaterCIPTestAdmin(admin.ModelAdmin):
    list_display = ['title', 'start_equipment', 'end_equipment', 'status', 'test_date', 'assignee']
    list_filter = ['status', 'test_date']
    search_fields = ['title', 'start_equipment__equipment_id', 'end_equipment__equipment_id', 'assignee']
    inlines = [WaterCIPPhReadingInline]


# ===== Steam Leak Test (ทดสอบระบบไอน้ำ - ตรวจรอยรั่ว) =====

class SteamLeakCheckItemInline(admin.TabularInline):
    model = SteamLeakCheckItem
    extra = 0

@admin.register(SteamLeakTest)
class SteamLeakTestAdmin(admin.ModelAdmin):
    list_display = ['title', 'equipment', 'status', 'inspection_date', 'assignee']
    list_filter = ['status', 'inspection_date']
    search_fields = ['title', 'equipment__equipment_id', 'equipment__name', 'assignee']
    inlines = [SteamLeakCheckItemInline]


# ===== Flushing Test (ทดสอบเป่าแป๊ป) =====

class FlushingRoundInline(admin.TabularInline):
    model = FlushingRound
    extra = 0

@admin.register(FlushingTest)
class FlushingTestAdmin(admin.ModelAdmin):
    list_display = ['title', 'equipment', 'status', 'test_date', 'assignee']
    list_filter = ['status', 'test_date']
    search_fields = ['title', 'equipment__equipment_id', 'equipment__name', 'assignee']
    inlines = [FlushingRoundInline]


# ===== Vehicle Service Booking Module =====

@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ['code', 'vehicle_type', 'readiness_status', 'not_ready_reason', 'is_active']
    list_filter = ['vehicle_type', 'readiness_status', 'is_active']
    search_fields = ['code']

@admin.register(VehicleBooking)
class VehicleBookingAdmin(admin.ModelAdmin):
    list_display = ['date_needed', 'start_time', 'end_time', 'vehicle_type', 'division', 'department', 'requester_name', 'booking_type']
    list_filter = ['division', 'vehicle_type', 'booking_type', 'date_needed']
    search_fields = ['requester_name', 'department', 'location', 'job_description']
    ordering = ['-date_needed', 'start_time']


# ===== Energy Tracking Module — Electricity (Phase 1) =====

@admin.register(ElectricityMeter)
class ElectricityMeterAdmin(admin.ModelAdmin):
    list_display = ['meter_code', 'name', 'plant', 'location', 'target_kwh_effective', 'is_active']
    list_filter = ['plant', 'is_active']
    search_fields = ['meter_code', 'name', 'location']

@admin.register(ElectricityReading)
class ElectricityReadingAdmin(admin.ModelAdmin):
    list_display = ['meter', 'date', 'reading_kwh', 'usage_kwh', 'is_meter_reset', 'is_anomalous']
    list_filter = ['meter', 'is_meter_reset']
    search_fields = ['meter__meter_code', 'meter__name']
    ordering = ['-date']


# ===== ME Inspection — ใบตรวจสอบซ่อมบำรุงเครื่องจักรหมุน =====

@admin.register(MEInspection)
class MEInspectionAdmin(admin.ModelAdmin):
    list_display = ['id', 'record_date', 'equipment', 'department', 'repair_group', 'status', 'updated_by']
    list_filter = ['status', 'repair_group', 'record_date']
    search_fields = ['equipment__equipment_id', 'equipment__name', 'department']
    raw_id_fields = ['equipment']
    ordering = ['-record_date', '-id']


# ===== Material Master — รหัสวัสดุ SAP =====

@admin.register(MaterialMaster)
class MaterialMasterAdmin(admin.ModelAdmin):
    list_display = ['material_id', 'short_desc', 'material_type', 'uom', 'status', 'source']
    list_filter = ['material_type', 'status', 'source']
    search_fields = ['material_id', 'short_desc', 'po_text']
    ordering = ['material_id']


# ===== Gear Trial Run — ใบตรวจสอบ Gear Box =====

@admin.register(GearTrialRun)
class GearTrialRunAdmin(admin.ModelAdmin):
    list_display = ['id', 'test_date', 'equipment', 'department', 'final_result', 'status']
    list_filter = ['status', 'final_result', 'purpose', 'test_date']
    search_fields = ['equipment__equipment_id', 'equipment__name', 'department', 'work_order_no']
    raw_id_fields = ['equipment']
    ordering = ['-test_date', '-id']


# ===== Tractor — แทรกเตอร์ดันเชื้อเพลิง =====

@admin.register(TractorUnit)
class TractorUnitAdmin(admin.ModelAdmin):
    list_display = ['number', 'contractor', 'is_active']
    list_filter = ['is_active']
    list_editable = ['is_active']
    ordering = ['number']

    def has_delete_permission(self, request, obj=None):
        # ลบรถไม่ได้ (บันทึกอ้างอิงด้วย PROTECT) — ให้ปิด "ใช้งานอยู่" แทน
        return False


class _TractorLogAdmin(admin.ModelAdmin):
    list_filter = ['date', 'unit']
    readonly_fields = ['created_by', 'created_at', 'updated_at']
    ordering = ['-date', '-id']
    date_hierarchy = 'date'

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def save_model(self, request, obj, form, change):
        if not change and not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(TractorWorkStart)
class TractorWorkStartAdmin(_TractorLogAdmin):
    list_display = ['date', 'unit', 'shift', 'driver_name', 'start_time', 'start_meter', 'created_by']
    search_fields = ['driver_name']


@admin.register(TractorWorkEnd)
class TractorWorkEndAdmin(_TractorLogAdmin):
    list_display = ['date', 'unit', 'shift', 'driver_name', 'end_time', 'engine_hours', 'maintenance_hours', 'net_hours', 'created_by']
    search_fields = ['driver_name']


@admin.register(TractorShiftSwap)
class TractorShiftSwapAdmin(_TractorLogAdmin):
    list_display = ['date', 'unit', 'replaced_unit', 'shift', 'driver_name', 'swap_time', 'created_by']
    search_fields = ['driver_name']


@admin.register(TractorRefuel)
class TractorRefuelAdmin(_TractorLogAdmin):
    list_display = ['date', 'time', 'unit', 'fueler_name', 'period', 'liters', 'created_by']
    search_fields = ['fueler_name']


@admin.register(TractorCleaning)
class TractorCleaningAdmin(_TractorLogAdmin):
    list_display = ['date', 'time', 'unit', 'shift', 'driver_name', 'is_ready', 'return_time', 'created_by']
    search_fields = ['driver_name']
