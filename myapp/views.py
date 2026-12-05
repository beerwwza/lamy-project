import os
import math
import random
import pandas as pd
import numpy as np
import csv
import io
import urllib.request
import base64
from datetime import datetime, date, time, timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.db import transaction, connection, IntegrityError
from django.db.models import Sum, Avg, Count, Q, F, Max
from django.db.models.functions import TruncMonth
from django.core.cache import cache
from django.core.paginator import Paginator
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse, JsonResponse, Http404
from functools import wraps
from .models import *
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
import json
from django.views.decorators.http import require_POST
from django.core.serializers.json import DjangoJSONEncoder
from .models import BoilerOperationLog, ChengchenLog, TakumaLog, YoshimineLog, Banpong1Log, Banpong2Log, BoilerDailyKPI, LatheJob
from .forms import BoilerOperationForm, ChengchenForm, TakumaForm, YoshimineForm, Banpong1Form, Banpong2Form, BoilerDailyKPIForm
from .models import MillReport
from .forms import MillReportForm
from .models import MaintenanceLog, KPIMetric, InventoryItem, InventoryTransaction
from .forms import MaintenanceLogForm, KPIMetricForm
from .models import Equipment, EquipmentBOM, EquipmentLink, CBMVisualTest, CBMVibration, CBMThermoscan, CBMOilAnalysis, CBMAcoustic, InventoryItem, InventoryTransaction
from .models import PMSchedule
from .forms import EquipmentForm, EquipmentBOMForm, EquipmentLinkForm, CBMVisualTestForm, CBMVibrationForm, CBMThermoscanForm, CBMOilAnalysisForm, CBMAcousticForm, RepairDocumentForm
from .forms import PMScheduleForm, PMPlanForm, PMPlanItemForm, WorkOrderForm, WorkOrderStatusForm
from .forms import MachineTaskForm, MachineTaskVibrationForm
from .forms import (WaterCIPTestForm, WaterCIPPhReadingFormSet,
                     SteamLeakTestForm, SteamLeakCheckItemFormSet)
from .forms import FlushingTestForm, FlushingRoundFormSet
from .models import TrainingSkill, EmployeeSkillLevel, TrainingCourse, TrainingRecord, TrainingExamScore
from .models import (TrainingCourseMaterial, TrainingQuizQuestion, TrainingQuizChoice,
                      TrainingCourseExamAttempt, TrainingCourseExamAnswer)
from .forms import (TrainingSkillForm, EmployeeSkillLevelForm, TrainingCourseForm, TrainingRecordForm,
                     TrainingCourseMaterialForm,
                     TrainingQuizQuestionForm, TrainingQuizChoiceFormSet, EmployeeForm, CareerLadderStepForm)
from .forms import (
    ManualForm, ManualSafetyItemFormSet, ManualPartItemFormSet, ManualPrecheckItemFormSet,
    ManualOperatingStepFormSet, ManualMaintenanceDailyItemFormSet, ManualMaintenancePeriodicItemFormSet,
    ManualTroubleshootItemFormSet, ManualSpecItemFormSet,
)
from decimal import Decimal, InvalidOperation
from django.utils import timezone
from django.utils.dateparse import parse_date
import calendar
from .models import Vehicle, VehicleBooking, VEHICLE_TYPE_CHOICES, VEHICLE_DIVISION_CHOICES
from .forms import VehicleForm, VehicleBookingForm
from .forms import LatheJobForm
from .forms import MEInspectionForm, ME_SIGNATURE_ROLES, GearTrialRunForm
from .forms import ElectricityMeterForm, ElectricityReadingForm
from .forms import MaterialMasterForm


def module_required(module_key):
    """ระดับเพิ่ม/แก้ไขข้อมูลเฉพาะโมดูล — ต้อง is_staff และมีสิทธิ์เขียนโมดูลนี้ (หรือ is_superuser)"""
    perm = f'myapp.write_{module_key}'
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if user.is_superuser:
                return view_func(request, *args, **kwargs)
            if not user.is_staff or not user.has_perm(perm):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def module_required_any(*module_keys):
    """เหมือน module_required แต่ผ่านได้ถ้ามีสิทธิ์เขียน "อย่างน้อยหนึ่ง" โมดูลในรายการ — ใช้กับ view ที่ถูกเรียกใช้ร่วมกันจากหลายโมดูล เช่น WorkOrder ที่แก้ไขได้ทั้งจากหน้าเครื่องจักร (equipment) และหน้าติดตามงานซ่อมรวม (maintenance)"""
    perms = [f'myapp.write_{k}' for k in module_keys]
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if user.is_superuser:
                return view_func(request, *args, **kwargs)
            if not user.is_staff or not any(user.has_perm(p) for p in perms):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def superuser_required(view_func):
    """ระดับลบข้อมูล/จัดการระบบ — ต้อง is_superuser"""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return _wrapped


def _add_interval(base_date, value, unit):
    """คำนวณวันที่ถัดไปจากวันที่ตั้งต้น + จำนวนหน่วยความถี่ (ไม่ใช้ python-dateutil)"""
    if unit == 'day':
        return base_date + timedelta(days=value)
    if unit == 'week':
        return base_date + timedelta(weeks=value)
    # month
    month_index = base_date.month - 1 + value
    year = base_date.year + month_index // 12
    month = month_index % 12 + 1
    day = min(base_date.day, calendar.monthrange(year, month)[1])
    return base_date.replace(year=year, month=month, day=day)


# --- Equipment Views ---
@login_required
def equipment_data(request, eq_id=None):
    if not eq_id:
        return redirect('equipment_list')
    equipment = Equipment.objects.filter(equipment_id=eq_id).first()
    if not equipment:
        messages.error(request, 'ไม่พบเครื่องจักรที่ระบุ')
        return redirect('equipment_list')
        
    boms = EquipmentBOM.objects.filter(equipment=equipment) if equipment else []
    # TODO: Fetch the latest records and forms for all 5 CBM models
    latest_cbm_visual = CBMVisualTest.objects.filter(equipment=equipment).order_by('-inspection_date').first() if equipment else None
    latest_cbm_vibration = CBMVibration.objects.filter(equipment=equipment).order_by('-inspection_date').first() if equipment else None
    latest_cbm_thermoscan = CBMThermoscan.objects.filter(equipment=equipment).order_by('-inspection_date').first() if equipment else None
    latest_cbm_oil = CBMOilAnalysis.objects.filter(equipment=equipment).order_by('-collection_date').first() if equipment else None
    latest_cbm_acoustic = CBMAcoustic.objects.filter(equipment=equipment).order_by('-inspection_date').first() if equipment else None
    
    # Optional list for a dropdown to switch equipment
    equipment_list = Equipment.objects.filter(is_active=True).values('equipment_id', 'name')
    
    motor_equipment = None
    if equipment and equipment.motor:
        motor_equipment = Equipment.objects.filter(equipment_id=equipment.motor.strip()).first()

    # Phase 2: maintenance history via FK
    maintenance_logs = MaintenanceLog.objects.filter(equipment_fk=equipment).order_by('-date')[:20]

    # Phase 3: PM schedules
    from django.urls import reverse
    pm_schedules = PMSchedule.objects.filter(equipment=equipment, is_active=True).order_by('next_due_date')
    pm_add_url   = reverse('pm_schedule_add', args=[equipment.equipment_id])

    # Phase 4: reliability metrics
    repair_count = MaintenanceLog.objects.filter(equipment_fk=equipment).count()
    total_down   = MaintenanceLog.objects.filter(equipment_fk=equipment).aggregate(
        td=Sum('downtime_stop'))['td'] or 0
    mttr_calc    = round(total_down / repair_count, 2) if repair_count else 0
    if equipment.mtbf and equipment.mttr:
        avail_pct = round(equipment.mtbf / (equipment.mtbf + equipment.mttr) * 100, 1) if (equipment.mtbf + equipment.mttr) else None
    else:
        avail_pct = None

    links = list(EquipmentLink.objects.filter(equipment=equipment)) if equipment else []
    if links:
        link_eq_ids = [l.linked_equipment_id.strip() for l in links if l.linked_equipment_id]
        link_eq_map = {e.equipment_id: e for e in Equipment.objects.filter(equipment_id__in=link_eq_ids)}
        for link in links:
            link.resolved = link_eq_map.get(link.linked_equipment_id.strip(), None) if link.linked_equipment_id else None

    today = timezone.localdate()
    pm_plans = list(PMPlan.objects.filter(equipment=equipment).prefetch_related('items'))
    for plan in pm_plans:
        base = plan.last_completed_date or plan.start_date
        plan.next_due_date = _add_interval(base, plan.interval_value, plan.interval_unit)
        days_left = (plan.next_due_date - today).days
        plan.days_left = days_left
        plan.days_overdue = abs(days_left) if days_left < 0 else 0
        plan.is_overdue = days_left < 0
        plan.is_due_soon = 0 <= days_left <= 7
    pm_plans.sort(key=lambda p: p.next_due_date)

    pm_summary = {
        'total': len(pm_plans),
        'overdue': sum(1 for p in pm_plans if p.is_overdue),
        'due_soon': sum(1 for p in pm_plans if p.is_due_soon),
        'completed_this_month': PMPlanCompletion.objects.filter(
            plan__equipment=equipment, completed_date__year=today.year, completed_date__month=today.month
        ).count(),
    }
    pm_completion_history = PMPlanCompletion.objects.filter(plan__equipment=equipment).select_related('plan')[:20]

    # Unified PM list for the merged panel (presentation-only; PMPlan/PMSchedule tables are untouched)
    pm_items = []
    for plan in pm_plans:
        pm_items.append({
            'source': 'pm_plan',
            'obj': plan,
            'id': plan.id,
            'code': plan.pm_code,
            'title': plan.title,
            'freq_label': f"ทุก {plan.interval_value} {plan.get_interval_unit_display()}",
            'next_due_date': plan.next_due_date,
            'status': 'overdue' if plan.is_overdue else ('due_soon' if plan.is_due_soon else 'ok'),
            'days_left': plan.days_left,
            'days_overdue': plan.days_overdue,
            'assigned': plan.assigned_team,
            'items_count': plan.items.all().count(),
            'complete_url': reverse('pm_plan_complete', args=[plan.id]),
            'delete_url': reverse('pm_plan_delete', args=[plan.id]),
            'edit_url': None,
        })
    for pm in pm_schedules:
        days_left = (pm.next_due_date - today).days if pm.next_due_date else None
        pm_items.append({
            'source': 'pm_schedule',
            'obj': pm,
            'id': pm.id,
            'code': pm.get_frequency_type_display(),
            'title': pm.task_name,
            'freq_label': pm.get_frequency_type_display(),
            'next_due_date': pm.next_due_date,
            'status': pm.pm_status,
            'days_left': days_left,
            'days_overdue': abs(days_left) if (days_left is not None and days_left < 0) else 0,
            'assigned': pm.assigned_to,
            'items_count': None,
            'complete_url': reverse('pm_schedule_complete', args=[pm.id]),
            'delete_url': reverse('pm_schedule_delete', args=[pm.id]),
            'edit_url': reverse('pm_schedule_edit', args=[pm.id]),
        })
    pm_items.sort(key=lambda i: (i['next_due_date'] is None, i['next_due_date'] or date.max))

    pm_summary_unified = {
        'total': len(pm_items),
        'overdue': sum(1 for i in pm_items if i['status'] == 'overdue'),
        'due_soon': sum(1 for i in pm_items if i['status'] == 'due_soon'),
        'completed_this_month': pm_summary['completed_this_month'] + PMSchedule.objects.filter(
            equipment=equipment, last_completed_date__year=today.year, last_completed_date__month=today.month
        ).count(),
    }

    manuals = RepairDocument.objects.filter(equipment=equipment).select_related('uploaded_by').order_by('-created_at')
    form_document = RepairDocumentForm(initial={'equipment': equipment})

    work_orders = WorkOrder.objects.filter(equipment=equipment)
    completed_wos = [wo for wo in work_orders if wo.status == 'completed' and wo.completed_date]
    wo_avg_resolution_days = (
        round(sum((wo.completed_date - wo.report_date).days for wo in completed_wos) / len(completed_wos), 1)
        if completed_wos else None
    )
    wo_summary = {
        'total': len(work_orders),
        'pending': sum(1 for wo in work_orders if wo.status == 'pending'),
        'in_progress': sum(1 for wo in work_orders if wo.status == 'in_progress'),
        'completed': len(completed_wos),
        'avg_resolution_days': wo_avg_resolution_days,
    }

    # Unified repair-history list for the merged panel (WorkOrder/MaintenanceLog tables are untouched)
    repair_items = []
    for wo in work_orders:
        repair_items.append({
            'source': 'work_order',
            'obj': wo,
            'id': wo.id,
            'date': wo.report_date,
            'code': wo.wo_no,
            'title': wo.problem_title,
            'detail': wo.description,
            'status': wo.status,
            'status_label': wo.get_status_display(),
            'reporter': wo.reporter,
            'resolver': wo.mechanic,
            'delete_url': reverse('work_order_delete', args=[wo.id]),
            'edit_url': None,
        })
    for log in maintenance_logs:
        repair_items.append({
            'source': 'maintenance_log',
            'obj': log,
            'id': log.id,
            'date': log.date,
            'code': None,
            'title': log.problem,
            'detail': log.solution,
            'status': 'stopped' if log.downtime_stop else 'logged',
            'status_label': f"หยุด {log.downtime_stop:.1f} ชม." if log.downtime_stop else "ไม่หยุด",
            'reporter': log.reporter,
            'resolver': log.resolver,
            'edit_url': reverse('maintenance_log_edit', args=[log.id]),
            'delete_url': None,
        })
    repair_items.sort(key=lambda i: i['date'], reverse=True)

    repair_summary_unified = {
        'total': wo_summary['total'] + len(maintenance_logs),
        'pending': wo_summary['pending'],
        'in_progress': wo_summary['in_progress'],
        'completed': wo_summary['completed'],
        'rca_logged': len(maintenance_logs),
        'avg_resolution_days': wo_summary['avg_resolution_days'],
    }

    context = {
        'equipment': equipment,
        'motor_equipment': motor_equipment,
        'links': links,
        'form_link': EquipmentLinkForm(),
        'boms': boms,
        'latest_cbm_visual': latest_cbm_visual,
        'latest_cbm_vibration': latest_cbm_vibration,
        'latest_cbm_thermoscan': latest_cbm_thermoscan,
        'latest_cbm_oil': latest_cbm_oil,
        'latest_cbm_acoustic': latest_cbm_acoustic,
        'equipment_list': equipment_list,
        'maintenance_logs': maintenance_logs,
        'pm_schedules': pm_schedules,
        'pm_add_url': pm_add_url,
        'repair_count': repair_count,
        'total_down': total_down,
        'mttr_calc': mttr_calc,
        'avail_pct': avail_pct,
        'form_visual': CBMVisualTestForm(),
        'form_vibration': CBMVibrationForm(),
        'form_thermoscan': CBMThermoscanForm(),
        'form_oil': CBMOilAnalysisForm(),
        'form_acoustic': CBMAcousticForm(),
        'form_bom': EquipmentBOMForm(),
        'pm_plans': pm_plans,
        'form_pm_plan': PMPlanForm(),
        'form_pm_item': PMPlanItemForm(),
        'work_orders': work_orders,
        'form_wo': WorkOrderForm(),
        'form_wo_status': WorkOrderStatusForm(),
        'pm_summary': pm_summary,
        'pm_completion_history': pm_completion_history,
        'wo_summary': wo_summary,
        'manuals': manuals,
        'form_document': form_document,
        'pm_items': pm_items,
        'pm_summary_unified': pm_summary_unified,
        'repair_items': repair_items,
        'repair_summary_unified': repair_summary_unified,
    }
    return render(request, 'myapp/equipment_data.html', context)

@login_required
@module_required('equipment')
@csrf_exempt
def equipment_form(request, eq_id=None):
    equipment = Equipment.objects.filter(equipment_id=eq_id).first() if eq_id else None
    
    if request.method == 'POST':
        form = EquipmentForm(request.POST, request.FILES, instance=equipment)
        if form.is_valid():
            try:
                instance = form.save(commit=False)
                instance.mtbf = instance.mtbf if instance.mtbf is not None else 0
                instance.mttr = instance.mttr if instance.mttr is not None else 0
                instance.acc_cost = instance.acc_cost if instance.acc_cost is not None else 0
                instance.updated_by = request.user.username
                instance.save()
                messages.success(request, f'บันทึกข้อมูลเครื่องจักร {instance.equipment_id} เรียบร้อยแล้ว')
                if eq_id:
                    return redirect('equipment_form_edit', eq_id=instance.equipment_id)
                else:
                    return redirect('equipment_list')
            except Exception as e:
                messages.error(request, f'เกิดข้อผิดพลาดในการบันทึก: [{type(e).__name__}] {str(e)}')
        else:
            error_details = '; '.join([f'{k}: {", ".join(v)}' for k, v in form.errors.items()])
            messages.error(request, f'บันทึกไม่สำเร็จ — {error_details}')
        return render(request, 'myapp/equipment_form.html', {'form': form, 'equipment': equipment})

    else:
        form = EquipmentForm(instance=equipment)

    return render(request, 'myapp/equipment_form.html', {'form': form, 'equipment': equipment})

@login_required
def equipment_bom(request):
    # This is a popup modal view. Passing the parameters into the template.
    action = request.GET.get('action', 'add')
    part_no = request.GET.get('partNo', '')
    
    # Send an empty form to the frontend
    form = EquipmentBOMForm()
    
    context = {
        'action': action,
        'part_no': part_no,
        'form': form
    }
    return render(request, 'myapp/equipment_BOM.html', context)

@login_required
@module_required('equipment')
def bom_add(request, eq_id):
    equipment = Equipment.objects.filter(equipment_id=eq_id).first()
    if not equipment:
        messages.error(request, 'ไม่พบเครื่องจักรที่ระบุ')
        return redirect('equipment_list')
    
    if request.method == 'POST':
        form = EquipmentBOMForm(request.POST)
        if form.is_valid():
            bom = form.save(commit=False)
            bom.equipment = equipment
            bom.save()
            messages.success(request, f'เพิ่มอะไหล่ {bom.part_no} เรียบร้อยแล้ว')
        else:
            messages.error(request, 'เพิ่มอะไหล่ไม่สำเร็จ กรุณาตรวจสอบข้อมูลอีกครั้ง')
    
    return redirect('equipment_data_detail', eq_id=eq_id)

@login_required
@superuser_required
def bom_delete(request, bom_id):
    bom = EquipmentBOM.objects.filter(id=bom_id).first()
    if bom:
        eq_id = bom.equipment.equipment_id
        part_no = bom.part_no
        bom.delete()
        messages.success(request, f'ลบอะไหล่ {part_no} เรียบร้อยแล้ว')
        return redirect('equipment_data_detail', eq_id=eq_id)
    else:
        messages.error(request, 'ไม่พบรายการอะไหล่ที่ต้องการลบ')
        return redirect('equipment_list')

@login_required
@module_required('equipment')
def bom_edit(request, bom_id):
    bom = EquipmentBOM.objects.filter(id=bom_id).first()
    if not bom:
        messages.error(request, 'ไม่พบรายการอะไหล่ที่ต้องการแก้ไข')
        return redirect('equipment_list')

    eq_id = bom.equipment.equipment_id
    if request.method == 'POST':
        form = EquipmentBOMForm(request.POST, instance=bom)
        if form.is_valid():
            form.save()
            messages.success(request, f'แก้ไขอะไหล่ {bom.part_no} เรียบร้อยแล้ว')
        else:
            messages.error(request, 'แก้ไขอะไหล่ไม่สำเร็จ กรุณาตรวจสอบข้อมูลอีกครั้ง')
    return redirect('equipment_data_detail', eq_id=eq_id)

@login_required
@module_required('equipment')
def equipment_link_add(request, eq_id):
    equipment = Equipment.objects.filter(equipment_id=eq_id).first()
    if not equipment:
        messages.error(request, 'ไม่พบเครื่องจักรที่ระบุ')
        return redirect('equipment_list')
    if request.method == 'POST':
        form = EquipmentLinkForm(request.POST)
        if form.is_valid():
            link = form.save(commit=False)
            link.equipment = equipment
            link.save()
            messages.success(request, f'เพิ่ม {link.label} เรียบร้อยแล้ว')
        else:
            messages.error(request, 'เพิ่มไม่สำเร็จ กรุณาตรวจสอบข้อมูล')
    return redirect('equipment_data_detail', eq_id=eq_id)


@login_required
@superuser_required
def equipment_link_delete(request, link_id):
    link = EquipmentLink.objects.filter(id=link_id).first()
    if link:
        eq_id = link.equipment.equipment_id
        label = link.label
        link.delete()
        messages.success(request, f'ลบ {label} เรียบร้อยแล้ว')
        return redirect('equipment_data_detail', eq_id=eq_id)
    messages.error(request, 'ไม่พบรายการที่ต้องการลบ')
    return redirect('equipment_list')


# --- PM Plan Views ---
@login_required
@module_required('equipment')
def pm_plan_add(request, eq_id):
    equipment = Equipment.objects.filter(equipment_id=eq_id).first()
    if not equipment:
        messages.error(request, 'ไม่พบเครื่องจักรที่ระบุ')
        return redirect('equipment_list')
    if request.method == 'POST':
        form = PMPlanForm(request.POST)
        if form.is_valid():
            plan = form.save(commit=False)
            plan.equipment = equipment
            plan.save()
            messages.success(request, f'เพิ่มแผน PM {plan.pm_code} เรียบร้อยแล้ว')
        else:
            messages.error(request, 'เพิ่มแผน PM ไม่สำเร็จ กรุณาตรวจสอบข้อมูล')
    return redirect('equipment_data_detail', eq_id=eq_id)


@login_required
@module_required('equipment')
def pm_plan_edit(request, plan_id):
    plan = PMPlan.objects.filter(id=plan_id).first()
    if not plan:
        messages.error(request, 'ไม่พบแผน PM ที่ต้องการแก้ไข')
        return redirect('equipment_list')
    eq_id = plan.equipment.equipment_id
    if request.method == 'POST':
        form = PMPlanForm(request.POST, instance=plan)
        if form.is_valid():
            form.save()
            messages.success(request, f'แก้ไขแผน PM {plan.pm_code} เรียบร้อยแล้ว')
        else:
            messages.error(request, 'แก้ไขแผน PM ไม่สำเร็จ กรุณาตรวจสอบข้อมูล')
    return redirect('equipment_data_detail', eq_id=eq_id)


@login_required
@superuser_required
def pm_plan_delete(request, plan_id):
    plan = PMPlan.objects.filter(id=plan_id).first()
    if plan:
        eq_id = plan.equipment.equipment_id
        pm_code = plan.pm_code
        plan.delete()
        messages.success(request, f'ลบแผน PM {pm_code} เรียบร้อยแล้ว')
        return redirect('equipment_data_detail', eq_id=eq_id)
    messages.error(request, 'ไม่พบแผน PM ที่ต้องการลบ')
    return redirect('equipment_list')


@login_required
@module_required('equipment')
@require_POST
def pm_plan_complete(request, plan_id):
    plan = PMPlan.objects.filter(id=plan_id).first()
    if plan:
        eq_id = plan.equipment.equipment_id
        today = timezone.localdate()
        plan.last_completed_date = today
        plan.save()
        PMPlanCompletion.objects.create(plan=plan, completed_date=today, completed_by=request.user.username)
        messages.success(request, f'บันทึกการทำ PM {plan.pm_code} เรียบร้อยแล้ว')
        return redirect('equipment_data_detail', eq_id=eq_id)
    messages.error(request, 'ไม่พบแผน PM ที่ระบุ')
    return redirect('equipment_list')


@login_required
@module_required('equipment')
def pm_plan_item_add(request, plan_id):
    plan = PMPlan.objects.filter(id=plan_id).first()
    if not plan:
        messages.error(request, 'ไม่พบแผน PM ที่ระบุ')
        return redirect('equipment_list')
    eq_id = plan.equipment.equipment_id
    if request.method == 'POST':
        form = PMPlanItemForm(request.POST)
        if form.is_valid():
            item = form.save(commit=False)
            item.plan = plan
            item.save()
            messages.success(request, f'เพิ่มรายการตรวจ "{item.description}" เรียบร้อยแล้ว')
        else:
            messages.error(request, 'เพิ่มรายการตรวจไม่สำเร็จ กรุณาตรวจสอบข้อมูล')
    return redirect('equipment_data_detail', eq_id=eq_id)


@login_required
@superuser_required
def pm_plan_item_delete(request, item_id):
    item = PMPlanItem.objects.filter(id=item_id).first()
    if item:
        eq_id = item.plan.equipment.equipment_id
        description = item.description
        item.delete()
        messages.success(request, f'ลบรายการตรวจ "{description}" เรียบร้อยแล้ว')
        return redirect('equipment_data_detail', eq_id=eq_id)
    messages.error(request, 'ไม่พบรายการตรวจที่ต้องการลบ')
    return redirect('equipment_list')


# --- Work Order Views ---
# Valid redirect targets for the 'next' POST field — the two global (non-equipment-scoped)
# pages that can launch a WorkOrder action: the untouched legacy /maintenance/ page and the
# new cross-equipment repair_tracking page. Whitelisted to avoid an open redirect.
_WORK_ORDER_NEXT_TARGETS = {'maintenance_dashboard', 'repair_tracking'}

# eq_id comes from the URL when called from a single equipment's detail tab
# (equipment/<eq_id>/wo/add/), or is left out and read from POST['equipment_id']
# when called from a global cross-equipment page (maintenance/wo/add/).
# 'next' in POST decides where to redirect back to (see _WORK_ORDER_NEXT_TARGETS).
@login_required
@module_required_any('equipment', 'maintenance')
def work_order_add(request, eq_id=None):
    if eq_id is None and request.method == 'POST':
        eq_id = request.POST.get('equipment_id')
    equipment = Equipment.objects.filter(equipment_id=eq_id).first() if eq_id else None
    next_page = request.POST.get('next') if request.method == 'POST' else None
    if not equipment:
        messages.error(request, 'ไม่พบเครื่องจักรที่ระบุ')
        return redirect(next_page if next_page in _WORK_ORDER_NEXT_TARGETS else 'equipment_list')
    if request.method == 'POST':
        form = WorkOrderForm(request.POST)
        if form.is_valid():
            wo = form.save(commit=False)
            wo.equipment = equipment
            if not wo.report_date:
                wo.report_date = timezone.localdate()
            yymm = wo.report_date.strftime('%y%m')
            seq = WorkOrder.objects.filter(wo_no__startswith=f'WO-{yymm}-').count() + 1
            wo.wo_no = f'WO-{yymm}-{seq:04d}'
            wo.status = 'pending'
            wo.save()
            messages.success(request, f'แจ้งซ่อม {wo.wo_no} เรียบร้อยแล้ว')
        else:
            messages.error(request, 'แจ้งซ่อมไม่สำเร็จ กรุณาตรวจสอบข้อมูล')
    if next_page in _WORK_ORDER_NEXT_TARGETS:
        return redirect(next_page)
    return redirect('equipment_data_detail', eq_id=equipment.equipment_id)


@login_required
@module_required_any('equipment', 'maintenance')
def work_order_edit(request, wo_id):
    wo = WorkOrder.objects.filter(id=wo_id).first()
    if not wo:
        messages.error(request, 'ไม่พบใบสั่งซ่อมที่ระบุ')
        return redirect('equipment_list')
    eq_id = wo.equipment.equipment_id
    next_page = request.POST.get('next') if request.method == 'POST' else None
    if request.method == 'POST':
        form = WorkOrderStatusForm(request.POST, instance=wo)
        if form.is_valid():
            wo = form.save(commit=False)
            if wo.status == 'completed' and not wo.completed_date:
                wo.completed_date = timezone.localdate()
            wo.save()
            messages.success(request, f'อัปเดตสถานะ {wo.wo_no} เรียบร้อยแล้ว')
        else:
            messages.error(request, 'อัปเดตสถานะไม่สำเร็จ กรุณาตรวจสอบข้อมูล')
    if next_page in _WORK_ORDER_NEXT_TARGETS:
        return redirect(next_page)
    return redirect('equipment_data_detail', eq_id=eq_id)


@login_required
@superuser_required
def work_order_delete(request, wo_id):
    wo = WorkOrder.objects.filter(id=wo_id).first()
    if wo:
        eq_id = wo.equipment.equipment_id
        wo_no = wo.wo_no
        next_page = request.POST.get('next')
        wo.delete()
        messages.success(request, f'ลบใบสั่งซ่อม {wo_no} เรียบร้อยแล้ว')
        if next_page in _WORK_ORDER_NEXT_TARGETS:
            return redirect(next_page)
        return redirect('equipment_data_detail', eq_id=eq_id)
    messages.error(request, 'ไม่พบใบสั่งซ่อมที่ต้องการลบ')
    return redirect('equipment_list')


@login_required
@module_required('cbm')
def equipment_cbm(request, eq_id=None):
    equipment = Equipment.objects.filter(equipment_id=eq_id).first()
    if not equipment:
        messages.error(request, 'ไม่พบเครื่องจักรที่ระบุ')
        return redirect('equipment_list')
        
    if request.method == 'POST':
        cbm_type = request.POST.get('cbm_type')
        form = None
        
        # Determine which form to process
        if cbm_type == 'visual':
            form = CBMVisualTestForm(request.POST)
        elif cbm_type == 'vibration':
            form = CBMVibrationForm(request.POST)
        elif cbm_type == 'thermoscan':
            form = CBMThermoscanForm(request.POST)
        elif cbm_type == 'oil':
            form = CBMOilAnalysisForm(request.POST)
        elif cbm_type == 'acoustic':
            form = CBMAcousticForm(request.POST)
            
        if form and form.is_valid():
            cbm = form.save(commit=False)
            cbm.equipment = equipment
            cbm.save()
            messages.success(request, f'บันทึกข้อมูล {cbm_type} สำเร็จ')
        else:
            messages.error(request, 'กรุณาตรวจสอบข้อมูลอีกครั้ง: ' + str(form.errors if form else 'Invalid CBM type'))
    
    return redirect('equipment_data_detail', eq_id=eq_id)


CBM_TYPE_CONFIG = {
    'visual':     {'model': CBMVisualTest, 'date_field': 'inspection_date', 'label': 'Visual Test', 'numeric_fields': []},
    'vibration':  {'model': CBMVibration, 'date_field': 'inspection_date', 'label': 'Vibration',
                   'numeric_fields': [
                       ('amp', 'Amp'),
                       ('de_ge', 'DE (gE)'), ('de_v', 'DE (V)'), ('de_h', 'DE (H)'), ('de_a', 'DE (A)'), ('de_m', 'DE (M)'),
                       ('nde_ge', 'NDE (gE)'), ('nde_v', 'NDE (V)'), ('nde_h', 'NDE (H)'), ('nde_a', 'NDE (A)'), ('nde_m', 'NDE (M)'),
                       ('temp_de', 'Temp.(DE)'), ('temp_frame', 'Temp.(FRAME)'), ('temp_nde', 'Temp.(NDE)'),
                   ]},
    'thermoscan': {'model': CBMThermoscan, 'date_field': 'inspection_date', 'label': 'Thermoscan',
                   'numeric_fields': [('max_temp', 'Max Temp (°C)'), ('ambient_temp', 'Ambient (°C)'), ('delta_t', 'Delta T (°C)')]},
    'oil':        {'model': CBMOilAnalysis, 'date_field': 'collection_date', 'label': 'Oil Analysis',
                   'numeric_fields': [('viscosity', 'Viscosity (cSt)'), ('water_content', 'Water Content (%)')]},
    'acoustic':   {'model': CBMAcoustic, 'date_field': 'inspection_date', 'label': 'Acoustic Emission',
                   'numeric_fields': [('decibel', 'Decibel (dB/RMS)')]},
}

@login_required
def cbm_summary(request, eq_id, cbm_type):
    equipment = Equipment.objects.filter(equipment_id=eq_id).first()
    if not equipment:
        messages.error(request, 'ไม่พบเครื่องจักรที่ระบุ')
        return redirect('equipment_list')

    config = CBM_TYPE_CONFIG.get(cbm_type)
    if not config:
        messages.error(request, 'ประเภทการตรวจสอบไม่ถูกต้อง')
        return redirect('equipment_data_detail', eq_id=eq_id)

    records = list(config['model'].objects.filter(equipment=equipment).order_by(config['date_field']))
    dates = [getattr(r, config['date_field']).strftime('%Y-%m-%d') for r in records]

    condition_counts = None
    if cbm_type == 'visual':
        condition_counts = {
            'good': sum(1 for r in records if r.overall_condition == 'good'),
            'fair': sum(1 for r in records if r.overall_condition == 'fair'),
            'poor': sum(1 for r in records if r.overall_condition == 'poor'),
        }
        chart_data_json = json.dumps(condition_counts, cls=DjangoJSONEncoder)
    else:
        chart_data = {
            'labels': dates,
            'datasets': [
                {'label': field_label, 'data': [getattr(r, field_name) for r in records]}
                for field_name, field_label in config['numeric_fields']
            ],
        }
        chart_data_json = json.dumps(chart_data, cls=DjangoJSONEncoder)

    context = {
        'equipment': equipment,
        'cbm_type': cbm_type,
        'cbm_label': config['label'],
        'records': list(reversed(records)),
        'chart_data_json': chart_data_json,
        'condition_counts': condition_counts,
    }
    return render(request, 'myapp/cbm_summary.html', context)


ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'}
ALLOWED_IMAGE_MIMETYPES = {'image/jpeg', 'image/png', 'image/gif', 'image/webp', 'image/bmp'}

@login_required
@module_required('equipment')
def upload_equipment_image(request, eq_id):
    if request.method == 'POST' and request.FILES.get('image'):
        uploaded = request.FILES['image']
        ext = os.path.splitext(uploaded.name)[1].lower()
        content_type = uploaded.content_type.split(';')[0].strip().lower()
        if ext not in ALLOWED_IMAGE_EXTENSIONS or content_type not in ALLOWED_IMAGE_MIMETYPES:
            return JsonResponse({'status': 'error', 'message': 'อนุญาตเฉพาะไฟล์รูปภาพ (jpg, png, gif, webp, bmp) เท่านั้น'})
        equipment = Equipment.objects.filter(equipment_id=eq_id).first()
        if equipment:
            equipment.image = uploaded
            equipment.save()
            return JsonResponse({'status': 'success', 'message': 'อัปโหลดรูปภาพสำเร็จ'})
        return JsonResponse({'status': 'error', 'message': 'ไม่พบเครื่องจักร'})
    return JsonResponse({'status': 'error', 'message': 'ไม่มีรูปภาพถูกส่งมา'})

PROCESS_OTHER_BUCKET = '__other__'

EQUIPMENT_INLINE_FIELDS = {
    'name': 'str', 'location': 'str', 'process': 'str', 'belongs_to': 'str',
    'model': 'str', 'manufacturer': 'str', 'serial_no': 'str', 'capacity': 'str',
    'head_size': 'str', 'power_kw': 'decimal', 'rpm_input': 'decimal', 'rpm': 'str', 'motor': 'str', 'panel': 'str',
    'starter': 'str', 'breaker': 'str', 'drive_type': 'str',
    'installation_date': 'date', 'warranty_exp': 'date',
    'purchase_price': 'decimal', 'replacement_cost': 'decimal',
    'priority_level': 'choice', 'mtbf': 'float', 'mttr': 'float', 'acc_cost': 'decimal',
}

@login_required
@module_required('equipment')
@require_POST
def equipment_inline_update(request, eq_id):
    equipment = Equipment.objects.filter(equipment_id=eq_id).first()
    if not equipment:
        return JsonResponse({'status': 'error', 'message': 'ไม่พบเครื่องจักร'})

    for field, ftype in EQUIPMENT_INLINE_FIELDS.items():
        if field not in request.POST:
            continue
        raw = request.POST.get(field, '').strip()
        try:
            if ftype == 'str':
                setattr(equipment, field, raw)
            elif ftype == 'date':
                setattr(equipment, field, datetime.strptime(raw, '%Y-%m-%d').date() if raw else None)
            elif ftype == 'float':
                setattr(equipment, field, float(raw) if raw else 0)
            elif ftype == 'decimal':
                setattr(equipment, field, Decimal(raw) if raw else Decimal('0'))
            elif ftype == 'choice':
                if raw in ('1', '2', '3'):
                    setattr(equipment, field, raw)
        except (ValueError, InvalidOperation):
            return JsonResponse({'status': 'error', 'message': f'ค่าฟิลด์ {field} ไม่ถูกต้อง'})

    equipment.updated_by = request.user.username
    equipment.save()
    return JsonResponse({'status': 'success', 'message': 'บันทึกข้อมูลเรียบร้อยแล้ว'})

@login_required
@module_required('equipment')
@require_POST
def equipment_toggle_status(request, eq_id):
    equipment = Equipment.objects.filter(equipment_id=eq_id).first()
    if equipment:
        equipment.is_active = not equipment.is_active
        equipment.save()
        status_text = "เปิดใช้งาน" if equipment.is_active else "ปิดใช้งาน"
        messages.success(request, f'เปลี่ยนสถานะการใช้งานเครื่องจักร {equipment.equipment_id} เป็น {status_text} เรียบร้อยแล้ว')
    else:
        messages.error(request, 'ไม่พบเครื่องจักรที่ระบุ')
    return redirect('equipment_list')


@login_required
def api_equipment_by_process(request):
    process = request.GET.get('process', '').strip()
    if not process:
        return JsonResponse({'error': 'ต้องระบุ process'}, status=400)

    active_names = list(ProcessCategory.objects.filter(is_active=True).values_list('name', flat=True))
    qs = Equipment.objects.filter(is_active=True)
    if process == PROCESS_OTHER_BUCKET:
        qs = qs.filter(Q(process__isnull=True) | Q(process__exact='') | ~Q(process__in=active_names))
    else:
        if process not in active_names:
            return JsonResponse({'error': 'ไม่พบกระบวนการที่ระบุ'}, status=400)
        qs = qs.filter(process=process)

    rows = qs.order_by('equipment_id').values('equipment_id', 'name', 'power_kw', 'rpm_input', 'rpm')
    equipment = [
        {
            'equipment_id': r['equipment_id'],
            'name': r['name'],
            'power_kw': str(r['power_kw']) if r['power_kw'] is not None else '',
            'rpm_input': str(r['rpm_input']) if r['rpm_input'] is not None else '',
            'rpm': r['rpm'] or '',
        }
        for r in rows
    ]
    return JsonResponse({'equipment': equipment})


# ─── PM Schedule Views ────────────────────────────────────────────────────────

@login_required
@module_required('equipment')
def pm_schedule_add(request, eq_id):
    equipment = get_object_or_404(Equipment, equipment_id=eq_id)
    if request.method == 'POST':
        form = PMScheduleForm(request.POST)
        if form.is_valid():
            pm = form.save(commit=False)
            pm.equipment = equipment
            if pm.last_completed_date and not pm.next_due_date:
                pm.calculate_next_due()
            pm.save()
            messages.success(request, f'เพิ่มแผน PM "{pm.task_name}" เรียบร้อยแล้ว')
            return redirect('equipment_data_detail', eq_id=eq_id)
    else:
        form = PMScheduleForm()
    return render(request, 'myapp/pm_form.html', {
        'form': form, 'equipment': equipment, 'action': 'เพิ่มแผน PM ใหม่',
    })


@login_required
@module_required('equipment')
def pm_schedule_edit(request, pm_id):
    pm = get_object_or_404(PMSchedule, id=pm_id)
    if request.method == 'POST':
        form = PMScheduleForm(request.POST, instance=pm)
        if form.is_valid():
            pm = form.save()
            messages.success(request, f'แก้ไขแผน PM "{pm.task_name}" เรียบร้อยแล้ว')
            return redirect('equipment_data_detail', eq_id=pm.equipment_id)
    else:
        form = PMScheduleForm(instance=pm)
    return render(request, 'myapp/pm_form.html', {
        'form': form, 'equipment': pm.equipment, 'action': 'แก้ไขแผน PM', 'pm': pm,
    })


@login_required
@module_required('equipment')
def pm_schedule_complete(request, pm_id):
    if request.method != 'POST':
        return redirect('equipment_list')
    pm = get_object_or_404(PMSchedule, id=pm_id)
    pm.last_completed_date = timezone.localdate()
    pm.calculate_next_due()
    pm.save()
    messages.success(request, f'บันทึกการทำ PM "{pm.task_name}" เรียบร้อย — ครั้งต่อไป {pm.next_due_date}')
    return redirect('equipment_data_detail', eq_id=pm.equipment_id)


@login_required
@superuser_required
def pm_schedule_delete(request, pm_id):
    if request.method != 'POST':
        return redirect('equipment_list')
    pm = get_object_or_404(PMSchedule, id=pm_id)
    eq_id = pm.equipment_id
    task  = pm.task_name
    pm.delete()
    messages.success(request, f'ลบแผน PM "{task}" เรียบร้อยแล้ว')
    return redirect('equipment_data_detail', eq_id=eq_id)


@login_required
def equipment_list(request):
    search_query    = request.GET.get('q', '').strip()
    process_filter  = request.GET.get('process', '')
    location_filter = request.GET.get('location', '')
    status_filter   = request.GET.get('status', '')  # '', 'active', 'inactive'

    equipments = Equipment.objects.annotate(
        manual_count=Count('repair_documents', distinct=True)
    ).order_by('equipment_id')

    active_process_names = list(
        ProcessCategory.objects.filter(is_active=True).order_by('name').values_list('name', flat=True)
    )

    if process_filter == PROCESS_OTHER_BUCKET:
        equipments = equipments.filter(
            Q(process__isnull=True) | Q(process__exact='') | ~Q(process__in=active_process_names)
        )
    elif process_filter:
        equipments = equipments.filter(process=process_filter)
    if location_filter:
        equipments = equipments.filter(location=location_filter)
    if status_filter == 'active':
        equipments = equipments.filter(is_active=True)
    elif status_filter == 'inactive':
        equipments = equipments.filter(is_active=False)
    if search_query:
        equipments = equipments.filter(
            Q(equipment_id__icontains=search_query) |
            Q(name__icontains=search_query) |
            Q(manufacturer__icontains=search_query) |
            Q(serial_no__icontains=search_query)
        )

    paginator = Paginator(equipments, 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    querystring = request.GET.copy()
    querystring.pop('page', None)
    querystring = querystring.urlencode()

    locations = Equipment.objects.exclude(location__isnull=True).exclude(location__exact='').values_list('location', flat=True).distinct().order_by('location')

    context = {
        'page_obj': page_obj,
        'processes': active_process_names,
        'locations': list(locations),
        'search_query': search_query,
        'process_filter': process_filter,
        'location_filter': location_filter,
        'status_filter': status_filter,
        'querystring': querystring,
    }
    return render(request, 'myapp/equipment_list.html', context)

#def Home(request):
    #if request.method == 'POST':
        #data = request.POST.copy()
        #print('DATA: ',data)
        #name = data.get('ชื่อ')
        #employeeID = data.get('รหัสพนักงาน')
        #tel = data.get('เบอร์โทรศัพท์')
        #group = data.get('ฝ่าย')
        #department = data.get('แผนก')
        #print('ชื่อ: ',name)
        #print('รหัสพนักงาน: ',employeeID)
        #print('เบอร์โทรศัพท์: ',tel)
        #print('ฝ่าย: ',group)
        #print('แผนก: ',department)
        
        #newemployee = employee()
        #newemployee.name = name
        #newemployee.employeeID = employeeID
        #newemployee.tel = tel
        #newemployee.group = group
        #newemployee.department = department
        #newemployee.save()

    #return render(request, 'myapp/home.html')

# --- แก้ไขฟังก์ชัน Register ---
def register(request):
    context = {}
    if request.method == 'POST':
        data = request.POST.copy()
        
        # 1. รับค่าจากฟอร์มให้ครบ 8 ค่า
        username = data.get("username")         # 1. Username
        password = data.get("password")         # 2. Password
        email = data.get("email")               # 3. Email
        first_name = data.get("first_name")     # 4. ชื่อ-นามสกุล
        employeeID = data.get("employeeID")     # 5. รหัสพนักงาน
        tel = data.get("tel")                   # 6. เบอร์โทรศัพท์
        group = data.get("group")               # 7. ฝ่าย
        department = data.get("department")     # 8. แผนก

        # ตรวจสอบว่า Username ซ้ำหรือไม่
        if User.objects.filter(username=username).exists():
            context["user_taken"] = True
            context["message"] = "Username นี้ถูกใช้งานแล้ว"
            return render(request, "myapp/register.html", context)
            
        # สร้าง User ใหม่
        try:
            # สร้าง User หลัก (เก็บ Username, Email, Password, ชื่อ)
            new_user = User.objects.create_user(username=username, email=email, password=password)
            new_user.first_name = first_name
            new_user.is_active = False  # รออนุมัติจาก Superuser ผ่าน Django Admin
            new_user.save()

            # สร้าง Profile เพื่อเก็บข้อมูลเพิ่มเติม (รหัสพนักงาน, เบอร์, ฝ่าย, แผนก)
            # หมายเหตุ: ต้องมี models.Profile ตามข้อ 1
            profile = Profile(
                user=new_user,
                employeeID=employeeID,
                tel=tel,
                group=group,
                department=department
            )
            profile.save() # อย่าลืมวงเล็บ ()

            context['success'] = True
            return redirect("login")

        except Exception as e:
            print(e)
            context["error"] = "เกิดข้อผิดพลาดในการบันทึกข้อมูล"

    return render(request, "myapp/register.html", context)

def user_login(request):
    if request.method == 'POST':
        data = request.POST.copy()
        username = data.get('username')
        password = data.get('password')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            from .middleware import is_tractor_external
            if is_tractor_external(user):
                return redirect('tractor_home')
            return redirect('dashboard')
        elif User.objects.filter(username=username, is_active=False).exists():
            messages.error(request, 'บัญชีของคุณยังไม่ได้รับการอนุมัติ กรุณาติดต่อผู้ดูแลระบบ')
        else:
            messages.error(request, 'ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง!!')
    return render(request, 'myapp/login.html')

def user_logout(request):
    logout(request)
    messages.success(request, 'คุณได้ออกจากระบบแล้ว')
    return redirect('login')

#@login_required
#def table_employee(request):
    #if request.user.profile.user_type != 'admin':
        #return redirect('home')
    
    #Employee = employee.objects.all()
    #context = {'Employee':Employee}
    #return render(request,'myapp/tableemployee.html',context)

def detail_job(request,ID):
    Employee = employee.objects.get(id=ID)
    context = {'Employee':Employee}
    return render(request,'myapp/detail-job.html',context)

@login_required
def dashboard(request):
    # 1. Milling Data
    # A. Total Accumulated Cane & Avg Trash (All Records)
    mill_agg = MillReport.objects.aggregate(
        total_cane=Sum('cane_weight'),
        avg_trash=Avg('trash')
    )
    
    # B. Latest Records for Line A & Line B (Filter out empty/future records)
    line_a_obj = MillReport.objects.filter(line='A', cane_weight__gt=0).order_by('-date').first()
    line_b_obj = MillReport.objects.filter(line='B', cane_weight__gt=0).order_by('-date').first()
    
    recent_mill_qs = MillReport.objects.select_related('created_by', 'updated_by').order_by('-date')[:10]
    recent_mill = []
    for r in recent_mill_qs:
        recent_mill.append({
            'date': r.date.strftime('%Y-%m-%d'),
            'line': r.line,
            'cane_weight': f"{r.cane_weight:,.0f}" if r.cane_weight else "0",
            'ccs': f"{r.ccs:.2f}" if r.ccs else "-",
            'created_by': r.created_by.get_full_name() or r.created_by.username if r.created_by else None,
            'created_at': timezone.localtime(r.created_at).strftime('%d/%m %H:%M') if r.created_at else None,
            'updated_by': r.updated_by.get_full_name() or r.updated_by.username if r.updated_by else None,
            'updated_at': timezone.localtime(r.updated_at).strftime('%d/%m %H:%M') if r.updated_at else None,
        })

    mill_data = {
        'total_cane': f"{mill_agg['total_cane']:,.0f}" if mill_agg['total_cane'] else "0",
        'avg_trash': f"{mill_agg['avg_trash']:.2f}" if mill_agg['avg_trash'] else "0.00",
        'recent': recent_mill,
        'line_a': {
            'date': line_a_obj.date.strftime('%Y-%m-%d') if line_a_obj else "-",
            'cane_weight': f"{line_a_obj.cane_weight:,.0f}" if line_a_obj and line_a_obj.cane_weight else "0",
            'ccs': f"{line_a_obj.ccs:.2f}" if line_a_obj and line_a_obj.ccs else "0.00",
            'extraction_1st': f"{line_a_obj.first_mill_extraction:.2f}" if line_a_obj and line_a_obj.first_mill_extraction else "0.00",
            'pol_extraction': f"{line_a_obj.reduced_pol_extraction:.2f}" if line_a_obj and line_a_obj.reduced_pol_extraction else "0.00",
            'purity_drop': f"{line_a_obj.purity_drop:.2f}" if line_a_obj and line_a_obj.purity_drop else "0.00",
        },
        'line_b': {
            'date': line_b_obj.date.strftime('%Y-%m-%d') if line_b_obj else "-",
            'cane_weight': f"{line_b_obj.cane_weight:,.0f}" if line_b_obj and line_b_obj.cane_weight else "0",
            'ccs': f"{line_b_obj.ccs:.2f}" if line_b_obj and line_b_obj.ccs else "0.00",
            'extraction_1st': f"{line_b_obj.first_mill_extraction:.2f}" if line_b_obj and line_b_obj.first_mill_extraction else "0.00",
            'pol_extraction': f"{line_b_obj.reduced_pol_extraction:.2f}" if line_b_obj and line_b_obj.reduced_pol_extraction else "0.00",
            'purity_drop': f"{line_b_obj.purity_drop:.2f}" if line_b_obj and line_b_obj.purity_drop else "0.00",
        }
    }

    # 2. Boiler Data — ดึงจาก BoilerDailyKPI เหมือนหน้า boiler.html
    boiler_kpi = BoilerDailyKPI.objects.order_by('-date').first()
    boiler_data = {
        'date': boiler_kpi.date.strftime('%Y-%m-%d') if boiler_kpi else "-",
        'downtime_a': float(boiler_kpi.downtime_a) if boiler_kpi else 0,
        'downtime_b': float(boiler_kpi.downtime_b) if boiler_kpi else 0,
        'reduced_cap_a': float(boiler_kpi.reduced_cap_a) if boiler_kpi else 0,
        'reduced_cap_b': float(boiler_kpi.reduced_cap_b) if boiler_kpi else 0,
        'flow_20bar': float(boiler_kpi.flow_20bar) if boiler_kpi else 0,
        'flow_40bar': float(boiler_kpi.flow_40bar) if boiler_kpi else 0,
        'alert': bool(boiler_kpi and (boiler_kpi.downtime_a > 1.01 or boiler_kpi.downtime_b > 1.01
                                      or boiler_kpi.reduced_cap_a > 1.02 or boiler_kpi.reduced_cap_b > 1.02)),
        'downtime_a_alert': bool(boiler_kpi and boiler_kpi.downtime_a > 1.01),
        'downtime_b_alert': bool(boiler_kpi and boiler_kpi.downtime_b > 1.01),
        'reduced_cap_a_alert': bool(boiler_kpi and boiler_kpi.reduced_cap_a > 1.02),
        'reduced_cap_b_alert': bool(boiler_kpi and boiler_kpi.reduced_cap_b > 1.02),
    }

    # 3. Maintenance Data — วันนี้ (ยกเว้นโรงกลึง)
    today = timezone.localdate()
    maint_qs = MaintenanceLog.objects.filter(date=today).exclude(dept='โรงกลึง')
    maint_count = maint_qs.count()
    maint_agg = maint_qs.aggregate(
        total_stop=Sum('downtime_stop'),
        total_reduced=Sum('downtime_reduced'),
    )
    maint_stop = maint_agg['total_stop'] or 0
    maint_reduced = maint_agg['total_reduced'] or 0
    maint_leaks = maint_qs.filter(is_leak=True).count()
    maint_mttr = round(maint_stop / maint_count, 2) if maint_count > 0 else 0
    maint_data = {
        'repairs': maint_count,
        'mttr': maint_mttr,
        'downtime_stop': round(maint_stop, 2),
        'downtime_reduced': round(maint_reduced, 2),
        'leaks': maint_leaks,
        'alert': maint_count > 0 or maint_leaks > 0,
        'mttr_alert': maint_mttr > 2,
        'stop_alert': float(maint_stop) > 0,
        'reduced_alert': float(maint_reduced) > 0,
        'leaks_alert': maint_leaks > 0,
    }

    # 4. Lathe Data
    lathe_qs = LatheJob.objects.all()
    lathe_agg = lathe_qs.aggregate(total_pieces=Sum('pieces'), total_hours=Sum('hours'))
    lathe_pending = lathe_qs.filter(status='Pending').count()
    lathe_data = {
        'pending': lathe_pending,
        'in_progress': lathe_qs.filter(status='In Progress').count(),
        'done': lathe_qs.filter(status='Done').count(),
        'total_pieces': int(lathe_agg['total_pieces'] or 0),
        'total_hours': round(float(lathe_agg['total_hours'] or 0), 1),
        'alert': lathe_pending > 5,
    }

    context = {
        'mill': mill_data,
        'boiler': boiler_data,
        'maint': maint_data,
        'lathe': lathe_data,
    }
    return render(request, 'myapp/dashboard.html', context)

@login_required
def dashboard_api(request):
    department = request.GET.get('department')
    metric = request.GET.get('metric')
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')

    if not all([department, metric]):
        return JsonResponse({'error': 'Missing parameters'}, status=400)

    # Date Filtering
    try:
        if start_date:
            start = datetime.strptime(start_date, '%Y-%m-%d').date()
        else:
             # Default to last 7 days
            start = timezone.localdate() - pd.Timedelta(days=7)

        if end_date:
            end = datetime.strptime(end_date, '%Y-%m-%d').date()
        else:
            end = timezone.localdate()
    except ValueError:
        return JsonResponse({'error': 'Invalid date format'}, status=400)

    data = []
    labels = []

    if department == 'milling':
        qs = MillReport.objects.filter(date__range=[start, end]).order_by('date')
        
        # Mapping metric to field
        field_map = {
            'cane_weight': 'cane_weight',
            'ccs': 'ccs',
            'trash': 'trash',
            'purity': 'purity_drop'
        }
        field = field_map.get(metric)
        if field:
            for item in qs:
                val = getattr(item, field, 0)
                labels.append(item.date.strftime('%Y-%m-%d'))
                data.append(val or 0)

    elif department == 'boiler':
        # Using Yoshimine as representative
        # Note: Logs are frequent (hourly?), so we should probably AVG per day for the graph
        # OR just show all data points if range is small.
        # Let's Aggregate by Day for clarity in "History"
        
        qs = YoshimineLog.objects.filter(yos_date__range=[start, end])
        
        field_map = {
            'steam_flow': 'yos_main_steam_flow',
            'pressure': 'yos_main_steam_pressure',
            'temp': 'yos_main_steam_temp',
            'eco': 'yos_eco_out_temp'
        }
        field = field_map.get(metric)

        if field:
            # Aggregate avg per day
            daily_data = qs.values('yos_date').annotate(avg_val=Avg(field)).order_by('yos_date')
            for item in daily_data:
                labels.append(item['yos_date'].strftime('%Y-%m-%d'))
                data.append(round(item['avg_val'] or 0, 2))

    elif department == 'maintenance':
        qs = MaintenanceLog.objects.filter(date__range=[start, end]).exclude(dept='โรงกลึง')
        
        if metric == 'downtime':
             daily_data = qs.values('date').annotate(total=Sum('downtime_stop')).order_by('date')
             for item in daily_data:
                labels.append(item['date'].strftime('%Y-%m-%d'))
                data.append(item['total'])
        elif metric == 'tickets':
             daily_data = qs.values('date').annotate(count=Count('id')).order_by('date')
             for item in daily_data:
                labels.append(item['date'].strftime('%Y-%m-%d'))
                data.append(item['count'])

    elif department == 'lathe':
        qs = MaintenanceLog.objects.filter(date__range=[start, end], dept='โรงกลึง')
        
        if metric == 'downtime':
             daily_data = qs.values('date').annotate(total=Sum('downtime_stop')).order_by('date')
             for item in daily_data:
                labels.append(item['date'].strftime('%Y-%m-%d'))
                data.append(item['total'])
        elif metric == 'jobs':
             daily_data = qs.values('date').annotate(count=Count('id')).order_by('date')
             for item in daily_data:
                labels.append(item['date'].strftime('%Y-%m-%d'))
                data.append(item['count'])

    return JsonResponse({
        'labels': labels,
        'data': data,
        'metric_label': metric.replace('_', ' ').title()
    })


@login_required
def boiler_history_api(request):
    machine = request.GET.get('machine')
    metric = request.GET.get('metric')
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')

    if not all([machine, metric]):
        return JsonResponse({'error': 'Missing parameters'}, status=400)

    # 1. Date Parsing
    try:
        if start_date:
            start = datetime.strptime(start_date, '%Y-%m-%d').date()
        else:
            start = timezone.localdate() - timedelta(days=7)

        if end_date:
            end = datetime.strptime(end_date, '%Y-%m-%d').date()
        else:
            end = timezone.localdate()
    except ValueError:
        return JsonResponse({'error': 'Invalid date format'}, status=400)

    # 2. Config & Mapping
    # Structure: machine_key: (ModelClass, prefix)
    config = {
        'john_thomson': (BoilerOperationLog, 'jt'),
        'chengchen': (ChengchenLog, 'ch'),
        'takuma': (TakumaLog, 'tk'),
        'yoshimine': (YoshimineLog, 'yos'),
        'banpong1': (Banpong1Log, 'bp1'),
        'banpong2': (Banpong2Log, 'bp2'),
    }

    if machine not in config:
        return JsonResponse({'error': 'Invalid machine'}, status=400)

    model_class, prefix = config[machine]

    # Map generic metric names to specific DB fields
    # metric input ex: 'press', 'flow', 'temp', 'fw_flow'
    field_map = {
        'press': f'{prefix}_steam_pressure' if prefix in ['jt','ch','tk'] else f'{prefix}_main_steam_pressure',
        'flow': f'{prefix}_steam_flow' if prefix in ['jt','ch','tk'] else f'{prefix}_main_steam_flow',
        'temp': f'{prefix}_steam_temp' if prefix in ['jt','ch','tk'] else f'{prefix}_main_steam_temp',
        'fw_flow': f'{prefix}_feed_water_flow',
        'dea_temp': f'{prefix}_temp_deaerator' if prefix == 'jt' else (f'{prefix}_dea_temp' if prefix in ['ch','tk'] else f'{prefix}_feed_water_in_temp'), # Yos/BP uses feed_water_in_temp for Dea? Let's check model... Yos: feed_water_in_temp ok.
        'stack_temp': f'{prefix}_temp_gas_stack' if prefix == 'jt' else (f'{prefix}_stack_temp' if prefix in ['ch','tk'] else (f'{prefix}_dc_gas_out_temp' if prefix == 'yos' else f'{prefix}_ah1_gas_out_temp')),
        'ph': f'{prefix}_ph_boiler' if prefix == 'jt' else (f'{prefix}_ph_water' if prefix in ['ch','tk'] else f'{prefix}_bagasse_moisture'), # Placeholder for others if not present
        'bd_flow': f'{prefix}_blowdown_flow' if prefix == 'yos' else f'{prefix}_bd_flow',
    }
    
    # Specific fix for JT ph/tds/others if needed, but generic logic covers most.
    # Note: 'ph' for Yos/BP might not exist or be different? 
    # Yos Model: No pH field visible in previous `view_file` (checked lines 102-194). 
    # Wait, Yos has 'yos_bagasse_moisture' mapped in `operation_dashboard`? 
    # Line 421 of views.py: 'ph': get_val(yos, 'yos_bagasse_moisture'), <- User's existing code used this, I will stick to it or return specific failure.

    # Try mapped fields first, then direct attribute
    db_field = field_map.get(metric)
    if not db_field:
        # Security check: ensure the field actually exists on the model
        try:
            model_class._meta.get_field(metric)
            db_field = metric
        except:
            return JsonResponse({'error': f'Invalid metric: {metric}'}, status=400)
    
    data = []
    labels = []

    # 3. Query
    if db_field:
        date_field = f'{prefix}_date'
        time_field = f'{prefix}_time'
        
        # Order by Date, Time
        qs = model_class.objects.filter(**{f'{date_field}__range': [start, end]}).order_by(date_field, time_field)
        
        for item in qs:
            d = getattr(item, date_field)
            t = getattr(item, time_field)
            val = getattr(item, db_field, 0)
            
            if d and t:
                # Combine for chart label
                full_dt = datetime.combine(d, t)
                labels.append(full_dt.strftime('%Y-%m-%d %H:%M'))
                data.append(val if val is not None else 0)

    label_map = {
        'press': 'Steam Pressure (Bar)',
        'flow': 'Steam Flow (T/H)',
        'temp': 'Steam Temperature (°C)',
        'fw_flow': 'Feed Water Flow (T/H)',
        'dea_temp': 'Deaerator Temp (°C)',
        'stack_temp': 'Stack Temp (°C)',
        'ph': 'pH / Moisture',
        'bd_flow': 'Blowdown Flow (T/H)'
    }

    return JsonResponse({
        'labels': labels,
        'data': data,
        'machine': machine,
        'metric': metric,
        'metric_label': label_map.get(metric, metric.title())
    })

# --- Boiler Overview (Split Lines) ---
@login_required
def boiler(request):
    # Helper: ดึงข้อมูลล่าสุด
    def get_latest(model, date_field, time_field):
        return model.objects.order_by(f'-{date_field}', f'-{time_field}').first()

    # Helper: จัดรูปแบบข้อมูลสำหรับแสดงผล
    def format_boiler_data(obj, prefix, name):
        if not obj:
            return {
                'name': name,
                'status': 'Offline',
                'press': '-',
                'flow': '-',
                'temp': '-',
                'last_update': '-'
            }
        
        # กำหนดชื่อ Field ตาม Model ของแต่ละเครื่อง
        if prefix == 'jt':
            press_field = 'jt_steam_pressure'
            flow_field = 'jt_steam_flow'
            temp_field = 'jt_temp_steam'
        elif prefix in ['ch', 'tk']:
            press_field = f'{prefix}_steam_pressure'
            flow_field = f'{prefix}_steam_flow'
            temp_field = f'{prefix}_steam_temp'
        else: # yos, bp1, bp2
            press_field = f'{prefix}_main_steam_pressure'
            flow_field = f'{prefix}_main_steam_flow'
            temp_field = f'{prefix}_main_steam_temp'

        # ดึงค่า
        press = getattr(obj, press_field, 0)
        flow = getattr(obj, flow_field, 0)
        temp = getattr(obj, temp_field, 0)
        
        date_val = getattr(obj, f'{prefix}_date')
        time_val = getattr(obj, f'{prefix}_time')

        # Logic สถานะ (ตัวอย่าง: ถ้า Pressure > 5 ถือว่า Run)
        status = 'Running' if press and press > 5 else 'Offline'

        return {
            'name': name,
            'status': status,
            'press': press if press is not None else '-',
            'flow': flow if flow is not None else '-',
            'temp': temp if temp is not None else '-',
            'last_update': f"{date_val.strftime('%d/%m/%Y')} {time_val.strftime('%H:%M')}" if date_val and time_val else '-'
        }

    # 1. Boiler 20 Bar Group
    boilers_20bar = [
        format_boiler_data(get_latest(BoilerOperationLog, 'jt_date', 'jt_time'), 'jt', 'John Thomson'),
        format_boiler_data(get_latest(ChengchenLog, 'ch_date', 'ch_time'), 'ch', 'Chengchen'),
        format_boiler_data(get_latest(TakumaLog, 'tk_date', 'tk_time'), 'tk', 'Takuma'),
    ]

    # 2. Boiler 40 Bar Group
    boilers_40bar = [
        format_boiler_data(get_latest(YoshimineLog, 'yos_date', 'yos_time'), 'yos', 'Yoshimine'),
        format_boiler_data(get_latest(Banpong1Log, 'bp1_date', 'bp1_time'), 'bp1', 'Banpong 1'),
        format_boiler_data(get_latest(Banpong2Log, 'bp2_date', 'bp2_time'), 'bp2', 'Banpong 2'),
    ]

    # ข้อมูลสำหรับกราฟ (ใช้ของ JT เป็นตัวอย่าง หรือจะปรับออกก็ได้)
    logs = BoilerOperationLog.objects.order_by('jt_date', 'jt_time').last()
    graph_data = BoilerOperationLog.objects.order_by('jt_date', 'jt_time').all()[:24] 
    times = [log.jt_time.strftime('%H:%M') for log in graph_data] if graph_data else []
    pressure_data = [log.jt_steam_pressure for log in graph_data] if graph_data else []
    temp_data = [log.jt_temp_steam for log in graph_data] if graph_data else []
    o2_data = [log.jt_o2_gas for log in graph_data] if graph_data else []

    context = {
        'boilers_20bar': boilers_20bar,
        'boilers_40bar': boilers_40bar,
        'latest_log': logs,
        'chart_labels': json.dumps(times, cls=DjangoJSONEncoder),
        'chart_pressure': json.dumps(pressure_data, cls=DjangoJSONEncoder),
        'chart_temp': json.dumps(temp_data, cls=DjangoJSONEncoder),
        'chart_o2': json.dumps(o2_data, cls=DjangoJSONEncoder),
    }
    return render(request, 'myapp/boiler.html', context)


@login_required
def operation_dashboard(request):
    def get_val(obj, field, default="-"):
        return getattr(obj, field, default) if obj else default

    # Helper to get all fields dynamically
    def get_all_fields(obj, prefix):
        if not obj: return []
        fields_data = []
        # Exclude internal/header fields
        exclude = ['id', f'{prefix}_date', f'{prefix}_time', 'created_at', 'updated_at', 'yos_created_at', 'tk_created_at', 'ch_created_at', 'bp1_created_at', 'bp2_created_at', 'jt_created_at']
        
        for field in obj._meta.fields:
            if field.name in exclude: continue
            
            # Get values
            val = getattr(obj, field.name)
            if val is None: val = "-"
            elif isinstance(val, float): val = round(val, 2)
            
            # Determine unit from verbose name (simple heuristic or just show label)
            label = field.verbose_name
            
            fields_data.append({
                'name': field.name,
                'label': label,
                'value': val
            })
        return fields_data

    jt = BoilerOperationLog.objects.order_by('jt_date', 'jt_time').last()
    ch = ChengchenLog.objects.order_by('ch_date', 'ch_time').last()
    tk = TakumaLog.objects.order_by('tk_date', 'tk_time').last()
    yos = YoshimineLog.objects.order_by('yos_date', 'yos_time').last()
    bp1 = Banpong1Log.objects.order_by('bp1_date', 'bp1_time').last()
    bp2 = Banpong2Log.objects.order_by('bp2_date', 'bp2_time').last()

    def fmt_update(obj, date_field, time_field):
        d = getattr(obj, date_field, None) if obj else None
        t = getattr(obj, time_field, None) if obj else None
        if d and t:
            return f"{d.strftime('%d/%m/%Y')} {t.strftime('%H:%M')}"
        return None

    machine_data = {
        'john_thomson': {
            'name': 'John Thomson',
            'press': get_val(jt, 'jt_steam_pressure'),
            'flow': get_val(jt, 'jt_steam_flow'),
            'temp': get_val(jt, 'jt_temp_steam'),
            'last_update': fmt_update(jt, 'jt_date', 'jt_time'),
            'all_fields': get_all_fields(jt, 'jt')
        },
        'chengchen': {
            'name': 'Chengchen',
            'press': get_val(ch, 'ch_steam_pressure'),
            'flow': get_val(ch, 'ch_steam_flow'),
            'temp': get_val(ch, 'ch_steam_temp'),
            'last_update': fmt_update(ch, 'ch_date', 'ch_time'),
            'all_fields': get_all_fields(ch, 'ch')
        },
        'takuma': {
            'name': 'Takuma',
            'press': get_val(tk, 'tk_steam_pressure'),
            'flow': get_val(tk, 'tk_steam_flow'),
            'temp': get_val(tk, 'tk_steam_temp'),
            'last_update': fmt_update(tk, 'tk_date', 'tk_time'),
            'all_fields': get_all_fields(tk, 'tk')
        },
        'yoshimine': {
            'name': 'Yoshimine',
            'press': get_val(yos, 'yos_main_steam_pressure'),
            'flow': get_val(yos, 'yos_main_steam_flow'),
            'temp': get_val(yos, 'yos_main_steam_temp'),
            'last_update': fmt_update(yos, 'yos_date', 'yos_time'),
            'all_fields': get_all_fields(yos, 'yos')
        },
        'banpong1': {
            'name': 'Banpong 1',
            'press': get_val(bp1, 'bp1_main_steam_pressure'),
            'flow': get_val(bp1, 'bp1_main_steam_flow'),
            'temp': get_val(bp1, 'bp1_main_steam_temp'),
            'last_update': fmt_update(bp1, 'bp1_date', 'bp1_time'),
            'all_fields': get_all_fields(bp1, 'bp1')
        },
        'banpong2': {
            'name': 'Banpong 2',
            'press': get_val(bp2, 'bp2_main_steam_pressure'),
            'flow': get_val(bp2, 'bp2_main_steam_flow'),
            'temp': get_val(bp2, 'bp2_main_steam_temp'),
            'last_update': fmt_update(bp2, 'bp2_date', 'bp2_time'),
            'all_fields': get_all_fields(bp2, 'bp2')
        },
    }

    context = {
        'machine_data_json': json.dumps(machine_data, cls=DjangoJSONEncoder)
    }
    return render(request, 'myapp/boiler_operation.html', context)

# --- Import Data Logic (Fixed: NOT NULL constraint failed) ---
@login_required
@module_required('boiler')
def import_data(request):
    if request.method == 'POST' and request.FILES.get('file_upload'):
        file = request.FILES['file_upload']
        machine_type = request.POST.get('machine_type')
        
        # Configuration
        config = {
            'john_thomson': {'model': BoilerOperationLog, 'prefix': 'jt'},
            'chengchen': {'model': ChengchenLog, 'prefix': 'ch'},
            'takuma': {'model': TakumaLog, 'prefix': 'tk'},
            'yoshimine': {'model': YoshimineLog, 'prefix': 'yos'},
            'banpong1': {'model': Banpong1Log, 'prefix': 'bp1'},
            'banpong2': {'model': Banpong2Log, 'prefix': 'bp2'},
        }
        
        selected_config = config.get(machine_type)
        if not selected_config:
            messages.error(request, 'Invalid machine type selected')
            return redirect('operation_dashboard')

        try:
            # 1. READ FILE LOGIC
            df = None
            def is_valid_header(dataframe):
                # ตรวจสอบคอลัมน์สำคัญ (Case Insensitive)
                check_cols = ['Main Steam Flow', 'Steam Flow', 'Pressure', 'Temp', 'วันที่', 'Date']
                cols_upper = [str(c).upper().strip() for c in dataframe.columns]
                return any(any(k.upper() in c for k in check_cols) for c in cols_upper)

            # กำหนดค่าที่ควรอ่านเป็น NaN
            na_values = ['-', 'NaN', 'nan', '', ' ', 'NaT', 'None']

            if file.name.endswith('.csv'):
                encodings = ['utf-8-sig', 'utf-8', 'cp874', 'tis-620']
                for encoding in encodings:
                    try:
                        file.seek(0)
                        # Try reading header at row 0, 1, 2
                        for i in range(3):
                            try:
                                temp_df = pd.read_csv(file, header=i, encoding=encoding, na_values=na_values)
                                if is_valid_header(temp_df):
                                    df = temp_df
                                    break
                            except: pass
                            file.seek(0)
                        if df is not None: break
                    except UnicodeDecodeError: continue
            else:
                # Excel
                for i in range(3):
                    try:
                        file.seek(0)
                        temp_df = pd.read_excel(file, header=i, na_values=na_values)
                        if is_valid_header(temp_df):
                            df = temp_df
                            break
                    except Exception: pass
            
            if df is None:
                raise Exception("ไม่สามารถอ่านไฟล์ได้ กรุณาตรวจสอบ Header (Date, Time, Steam Flow)")

            # 2. CLEAN DATA
            df.columns = df.columns.str.strip() 
            # แทนค่า NaN/NaT เป็น None
            df = df.where(pd.notnull(df), None)
            
            model_class = selected_config['model']
            prefix = selected_config['prefix']
            
            # 3. MAPPING LOGIC
            col_to_field_map = {}
            model_fields = model_class._meta.get_fields()
            
            def normalize_name(name):
                if not name: return ""
                name = str(name).lower()
                name = name.replace('.', '').replace('/', '').replace('#', '').replace(' ', '').replace('_', '').replace('\n', '')
                name = name.replace('pressure', 'press').replace('temperature', 'temp')
                name = name.replace('outlet', 'out').replace('inlet', 'in')
                name = name.replace('flowcontrolvalve', 'valve').replace('controlvalve', 'valve')
                name = name.replace('continuous', '').replace('continous', '')
                return name

            field_lookup = {}
            for field in model_fields:
                if hasattr(field, 'verbose_name') and field.verbose_name:
                    norm_v_name = normalize_name(field.verbose_name)
                    field_lookup[norm_v_name] = field.name
            
            for col in df.columns:
                norm_col = normalize_name(col)
                if norm_col in field_lookup:
                    col_to_field_map[col] = field_lookup[norm_col]
                else:
                    # Specific Mapping
                    if 'steamflow' in norm_col and 'main' in norm_col: col_to_field_map[col] = f'{prefix}_main_steam_flow'
                    elif 'mainsteamtemp' in norm_col: col_to_field_map[col] = f'{prefix}_main_steam_temp'
                    elif 'desuperheatflow' in norm_col: col_to_field_map[col] = f'{prefix}_desuperheat_valve'
                    elif 'blowdownflow' in norm_col and ('continous' in norm_col or 'cbd' in norm_col): col_to_field_map[col] = f'{prefix}_cbd_valve'
                    elif 'blowdownflow' in norm_col: col_to_field_map[col] = f'{prefix}_blowdown_flow' if prefix == 'yos' else f'{prefix}_bd_flow'
                    
                    if 'date' == norm_col or 'วันที่' == norm_col: col_to_field_map[col] = f'{prefix}_date'
                    elif 'time' == norm_col or 'เวลา' == norm_col or 'data' == norm_col: col_to_field_map[col] = f'{prefix}_time'

            # 4. CREATE OBJECTS
            objects_to_create = []
            
            for index, row in df.iterrows():
                # FIX: Skip Control Row (Check value in first few columns)
                try:
                    # ตรวจสอบ 3 คอลัมน์แรก ถ้าเจอเครื่องหมายช่วงค่า ให้ข้าม
                    is_control_row = False
                    for c_idx in range(min(5, len(row))):
                        val_str = str(row.iloc[c_idx])
                        if " - " in val_str or "<" in val_str or ">" in val_str:
                            is_control_row = True
                            break
                    if is_control_row: continue
                except: pass

                obj = model_class()
                has_date = False
                has_time = False
                
                # วนลูปจับคู่ข้อมูล
                for excel_col, db_field in col_to_field_map.items():
                    val = row.get(excel_col)
                    
                    # Skip empty values
                    if val is None or pd.isna(val) or str(val).strip() == "" or str(val).strip() == "-":
                        continue

                    # --- Handle Date ---
                    if 'date' in db_field:
                        if isinstance(val, (datetime, pd.Timestamp)):
                             val = val.date()
                             has_date = True
                        elif isinstance(val, str):
                            try:
                                val = val.strip().replace('/', '-').replace('\\', '-')
                                parts = val.split('-')
                                if len(parts) == 3:
                                    y, m, d = 0, 0, 0
                                    # Case: YYYY-MM-DD
                                    if len(parts[0]) == 4: y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
                                    # Case: DD-MM-YYYY
                                    elif len(parts[2]) == 4: d, m, y = int(parts[0]), int(parts[1]), int(parts[2])
                                    
                                    # Convert Buddhist Year
                                    if y > 2400: y -= 543
                                    
                                    # Assign valid date
                                    val = f"{y}-{m:02d}-{d:02d}"
                                    has_date = True
                            except: continue
                    
                    # --- Handle Time ---
                    elif 'time' in db_field:
                        if isinstance(val, str):
                            val = val.replace('.', ':').strip()
                            if ':' in val: has_time = True
                        elif isinstance(val, (datetime, time)):
                            val = val if isinstance(val, time) else val.time()
                            has_time = True
                        
                    # --- Handle Numbers ---
                    else:
                        try:
                            if isinstance(val, str):
                                val = float(val.replace(',', ''))
                            setattr(obj, db_field, val)
                        except: pass
                    
                    # Set Date/Time to object if valid
                    if 'date' in db_field and has_date: setattr(obj, db_field, val)
                    if 'time' in db_field and has_time: setattr(obj, db_field, val)

                # *** CRITICAL FIX: Only save if BOTH Date and Time are present ***
                if has_date and has_time:
                    objects_to_create.append(obj)
            
            if objects_to_create:
                # Set active records based on (date, hour)
                active_map = {}
                for obj in objects_to_create:
                    d = getattr(obj, f'{prefix}_date')
                    t = getattr(obj, f'{prefix}_time')
                    if d and t:
                        active_map[(d, t.hour)] = obj
                
                # Update existing records to is_active=False
                for (d, h) in active_map.keys():
                    model_class.objects.filter(**{
                        f'{prefix}_date': d,
                        f'{prefix}_time__hour': h,
                        'is_active': True
                    }).update(is_active=False)
                
                # Handle active state within the imported file itself
                for obj in objects_to_create:
                    d = getattr(obj, f'{prefix}_date')
                    t = getattr(obj, f'{prefix}_time')
                    if d and t and active_map.get((d, t.hour)) is obj:
                        obj.is_active = True
                    else:
                        obj.is_active = False

                model_class.objects.bulk_create(objects_to_create)
                messages.success(request, f'Import สำเร็จ: {len(objects_to_create)} รายการ ({machine_type})')
            else:
                messages.warning(request, f'ไม่พบข้อมูลที่สมบูรณ์ (ต้องมีทั้งวันที่และเวลา) ตรวจสอบไฟล์: {file.name}')
                
        except Exception as e:
            messages.error(request, f'Error: {str(e)}')
            
    return redirect('operation_dashboard')

def save_timeseries_log(model_class, form, date_field, time_field):
    instance = form.save(commit=False)
    date_val = getattr(instance, date_field)
    time_val = getattr(instance, time_field)
    
    if date_val and time_val:
        filter_kwargs = {
            date_field: date_val,
            f"{time_field}__hour": time_val.hour,
            'is_active': True
        }
        model_class.objects.filter(**filter_kwargs).update(is_active=False)
        
    instance.is_active = True
    instance.save()
    return instance

@login_required
@module_required('boiler')
def boiler_operation_add(request):
    if request.method == 'POST':
        form = BoilerOperationForm(request.POST)
        if form.is_valid():
            save_timeseries_log(BoilerOperationLog, form, 'jt_date', 'jt_time')
            return redirect('boiler') 
        else:
            print(f"Boiler Form Errors: {form.errors}")
    else:
        form = BoilerOperationForm()

    # Control Values Configuration (Taken from JT.csv Row 2)
    control_values = {
        'jt_steam_flow': "100 - 150",
        'jt_steam_pressure': "17 - 21",
        'jt_o2_gas': "4 - 7",
        'jt_feeder_speed': "0 - 100",
        'jt_damper_fdf': "0 - 100",
        'jt_damper_idf': "0 - 100",
        'jt_amp_oaf': "0 - 150",
        'jt_amp_fdf': "0 - 300",
        'jt_amp_idf': "0 - 350",
        'jt_drum_level': "0 - 100",
        'jt_feed_water_valve': "0 - 100",
        'jt_feed_water_flow': "100 - 150",
        'jt_deaerator_level': "50 - 80",
        'jt_deaerator_valve': "0 - 100",
        'jt_ph_boiler': "9.5 - 11.5",
        'jt_tds_boiler': "< 2500",
        'jt_temp_steam': "240 - 280",
        'jt_temp_deaerator': "102 - 105",
        'jt_temp_feed_water_eco': "130 - 180",
        'jt_temp_air_out_ah': "130 - 170",
        'jt_temp_gas_in_ah': "220 - 270",
        'jt_temp_gas_in_eco': "280 - 350",
        'jt_temp_gas_stack': "< 180",
        'jt_press_furnace': "-5 - 0",
        'jt_press_gas_out_ah': "-50 - -30",
        'jt_press_gas_out_eco': "-25 - -15",
        'jt_press_gas_out_dc': "-60 - -40",
        'jt_inlet_wet_scrubber': "-80 - -50",
        'jt_outlet_wet_scrubber': "-100 - -80",
        'jt_inlet_stack': "-120 - -100",
        'jt_sum_steam': "-",
        'jt_sum_feed_water': "-",
        'jt_cem_so2': "< 60",
        'jt_cem_no2': "< 200",
        'jt_cem_nox': "< 200",
        'jt_cem_co': "-",
        'jt_cem_dust': "< 120",
        'jt_cem_o2': "-",
    }

    # Grouping Fields
    field_groups = {
        'steam_combustion': [],
        'water_drum': [],
        'air_gas': [],
        'chemistry': [],
        'emissions': [],
        'others': []
    }

    for field in form:
        field.control_val = control_values.get(field.name)
        
        name = field.name
        if name in ['jt_date', 'jt_time']: continue
        
        if 'steam' in name or 'o2' in name or 'feeder' in name or 'amp' in name:
            field_groups['steam_combustion'].append(field)
        elif 'water' in name or 'drum' in name or 'deaerator' in name:
            field_groups['water_drum'].append(field)
        elif 'gas' in name or 'air' in name or 'press' in name or 'stack' in name or 'scrubber' in name:
            field_groups['air_gas'].append(field)
        elif 'ph' in name or 'tds' in name:
            field_groups['chemistry'].append(field)
        elif 'cem' in name:
            field_groups['emissions'].append(field)
        else:
            field_groups['others'].append(field)

    return render(request, 'myapp/boiler_operation_form.html', {
        'form': form,
        'field_groups': field_groups
    })

@login_required
@module_required('boiler')
def yoshimine_operation_add(request):
    if request.method == 'POST':
        form = YoshimineForm(request.POST)
        if form.is_valid():
            save_timeseries_log(YoshimineLog, form, 'yos_date', 'yos_time')
            return redirect('boiler')
        else:
            print(f"Yoshimine Form Errors: {form.errors}")
    else:
        form = YoshimineForm()
    
    # Control Values Configuration
    control_values = {
        'yos_main_steam_flow': "0 - 150",
        'yos_main_steam_pressure': "40 - 43",
        'yos_main_steam_temp': "450 - 470",
        'yos_desuperheat_valve': "0 - 100",
        'yos_desuperheat_in_temp': "105 - 130",
        'yos_desuperheat_out_temp': "105 - 130",
        'yos_drum_level': "0 - 100",
        'yos_drum_pressure': "43 - 48",
        'yos_feed_water_flow': "0 - 150",
        'yos_feed_water_pressure': "50 - 65",
        'yos_feed_water_in_temp': "105 - 110",
        'yos_eco_out_temp': "180 - 230",
        'yos_blowdown_flow': "0 - 5",
        'yos_cbd_valve': "0 - 100",
        'yos_ins_air_pressure': "0 - 50",
        'yos_main_feeder': "0 - 100",
        'yos_bd_ah1_in_temp': "< 200",
        'yos_bd_ah1_in_press': "0 - 10",
        'yos_bd_ah1_out_temp': "< 180",
        'yos_ah1_air_out_press': "0 - 300",
        'yos_ah1_air_out_temp': "130 - 160",
        'yos_ah2_air_out_temp': "150 - 180",
        'yos_sh_out_gas_temp': "< 800",
        'yos_under_grate_press': "0 - 150",
        'yos_furnace_pressure': "-5 - 0",
        'yos_gas_exit_temp': "< 180",
        'yos_gas_exit_press': "-40 - -20",
        'yos_eco_out_gas_temp': "< 350",
        'yos_eco_out_gas_press': "-15 - -5",
        'yos_ah2_gas_out_temp': "< 250",
        'yos_ah2_gas_out_press': "-25 - -15",
        'yos_dc_gas_out_temp': "< 200",
        'yos_dc_gas_out_press': "-50 - -30",
        'yos_esp_gas_out_press': "-60 - -40",
        'yos_ah1_gas_out_press': "-40 - -20",
        'yos_sf_damper': "0 - 100",
        'yos_sf_air_press': "0 - 1000",
        'yos_fdf2_air_press': "0 - 400",
        'yos_under_gate_damper': "0 - 100",
        'yos_idf_damper': "0 - 100",
        'yos_esp_c1_volt': "40 - 60",
        'yos_esp_c1_curr': "200 - 800",
        'yos_esp_c2_volt': "40 - 60",
        'yos_esp_c2_curr': "200 - 800",
        'yos_steam_sum': "-",
        'yos_feed_water_sum': "-",
        'yos_cem_so2': "< 60",
        'yos_cem_no2': "< 200",
        'yos_cem_nox': "< 200",
        'yos_cem_co': "-",
        'yos_cem_dust': "< 120",
        'yos_cem_o2': "-",
        'yos_steam_transform_level': "0 - 100",
        'yos_steam_transform_valve': "0 - 100",
        'yos_condensate_tank_level': "0 - 100",
        'yos_header_temp': "< 450",
        'yos_dea_level': "50 - 80",
        'yos_dea_pressure': "0.2 - 0.5",
        'yos_dea_valve': "0 - 100",
        'yos_oxygen': "-",
    }

    # Prepare field groups for template
    steam_water_fields = []
    air_gas_fields = []
    other_fields = []

    for field in form:
        # ** FIX: Attach control value directly to field object **
        field.control_val = control_values.get(field.name)

        if field.name in ['yos_date', 'yos_time']:
            continue
        
        name = field.name.lower()
        is_steam_water = 'steam' in name or 'water' in name or 'drum' in name
        
        # Note: logic: ('temp' in name and 'steam' not in name)
        is_air_gas = 'air' in name or 'gas' in name or ('temp' in name and 'steam' not in name)

        if is_steam_water:
            steam_water_fields.append(field)
        elif is_air_gas:
            air_gas_fields.append(field)
        else:
            other_fields.append(field)

    return render(request, 'myapp/yoshimine_form.html', {
        'form': form,
        # 'control_values': control_values, # No longer needed in context
        'steam_water_fields': steam_water_fields,
        'air_gas_fields': air_gas_fields,
        'other_fields': other_fields,
    })

@login_required
@module_required('boiler')
def banpong1_operation_add(request):
    if request.method == 'POST':
        form = Banpong1Form(request.POST)
        if form.is_valid():
            save_timeseries_log(Banpong1Log, form, 'bp1_date', 'bp1_time')
            return redirect('boiler')
        else:
            print(f"Banpong1 Form Errors: {form.errors}")
    else:
        form = Banpong1Form()

    # Control Values (Row 2 from CSV)
    control_values = {
        'bp1_main_steam_flow': "< 150",
        'bp1_main_steam_pressure': "40 - 43",
        'bp1_main_steam_temp': "450 - 470",
        'bp1_desuperheat_valve': "< 99.5%",
        'bp1_desuperheat_in_temp': "390 - 450",
        'bp1_desuperheat_out_temp': "450 - 500",
        'bp1_drum_level': "100 - 200",
        'bp1_drum_pressure': "42 - 45",
        'bp1_feed_water_flow': "< 180",
        'bp1_feed_water_pressure': "61 - 66.5",
        'bp1_feed_water_in_temp': "50 - 110",
        'bp1_eco_out_temp': "150 - 200",
        'bp1_eco_out_pressure': "42 - 50",
        'bp1_bd_flow': "< 4",
        'bp1_cbd_valve': "< 99.5%",
        'bp1_ins_air_pressure': "> 7",
        'bp1_main_feeder': "16 - 100",
        'bp1_bd_ah1_in_temp': "-  C", # Placeholder
        'bp1_bd_ah1_in_press': "250 - 400",
        'bp1_bd_ah1_out_temp': "40 - 150",
        'bp1_bd_ah1_out_press': "0 - 10",
        'bp1_ah1_air_out_press': "150 - 200",
        'bp1_ah1_air_out_temp': "140 - 165",
        'bp1_ah2_air_out_temp': "140 - 165",
        'bp1_under_grate_air_temp': "< 165",
        'bp1_under_grate_air_press': "< 200",
        'bp1_furnace_pressure': "-5 - 0",
        'bp1_gas_exit_temp': "< 180",
        'bp1_gas_exit_pressure': "-35 - -20",
        'bp1_eco_out_gas_temp': "< 350",
        'bp1_eco_out_gas_press': "-15 - -5",
        'bp1_ah2_gas_out_temp': "< 260",
        'bp1_ah2_gas_out_press': "-25 - -15",
        'bp1_dc_gas_out_temp': "< 200",
        'bp1_dc_gas_out_press': "-35 - -20",
        'bp1_esp_gas_in_temp': "-40 - -25", # CSV Header says Inlet Pressure? but value seems temp range for pressure?
        'bp1_esp_gas_out_temp': "150 - 170",
        'bp1_esp_gas_out_press': "-50 - -30",
        'bp1_ah1_gas_out_temp': "< 200",
        'bp1_ah1_gas_out_press': "-35 - -20",
        'bp1_fdf_damper': "0 - 100",
        'bp1_faf_damper': "0 - 100",
        'bp1_faf_air_press': "< 1000",
        'bp1_fdf2_damper': "0 - 100",
        'bp1_fdf2_air_press': "< 400",
        'bp1_under_gate_damper': "0 - 100",
        'bp1_idf_damper': "0 - 100",
        'bp1_esp_c1_volt': "40 - 60",
        'bp1_esp_c1_curr': "200 - 800",
        'bp1_esp_c2_volt': "40 - 60",
        'bp1_esp_c2_curr': "200 - 800",
        'bp1_esp_c3_volt': "40 - 60",
        'bp1_esp_c3_curr': "200 - 800",
        'bp1_steam_sum': "-",
        'bp1_feed_water_sum': "-",
        'bp1_blowdown_sum': "-",
        'bp1_cem_so2': "< 60",
        'bp1_cem_no2': "< 200",
        'bp1_cem_nox': "< 200",
        'bp1_cem_co': "-",
        'bp1_cem_tsp': "< 120",
        'bp1_cem_o2': "-",
    }

    # Grouping Fields
    steam_water = []
    air_gas = []
    dampers_fans = []
    esp_system = []
    emissions = []
    others = []

    for field in form:
        field.control_val = control_values.get(field.name)
        
        name = field.name
        if name in ['bp1_date', 'bp1_time']: continue
        
        if 'steam' in name or 'water' in name or 'drum' in name or 'eco' in name or 'blowdown' in name or 'cbd' in name or 'desuperheat' in name:
            steam_water.append(field)
        elif 'air' in name or 'gas' in name or 'furnace' in name or 'press' in name or 'temp' in name:
            if 'esp' not in name:
                air_gas.append(field)
            else:
                esp_system.append(field)
        elif 'damper' in name or 'feeder' in name:
            dampers_fans.append(field)
        elif 'esp' in name:
            esp_system.append(field)
        elif 'cem' in name:
            emissions.append(field)
        else:
            others.append(field)

    return render(request, 'myapp/banpong1_form.html', {
        'form': form,
        'steam_water': steam_water,
        'air_gas': air_gas,
        'dampers_fans': dampers_fans,
        'esp_system': esp_system,
        'emissions': emissions,
        'others': others,
    })

@login_required
@module_required('boiler')
def chengchen_operation_add(request):
    if request.method == 'POST':
        form = ChengchenForm(request.POST)
        if form.is_valid():
            save_timeseries_log(ChengchenLog, form, 'ch_date', 'ch_time')
            return redirect('boiler')
        else:
            print(f"Chengchen Form Errors: {form.errors}")
    else:
        form = ChengchenForm()
    
    # Control Values (Row 2 from CSV)
    control_values = {
        'ch_steam_flow': "40 - 70",
        'ch_steam_pressure': "18 - 22",
        'ch_o2_percent': "3.5 - 6",
        'ch_feeder_control': "%", # No specific range in CSV, just unit
        'ch_fdf_damper': "%",
        'ch_idf_damper': "%",
        'ch_fdf_amp': "< 241",
        'ch_saf_amp_left': "< 86",
        'ch_saf_amp_right': "< 86",
        'ch_idf_amp': "< 131",
        'ch_drum_level': "40 - 60",
        'ch_feed_water_valve': "%",
        'ch_feed_water_flow': "40 - 75",
        'ch_ph_water': "9.5 - 11.5",
        'ch_tds_water': "< 2500",
        'ch_steam_temp': "360 - 410",
        'ch_dea_temp': "102 - 105",
        'ch_eco_out_temp': "140 - 190",
        'ch_air_heater_out_temp': "150 - 180",
        'ch_gas_furnace_ah_temp': "280 - 350",
        'ch_gas_in_eco_temp': "350 - 450",
        'ch_stack_temp': "< 180",
        'ch_furnace_pressure': "-5 - 0",
        'ch_gas_out_eco_pressure': "-30 - -10",
        'ch_gas_out_dc_pressure': "-60 - -30",
        'ch_inlet_wet_scrubber_press': "-100 - -60",
        'ch_outlet_wet_scrubber_press': "-120 - -80",
        'ch_inlet_stack_press': "-130 - -100",
    }

    # Grouping Fields
    field_groups = {
        'steam_combustion': [],
        'control_fans': [],
        'water_drum': [],
        'temperature': [],
        'pressure_draft': [],
        'others': []
    }

    for field in form:
        field.control_val = control_values.get(field.name)
        
        name = field.name
        if name in ['ch_date', 'ch_time']: continue
        
        if 'steam' in name or 'o2' in name:
            field_groups['steam_combustion'].append(field)
        elif 'feeder' in name or 'damper' in name or 'amp' in name:
            field_groups['control_fans'].append(field)
        elif 'water' in name or 'drum' in name or 'dea_level' in name or 'ph' in name or 'tds' in name:
            field_groups['water_drum'].append(field)
        elif 'temp' in name:
            field_groups['temperature'].append(field)
        elif 'pressure' in name and 'steam' not in name:
             field_groups['pressure_draft'].append(field)
        else:
            field_groups['others'].append(field)

    return render(request, 'myapp/chengchen_form.html', {
        'form': form,
        'field_groups': field_groups
    })

@login_required
@module_required('boiler')
def takuma_operation_add(request):
    if request.method == 'POST':
        form = TakumaForm(request.POST)
        if form.is_valid():
            save_timeseries_log(TakumaLog, form, 'tk_date', 'tk_time')
            return redirect('boiler')
        else:
            print(f"Takuma Form Errors: {form.errors}")
    else:
        form = TakumaForm()
    
    # Control Values (Row 2 from CSV)
    control_values = {
        'tk_steam_flow': "40 - 70",
        'tk_steam_pressure': "18 - 22",
        'tk_o2_percent': "3.5 - 6",
        'tk_feeder_control': "%", # No specific range
        'tk_fdf_damper': "%",
        'tk_idf_damper': "%",
        'tk_fdf_amp': "< 241",
        'tk_saf_amp_left': "< 86",
        'tk_saf_amp_right': "< 86",
        'tk_idf_amp': "< 131",
        'tk_drum_level': "30 - 75",
        'tk_feed_water_valve': "%",
        'tk_feed_water_flow': "T/H",
        'tk_ph_water': "10.5 - 11.5",
        'tk_tds_water': "< 3000",
        'tk_steam_temp': "350 +/- 20",
        'tk_dea_temp': "95 - 105",
        'tk_eco_out_temp': "< 190", # Not in CSV but common
        'tk_air_heater_out_temp': "150 - 190",
        'tk_gas_furnace_ah_temp': "280 - 360",
        'tk_gas_in_eco_temp': "350 - 450", # Not in CSV
        'tk_stack_temp': "< 180",
        'tk_furnace_pressure': "-5 - 0",
        'tk_gas_out_eco_pressure': "-30 - -10", # Not in CSV
        'tk_gas_out_dc_pressure': "-60 - -30",
        'tk_inlet_wet_scrubber_press': "-100 - -60",
        'tk_outlet_wet_scrubber_press': "-120 - -80",
        'tk_inlet_stack_press': "-130 - -100",
    }

    # Grouping Fields
    field_groups = {
        'steam_combustion': [],
        'control_fans': [],
        'water_drum': [],
        'temperature': [],
        'pressure_draft': [],
        'others': []
    }

    for field in form:
        field.control_val = control_values.get(field.name)
        
        name = field.name
        if name in ['tk_date', 'tk_time']: continue
        
        if 'steam' in name or 'o2' in name:
            field_groups['steam_combustion'].append(field)
        elif 'feeder' in name or 'damper' in name or 'amp' in name:
            field_groups['control_fans'].append(field)
        elif 'water' in name or 'drum' in name or 'dea_level' in name or 'ph' in name or 'tds' in name:
            field_groups['water_drum'].append(field)
        elif 'temp' in name:
            field_groups['temperature'].append(field)
        elif 'pressure' in name and 'steam' not in name:
             field_groups['pressure_draft'].append(field)
        else:
            field_groups['others'].append(field)

    return render(request, 'myapp/takuma_form.html', {
        'form': form,
        'field_groups': field_groups
    })

@login_required
@module_required('boiler')
def banpong2_operation_add(request):
    if request.method == 'POST':
        form = Banpong2Form(request.POST)
        if form.is_valid():
            save_timeseries_log(Banpong2Log, form, 'bp2_date', 'bp2_time')
            return redirect('boiler')
    else:
        form = Banpong2Form()
    return render(request, 'myapp/banpong2_form.html', {'form': form})

@login_required
def boiler(request):
    from datetime import date as date_cls

    # 1. Date range from query params
    days_param = request.GET.get('days', '7')
    start_str = request.GET.get('start', '')
    end_str = request.GET.get('end', '')
    today = timezone.localdate()

    is_custom = bool(start_str and end_str)
    if is_custom:
        try:
            start_date = date_cls.fromisoformat(start_str)
            end_date = date_cls.fromisoformat(end_str)
        except ValueError:
            start_date = today - timedelta(days=6)
            end_date = today
            is_custom = False
    else:
        try:
            days = int(days_param)
        except ValueError:
            days = 7
        end_date = today
        start_date = today - timedelta(days=days - 1)

    # 2. Latest KPI in period
    latest_kpi = BoilerDailyKPI.objects.filter(date__lte=end_date).order_by('-date').first()

    # 3. History for charts + stats
    history_qs = list(BoilerDailyKPI.objects.filter(
        date__gte=start_date, date__lte=end_date
    ).order_by('date'))

    # 4. Scorecard stats
    def _stats(qs, field, threshold):
        vals = [getattr(r, field) for r in qs if getattr(r, field) is not None]
        if not vals:
            return {'avg': None, 'max': None, 'min': None, 'days_ok': 0, 'days_total': 0}
        days_ok = sum(1 for v in vals if v <= threshold)
        return {
            'avg': round(sum(vals) / len(vals), 3),
            'max': round(max(vals), 3),
            'min': round(min(vals), 3),
            'days_ok': days_ok,
            'days_total': len(vals),
        }

    scorecard = {
        'downtime_a':   _stats(history_qs, 'downtime_a', 1.01),
        'downtime_b':   _stats(history_qs, 'downtime_b', 1.01),
        'downtime_melt':_stats(history_qs, 'downtime_sugar_melt', 0.70),
        'reduced_a':    _stats(history_qs, 'reduced_cap_a', 1.02),
        'reduced_b':    _stats(history_qs, 'reduced_cap_b', 1.02),
    }

    # 5. Trend: compare avg of current vs previous period
    period_days = (end_date - start_date).days + 1
    prev_end = start_date - timedelta(days=1)
    prev_start = prev_end - timedelta(days=period_days - 1)
    prev_qs = list(BoilerDailyKPI.objects.filter(date__gte=prev_start, date__lte=prev_end))

    def _avg(qs, field):
        vals = [getattr(r, field) for r in qs if getattr(r, field) is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    kpi_fields = ['downtime_a', 'downtime_b', 'downtime_sugar_melt', 'reduced_cap_a', 'reduced_cap_b']
    trend = {}
    for f in kpi_fields:
        curr = _avg(history_qs, f)
        prev = _avg(prev_qs, f)
        if curr is not None and prev is not None:
            delta = round(curr - prev, 3)
            trend[f] = {'delta': abs(delta), 'direction': 'up' if delta > 0 else ('down' if delta < 0 else 'flat')}
        else:
            trend[f] = {'delta': None, 'direction': 'flat'}

    # 6. Alert history: records that exceeded threshold
    thresholds = {
        'downtime_a': (1.01, 'Downtime A'),
        'downtime_b': (1.01, 'Downtime B'),
        'downtime_sugar_melt': (0.70, 'Downtime ละลาย'),
        'reduced_cap_a': (1.02, 'ลดกำลัง A'),
        'reduced_cap_b': (1.02, 'ลดกำลัง B'),
    }
    alert_records = []
    for rec in history_qs:
        for field, (threshold, label) in thresholds.items():
            val = getattr(rec, field)
            if val is not None and val > threshold:
                alert_records.append({
                    'date': rec.date.strftime('%d/%m/%Y'),
                    'kpi': label,
                    'value': round(val, 3),
                    'target': threshold,
                    'excess': round(val - threshold, 3),
                })
    alert_records.sort(key=lambda x: x['date'], reverse=True)

    # 7. Chart arrays
    dates  = [r.date.strftime('%d/%m') for r in history_qs]
    press_20 = [r.pressure_20bar or 0 for r in history_qs]
    flow_20  = [r.flow_20bar or 0 for r in history_qs]
    press_40 = [r.pressure_40bar or 0 for r in history_qs]
    flow_40  = [r.flow_40bar or 0 for r in history_qs]

    context = {
        'latest_kpi': latest_kpi,
        'scorecard': scorecard,
        'trend': trend,
        'alert_records': alert_records,
        'selected_days': days_param,
        'start_date': start_date.strftime('%Y-%m-%d'),
        'end_date': end_date.strftime('%Y-%m-%d'),
        'is_custom': is_custom,
        'chart_dates':    json.dumps(dates, cls=DjangoJSONEncoder),
        'chart_press_20': json.dumps(press_20, cls=DjangoJSONEncoder),
        'chart_flow_20':  json.dumps(flow_20, cls=DjangoJSONEncoder),
        'chart_press_40': json.dumps(press_40, cls=DjangoJSONEncoder),
        'chart_flow_40':  json.dumps(flow_40, cls=DjangoJSONEncoder),
    }
    return render(request, 'myapp/boiler.html', context)


@login_required
def boiler_export_csv(request):
    import csv
    from datetime import date as date_cls
    from django.http import HttpResponse

    days_param = request.GET.get('days', '7')
    start_str = request.GET.get('start', '')
    end_str = request.GET.get('end', '')
    today = timezone.localdate()

    if start_str and end_str:
        try:
            start_date = date_cls.fromisoformat(start_str)
            end_date = date_cls.fromisoformat(end_str)
        except ValueError:
            start_date = today - timedelta(days=6)
            end_date = today
    else:
        try:
            days = int(days_param)
        except ValueError:
            days = 7
        end_date = today
        start_date = today - timedelta(days=days - 1)

    qs = BoilerDailyKPI.objects.filter(date__gte=start_date, date__lte=end_date).order_by('date')
    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = f'attachment; filename="boiler_kpi_{start_date}_{end_date}.csv"'

    writer = csv.writer(response)
    writer.writerow(['Date', 'Downtime A%', 'Downtime B%', 'Downtime Melt%',
                     'Reduced Cap A%', 'Reduced Cap B%',
                     'Pressure 20bar', 'Flow 20bar', 'Pressure 40bar', 'Flow 40bar',
                     'Shredder (T/Day)'])
    for r in qs:
        writer.writerow([r.date, r.downtime_a, r.downtime_b, r.downtime_sugar_melt,
                         r.reduced_cap_a, r.reduced_cap_b,
                         r.pressure_20bar, r.flow_20bar, r.pressure_40bar, r.flow_40bar,
                         r.shredder_consumption])
    return response

@login_required
@module_required('boiler')
def boiler_kpi_form(request):
    if request.method == 'POST':
        form = BoilerDailyKPIForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "บันทึกข้อมูล KPI เรียบร้อยแล้ว")
            return redirect('boiler')
        else:
            messages.error(request, "เกิดข้อผิดพลาด กรุณาตรวจสอบข้อมูล")
            print(form.errors) # ปริ้น Error ออกมาดูใน Terminal ถ้าบันทึกไม่ได้
    else:
        form = BoilerDailyKPIForm()
    
    return render(request, 'myapp/boiler_kpi_form.html', {'form': form})


def _auto_link_equipment(log):
    if log.equipment_fk_id:
        return
    key = (log.machine or '').strip().lower()
    if not key:
        return
    eq = (Equipment.objects.filter(equipment_id__iexact=key).first() or
          Equipment.objects.filter(name__iexact=key).first() or
          Equipment.objects.filter(name__icontains=key).first())
    if eq:
        log.equipment_fk = eq


@login_required
def maintenance_dashboard(request):
    logs = MaintenanceLog.objects.all().order_by('-date')
    logs_data = []
    for log in logs:
        logs_data.append({
            'id': log.id,
            'date': log.date.strftime('%d/%m/%Y') if log.date else "-",
            'machine': log.machine,
            'dept': log.dept,
            'problem': log.problem,
            'cause': log.cause or "-",
            'solution': log.solution or "-",
            'downtimeStop': log.downtime_stop or 0,
            'downtimeReduced': log.downtime_reduced or 0,
            'downtimeNonStop': log.downtime_non_stop or 0,
            'downtimeDissolve': log.downtime_dissolve or 0,
            'category': log.category,
            'isLeak': log.is_leak,
            'sparePart': log.spare_part,
            'qty': log.qty,
            'reporter': log.reporter,
            'resolver': log.resolver,
        })

    kpis = KPIMetric.objects.all()
    kpi_data = []
    for k in kpis:
        kpi_data.append({
            'id': k.id,
            'name': k.name,
            'category': k.category,
            'target': k.target,
            'unit': k.unit,
            'weight': k.weight,
            'actual': k.actual,
            'score': k.score,
            'weightedScore': k.weight * k.score
        })

    context = {
        'logs_json': json.dumps(logs_data, cls=DjangoJSONEncoder),
        'kpi_json': json.dumps(kpi_data, cls=DjangoJSONEncoder),
    }
    return render(request, 'myapp/maintenance_dashboard.html', context)


@login_required
def repair_tracking(request):
    """ติดตามงานและสถานะแจ้งซ่อมข้ามเครื่องจักรทั้งหมด — รวม WorkOrder (สถานะ pending/in_progress/completed)
    และ MaintenanceLog (บันทึก RCA) เป็นรายการเดียว เรียงตามวันที่ล่าสุด — หน้านี้แยกจาก /maintenance/ เดิม
    (ซึ่งยังคงเป็น React/Babel SPA เดิมสำหรับ KPI/CSV import ตามเดิม ไม่เกี่ยวข้องกัน)"""
    search_query = request.GET.get('q', '').strip()
    equipment_filter = request.GET.get('equipment', '').strip()
    status_filter = request.GET.get('status', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()

    wo_qs = WorkOrder.objects.select_related('equipment').all()
    log_qs = MaintenanceLog.objects.select_related('equipment_fk').all()

    if equipment_filter:
        wo_qs = wo_qs.filter(equipment__equipment_id=equipment_filter)
        log_qs = log_qs.filter(equipment_fk__equipment_id=equipment_filter)
    if date_from:
        wo_qs = wo_qs.filter(report_date__gte=date_from)
        log_qs = log_qs.filter(date__gte=date_from)
    if date_to:
        wo_qs = wo_qs.filter(report_date__lte=date_to)
        log_qs = log_qs.filter(date__lte=date_to)
    if search_query:
        wo_qs = wo_qs.filter(
            Q(wo_no__icontains=search_query) | Q(problem_title__icontains=search_query) |
            Q(description__icontains=search_query) | Q(reporter__icontains=search_query) |
            Q(mechanic__icontains=search_query) | Q(equipment__name__icontains=search_query) |
            Q(equipment__equipment_id__icontains=search_query)
        )
        log_qs = log_qs.filter(
            Q(machine__icontains=search_query) | Q(problem__icontains=search_query) |
            Q(solution__icontains=search_query) | Q(reporter__icontains=search_query) |
            Q(resolver__icontains=search_query)
        )
    if status_filter in ('pending', 'in_progress', 'completed'):
        log_qs = log_qs.none()
        wo_qs = wo_qs.filter(status=status_filter)
    elif status_filter == 'logged':
        wo_qs = wo_qs.none()

    items = []
    for wo in wo_qs:
        items.append({
            'source': 'work_order', 'id': wo.id, 'date': wo.report_date,
            'equipment_id': wo.equipment.equipment_id, 'equipment_name': wo.equipment.name,
            'code': wo.wo_no, 'title': wo.problem_title, 'detail': wo.description,
            'status': wo.status, 'status_label': wo.get_status_display(),
            'reporter': wo.reporter, 'resolver': wo.mechanic, 'obj': wo,
        })
    for log in log_qs:
        items.append({
            'source': 'maintenance_log', 'id': log.id, 'date': log.date,
            'equipment_id': log.equipment_fk.equipment_id if log.equipment_fk else None,
            'equipment_name': log.equipment_fk.name if log.equipment_fk else log.machine,
            'code': None, 'title': log.problem, 'detail': log.solution,
            'status': 'stopped' if log.downtime_stop else 'logged',
            'status_label': f"หยุด {log.downtime_stop:.1f} ชม." if log.downtime_stop else "บันทึก RCA",
            'reporter': log.reporter, 'resolver': log.resolver, 'obj': log,
        })
    items.sort(key=lambda i: i['date'] or date.min, reverse=True)

    paginator = Paginator(items, 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    querystring = request.GET.copy()
    querystring.pop('page', None)
    querystring = querystring.urlencode()

    all_wo = WorkOrder.objects.all()
    overview = {
        'open_wo': all_wo.filter(status__in=['pending', 'in_progress']).count(),
        'pending_wo': all_wo.filter(status='pending').count(),
        'in_progress_wo': all_wo.filter(status='in_progress').count(),
        'completed_wo': all_wo.filter(status='completed').count(),
        'total_logs': MaintenanceLog.objects.count(),
        'total_downtime': round(MaintenanceLog.objects.aggregate(t=Sum('downtime_stop'))['t'] or 0, 1),
        'total_leaks': MaintenanceLog.objects.filter(is_leak=True).count(),
    }

    context = {
        'page_obj': page_obj,
        'querystring': querystring,
        'search_query': search_query,
        'equipment_filter': equipment_filter,
        'status_filter': status_filter,
        'date_from': date_from,
        'date_to': date_to,
        'equipment_choices': Equipment.objects.filter(is_active=True).order_by('equipment_id'),
        'overview': overview,
        'form_wo': WorkOrderForm(),
    }
    return render(request, 'myapp/repair_tracking.html', context)

@login_required
@module_required('maintenance')
def maintenance_log_add(request):
    equipment_choices = Equipment.objects.filter(is_active=True).order_by('equipment_id')
    prefill_eq = request.GET.get('equipment', '')
    next_page = request.GET.get('next', 'maintenance_dashboard')
    if request.method == 'POST':
        form = MaintenanceLogForm(request.POST)
        if form.is_valid():
            log = form.save(commit=False)
            _auto_link_equipment(log)
            log.save()
            if log.equipment_fk:
                log.equipment_fk.update_reliability_metrics()
            posted_next = request.POST.get('next')
            return redirect(posted_next if posted_next in _WORK_ORDER_NEXT_TARGETS else 'maintenance_dashboard')
    else:
        initial = {}
        if prefill_eq:
            eq = Equipment.objects.filter(equipment_id=prefill_eq).first()
            if eq:
                initial['machine'] = eq.name
        form = MaintenanceLogForm(initial=initial)
    return render(request, 'myapp/maintenance_log_form.html', {
        'form': form,
        'equipment_choices': equipment_choices,
        'next': next_page if next_page in _WORK_ORDER_NEXT_TARGETS else 'maintenance_dashboard',
    })

@login_required
@module_required('maintenance')
def maintenance_log_edit(request, log_id):
    log = get_object_or_404(MaintenanceLog, id=log_id)
    equipment_choices = Equipment.objects.filter(is_active=True).order_by('equipment_id')
    next_page = request.GET.get('next', 'maintenance_dashboard')
    if request.method == 'POST':
        form = MaintenanceLogForm(request.POST, instance=log)
        if form.is_valid():
            log = form.save(commit=False)
            _auto_link_equipment(log)
            log.save()
            if log.equipment_fk:
                log.equipment_fk.update_reliability_metrics()
            posted_next = request.POST.get('next')
            return redirect(posted_next if posted_next in _WORK_ORDER_NEXT_TARGETS else 'maintenance_dashboard')
    else:
        form = MaintenanceLogForm(instance=log)
    return render(request, 'myapp/maintenance_log_form.html', {
        'form': form,
        'equipment_choices': equipment_choices,
        'is_edit': True,
        'log_id': log_id,
        'next': next_page if next_page in _WORK_ORDER_NEXT_TARGETS else 'maintenance_dashboard',
    })

@login_required
@module_required('maintenance')
def maintenance_kpi_metric_add(request):
    if request.method == 'POST':
        form = KPIMetricForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('maintenance_dashboard')
    else:
        form = KPIMetricForm()
    return render(request, 'myapp/maintenance_kpi_metric_form.html', {'form': form})

@login_required
@module_required('maintenance')
def maintenance_import_csv(request):
    if request.method == 'POST' and request.FILES.get('file'):
        csv_file = request.FILES['file']
        
        # ตรวจสอบนามสกุลไฟล์
        if not csv_file.name.endswith('.csv'):
            return JsonResponse({'success': False, 'error': 'กรุณาอัปโหลดไฟล์นามสกุล .csv เท่านั้น'})
            
        try:
            # อ่านไฟล์และจัดการภาษาไทย (utf-8-sig เพื่อตัด BOM)
            decoded_file = csv_file.read().decode('utf-8-sig')
            io_string = io.StringIO(decoded_file)
            reader = csv.DictReader(io_string)
            
            headers = reader.fieldnames
            if not headers:
                return JsonResponse({'success': False, 'error': 'ไฟล์ CSV ว่างเปล่าหรือไม่ถูกต้อง'})
                
            success_count = 0
            import_type = 'unknown'

            # -----------------------------------------------------
            # 1. ตรวจสอบว่าเป็นไฟล์ KPI
            # -----------------------------------------------------
            if 'name' in headers or 'หัวข้อ KPI' in headers or 'weight' in headers:
                import_type = 'kpi'
                for row in reader:
                    name_val = row.get('name') or row.get('หัวข้อ KPI')
                    if not name_val:
                        continue # ข้ามแถวที่ไม่มีชื่อ KPI
                        
                    def to_float(val):
                        try: return float(val) if val else 0.0
                        except ValueError: return 0.0
                        
                    def to_int(val):
                        try: return int(float(val)) if val else 0
                        except ValueError: return 0

                    KPIMetric.objects.create(
                        name=name_val.strip(),
                        category=row.get('category') or row.get('หมวดหมู่') or 'General',
                        target=to_float(row.get('target') or row.get('เป้าหมาย')),
                        unit=row.get('unit') or row.get('หน่วย') or '',
                        weight=to_float(row.get('weight') or row.get('น้ำหนัก')),
                        actual=to_float(row.get('actual') or row.get('ผลลัพธ์')),
                        score=to_int(row.get('score') or row.get('คะแนน'))
                    )
                    success_count += 1
            
            # -----------------------------------------------------
            # 2. กรณีที่เป็นไฟล์ งานซ่อมเครื่องจักร (Maintenance Log)
            # -----------------------------------------------------
            else:
                import_type = 'maintenance'
                for row in reader:
                    date_str = row.get('date') or row.get('วันที่')
                    machine_name = row.get('machine') or row.get('ชื่อเครื่องจักร')
                    
                    if not date_str or not machine_name:
                        continue # ข้ามแถวที่ข้อมูลหลักไม่ครบ
                        
                    try:
                        d, m, y = map(int, date_str.split('/'))
                        if y > 2400: y -= 543 # แปลง พ.ศ. เป็น ค.ศ.
                        parsed_date = datetime(y, m, d).date()
                    except Exception:
                        parsed_date = timezone.localdate()
                    
                    def to_float(val):
                        try: return float(val) if val else 0.0
                        except ValueError: return 0.0
                    
                    problem_text = row.get('problem') or row.get('ปัญหาที่เกิด') or '-'
                    cause_text = row.get('cause') or row.get('สาเหตุที่เกิด') or '-'
                    
                    is_leak_val = str(row.get('isLeak') or row.get('รั่วไหล') or '').lower()
                    is_leak = is_leak_val in ['true', '1', 'yes', 'ใช่'] or 'รั่ว' in problem_text or 'รั่ว' in cause_text

                    MaintenanceLog.objects.create(
                        date=parsed_date,
                        machine=machine_name.strip(),
                        dept=row.get('dept') or row.get('แผนก') or 'ไม่ระบุ',
                        problem=problem_text,
                        cause=cause_text,
                        solution=row.get('solution') or row.get('การแก้ไข') or '-',
                        downtime_stop=to_float(row.get('downtimeStop') or row.get('เสียเวลาหยุดหีบ')),
                        downtime_reduced=to_float(row.get('downtimeReduced') or row.get('ลดรอบ')),
                        downtime_non_stop=to_float(row.get('downtimeNonStop') or row.get('เสียเวลาไม่หยุดหีบ')),
                        category=row.get('category') or row.get('หัวข้อ') or 'อื่นๆ',
                        is_leak=is_leak,
                        spare_part=row.get('sparePart') or row.get('อะไหล่ที่เปลี่ยน') or '-',
                        qty=to_float(row.get('qty') or row.get('จำนวน')),
                        reporter=row.get('reporter') or row.get('ผู้แจ้ง') or '-',
                        resolver=row.get('resolver') or row.get('ผู้แก้ไข') or '-'
                    )
                    success_count += 1
                    
            return JsonResponse({'success': True, 'count': success_count, 'type': import_type})
            
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})
            
    return JsonResponse({'success': False, 'error': 'ไม่มีไฟล์ถูกส่งมา'})
    
@login_required
def mill(request):
    # (Same as provided logic)
    today = timezone.localdate()
    # Get latest report that actually has data (cane_weight is not null)
    latest_a = MillReport.objects.filter(line='A', cane_weight__isnull=False).order_by('-date', '-created_at').first()
    sum_cane_a = MillReport.objects.filter(line='A').aggregate(total=Sum('cane_weight'))['total'] or 0
    avg_a = MillReport.objects.filter(line='A').aggregate(
        first_mill_extraction__avg=Avg('first_mill_extraction'),
        reduced_pol_extraction__avg=Avg('reduced_pol_extraction'),
        purity_drop__avg=Avg('purity_drop'),
        imbibition_cane__avg=Avg('imbibition_cane'),
        imbibition_fiber__avg=Avg('imbibition_fiber'),
        bagasse_moisture__avg=Avg('bagasse_moisture'),
        cane_preparation_index__avg=Avg('cane_preparation_index'),
        pol_bagasse__avg=Avg('pol_bagasse'),
        loss_bagasse__avg=Avg('loss_bagasse'),
        ccs__avg=Avg('ccs'),
        trash__avg=Avg('trash')
    )

    latest_b = MillReport.objects.filter(line='B', cane_weight__isnull=False).order_by('-date', '-created_at').first()
    sum_cane_b = MillReport.objects.filter(line='B').aggregate(total=Sum('cane_weight'))['total'] or 0
    avg_b = MillReport.objects.filter(line='B').aggregate(
        first_mill_extraction__avg=Avg('first_mill_extraction'),
        reduced_pol_extraction__avg=Avg('reduced_pol_extraction'),
        purity_drop__avg=Avg('purity_drop'),
        imbibition_cane__avg=Avg('imbibition_cane'),
        imbibition_fiber__avg=Avg('imbibition_fiber'),
        bagasse_moisture__avg=Avg('bagasse_moisture'),
        cane_preparation_index__avg=Avg('cane_preparation_index'),
        pol_bagasse__avg=Avg('pol_bagasse'),
        loss_bagasse__avg=Avg('loss_bagasse'),
        ccs__avg=Avg('ccs'),
        trash__avg=Avg('trash')
    )

    def format_data(report, total_sum_cane, averages):
        if not averages: averages = {}
        if not report:
            if total_sum_cane > 0:
                 return {
                    'meta': {
                        'date': '-',
                        'cane_weight': 0,
                        'sum_cane_weight': total_sum_cane,
                        'target_crushing': 0,
                        
                    },
                    'kpis': {} 
                 }
            return None
            
        return {
            'meta': {
                'date': report.date.strftime('%d/%m/%Y'),
                'cane_weight': report.cane_weight,
                'sum_cane_weight': total_sum_cane,
                'target_crushing': report.target_crushing,
                
            },
            'kpis': {
                1: {'current': report.first_mill_extraction, 'average': averages.get('first_mill_extraction__avg') or 0},
                2: {'current': report.reduced_pol_extraction, 'average': averages.get('reduced_pol_extraction__avg') or 0},
                3: {'current': report.purity_drop, 'average': averages.get('purity_drop__avg') or 0},
                4: {'current': report.imbibition_cane, 'average': averages.get('imbibition_cane__avg') or 0},
                5: {'current': report.imbibition_fiber, 'average': averages.get('imbibition_fiber__avg') or 0},
                6: {'current': report.bagasse_moisture, 'average': averages.get('bagasse_moisture__avg') or 0},
                7: {'current': report.cane_preparation_index, 'average': averages.get('cane_preparation_index__avg') or 0},
                8: {'current': report.pol_bagasse, 'average': averages.get('pol_bagasse__avg') or 0},
                9: {'current': report.loss_bagasse, 'average': averages.get('loss_bagasse__avg') or 0},
                10: {'current': report.ccs, 'average': averages.get('ccs__avg') or 0},
                11: {'current': report.trash, 'average': averages.get('trash__avg') or 0},
            }
        }

    context = {
        'data_a': json.dumps(format_data(latest_a, sum_cane_a, avg_a)),
        'data_b': json.dumps(format_data(latest_b, sum_cane_b, avg_b)),
        'combined_sum': sum_cane_a + sum_cane_b, # Add combined sum
    }
    
    
    return render(request, 'myapp/mill.html', context)

@login_required
def mill_history_api(request):
    try:
        line = request.GET.get('line', 'A')
        start_date_str = request.GET.get('start_date')
        end_date_str = request.GET.get('end_date')

        # Default to last 7 days if no date provided
        if not end_date_str:
            end_date = timezone.localdate()
        else:
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            
        if not start_date_str:
            start_date = end_date - timedelta(days=29) # 30 days total (inclusive)
        else:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()

        if line == 'ALL':
             reports_a = MillReport.objects.filter(line='A', date__range=[start_date, end_date]).values('date', 'cane_weight')
             reports_b = MillReport.objects.filter(line='B', date__range=[start_date, end_date]).values('date', 'cane_weight')
             
             # Convert to dict for easy lookup
             dict_a = {r['date']: r['cane_weight'] or 0 for r in reports_a}
             dict_b = {r['date']: r['cane_weight'] or 0 for r in reports_b}
             
             # Merge dates
             all_dates = sorted(list(set(list(dict_a.keys()) + list(dict_b.keys()))))
             
             data = []
             for d in all_dates:
                 val_a = dict_a.get(d, 0)
                 val_b = dict_b.get(d, 0)
                 data.append({
                     'date': d.strftime('%Y-%m-%d'),
                     'cane_a': val_a,
                     'cane_b': val_b,
                     'total': val_a + val_b
                 })
                 
             return JsonResponse({'status': 'success', 'data': data})

        reports = MillReport.objects.filter(
            line=line,
            date__range=[start_date, end_date]
        ).order_by('date')

        data = []
        for r in reports:
            data.append({
                'date': r.date.strftime('%Y-%m-%d'), ### Format for Chart.js
                'cane_weight': r.cane_weight,
                'kpis': {
                    1: r.first_mill_extraction,
                    2: r.reduced_pol_extraction,
                    3: r.purity_drop,
                    4: r.imbibition_cane,
                    5: r.imbibition_fiber,
                    6: r.bagasse_moisture,
                    7: r.cane_preparation_index,
                    8: r.pol_bagasse,
                    9: r.loss_bagasse,
                    10: r.ccs,
                    11: r.trash,
                }
            })

        return JsonResponse({'status': 'success', 'data': data})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

@login_required
@module_required('mill')
def mill_report(request):
    if request.method == 'POST':
        form = MillReportForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.created_by = request.user
            obj.save()
            return redirect('mill')
        else:
            print("Form errors:", form.errors)
    else:
        form = MillReportForm()
    return render(request, 'myapp/mill_report.html', {'form': form})

# 3. View สำหรับ Import Data
@login_required
@module_required('mill')
def mill_import(request):
    if request.method == 'POST' and request.FILES.get('file'):
        line_selected = request.POST.get('line', 'A')
        uploaded_file = request.FILES['file']
        
        try:
            # 1. ตรวจสอบและอ่านไฟล์ (Auto-detect Encoding & File Type)
            df = None
            detected_encoding = None
            
            if uploaded_file.name.lower().endswith('.csv'):
                # เพิ่ม Encoding ภาษาไทยให้ครบถ้วน
                encodings_to_try = ['utf-8-sig', 'utf-8', 'cp874', 'tis-620', 'iso-8859-11', 'windows-874', 'latin-1']
                
                for encoding in encodings_to_try:
                    try:
                        uploaded_file.seek(0)
                        # ลองอ่าน 10 บรรทัดแรกเพื่อเช็ค Encoding
                        pd.read_csv(uploaded_file, header=None, encoding=encoding, nrows=10)
                        detected_encoding = encoding
                        break 
                    except Exception:
                        continue 
                
                if detected_encoding:
                    # ถ้าเจอ Encoding ที่ถูกต้อง ให้อ่านไฟล์ CSV
                    uploaded_file.seek(0)
                    df = pd.read_csv(uploaded_file, header=None, encoding=detected_encoding)
                else:
                    # Fallback: ถ้าอ่าน CSV ไม่ได้เลย อาจเป็นไฟล์ Excel ที่ตั้งชื่อเป็น .csv
                    try:
                        uploaded_file.seek(0)
                        df = pd.read_excel(uploaded_file, header=None)
                    except Exception:
                        raise Exception("ไม่สามารถอ่านไฟล์ CSV ได้ (Encoding ไม่รองรับ หรือรูปแบบไฟล์ไม่ถูกต้อง)")
            
            else:
                # กรณีไฟล์ Excel (.xlsx, .xls)
                try:
                    df = pd.read_excel(uploaded_file, header=None)
                except Exception as e:
                     raise Exception(f"อ่านไฟล์ Excel ไม่สำเร็จ: {str(e)}")

            # 2. ค้นหาบรรทัด Header (หาคำว่า "Date" หรือ "วันที่")
            header_idx = -1
            if df is not None:
                for i, row in df.iterrows():
                    # Convert row to string, lowercase, and strip whitespace for flexible matching
                    row_values = [str(val).lower().strip() for val in row.values]
                    if any(x in ['date', 'วันที่', 'วัน/เดือน/ปี'] for x in row_values):
                        header_idx = i
                        break
            
            if header_idx == -1:
                messages.error(request, "ไม่พบคอลัมน์ 'Date' หรือ 'วันที่' ในไฟล์")
                return redirect('mill')

            # 3. จัดการ Header และอ่านข้อมูลจริง
            # ตั้งบรรทัดที่หาเจอเป็น Header
            df.columns = df.iloc[header_idx] 
            df = df.iloc[header_idx+1:].reset_index(drop=True)

            # 4. Clean Header (ลบช่องว่างหน้าหลังชื่อคอลัมน์ออก)
            df.columns = df.columns.astype(str).str.strip()
            
            # ลบแถวที่ไม่มีวันที่
            date_col_name = next((col for col in df.columns if str(col).lower().strip() in ['date', 'วันที่', 'วัน/เดือน/ปี']), None)
            if date_col_name:
                df = df.dropna(subset=[date_col_name])
            else:
                messages.error(request, "ไม่พบคอลัมน์วันที่ในการประมวลผล")
                return redirect('mill')

            count = 0
            for index, row in df.iterrows():
                # --- จัดการเรื่องวันที่ ---
                date_val = row.get(date_col_name)
                date_obj = None
                
                if pd.isna(date_val): continue

                if isinstance(date_val, (datetime, pd.Timestamp)):
                    date_obj = date_val.date()
                elif isinstance(date_val, str):
                    date_val = date_val.strip()
                    try:
                        for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%d/%m/%y'):
                            try:
                                date_obj = datetime.strptime(date_val, fmt).date()
                                break
                            except ValueError:
                                pass
                    except:
                        pass
                
                if not date_obj: continue

                # แก้ไขปี พ.ศ. เป็น ค.ศ.
                if date_obj.year > 2400:
                    try:
                        date_obj = date_obj.replace(year=date_obj.year - 543)
                    except ValueError:
                        continue

                # --- Helper Function แปลงตัวเลข ---
                def get_num(col_name_part):
                    col_match = [c for c in df.columns if col_name_part.lower() in c.lower()]
                    if col_match:
                        val = row.get(col_match[0])
                        if isinstance(val, str):
                            val = val.replace(',', '')
                        return pd.to_numeric(val, errors='coerce') or 0
                    return 0

                # --- บันทึกข้อมูลลง Database ---
                mill_obj, created = MillReport.objects.update_or_create(
                    date=date_obj,
                    line=line_selected,
                    defaults={
                        'cane_weight': get_num('น้ำหนักอ้อย'),
                        'target_crushing': get_num('เป้าหีบอ้อย'),

                        'first_mill_extraction': get_num('1st Mill Extraction'),
                        'reduced_pol_extraction': get_num('Reduced Pol Extraction'),

                        'cane_preparation_index': get_num('Cane Preparation Index'),
                        'purity_drop': get_num('Purity Drop'),
                        'bagasse_moisture': get_num('Bagasse Moisture'),
                        'pol_bagasse': get_num('Pol % Bagasse'),

                        'imbibition_cane': get_num('Imbibition % Cane'),
                        'imbibition_fiber': get_num('Imbibition % Fiber'),
                        'loss_bagasse': get_num('Loss in Bagasse'),

                        'ccs': get_num('CCS') if get_num('CCS') else 0,
                        'trash': get_num('Trash') if get_num('Trash') else 0,
                    }
                )
                if created:
                    mill_obj.created_by = request.user
                    mill_obj.save(update_fields=['created_by'])
                else:
                    mill_obj.updated_by = request.user
                    mill_obj.save(update_fields=['updated_by'])
                count += 1
            
            messages.success(request, f"Import ข้อมูลสำเร็จ {count} รายการ (Line {line_selected})")
            return redirect('mill')

        except Exception as e:
            print(f"Error: {e}")
            messages.error(request, f"เกิดข้อผิดพลาด: {str(e)}")
            return redirect('mill')

    return redirect('mill')


# ==========================================
# Lathe (โรงกลึง) — ใบสั่งงานโรงกลึง
# ==========================================

LATHE_PAGE_SIZE = 20
LATHE_IMPORT_MAX_BYTES = 2 * 1024 * 1024
LATHE_IMPORT_MAX_ROWS = 2000
LATHE_EXPORT_FIELDS = [
    'job_no', 'date', 'requester', 'dept', 'tel', 'machine', 'cust_machine', 'topic', 'job_type',
    'priority', 'req_date', 'plan_status', 'plan_reject_reason', 'plan_due_date', 'maker',
    'job_value', 'labor_cost', 'material_cost', 'machine_cost', 'service_cost', 'hours', 'pieces',
    'qc_result', 'qc_note', 'receiver', 'status', 'attachment', 'attachment_name',
]


def _lathe_next_job_no():
    """JOB-YYMM-NNN ตามเดือนปัจจุบัน (เวลาไทย) และไม่ซ้ำกับของเดิม"""
    prefix = f"JOB-{timezone.localdate():%y%m}-"
    count = LatheJob.objects.filter(job_no__startswith=prefix).count() + 1
    while LatheJob.objects.filter(job_no=f"{prefix}{count:03d}").exists():
        count += 1
    return f"{prefix}{count:03d}"


def _lathe_filtered(request):
    jobs = LatheJob.objects.all()
    q = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    machine = request.GET.get('machine', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()
    if q:
        jobs = jobs.filter(Q(job_no__icontains=q) | Q(requester__icontains=q) |
                           Q(topic__icontains=q) | Q(dept__icontains=q))
    if status:
        jobs = jobs.filter(status=status)
    if machine:
        jobs = jobs.filter(machine=machine)
    if date_from:
        jobs = jobs.filter(date__gte=date_from)
    if date_to:
        jobs = jobs.filter(date__lte=date_to)
    return jobs, {'q': q, 'status': status, 'machine': machine, 'date_from': date_from, 'date_to': date_to}


def _lathe_machine_choices():
    """ชื่อเครื่องที่เคยกรอกไว้ (ช่องเครื่องจักรเป็นข้อความอิสระ) ใช้เป็นตัวกรองและคำแนะนำ"""
    return list(LatheJob.objects.exclude(machine__isnull=True).exclude(machine='')
                .order_by('machine').values_list('machine', flat=True).distinct())


class _LatheUploadError(Exception):
    pass


def _lathe_apply_attachment(job, form):
    """อัปโหลดไฟล์แนบใหม่ขึ้น Drive (LAMY/Lathe/<ปี>/<job_no>) หรือล้างไฟล์เดิมถ้าติ๊กลบ
    ล้มเหลว → raise _LatheUploadError ให้ผู้เรียก rollback (ไม่บันทึกใบสั่งงานโดยไม่มีไฟล์)"""
    upload = form.cleaned_data.get('attachment_file')
    if upload:
        year = (job.date or timezone.localdate()).year
        folder_path = f'LAMY/Lathe/{year}/{job.job_no}'
        if upload.size <= GAS_SIZE_LIMIT_BYTES:
            file_id = _upload_to_drive(upload, upload.name, folder_path)
        else:
            file_id = _upload_to_drive_chunked(upload, upload.name, folder_path)
        if not file_id:
            raise _LatheUploadError
        job.attachment = file_id
        job.attachment_name = upload.name[:255]
    elif form.cleaned_data.get('remove_attachment'):
        job.attachment = None
        job.attachment_name = None


@login_required
def lathe_list(request):
    try:
        jobs, filters = _lathe_filtered(request)
    except (ValidationError, ValueError):  # วันที่ใน query string ผิดรูปแบบ
        messages.error(request, 'เงื่อนไขการค้นหาไม่ถูกต้อง (รูปแบบวันที่)')
        return redirect('lathe_list')
    paginator = Paginator(jobs, LATHE_PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get('page'))

    agg = LatheJob.objects.aggregate(hours=Sum('hours'), pieces=Sum('pieces'), cost=Sum('job_value'))
    overview = {
        'hours': agg['hours'] or 0,
        'pieces': agg['pieces'] or 0,
        'cost': agg['cost'] or 0,
    }
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'myapp/lathe_list.html', {
        **_lathe_chart_context(jobs),
        'page_obj': page_obj,
        'overview': overview,
        'filters': filters,
        'querystring': params.urlencode(),
        'status_choices': LATHE_STATUS_CHOICES,
        'machine_choices': _lathe_machine_choices(),
        'total_count': paginator.count,
    })


LATHE_CHART_MAX_BARS = 12  # เกินนี้รวมเป็น "อื่นๆ"


def _lathe_dim_rows(jobs, dim):
    """รวม ชิ้นงาน/ชั่วโมง/มูลค่า ตามมิติที่เลือก → [{'label','pieces','hours','value','jobs'}]"""
    if dim == 'month':
        raw = (jobs.exclude(date__isnull=True).annotate(k=TruncMonth('date')).values('k')
               .annotate(p=Sum('pieces'), h=Sum('hours'), v=Sum('job_value'), n=Count('id')).order_by('k'))
        rows = [{'label': f'{r["k"]:%m/%y}', 'pieces': r['p'], 'hours': r['h'], 'value': r['v'], 'jobs': r['n']} for r in raw]
        return rows[-LATHE_CHART_MAX_BARS:]
    if dim == 'job_type':
        acc = {}
        for jt, p, h, v in jobs.values_list('job_type', 'pieces', 'hours', 'job_value'):
            for t in ([x for x in (jt or '').split(',') if x] or ['ไม่ระบุ']):
                row = acc.setdefault(t, {'label': t, 'pieces': 0, 'hours': 0, 'value': 0, 'jobs': 0})
                row['pieces'] += p or 0
                row['hours'] += h or 0
                row['value'] += v or 0
                row['jobs'] += 1
        rows = list(acc.values())
    else:
        raw = jobs.values(dim).annotate(p=Sum('pieces'), h=Sum('hours'), v=Sum('job_value'), n=Count('id'))
        acc = {}
        for r in raw:  # ค่าว่าง/ช่องว่างล้วนรวมเป็น "ไม่ระบุ"
            label = (r[dim] or '').strip() or 'ไม่ระบุ'
            row = acc.setdefault(label, {'label': label, 'pieces': 0, 'hours': 0, 'value': 0, 'jobs': 0})
            row['pieces'] += r['p'] or 0
            row['hours'] += r['h'] or 0
            row['value'] += r['v'] or 0
            row['jobs'] += r['n']
        rows = list(acc.values())
    rows.sort(key=lambda r: (-float(r['hours']), r['label']))
    if len(rows) > LATHE_CHART_MAX_BARS:
        head, tail = rows[:LATHE_CHART_MAX_BARS - 1], rows[LATHE_CHART_MAX_BARS - 1:]
        head.append({'label': 'อื่นๆ', 'pieces': sum(r['pieces'] for r in tail), 'hours': sum(r['hours'] for r in tail),
                     'value': sum(r['value'] for r in tail), 'jobs': sum(r['jobs'] for r in tail)})
        rows = head
    return rows


LATHE_CHART_DIMENSIONS = [
    ('month', 'เดือน'),
    ('machine', 'เครื่องจักร'),
    ('job_type', 'ประเภทงาน'),
    ('maker', 'ผู้รับผิดชอบ'),
    ('dept', 'แผนกผู้ขอ'),
]


LATHE_RANKING_SIZE = 10


def _lathe_maker_ranking(jobs):
    """จัดอันดับผู้รับผิดชอบ (โรงกลึง) ตามจำนวนชิ้นงานรวม — เสมอกันได้อันดับเท่ากัน"""
    acc = {}
    for r in (jobs.exclude(maker__isnull=True)
              .values('maker').annotate(p=Sum('pieces'), h=Sum('hours'), v=Sum('job_value'), n=Count('id'))):
        name = (r['maker'] or '').strip()
        if not name:
            continue
        row = acc.setdefault(name, {'name': name, 'pieces': 0, 'hours': 0, 'value': 0, 'jobs': 0})
        row['pieces'] += r['p'] or 0
        row['hours'] += r['h'] or 0
        row['value'] += r['v'] or 0
        row['jobs'] += r['n']
    rows = sorted(acc.values(), key=lambda r: (-r['pieces'], -r['hours'], r['name']))
    top = float(rows[0]['pieces']) if rows else 0
    prev_pieces, prev_rank = None, 0
    for i, r in enumerate(rows, start=1):
        r['rank'] = prev_rank if r['pieces'] == prev_pieces else i
        prev_pieces, prev_rank = r['pieces'], r['rank']
        r['percent'] = round(float(r['pieces']) / top * 100) if top else 0
    return rows[:LATHE_RANKING_SIZE]


def _lathe_chart_context(jobs):
    """ข้อมูลกราฟสรุปในหน้า /lathe/ — ใช้ใบสั่งงานที่ผ่านตัวกรองของหน้ารายการ"""
    dims = []
    for key, label in LATHE_CHART_DIMENSIONS:
        rows = _lathe_dim_rows(jobs, key)
        dims.append({
            'key': key, 'label': label,
            'labels': [r['label'] for r in rows],
            'pieces': [float(r['pieces'] or 0) for r in rows],
            'hours': [float(r['hours'] or 0) for r in rows],
            'value': [float(r['value'] or 0) for r in rows],
        })
    status_counts = {row['status']: row['n'] for row in jobs.values('status').annotate(n=Count('id'))}
    status_rows = [{'key': key, 'label': label, 'count': status_counts.get(key, 0)}
                   for key, label in LATHE_STATUS_CHOICES]
    return {'chart_dims': dims, 'status_rows': status_rows, 'maker_ranking': _lathe_maker_ranking(jobs)}


def _lathe_form_context(form, is_edit, job=None):
    return {'form': form, 'is_edit': is_edit, 'job': job, 'machine_suggestions': _lathe_machine_choices()}


@login_required
@module_required('general')
def lathe_add(request):
    if request.method == 'POST':
        form = LatheJobForm(request.POST, request.FILES)
        if form.is_valid():
            job = form.save(commit=False)
            job.updated_by = request.user.username
            try:
                for attempt in range(3):  # กันเลขชนกันเมื่อมีสองคนบันทึกพร้อมกัน
                    job.job_no = _lathe_next_job_no()
                    try:
                        with transaction.atomic():
                            _lathe_apply_attachment(job, form)
                            job.save()
                        break
                    except IntegrityError:
                        if attempt == 2:
                            raise
            except _LatheUploadError:
                form.add_error('attachment_file', 'อัปโหลดไฟล์ไป Google Drive ไม่สำเร็จ ยังไม่ได้บันทึกใบสั่งงาน กรุณาลองใหม่อีกครั้ง')
            else:
                messages.success(request, f'บันทึกใบสั่งงาน {job.job_no} เรียบร้อย')
                return redirect('lathe_list')
        messages.error(request, 'กรุณาตรวจสอบข้อมูลที่กรอก')
    else:
        form = LatheJobForm(initial={'date': timezone.localdate()})
    return render(request, 'myapp/lathe_form.html', _lathe_form_context(form, False))


@login_required
@module_required('general')
def lathe_edit(request, job_id):
    job = get_object_or_404(LatheJob, pk=job_id)
    if request.method == 'POST':
        form = LatheJobForm(request.POST, request.FILES, instance=job)
        if form.is_valid():
            job = form.save(commit=False)
            job.updated_by = request.user.username
            try:
                with transaction.atomic():
                    _lathe_apply_attachment(job, form)
                    job.save()
            except _LatheUploadError:
                form.add_error('attachment_file', 'อัปโหลดไฟล์ไป Google Drive ไม่สำเร็จ ยังไม่ได้บันทึกการแก้ไข กรุณาลองใหม่อีกครั้ง')
                job = LatheJob.objects.get(pk=job_id)  # ไม่ให้ instance ที่แก้ค้างไปโผล่ในหน้าจอ
            else:
                messages.success(request, f'แก้ไขใบสั่งงาน {job.job_no} เรียบร้อย')
                return redirect('lathe_list')
        messages.error(request, 'กรุณาตรวจสอบข้อมูลที่กรอก')
    else:
        form = LatheJobForm(instance=job)
    return render(request, 'myapp/lathe_form.html', _lathe_form_context(form, True, job))


@login_required
@module_required('general')
@require_POST
def lathe_status_update(request, job_id):
    job = get_object_or_404(LatheJob, pk=job_id)
    new_status = request.POST.get('status', '')
    if new_status not in dict(LATHE_STATUS_CHOICES):
        messages.error(request, 'สถานะไม่ถูกต้อง')
    else:
        job.status = new_status
        job.updated_by = request.user.username
        job.save(update_fields=['status', 'updated_by', 'updated_at'])
        messages.success(request, f'เปลี่ยนสถานะ {job.job_no} เป็น "{job.get_status_display()}" แล้ว')
    return redirect(request.POST.get('next') if (request.POST.get('next') or '').startswith('/lathe/') else 'lathe_list')


@login_required
@superuser_required
@require_POST
def lathe_delete(request, job_id):
    job = get_object_or_404(LatheJob, pk=job_id)
    job_no = job.job_no
    job.delete()
    messages.success(request, f'ลบใบสั่งงาน {job_no} แล้ว')
    return redirect('lathe_list')


@login_required
def lathe_print(request, job_id):
    job = get_object_or_404(LatheJob, pk=job_id)
    return render(request, 'myapp/lathe_print.html', {
        'job': job,
        'job_types': job.job_type_list,
        'type_choices': [v for v, _ in LATHE_JOB_TYPE_CHOICES],
        'priority_choices': LATHE_PRIORITY_CHOICES,
    })


def _lathe_export_row(job):
    row = {}
    for f in LATHE_EXPORT_FIELDS:
        value = getattr(job, f)
        if hasattr(value, 'isoformat'):
            value = value.isoformat()
        elif isinstance(value, Decimal):
            value = str(value)
        row[f] = value
    return row


@login_required
def lathe_export(request):
    jobs, _ = _lathe_filtered(request)
    rows = [_lathe_export_row(j) for j in jobs]
    stamp = timezone.localtime(timezone.now()).strftime('%Y%m%d_%H%M')
    if request.GET.get('format') == 'json':
        response = HttpResponse(json.dumps({'jobs': rows}, ensure_ascii=False, indent=2),
                                content_type='application/json; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="lathe_jobs_{stamp}.json"'
        return response
    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = f'attachment; filename="lathe_jobs_{stamp}.csv"'
    response.write('\ufeff')
    writer = csv.DictWriter(response, fieldnames=LATHE_EXPORT_FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return response


def _lathe_import_rows(upload):
    raw = upload.read().decode('utf-8-sig')
    if upload.name.lower().endswith('.json'):
        payload = json.loads(raw)
        if isinstance(payload, dict):
            payload = next((v for v in payload.values() if isinstance(v, list)), [])
        return [r for r in payload if isinstance(r, dict)]
    return list(csv.DictReader(io.StringIO(raw)))


@login_required
@module_required('general')
@require_POST
def lathe_import(request):
    upload = request.FILES.get('file')
    if not upload or not upload.name.lower().endswith(('.csv', '.json')):
        messages.error(request, 'กรุณาเลือกไฟล์ .csv หรือ .json')
        return redirect('lathe_list')
    if upload.size > LATHE_IMPORT_MAX_BYTES:
        messages.error(request, 'ไฟล์ใหญ่เกิน 2 MB')
        return redirect('lathe_list')
    try:
        rows = _lathe_import_rows(upload)
    except (UnicodeDecodeError, ValueError, csv.Error):
        messages.error(request, 'อ่านไฟล์ไม่ได้ ตรวจสอบรูปแบบไฟล์ (UTF-8, CSV หรือ JSON)')
        return redirect('lathe_list')
    if len(rows) > LATHE_IMPORT_MAX_ROWS:
        messages.error(request, f'จำนวนแถวเกิน {LATHE_IMPORT_MAX_ROWS} รายการ')
        return redirect('lathe_list')

    created = updated = 0
    errors = []
    with transaction.atomic():
        for idx, row in enumerate(rows, start=2):
            job_no = str(row.get('job_no') or '').strip()
            if not job_no:
                errors.append(f'แถว {idx}: ไม่มีเลขที่ใบงาน')
                continue
            data = {f: ('' if row.get(f) is None else row.get(f)) for f in LATHE_EXPORT_FIELDS}
            jt = data['job_type']
            data['job_type'] = jt if isinstance(jt, list) else [t.strip() for t in str(jt).split(',') if t.strip()]
            instance = LatheJob.objects.filter(job_no=job_no).first()
            form = LatheJobForm(data, instance=instance)
            if not form.is_valid():
                errors.append(f'แถว {idx} ({job_no}): ' + ', '.join(form.errors.keys()))
                continue
            job = form.save(commit=False)
            job.job_no = job_no
            if str(row.get('attachment') or '').strip():  # ไฟล์แนบอัปโหลดผ่านฟอร์มเท่านั้น; นำเข้าได้แค่ ID เดิม
                job.attachment = str(row['attachment']).strip()[:255]
                job.attachment_name = str(row.get('attachment_name') or '').strip()[:255] or None
            job.updated_by = request.user.username
            job.save()
            if instance:
                updated += 1
            else:
                created += 1
    if created or updated:
        messages.success(request, f'นำเข้าสำเร็จ: เพิ่มใหม่ {created} แก้ไข {updated} รายการ')
    if errors:
        messages.error(request, f'ข้ามบางแถว {len(errors)} รายการ — ' + '; '.join(errors[:5]))
    if not (created or updated or errors):
        messages.info(request, 'ไม่พบข้อมูลในไฟล์')
    return redirect('lathe_list')


# ─── View 1: หน้ารายการ + Dashboard ─────────────────────────────────────────
@login_required
def doc_repository(request):
    from django.db.models import Sum, Count

    # ── Filters ──────────────────────────────────────────────
    dept_filter  = request.GET.get('dept', '')
    type_filter  = request.GET.get('type', '')
    year_filter  = request.GET.get('year', '')
    search_query = request.GET.get('q', '').strip()

    docs = RepairDocument.objects.select_related('equipment', 'uploaded_by').all()

    if dept_filter:
        docs = docs.filter(department=dept_filter)
    if type_filter:
        docs = docs.filter(doc_type=type_filter)
    if year_filter:
        docs = docs.filter(budget_year=year_filter)
    if search_query:
        docs = docs.filter(
            models.Q(title__icontains=search_query) |
            models.Q(equipment__equipment_id__icontains=search_query) |
            models.Q(po_number__icontains=search_query)
        )

    # ── KPIs ─────────────────────────────────────────────────
    today        = timezone.localdate()
    all_docs     = RepairDocument.objects.all()
    total_docs   = all_docs.count()
    monthly_docs = all_docs.filter(
        created_at__year=today.year, created_at__month=today.month
    ).count()
    total_budget = all_docs.aggregate(s=Sum('budget_amount'))['s'] or 0

    # นับแยกแผนก (สำหรับ filter badge)
    dept_counts = {}
    for dept, _ in DEPARTMENT_CHOICES_FLAT:
        dept_counts[dept] = all_docs.filter(department=dept).count()

    # ปีงบประมาณที่มีในระบบ (สำหรับ dropdown) — ต้องเป็น string เพื่อเทียบกับ year_filter ที่มาจาก GET
    budget_years = [
        str(y) for y in all_docs.values_list('budget_year', flat=True).distinct().order_by('-budget_year')
    ]

    context = {
        'docs':          docs,
        'equipments':    Equipment.objects.filter(is_active=True).order_by('equipment_id'),
        'form':          RepairDocumentForm(),
        # KPIs
        'total_docs':    total_docs,
        'monthly_docs':  monthly_docs,
        'total_budget':  total_budget,
        # Filter state
        'dept_filter':   dept_filter,
        'type_filter':   type_filter,
        'year_filter':   year_filter,
        'search_query':  search_query,
        'dept_counts':   dept_counts,
        'budget_years':  budget_years,
        # Dept choices for filter tabs
        'dept_choices':  DEPARTMENT_CHOICES_FLAT,
        'doc_count':     docs.count(),
    }
    return render(request, 'myapp/doc_repository.html', context)

# ─── Helper: อัปโหลดไฟล์ไป Google Drive ผ่าน Apps Script ────────────────────

def _upload_to_drive(uploaded_file, filename, folder_path):
    """
    อัปโหลดไฟล์ไป Google Drive ผ่าน Google Apps Script Web App
    ต้องตั้งค่า GAS_WEBAPP_URL ใน .env ก่อน
    คืนค่า file_id หากสำเร็จ หรือ None หากล้มเหลว
    """
    if not os.environ.get('GAS_WEBAPP_URL', ''):
        print('[Drive] GAS_WEBAPP_URL ยังไม่ได้ตั้งค่าใน .env')
        return None

    try:
        file_data = base64.b64encode(uploaded_file.read()).decode('utf-8')
        mime_type = getattr(uploaded_file, 'content_type', 'application/octet-stream')
        result = _send_to_gas({
            'action':     'upload',
            'filename':   filename,
            'mimeType':   mime_type,
            'fileData':   file_data,
            'folderPath': folder_path,
        }, timeout=90)

        if not result:
            print('[Drive] ไม่ได้รับ response จาก GAS')
            return None

        file_id = result.get('fileId') or result.get('id') or result.get('file_id')
        if file_id:
            print(f'[Drive] อัปโหลดสำเร็จ: {file_id}')
            return file_id
        print(f'[Drive] ตอบกลับไม่มี fileId: {result}')
        return None
    except Exception as e:
        print(f'[Drive Error] {type(e).__name__}: {e}')
        return None


# ─── Helper: ส่ง JSON ไป GAS (รองรับ redirect) ───────────────────────────────

def _send_to_gas(payload_dict, timeout=90):
    script_url = os.environ.get('GAS_WEBAPP_URL', '')
    if not script_url:
        return None
    import http.cookiejar
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    )
    payload = json.dumps(payload_dict).encode('utf-8')
    req = urllib.request.Request(
        script_url,
        data=payload,
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode('utf-8')
        return json.loads(raw)
    except Exception as e:
        print(f'[GAS] {type(e).__name__}: {e}')
        return None


# ─── Helper: อัปโหลดไฟล์ใหญ่ผ่าน GAS chunk upload ───────────────────────────

CHUNK_SIZE_BYTES = 20 * 1024 * 1024   # 20 MB raw → ~26 MB base64 (ปลอดภัยใต้ขีด GAS 50 MB)

def _upload_to_drive_chunked(uploaded_file, filename, folder_path):
    """
    ใช้กับไฟล์ที่ใหญ่เกิน GAS single-upload limit (~35 MB)
    GAS จะสร้าง Drive resumable session แล้วรับ chunk ทีละก้อน
    """
    import uuid
    script_url = os.environ.get('GAS_WEBAPP_URL', '')
    if not script_url:
        print('[Drive Chunk] GAS_WEBAPP_URL ยังไม่ได้ตั้งค่าใน .env')
        return None

    upload_id = str(uuid.uuid4())
    file_size  = uploaded_file.size
    mime_type  = getattr(uploaded_file, 'content_type', 'application/octet-stream')

    try:
        # ① สร้าง resumable upload session ใน GAS
        init = _send_to_gas({
            'action':     'init',
            'uploadId':   upload_id,
            'filename':   filename,
            'mimeType':   mime_type,
            'folderPath': folder_path,
            'fileSize':   file_size,
        })
        if not init or init.get('status') != 'ok':
            print(f'[Drive Chunk] init ล้มเหลว: {init}')
            return None

        # ② ส่ง chunk ทีละก้อน
        chunk_start = 0
        while True:
            chunk_data = uploaded_file.read(CHUNK_SIZE_BYTES)
            if not chunk_data:
                break

            is_last = (chunk_start + len(chunk_data) >= file_size)
            result  = _send_to_gas({
                'action':     'chunk',
                'uploadId':   upload_id,
                'chunkStart': chunk_start,
                'chunkData':  base64.b64encode(chunk_data).decode('utf-8'),
                'fileSize':   file_size,
                'mimeType':   mime_type,
                'isLast':     is_last,
            }, timeout=120)

            if result is None:
                print(f'[Drive Chunk] ไม่ได้รับ response ที่ offset {chunk_start}')
                return None

            if result.get('status') == 'done':
                file_id = result.get('fileId')
                print(f'[Drive Chunk] อัปโหลดสำเร็จ: {file_id}')
                return file_id

            if result.get('error'):
                print(f'[Drive Chunk] error: {result["error"]}')
                return None

            chunk_start += len(chunk_data)

        print('[Drive Chunk] สิ้นสุด loop โดยไม่ได้รับ fileId')
        return None

    except Exception as e:
        print(f'[Drive Chunk Error] {type(e).__name__}: {e}')
        return None


# ─── View 2: รับฟอร์มลงทะเบียน + อัปโหลด Drive + แจ้ง LINE ─────────────────
MAX_UPLOAD_BYTES     = 100 * 1024 * 1024  # 100 MB
GAS_SIZE_LIMIT_BYTES =  35 * 1024 * 1024  # 35 MB — เกินนี้ใช้ chunk upload

@login_required
@module_required('docs')
def doc_register(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    form = RepairDocumentForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'status': 'error', 'message': str(form.errors)}, status=400)

    doc = form.save(commit=False)
    doc.uploaded_by = request.user

    # ── ① อัปโหลดไฟล์ไป Google Drive ─────────────────────────
    uploaded_file = request.FILES.get('document_file')
    drive_success = False

    if uploaded_file:
        if uploaded_file.size > MAX_UPLOAD_BYTES:
            return JsonResponse({'status': 'error', 'message': f'ไฟล์ใหญ่เกิน 100 MB ({uploaded_file.size // (1024*1024)} MB)'}, status=400)

        eq_id       = doc.equipment.equipment_id if doc.equipment else 'UNASSIGNED'
        folder_path = f'LAMY/{doc.budget_year}/{eq_id}'

        if uploaded_file.size <= GAS_SIZE_LIMIT_BYTES:
            # ไฟล์ ≤ 35 MB → ใช้ GAS single upload (base64 JSON)
            file_id = _upload_to_drive(uploaded_file, uploaded_file.name, folder_path)
        else:
            # ไฟล์ > 35 MB → แบ่ง chunk ส่งผ่าน GAS resumable session
            print(f'[Drive] ไฟล์ {uploaded_file.size // (1024*1024)} MB เกิน GAS limit → ใช้ chunk upload')
            file_id = _upload_to_drive_chunked(uploaded_file, uploaded_file.name, folder_path)

        if file_id:
            doc.drive_file_id   = file_id
            doc.drive_file_name = uploaded_file.name
            drive_success       = True
        else:
            print(f'[Drive] upload ล้มเหลวสำหรับเอกสาร: {doc.title}')

    # ── ② บันทึกลงฐานข้อมูล ───────────────────────────────────
    doc.save()

    # ── ③ แจ้งเตือน LINE Notify ───────────────────────────────
    uploader_name = request.user.get_full_name() or request.user.username
    eq_display    = doc.equipment.equipment_id if doc.equipment else '—'
    drive_line    = f'\n📎 Drive: https://drive.google.com/file/d/{doc.drive_file_id}/view' if doc.drive_file_id else '\n📎 Drive: ยังไม่ได้อัปโหลด'

    line_message = (
        f'\n'
        f'📄 เอกสารใหม่ลงทะเบียนแล้ว\n'
        f'━━━━━━━━━━━━━━━━━━\n'
        f'📋 ชื่อ: {doc.title}\n'
        f'🔧 เครื่องจักร: {eq_display}\n'
        f'🏭 แผนก: {doc.department}\n'
        f'📝 ประเภท: {doc.get_doc_type_display()}\n'
        f'💰 PO: {doc.po_number or "—"}\n'
        f'👤 บันทึกโดย: {uploader_name}'
        f'{drive_line}'
    )
    _send_line_notify(line_message)

    # ── ④ ตอบกลับ ─────────────────────────────────────────────
    messages.success(request, f'ลงทะเบียนเอกสาร "{doc.title}" เรียบร้อยแล้ว')
    return JsonResponse({
        'status':       'success',
        'doc_id':       doc.id,
        'title':        doc.title,
        'drive_file_id': doc.drive_file_id or '',
        'drive_success': drive_success,
    })



# ─── View 3: ลบเอกสาร (optional) ────────────────────────────────────────────
@login_required
@superuser_required
def doc_delete(request, doc_id):
    doc = RepairDocument.objects.filter(id=doc_id).first()
    if doc:
        title = doc.title
        doc.delete()
        messages.success(request, f'ลบเอกสาร "{title}" เรียบร้อยแล้ว')
    else:
        messages.error(request, 'ไม่พบเอกสารที่ระบุ')
    next_url = request.POST.get('next') or request.GET.get('next')
    if next_url and next_url.startswith('/'):
        return redirect(next_url)
    return redirect('doc_repository')

# ── LINE Bot helpers ──────────────────────────────────────────────────────────

# คำที่ใช้ปลุก bot
_LINE_TRIGGERS = {'lamy', 'LAMY', 'Lamy', 'รามี่'}
# timeout สถานะ "รอคำสั่ง" (วินาที)
_LINE_STATE_TTL = 300


def _reply_line(reply_token, text):
    """ตอบกลับข้อความผ่าน LINE Reply API (ใช้ replyToken จาก webhook event)"""
    token = os.environ.get('LINE_CHANNEL_ACCESS_TOKEN', '')
    if not token or not reply_token:
        return False
    try:
        payload = json.dumps({
            'replyToken': reply_token,
            'messages': [{'type': 'text', 'text': text}],
        }).encode('utf-8')
        req = urllib.request.Request(
            'https://api.line.me/v2/bot/message/reply',
            data=payload,
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {token}',
            },
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            print(f'[LINE Bot] Reply OK: {resp.status}')
            return True
    except Exception as e:
        print(f'[LINE Bot Reply Error] {e}')
        return False


@csrf_exempt
def line_webhook(request):
    """
    Conversation flow:
      1. ผู้ใช้พิมพ์ trigger word (lamy / LAMY / Lamy / รามี่)
         → bot ตอบ "คะ เจ้านาย" และจำ state ไว้ 5 นาที
      2. ผู้ใช้พิมพ์ "ค้นหา <คำ>"
         → bot ค้นหาใน RepairDocument แล้วส่งผลลัพธ์พร้อมลิงก์
    """
    if request.method != 'POST':
        return HttpResponse('OK', status=200)

    try:
        body = json.loads(request.body.decode('utf-8'))
    except Exception:
        return HttpResponse('OK', status=200)

    events = body.get('events', [])
    print(f'[LINE Webhook] รับ {len(events)} event(s)')

    for event in events:
        if event.get('type') != 'message':
            continue
        msg = event.get('message', {})
        if msg.get('type') != 'text':
            continue

        text        = msg.get('text', '').strip()
        reply_token = event.get('replyToken', '')
        source      = event.get('source', {})
        user_id     = source.get('userId', 'unknown')
        chat_id     = source.get('groupId', source.get('roomId', user_id))
        state_key   = f'line_awake_{chat_id}_{user_id}'

        print(f'[LINE Webhook] text="{text}" user={user_id[:8]}... chat={chat_id[:8]}...')

        # ── ขั้นที่ 1: ปลุก bot ──────────────────────────────────
        if text in _LINE_TRIGGERS:
            cache.set(state_key, True, _LINE_STATE_TTL)
            print(f'[LINE Webhook] Bot ตื่นแล้ว state_key={state_key}')
            _reply_line(
                reply_token,
                'คะ เจ้านาย 🙏 พร้อมค้นหาแล้วค่ะ\n'
                'พิมพ์ชื่อ / PO / รหัสเครื่องได้เลย\n'
                'เช่น: PO-001  หรือ  BL-JT-001',
            )
            continue

        # ── ขั้นที่ 2: รับคำสั่งค้นหา ──────────────────────────────
        # รองรับทั้งแบบ "ค้นหา xxx" และแบบพิมพ์ตรงๆ เมื่อ bot ตื่นอยู่
        is_awake = bool(cache.get(state_key))
        has_prefix = text.startswith('ค้นหา')

        if has_prefix and not is_awake:
            _reply_line(reply_token, 'พิมพ์ "lamy" ก่อนเพื่อปลุก bot แล้วค่อยค้นหาค่ะ 🙏')
            continue

        if is_awake or has_prefix:
            query = text[len('ค้นหา'):].strip() if has_prefix else text
            print(f'[LINE Webhook] ค้นหา: "{query}"')

            if not query:
                _reply_line(reply_token, 'กรุณาระบุสิ่งที่ต้องการค้นหาด้วยค่ะ\nเช่น: ค้นหา PO-001')
                continue

            docs_qs = RepairDocument.objects.filter(
                Q(po_number__icontains=query)  |
                Q(title__icontains=query)       |
                Q(equipment__equipment_id__icontains=query)
            ).select_related('equipment').order_by('-created_at')

            total = docs_qs.count()
            docs  = docs_qs[:5]

            if total == 0:
                _reply_line(reply_token, f'ไม่พบเอกสารที่ตรงกับ "{query}" ค่ะ')
                continue

            header = f'พบ {total} รายการสำหรับ "{query}"'
            if total > 5:
                header += ' (แสดง 5 รายการล่าสุด)'
            header += '\n' + '─' * 30

            blocks = [header]
            for doc in docs:
                eq   = doc.equipment.equipment_id if doc.equipment else '-'
                po   = doc.po_number or '-'
                link = doc.drive_url or '(ยังไม่มีลิงก์ Drive)'
                dept = doc.department or '-'
                blocks.append(
                    f'📄 {doc.title}\n'
                    f'   แผนก : {dept}\n'
                    f'   เครื่อง: {eq}  |  PO: {po}\n'
                    f'   {link}'
                )

            _reply_line(reply_token, '\n\n'.join(blocks))
            continue

    return HttpResponse('OK', status=200)


def _send_line_notify(message):
    """ส่งข้อความผ่าน LINE Messaging API (Push Message)"""
    token    = os.environ.get('LINE_CHANNEL_ACCESS_TOKEN', '')
    group_id = os.environ.get('LINE_GROUP_ID', '')

    if not token or not group_id:
        print('[LINE Bot] LINE_CHANNEL_ACCESS_TOKEN หรือ LINE_GROUP_ID ยังไม่ได้ตั้งค่า')
        return False

    try:
        payload = json.dumps({
            'to': group_id,
            'messages': [{'type': 'text', 'text': message}]
        }).encode('utf-8')

        req = urllib.request.Request(
            'https://api.line.me/v2/bot/message/push',
            data    = payload,
            headers = {
                'Content-Type':  'application/json',
                'Authorization': f'Bearer {token}',
            },
            method = 'POST',
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            print(f'[LINE Bot] ส่งสำเร็จ: {resp.status}')
            return True
    except Exception as e:
        print(f'[LINE Bot Error] {e}')
        return False

# ---- helper: map choices -> dict สำหรับส่งสีไป template ----
CATEGORY_META = {
    'tools':       {'name': 'เครื่องมือช่าง',   'icon': '🔧', 'color': '#4f46e5'},
    'spares':      {'name': 'อะไหล่เครื่องจักร', 'icon': '⚙️', 'color': '#ea580c'},
    'consumables': {'name': 'วัสดุสิ้นเปลือง',   'icon': '📦', 'color': '#16a34a'},
    'lubricants':  {'name': 'น้ำมัน/สารเคมี',    'icon': '🛢️', 'color': '#b45309'},
    'steel':       {'name': 'เหล็กรูปพรรณ',     'icon': '🏗️', 'color': '#7c3aed'},
}
DEPARTMENT_META = {
    'mill_a':      {'name': 'ลูกหีบ A',        'color': '#2563eb'},
    'mill_b':      {'name': 'ลูกหีบ B',        'color': '#0284c7'},
    'boiler_20':   {'name': 'หม้อน้ำ 20 bar',  'color': '#ea580c'},
    'boiler_40':   {'name': 'หม้อน้ำ 40 bar',  'color': '#d97706'},
    'maintenance': {'name': 'ซ่อมบำรุงเครื่องกล', 'color': '#dc2626'},
    'lathe':       {'name': 'โรงกลึง',         'color': '#7c3aed'},
}


def _inv_txs():
    """สมุดสต็อก Inventory — ไม่รวมเครื่องมือ (เครื่องมือใช้ ToolUnit/ToolCheckout; แถวเก่าใน DB คงไว้เป็นประวัติ)"""
    return InventoryTransaction.objects.exclude(item__category='tools')


def _to_decimal(value, default='0'):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError):
        return Decimal(default)


# =====================================================================
# 1) DASHBOARD — ภาพรวม + KPI + Stock ต่ำ + TX ล่าสุด + สรุปแผนก
# =====================================================================
@login_required
def inventory_dashboard(request):
    # หมวด 'tools' แยกไปอยู่โมดูลเครื่องมือ (/tools/) แล้ว — ไม่นับรวมในภาพรวม Inventory ทั่วไป
    items = InventoryItem.objects.filter(is_active=True).exclude(category='tools')
    # สต็อกแยกรายแผนก: 1 แถว = 1 รายการ × 1 แผนก
    rows = InventoryStock.objects.filter(item__in=items).select_related('item')
    low_stock = rows.filter(stock__lte=F('min_stock'))

    # สรุปแยกแผนก
    dept_stats = []
    for key, meta in DEPARTMENT_META.items():
        di = rows.filter(department=key)
        issued = (_inv_txs()
                  .filter(department=key, tx_type='issue')
                  .aggregate(s=Sum('quantity'))['s'] or 0)
        dept_stats.append({
            'key': key, 'name': meta['name'], 'color': meta['color'],
            'total': di.count(),
            'low': di.filter(stock__lte=F('min_stock')).count(),
            'issued': issued,
            'value': sum(r.stock_value for r in di),
        })

    context = {
        'total_items':     items.count(),
        'low_stock_count': low_stock.count(),
        'tx_total':        _inv_txs().count(),
        'total_value':     sum(r.stock_value for r in rows),
        'low_stock_items': low_stock[:6],
        'recent_txs':      _inv_txs().select_related('item')[:8],
        'dept_stats':      dept_stats,
        'category_meta':   CATEGORY_META,
        'department_meta': DEPARTMENT_META,
    }
    return render(request, 'myapp/inventory/dashboard.html', context)


@login_required
def inventory_help(request):
    """คู่มือการใช้งานระบบ Inventory — รับเข้า / เบิก-คืน / ยืมข้ามแผนก"""
    return render(request, 'myapp/inventory/help.html')


# =====================================================================
# 2) LIST — ตารางรายการ + filter หมวด/แผนก/สถานะ/ค้นหา + เบิก-คืน/รับเข้า
#    (รวม inventory_checkout_page และ inventory_receive_page เดิมเข้าที่นี่)
#    หมวด 'tools' แยกไปอยู่โมดูลเครื่องมือ (/tools/) แล้ว — ไม่แสดงในลิสต์นี้
# =====================================================================
@login_required
def inventory_list(request):
    # 1 แถว = 1 รายการ × 1 แผนก (รหัสเดียวกันที่อยู่หลายแผนกจะแสดงหลายแถว)
    items = (InventoryStock.objects.filter(item__is_active=True)
             .exclude(item__category='tools').select_related('item'))
    cat    = request.GET.get('cat', '')
    dept   = request.GET.get('dept', '')
    status = request.GET.get('status', '')
    q      = request.GET.get('q', '')

    if cat:
        items = items.filter(item__category=cat)
    if dept:
        items = items.filter(department=dept)
    if status == 'low':
        items = items.filter(stock__lte=F('min_stock'))
    elif status == 'out':
        items = items.filter(stock__lte=0)
    if q:
        items = items.filter(Q(item__name__icontains=q) | Q(item__code__icontains=q))

    # outstanding_issued ต่อแผนก (เบิกแล้วยังไม่คืน) — คำนวณทีเดียวต่อหน้า กัน query ต่อแถว
    out_map = {
        (g['item_id'], g['department']): (g['i'] or Decimal(0)) - (g['r'] or Decimal(0))
        for g in InventoryTransaction.objects.filter(tx_type__in=['issue', 'return'])
        .values('item_id', 'department')
        .annotate(i=Sum('quantity', filter=Q(tx_type='issue')), r=Sum('quantity', filter=Q(tx_type='return')))
    }
    items = list(items)
    for row in items:
        row.outstanding = out_map.get((row.item_id, row.department), Decimal(0))

    context = {
        'items': items,
        'category_meta': CATEGORY_META,
        'department_meta': DEPARTMENT_META,
        'f_cat': cat, 'f_dept': dept, 'f_status': status, 'f_q': q,
        'category_choices': [c for c in InventoryItem.CATEGORY_CHOICES if c[0] != 'tools'],
        'department_choices': InventoryItem.DEPARTMENT_CHOICES,
        'equipment_choices': Equipment.objects.all().order_by('equipment_id'),
        'process_choices': list(ProcessCategory.objects.filter(is_active=True).order_by('name').values_list('name', flat=True)),
    }
    return render(request, 'myapp/inventory/list.html', context)


# =====================================================================
# 3) STOCK CARD — รายละเอียด 1 รายการ + ประวัติเคลื่อนไหว
# =====================================================================
@login_required
def inventory_stock_card(request, pk):
    item = get_object_or_404(InventoryItem, pk=pk)
    if item.category == 'tools':
        return redirect('tools_type_detail', item.pk)
    stocks = list(item.stocks.all())
    # ยืมข้ามแผนก: ยอดที่ยังอยู่ที่ผู้ยืม (ไม่ได้นับในยอดคงเหลือของใคร) แยกตามแผนกเจ้าของ
    on_loan = {
        g['department']: (g['o'] or Decimal(0)) - (g['r'] or Decimal(0))
        for g in item.transactions.filter(tx_type__in=['loan_out', 'loan_return']).values('department')
        .annotate(o=Sum('quantity', filter=Q(tx_type='loan_out')), r=Sum('quantity', filter=Q(tx_type='loan_return')))
    }
    for s in stocks:
        s.outstanding = item.outstanding_issued_for(s.department)
        s.on_loan = max(on_loan.get(s.department, Decimal(0)), Decimal(0))
    context = {
        'item': item,
        'stocks': stocks,
        'loaned_total': sum(s.on_loan for s in stocks),
        'adjust_reasons': InventoryTransaction.ADJUST_REASONS,
        'transactions': item.transactions.select_related('maintenance_log', 'equipment')[:30],
        'category_meta': CATEGORY_META,
        'department_meta': DEPARTMENT_META,
        'category_choices': [c for c in InventoryItem.CATEGORY_CHOICES if c[0] != 'tools'],
        'department_choices': InventoryItem.DEPARTMENT_CHOICES,
        'equipment_choices': Equipment.objects.all().order_by('equipment_id'),
        'process_choices': list(ProcessCategory.objects.filter(is_active=True).order_by('name').values_list('name', flat=True)),
    }
    return render(request, 'myapp/inventory/stock_card.html', context)


# =====================================================================
# 4) DEPT SUMMARY + DETAIL — สรุปตามแผนก / drill-down
# =====================================================================
@login_required
def inventory_dept_summary(request):
    cards = []
    for key, meta in DEPARTMENT_META.items():
        di = (InventoryStock.objects.filter(department=key, item__is_active=True)
              .exclude(item__category='tools').select_related('item'))
        issued = (_inv_txs()
                  .filter(department=key, tx_type='issue')
                  .aggregate(s=Sum('quantity'))['s'] or 0)
        cards.append({
            'key': key, 'name': meta['name'], 'color': meta['color'],
            'total': di.count(),
            'low': di.exclude(item__category='tools').filter(stock__lte=F('min_stock')).count(),
            'issued': issued,
            'value': sum(r.stock_value for r in di),
        })
    return render(request, 'myapp/inventory/dept_summary.html',
                  {'cards': cards, 'category_meta': CATEGORY_META})


@login_required
def inventory_dept_detail(request, key):
    meta = DEPARTMENT_META.get(key)
    items = (InventoryStock.objects.filter(department=key, item__is_active=True)
             .exclude(item__category='tools').select_related('item'))
    txs = _inv_txs().filter(department=key).select_related('item')
    context = {
        'dept_key': key, 'dept_meta': meta,
        'items': items,
        'recent_txs': txs[:8],
        'issued': txs.filter(tx_type='issue').aggregate(s=Sum('quantity'))['s'] or 0,
        'received': txs.filter(tx_type='receive').aggregate(s=Sum('quantity'))['s'] or 0,
        'low_count': items.exclude(item__category='tools').filter(stock__lte=F('min_stock')).count(),
        'total_value': sum(r.stock_value for r in items),
        'category_meta': CATEGORY_META,
    }
    return render(request, 'myapp/inventory/dept_detail.html', context)


# =====================================================================
# 4b) COUNT SHEET — ใบนับสต็อกประจำแผนก (กรอกยอดที่นับได้จริง → api_inventory_adjust)
# =====================================================================
@login_required
def inventory_count(request):
    dept = request.GET.get('dept') or 'maintenance'
    if dept not in DEPARTMENT_META:
        dept = 'maintenance'
    rows = (InventoryStock.objects.filter(department=dept, item__is_active=True)
            .exclude(item__category='tools').select_related('item').order_by('item__code'))
    context = {
        'dept': dept, 'dept_meta': DEPARTMENT_META[dept],
        'rows': rows,
        'department_choices': InventoryItem.DEPARTMENT_CHOICES,
        'adjust_reasons': InventoryTransaction.ADJUST_REASONS,
        'can_write': request.user.is_superuser or (request.user.is_staff and request.user.has_perm('myapp.write_inventory')),
    }
    return render(request, 'myapp/inventory/count.html', context)


# =====================================================================
# 5) TRANSACTIONS — ประวัติทั้งหมด + filter
# =====================================================================
@login_required
def inventory_tx_list(request):
    txs = _inv_txs().select_related('item')
    t_type = request.GET.get('type', '')
    dept   = request.GET.get('dept', '')
    if t_type:
        txs = txs.filter(tx_type=t_type)
    if dept:
        txs = txs.filter(department=dept)
    context = {
        'transactions': txs,
        'category_meta': CATEGORY_META,
        'department_meta': DEPARTMENT_META,
        'f_type': t_type, 'f_dept': dept,
        'tx_types': InventoryTransaction.TX_TYPES,
        'department_choices': InventoryItem.DEPARTMENT_CHOICES,
    }
    return render(request, 'myapp/inventory/transactions.html', context)


# =====================================================================
# 5b) LOANS — ยอดค้างคืนข้ามแผนก (loan_out/loan_return) + filter
# =====================================================================
@login_required
def inventory_loans_list(request):
    dept    = request.GET.get('dept', '')
    to_dept = request.GET.get('to_dept', '')

    loan_txs = InventoryTransaction.objects.filter(tx_type__in=['loan_out', 'loan_return'])
    if dept:
        loan_txs = loan_txs.filter(department=dept)
    if to_dept:
        loan_txs = loan_txs.filter(to_department=to_dept)

    groups = (loan_txs
              .values('item_id', 'item__code', 'item__name', 'item__unit', 'department', 'to_department')
              .annotate(
                  loaned=Sum('quantity', filter=Q(tx_type='loan_out')),
                  returned=Sum('quantity', filter=Q(tx_type='loan_return')),
                  latest_due=Max('due_date', filter=Q(tx_type='loan_out')),
              ))

    today = timezone.localdate()
    rows = []
    for g in groups:
        outstanding = (g['loaned'] or Decimal(0)) - (g['returned'] or Decimal(0))
        if outstanding <= 0:
            continue
        rows.append({
            'item_id': g['item_id'], 'item_code': g['item__code'], 'item_name': g['item__name'],
            'unit': g['item__unit'], 'department': g['department'], 'to_department': g['to_department'],
            'outstanding': outstanding, 'due_date': g['latest_due'],
            'is_overdue': bool(g['latest_due'] and g['latest_due'] < today),
        })
    rows.sort(key=lambda r: (not r['is_overdue'], r['due_date'] is None, r['due_date'] or today))

    context = {
        'rows': rows,
        'department_meta': DEPARTMENT_META,
        'department_choices': InventoryItem.DEPARTMENT_CHOICES,
        'f_dept': dept, 'f_to_dept': to_dept,
    }
    return render(request, 'myapp/inventory/loans_list.html', context)


# =====================================================================
# 6) API — เบิก-คืน / รับเข้า / เพิ่มรายการ  (เรียกด้วย fetch + CSRF)
#    คืน JSON ให้ JS อัปเดตหน้าได้แบบ real-time
# =====================================================================
TOOL_NOT_IN_LEDGER_ERROR = 'เครื่องมือจัดการที่โมดูลเครื่องมือ (/tools/) ไม่ใช้สมุดสต็อก Inventory'


@login_required
@module_required('inventory')
@require_POST
def api_inventory_checkout(request):
    """เบิกออก / คืน วัสดุอะไหล่ (เครื่องมือช่างใช้โมดูลเครื่องมือ /tools/)"""
    data = json.loads(request.body or '{}')
    item = get_object_or_404(InventoryItem, pk=data.get('item_id'))
    if item.category == 'tools':
        return JsonResponse({'error': TOOL_NOT_IN_LEDGER_ERROR}, status=400)
    tx_type = data.get('type', 'issue')      # 'issue' หรือ 'return'
    qty = _to_decimal(data.get('quantity', 1))
    dept = data.get('dept') or item.department

    if not data.get('employee'):
        return JsonResponse({'error': 'กรุณากรอกชื่อพนักงาน'}, status=400)
    # เบิกต้องบอกว่าเอาไปใช้กับอะไร: ระบุเครื่องจักร/ใบแจ้งซ่อม ถ้าไม่ได้ (เครื่องจักรยังนำเข้าไม่ครบ) ให้เขียนเหตุผลแทน
    if tx_type == 'issue' and not (data.get('equipment_id') or data.get('maintenance_log_id')
                                   or (data.get('note') or '').strip()):
        return JsonResponse({'error': 'กรุณาระบุเครื่องจักร หรือเขียนเหตุผลการเบิกในหมายเหตุ'}, status=400)
    if tx_type == 'issue' and item.stock_in(dept) < qty:
        return JsonResponse({'error': 'Stock ไม่เพียงพอ'}, status=400)
    outstanding = item.outstanding_issued_for(dept)
    if tx_type == 'return' and qty > outstanding:
        return JsonResponse({'error': f'คืนได้ไม่เกินยอดที่เบิกไป ({outstanding} {item.unit})'}, status=400)

    tx = InventoryTransaction.objects.create(
        item=item, tx_type=tx_type, quantity=qty,
        department=dept,
        work_group=data.get('work_group', ''),
        equipment_id=data.get('equipment_id') or None,
        employee_name=data.get('employee', ''),
        note=data.get('note', ''),
        # ถ้าส่ง maintenance_log_id มา จะ link เข้าใบแจ้งซ่อมให้อัตโนมัติ
        maintenance_log_id=data.get('maintenance_log_id') or None,
        created_by=request.user,
    )
    return JsonResponse({'success': True, 'new_stock': float(item.stock_in(dept)), 'tx_id': tx.id})


@login_required
@module_required('inventory')
@require_POST
def api_inventory_receive(request):
    """รับสินค้าเข้าคลัง (พร้อม PO)"""
    data = json.loads(request.body or '{}')
    item = get_object_or_404(InventoryItem, pk=data.get('item_id'))
    if item.category == 'tools':
        return JsonResponse({'error': TOOL_NOT_IN_LEDGER_ERROR}, status=400)
    if not data.get('po_number'):
        return JsonResponse({'error': 'กรุณาระบุเลขที่ PO'}, status=400)

    dept = data.get('dept') or item.department
    InventoryTransaction.objects.create(
        item=item, tx_type='receive',
        quantity=_to_decimal(data.get('quantity', 1)),
        department=dept,
        work_group=data.get('work_group', ''),
        equipment_id=data.get('equipment_id') or None,
        employee_name=request.user.get_full_name() or request.user.username,
        po_number=data.get('po_number', ''),
        supplier=data.get('supplier', ''),
        created_by=request.user,
    )
    # อัปเดตราคา/หน่วยล่าสุดถ้าส่งมา
    price = data.get('unit_price')
    if price:
        item.unit_price = _to_decimal(price)
        item.save(update_fields=['unit_price'])
    return JsonResponse({'success': True, 'new_stock': float(item.stock_in(dept))})


def _inventory_outstanding_loan(item, to_department, from_department=None):
    """ยอดค้างคืนของ item ที่แผนก to_department ยืมไป (Σloan_out − Σloan_return)
       from_department = แผนกเจ้าของ — ใส่เพื่อไม่ให้ยอดคืนปนข้ามเจ้าของเมื่อรายการอยู่หลายแผนก"""
    qs = InventoryTransaction.objects.filter(item=item, to_department=to_department)
    if from_department:
        qs = qs.filter(department=from_department)
    agg = qs.aggregate(
        loaned=Sum('quantity', filter=Q(tx_type='loan_out')),
        returned=Sum('quantity', filter=Q(tx_type='loan_return')),
    )
    return (agg['loaned'] or Decimal(0)) - (agg['returned'] or Decimal(0))


@login_required
@module_required('inventory')
@require_POST
def api_inventory_loan(request):
    """ยืมออกข้ามแผนก / คืนของยืม — แยกจาก issue/return ปกติ เพราะเป็นการยืมที่คาดว่าจะได้คืน
       department ของ transaction คือแผนกเจ้าของ (from_department — ไม่ส่งมาใช้ item.department), to_department คือแผนกผู้ยืม"""
    data = json.loads(request.body or '{}')
    item = get_object_or_404(InventoryItem, pk=data.get('item_id'))
    if item.category == 'tools':
        return JsonResponse({'error': TOOL_NOT_IN_LEDGER_ERROR}, status=400)
    tx_type = data.get('type', 'loan_out')  # 'loan_out' หรือ 'loan_return'
    qty = _to_decimal(data.get('quantity', 1))
    to_department = data.get('to_department', '')
    from_department = data.get('from_department') or item.department

    if tx_type not in ('loan_out', 'loan_return'):
        return JsonResponse({'error': 'ประเภทรายการไม่ถูกต้อง'}, status=400)
    if not to_department:
        return JsonResponse({'error': 'กรุณาระบุแผนกผู้ยืม'}, status=400)
    if to_department == from_department:
        return JsonResponse({'error': 'แผนกผู้ยืมต้องไม่ใช่แผนกเจ้าของรายการนี้'}, status=400)
    if not data.get('employee'):
        return JsonResponse({'error': 'กรุณากรอกชื่อพนักงาน'}, status=400)
    if tx_type == 'loan_out' and item.stock_in(from_department) < qty:
        return JsonResponse({'error': 'Stock ไม่เพียงพอ'}, status=400)
    if tx_type == 'loan_return':
        outstanding = _inventory_outstanding_loan(item, to_department, from_department)
        if qty > outstanding:
            return JsonResponse({'error': f'คืนได้ไม่เกินยอดที่ยืมไป ({outstanding} {item.unit})'}, status=400)

    tx = InventoryTransaction.objects.create(
        item=item, tx_type=tx_type, quantity=qty,
        department=from_department,
        to_department=to_department,
        due_date=data.get('due_date') or None if tx_type == 'loan_out' else None,
        work_group=data.get('work_group', ''),
        employee_name=data.get('employee', ''),
        note=data.get('note', ''),
        created_by=request.user,
    )
    return JsonResponse({'success': True, 'new_stock': float(item.stock_in(from_department)), 'tx_id': tx.id})


@login_required
@module_required('inventory')
@require_POST
def api_inventory_adjust(request):
    """นับ/ปรับยอดสต็อกของ 1 แผนก — ส่งยอดที่นับได้จริง ระบบคำนวณส่วนต่างแล้วบันทึกเป็น transaction 'adjust'
       body: {dept, reason, note, entries: [{item_id, counted}]} · ต้องมีเหตุผลเมื่อมีส่วนต่าง · ทำทั้งชุดหรือไม่ทำเลย"""
    data = json.loads(request.body or '{}')
    dept = data.get('dept')
    reason = data.get('reason') or ''
    note = (data.get('note') or '').strip()
    entries = data.get('entries') or []
    if dept not in DEPARTMENT_META:
        return JsonResponse({'error': 'แผนกไม่ถูกต้อง'}, status=400)
    if reason and reason not in dict(InventoryTransaction.ADJUST_REASONS):
        return JsonResponse({'error': 'เหตุผลไม่ถูกต้อง'}, status=400)
    if not entries:
        return JsonResponse({'error': 'ไม่มีรายการที่นับ'}, status=400)

    planned = []
    for e in entries:
        item = InventoryItem.objects.filter(pk=e.get('item_id'), is_active=True).first()
        if item is None:
            return JsonResponse({'error': 'ไม่พบรายการที่นับ'}, status=400)
        if item.category == 'tools':
            return JsonResponse({'error': TOOL_NOT_IN_LEDGER_ERROR}, status=400)
        try:
            counted = Decimal(str(e.get('counted')))
        except (InvalidOperation, TypeError):
            return JsonResponse({'error': f'ยอดที่นับของ {item.code} ไม่ถูกต้อง'}, status=400)
        if counted < 0:
            return JsonResponse({'error': f'ยอดที่นับของ {item.code} ติดลบไม่ได้'}, status=400)
        planned.append((item, counted))

    with transaction.atomic():
        matched, adjusted = 0, 0
        who = request.user.get_full_name() or request.user.username
        for item, counted in planned:
            system = item.stock_in(dept)
            diff = counted - system
            if diff == 0:
                matched += 1
                continue
            if not reason:
                transaction.set_rollback(True)
                return JsonResponse({'error': 'กรุณาเลือกเหตุผลการปรับยอด'}, status=400)
            if reason == 'other' and not note:
                transaction.set_rollback(True)
                return JsonResponse({'error': 'เลือก "อื่น ๆ" ต้องระบุรายละเอียดในหมายเหตุ'}, status=400)
            InventoryTransaction.objects.create(
                item=item, tx_type='adjust', quantity=diff, department=dept,
                qty_before=system, reason=reason, note=note,
                employee_name=who, created_by=request.user,
            )
            adjusted += 1
    return JsonResponse({'success': True, 'matched': matched, 'adjusted': adjusted})


def _resolve_inventory_material(data, current_item=None, allow_existing=False):
    """อ่าน data['material'] (id ภายในของ MaterialMaster) -> (material, error)
       คืน (None, None) เมื่อไม่ได้เลือก · 1 Material ผูกได้กับ 1 รายการคลังเท่านั้น
       allow_existing=True (ตอนเพิ่มรายการ): Material ที่มีรายการอยู่แล้วไม่ใช่ error — ผู้เรียกเพิ่มแผนกให้รายการเดิมแทน"""
    raw = data.get('material')
    if raw in (None, '', 0, '0'):
        return None, None
    try:
        pk = int(raw)
    except (TypeError, ValueError):
        return None, 'ข้อมูล Material ไม่ถูกต้อง'
    material = MaterialMaster.objects.filter(pk=pk).first()
    if not material:
        return None, 'ไม่พบ Material ที่เลือก'
    current_pk = current_item.material_id if current_item else None
    if material.status != 'active' and material.pk != current_pk:
        return None, f'Material {material.material_id} เลิกใช้แล้ว เลือกผูกใหม่ไม่ได้'
    used = InventoryItem.objects.filter(material=material)
    if current_item:
        used = used.exclude(pk=current_item.pk)
    existing = used.first()
    if existing and not allow_existing:
        return None, f'Material {material.material_id} ถูกใช้กับรายการคลัง {existing.code} แล้ว (1 Material = 1 รายการคลัง)'
    return material, None


MATERIAL_TYPE_DEFAULT_CATEGORY = {'ZSP': 'spares', 'ZOS': 'consumables'}


@login_required
@module_required('inventory')
@require_POST
def api_inventory_add_item(request):
    """เพิ่มรายการใหม่เข้าคลัง + เปิดยอดตั้งต้น (ถ้ามี)
       ถ้ารหัส/Material นี้มีรายการอยู่แล้ว จะเพิ่ม "แผนก" ใหม่ให้รายการเดิม (แยกสต็อกต่อแผนก) แทนการสร้างซ้ำ"""
    data = json.loads(request.body or '{}')
    material, mat_error = _resolve_inventory_material(data, allow_existing=True)
    if mat_error:
        return JsonResponse({'error': mat_error}, status=400)
    if material:
        # เลือก Material -> รหัสคลัง = Material ID เสมอ, ชื่อ/หน่วย/หมวดเติมให้ถ้าไม่ได้ส่งมา
        data['code'] = material.material_id
        data['name'] = data.get('name') or material.short_desc
        data['unit'] = data.get('unit') or material.uom or 'ชิ้น'
        data['category'] = data.get('category') or MATERIAL_TYPE_DEFAULT_CATEGORY.get(material.material_type, 'consumables')
    if not data.get('code') or not data.get('name'):
        return JsonResponse({'error': 'กรุณากรอกรหัสและชื่อรายการ'}, status=400)
    dept = data.get('department') or 'maintenance'
    if dept not in DEPARTMENT_META:
        return JsonResponse({'error': 'แผนกไม่ถูกต้อง'}, status=400)
    min_stock = _to_decimal(data.get('min_stock', 0))
    max_stock = _to_decimal(data.get('max_stock', 0))
    location = data.get('location', '')

    item = InventoryItem.objects.filter(code=data['code']).first()
    if item is None and material:
        item = InventoryItem.objects.filter(material=material).first()
    if item:
        # รายการมีอยู่แล้ว -> เพิ่มแผนกใหม่ (ถ้าแผนกนั้นมีแถวอยู่แล้วถือว่าซ้ำจริง)
        if not item.is_active:
            return JsonResponse({'error': 'รายการนี้ถูกปิดใช้งานอยู่ — กรุณาติดต่อผู้ดูแลระบบ'}, status=400)
        if item.stocks.filter(department=dept).exists():
            return JsonResponse({'error': 'แผนกนี้มีรายการนี้อยู่แล้ว'}, status=400)
        InventoryStock.objects.create(item=item, department=dept, min_stock=min_stock,
                                      max_stock=max_stock, location=location)
    else:
        item = InventoryItem.objects.create(
            code=data['code'], name=data['name'], material=material,
            category=data.get('category', 'consumables'),
            department=dept,
            unit=data.get('unit', 'ชิ้น'),
            min_stock=min_stock, max_stock=max_stock, location=location,
            unit_price=_to_decimal(data.get('unit_price', 0)),
        )
        InventoryStock.objects.create(item=item, department=dept, min_stock=min_stock,
                                      max_stock=max_stock, location=location)
    initial = _to_decimal(data.get('initial_stock', 0))
    if initial > 0:
        InventoryTransaction.objects.create(
            item=item, tx_type='receive', quantity=initial,
            department=dept,
            employee_name=request.user.get_full_name() or request.user.username,
            po_number='Initial Stock', note='เปิดบัญชีครั้งแรก',
            created_by=request.user,
        )
    return JsonResponse({'success': True, 'item_id': item.id})


@login_required
@module_required('inventory')
@require_POST
def api_inventory_update_item(request, pk):
    """แก้ไขข้อมูลรายการที่มีอยู่แล้ว (ไม่รวม stock — เปลี่ยนได้ผ่าน transaction เท่านั้น)"""
    item = get_object_or_404(InventoryItem, pk=pk)
    data = json.loads(request.body or '{}')
    link_changed = 'material' in data  # ไม่ส่ง key = ไม่แตะการผูก · ส่งค่าว่าง = ล้างการผูก
    material, mat_error = _resolve_inventory_material(data, current_item=item)
    if mat_error:
        return JsonResponse({'error': mat_error}, status=400)
    code = data.get('code', '').strip()
    name = data.get('name', '').strip()
    if material:
        code = material.material_id
        name = name or material.short_desc
    elif item.material_id and not link_changed:
        code = item.material.material_id  # รายการที่ผูกอยู่ต้องคงรหัสตาม Material ID
    if not code or not name:
        return JsonResponse({'error': 'กรุณากรอกรหัสและชื่อรายการ'}, status=400)
    if InventoryItem.objects.exclude(pk=item.pk).filter(code=code).exists():
        return JsonResponse({'error': 'รหัสสินค้านี้มีอยู่แล้ว'}, status=400)

    if link_changed:
        item.material = material
    item.code = code
    item.name = name
    new_category = data.get('category', item.category)
    if (new_category == 'tools') != (item.category == 'tools'):
        return JsonResponse({'error': 'เปลี่ยนหมวดเข้า/ออกจาก "เครื่องมือช่าง" ไม่ได้ — จัดการเครื่องมือที่โมดูลเครื่องมือ'}, status=400)
    item.category = new_category
    item.unit = data.get('unit', item.unit)
    item.unit_price = _to_decimal(data.get('unit_price', item.unit_price))
    item.save()
    # min/max/ที่เก็บ เป็นของแต่ละแผนก — แก้ที่แถวสต็อกของแผนก `dept` (ไม่ส่ง dept = ไม่แตะ)
    dept = data.get('dept')
    if dept in DEPARTMENT_META:
        row = item.stocks.filter(department=dept).first()
        if row is None:
            return JsonResponse({'error': 'รายการนี้ยังไม่มีสต็อกในแผนกที่เลือก'}, status=400)
        row.min_stock = _to_decimal(data.get('min_stock', row.min_stock))
        row.max_stock = _to_decimal(data.get('max_stock', row.max_stock))
        row.location = data.get('location', row.location)
        row.save(update_fields=['min_stock', 'max_stock', 'location'])
    return JsonResponse({'success': True})


@login_required
@superuser_required
@require_POST
def api_inventory_delete_item(request, pk):
    """ปิดใช้งานรายการ (soft-delete) — คงประวัติ transaction ไว้เพราะ FK เป็น PROTECT"""
    item = get_object_or_404(InventoryItem, pk=pk)
    item.is_active = False
    item.save(update_fields=['is_active', 'updated_at'])
    return JsonResponse({'success': True})


@login_required
@module_required('inventory')
@require_POST
def upload_inventory_item_image(request, pk):
    item = get_object_or_404(InventoryItem, pk=pk)
    uploaded = request.FILES.get('image')
    if not uploaded:
        return JsonResponse({'error': 'ไม่มีรูปภาพถูกส่งมา'}, status=400)
    ext = os.path.splitext(uploaded.name)[1].lower()
    content_type = uploaded.content_type.split(';')[0].strip().lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS or content_type not in ALLOWED_IMAGE_MIMETYPES:
        return JsonResponse({'error': 'อนุญาตเฉพาะไฟล์รูปภาพ (jpg, png, gif, webp, bmp) เท่านั้น'}, status=400)
    item.image = uploaded
    item.save(update_fields=['image', 'updated_at'])
    return JsonResponse({'success': True, 'image_url': item.image.url})


# =====================================================================
# 9) TOOL READINESS CHECKLIST — log ความพร้อมเครื่องมือก่อนเบิก
# =====================================================================
@login_required
def inventory_readiness_list(request):
    checks = ToolReadinessCheck.objects.select_related('item', 'created_by')
    status  = request.GET.get('status', '')
    item_id = request.GET.get('item', '')

    if status:
        checks = checks.filter(overall_status=status)
    if item_id:
        checks = checks.filter(item_id=item_id)

    context = {
        'checks': checks,
        'tool_items': InventoryItem.objects.filter(category='tools', is_active=True),
        'f_status': status, 'f_item': item_id,
        'status_choices': ToolReadinessCheck.STATUS_CHOICES,
    }
    return render(request, 'myapp/inventory/readiness_list.html', context)


@login_required
@module_required('inventory')
def inventory_readiness_add(request):
    tool_items = InventoryItem.objects.filter(category='tools', is_active=True)

    if request.method == 'POST':
        item = get_object_or_404(InventoryItem, pk=request.POST.get('item'), category='tools')
        inspector = request.POST.get('inspector', '').strip()
        check_date = request.POST.get('check_date') or timezone.localdate()

        if not inspector:
            return render(request, 'myapp/inventory/readiness_form.html', {
                'tool_items': tool_items,
                'status_choices': ToolReadinessCheck.STATUS_CHOICES,
                'today': timezone.localdate(),
                'error': 'กรุณากรอกชื่อผู้ตรวจสอบ',
            })

        ToolReadinessCheck.objects.create(
            item=item,
            check_date=check_date,
            inspector=inspector,
            condition_ok='condition_ok' in request.POST,
            calibration_ok='calibration_ok' in request.POST,
            completeness_ok='completeness_ok' in request.POST,
            safety_ok='safety_ok' in request.POST,
            overall_status=request.POST.get('overall_status', 'ready'),
            note=request.POST.get('note', '').strip(),
            created_by=request.user,
        )
        return redirect('inventory_readiness_list')

    context = {
        'tool_items': tool_items,
        'status_choices': ToolReadinessCheck.STATUS_CHOICES,
        'today': timezone.localdate(),
    }
    return render(request, 'myapp/inventory/readiness_form.html', context)


# =====================================================================
# 10) TOOLS MODULE — เครื่องมือ แยกจาก Inventory ทั่วไป
#     - ติดตามรายชิ้น (ToolUnit) แก้ปัญหาเครื่องมือชนิดเดียวกันมีหลายชิ้น
#     - รวมหน้าตรวจสอบความพร้อม (ToolReadinessCheck) เข้ามาในโมดูลเดียวกัน
#     - เบิก/คืน (ToolCheckout) เตือนถ้าล่าสุด "ไม่พร้อมใช้งาน" แต่ไม่บล็อก
# =====================================================================
@login_required
def tools_dashboard(request):
    tool_items = InventoryItem.objects.filter(category='tools', is_active=True)
    units = ToolUnit.objects.filter(item__is_active=True)
    today = timezone.localdate()
    overdue_checkouts = (ToolCheckout.objects
                         .filter(return_date__isnull=True, due_date__lt=today)
                         .select_related('tool_unit', 'tool_unit__item')
                         .order_by('due_date'))
    maintenance_due = (units
                        .filter(next_maintenance_due__isnull=False,
                                next_maintenance_due__lte=today + timedelta(days=7))
                        .select_related('item')
                        .order_by('next_maintenance_due'))
    today_checkouts = (ToolCheckout.objects.filter(checkout_date=today)
                       .select_related('tool_unit', 'tool_unit__item'))
    due_today = (ToolCheckout.objects
                .filter(return_date__isnull=True, due_date=today)
                .select_related('tool_unit', 'tool_unit__item'))
    context = {
        'type_count': tool_items.count(),
        'unit_count': units.count(),
        'available_count': units.filter(status='available').count(),
        'checked_out_count': units.filter(status='checked_out').count(),
        'maintenance_count': units.filter(status='maintenance').count(),
        'lost_count': units.filter(status='lost').count(),
        'overdue_checkouts': overdue_checkouts[:8],
        'overdue_count': overdue_checkouts.count(),
        'recent_checkouts': ToolCheckout.objects.select_related('tool_unit', 'tool_unit__item')[:8],
        'maintenance_due': maintenance_due[:8],
        'maintenance_due_count': maintenance_due.count(),
        'today_checkouts': today_checkouts[:8],
        'today_checkouts_count': today_checkouts.count(),
        'due_today': due_today[:8],
        'due_today_count': due_today.count(),
    }
    return render(request, 'myapp/tools/dashboard.html', context)


@login_required
def tools_help(request):
    """คู่มือการใช้งานระบบเครื่องมือ — เบิก-คืนรายวัน / ยืมข้ามแผนก / บันทึกซ่อมบำรุง"""
    return render(request, 'myapp/tools/help.html')


@login_required
def tools_type_list(request):
    q = request.GET.get('q', '')
    items = InventoryItem.objects.filter(category='tools', is_active=True)
    if q:
        items = items.filter(Q(name__icontains=q) | Q(code__icontains=q))

    type_rows = []
    for item in items:
        units = item.tool_units.all()
        type_rows.append({
            'item': item,
            'total': units.count(),
            'available': units.filter(status='available').count(),
            'checked_out': units.filter(status='checked_out').count(),
            'maintenance': units.filter(status='maintenance').count(),
            'lost': units.filter(status='lost').count(),
        })

    context = {
        'type_rows': type_rows,
        'f_q': q,
        'category_choices': InventoryItem.CATEGORY_CHOICES,
        'department_choices': InventoryItem.DEPARTMENT_CHOICES,
    }
    return render(request, 'myapp/tools/type_list.html', context)


@login_required
def tools_type_detail(request, pk):
    item = get_object_or_404(InventoryItem, pk=pk, category='tools')
    units = item.tool_units.order_by('unit_code')

    unit_rows = []
    for u in units:
        latest = u.latest_readiness_check
        active_checkout = u.checkouts.filter(return_date__isnull=True).first() if u.status == 'checked_out' else None
        unit_rows.append({
            'unit': u,
            'latest_readiness': latest,
            'not_ready_alert': bool(latest and latest.overall_status == 'not_ready'),
            'active_checkout': active_checkout,
            'cross_dept': bool(active_checkout and active_checkout.department and active_checkout.department != u.department),
            'maintenance_alert': u.maintenance_status in ('overdue', 'due_soon'),
        })

    context = {
        'item': item,
        'unit_rows': unit_rows,
        'status_choices': ToolUnit.STATUS_CHOICES,
        'department_choices': InventoryItem.DEPARTMENT_CHOICES,
    }
    return render(request, 'myapp/tools/type_detail.html', context)


@login_required
def tools_unit_detail(request, pk):
    unit = get_object_or_404(ToolUnit, pk=pk)
    active_checkout = unit.checkouts.filter(return_date__isnull=True).first()
    context = {
        'unit': unit,
        'checkouts': unit.checkouts.all()[:30],
        'readiness_checks': unit.readiness_checks.all()[:30],
        'maintenance_logs': unit.maintenance_logs.all()[:30],
        'active_checkout': active_checkout,
        'cross_dept': bool(active_checkout and active_checkout.department and active_checkout.department != unit.department),
        'status_choices': ToolUnit.STATUS_CHOICES,
        'department_choices': InventoryItem.DEPARTMENT_CHOICES,
    }
    return render(request, 'myapp/tools/unit_detail.html', context)


@login_required
def tools_overdue_list(request):
    today = timezone.localdate()
    checkouts = (ToolCheckout.objects
                 .filter(return_date__isnull=True, due_date__lt=today)
                 .select_related('tool_unit', 'tool_unit__item')
                 .order_by('due_date'))
    context = {'checkouts': checkouts, 'today': today}
    return render(request, 'myapp/tools/overdue_list.html', context)


@login_required
def tools_dept_summary(request):
    cards = []
    for key, meta in DEPARTMENT_META.items():
        units = ToolUnit.objects.filter(department=key, item__is_active=True)
        cards.append({
            'key': key, 'name': meta['name'], 'color': meta['color'],
            'total': units.count(),
            'available': units.filter(status='available').count(),
            'checked_out': units.filter(status='checked_out').count(),
            'maintenance': units.filter(status='maintenance').count(),
        })
    return render(request, 'myapp/tools/dept_summary.html', {'cards': cards})


@login_required
def tools_dept_detail(request, key):
    meta = DEPARTMENT_META.get(key)
    units = ToolUnit.objects.filter(department=key, item__is_active=True).select_related('item')
    borrowed_out = (ToolCheckout.objects
                    .filter(tool_unit__department=key, return_date__isnull=True)
                    .exclude(department=key)
                    .select_related('tool_unit', 'tool_unit__item'))
    borrowed_in = (ToolCheckout.objects
                   .filter(department=key, return_date__isnull=True)
                   .exclude(tool_unit__department=key)
                   .select_related('tool_unit', 'tool_unit__item'))
    context = {
        'dept_key': key, 'dept_meta': meta,
        'units': units,
        'borrowed_out': borrowed_out,
        'borrowed_in': borrowed_in,
    }
    return render(request, 'myapp/tools/dept_detail.html', context)


@login_required
@module_required('tools')
def tools_readiness_add(request):
    tool_units = ToolUnit.objects.select_related('item').exclude(status='retired').order_by('item__code', 'unit_code')
    preselect_unit = request.GET.get('unit')

    if request.method == 'POST':
        unit = get_object_or_404(ToolUnit, pk=request.POST.get('tool_unit'))
        inspector = request.POST.get('inspector', '').strip()
        check_date = request.POST.get('check_date') or timezone.localdate()

        if not inspector:
            return render(request, 'myapp/tools/readiness_form.html', {
                'tool_units': tool_units,
                'status_choices': ToolReadinessCheck.STATUS_CHOICES,
                'today': timezone.localdate(),
                'error': 'กรุณากรอกชื่อผู้ตรวจสอบ',
            })

        ToolReadinessCheck.objects.create(
            item=unit.item,
            tool_unit=unit,
            check_date=check_date,
            inspector=inspector,
            condition_ok='condition_ok' in request.POST,
            calibration_ok='calibration_ok' in request.POST,
            completeness_ok='completeness_ok' in request.POST,
            safety_ok='safety_ok' in request.POST,
            overall_status=request.POST.get('overall_status', 'ready'),
            note=request.POST.get('note', '').strip(),
            created_by=request.user,
        )
        return redirect('tools_unit_detail', pk=unit.pk)

    context = {
        'tool_units': tool_units,
        'status_choices': ToolReadinessCheck.STATUS_CHOICES,
        'today': timezone.localdate(),
        'preselect_unit': preselect_unit,
    }
    return render(request, 'myapp/tools/readiness_form.html', context)


@login_required
@module_required('tools')
@require_POST
def api_tools_checkout(request):
    """เบิกเครื่องมือรายชิ้น — เตือนถ้าผลตรวจสอบความพร้อมล่าสุดคือ 'ไม่พร้อมใช้งาน' แต่ไม่บล็อก"""
    data = json.loads(request.body or '{}')
    unit = get_object_or_404(ToolUnit, pk=data.get('tool_unit_id'))
    borrower = (data.get('borrower') or '').strip()

    if not borrower:
        return JsonResponse({'error': 'กรุณากรอกชื่อผู้เบิก'}, status=400)
    if unit.status != 'available':
        return JsonResponse({'error': f'หน่วยนี้ไม่พร้อมเบิก (สถานะปัจจุบัน: {unit.get_status_display()})'}, status=400)

    checkout = ToolCheckout.objects.create(
        tool_unit=unit,
        borrower_name=borrower,
        department=data.get('department') or unit.department,
        checkout_date=data.get('checkout_date') or timezone.localdate(),
        due_date=data.get('due_date') or None,
        note=data.get('note', ''),
        created_by=request.user,
    )
    unit.status = 'checked_out'
    unit.save(update_fields=['status', 'updated_at'])

    warning = None
    latest = unit.latest_readiness_check
    if latest and latest.overall_status == 'not_ready':
        warning = f'คำเตือน: ผลตรวจสอบความพร้อมล่าสุด ({latest.check_date}) ระบุว่า "ไม่พร้อมใช้งาน" — ระบบยังบันทึกการเบิกให้ตามที่ร้องขอ'

    return JsonResponse({'success': True, 'checkout_id': checkout.id, 'warning': warning})


@login_required
@module_required('tools')
@require_POST
def api_tools_return(request):
    """คืนเครื่องมือรายชิ้น — ปิด ToolCheckout ที่ค้างอยู่ล่าสุดของหน่วยนั้น"""
    data = json.loads(request.body or '{}')
    unit = get_object_or_404(ToolUnit, pk=data.get('tool_unit_id'))
    checkout = unit.checkouts.filter(return_date__isnull=True).order_by('-checkout_date').first()

    if not checkout:
        return JsonResponse({'error': 'หน่วยนี้ไม่มีรายการเบิกที่ค้างคืนอยู่'}, status=400)

    checkout.return_date = data.get('return_date') or timezone.localdate()
    note = data.get('note', '').strip()
    if note:
        checkout.note = (checkout.note + '\n' if checkout.note else '') + note
    checkout.save(update_fields=['return_date', 'note'])

    unit.status = 'available'
    unit.save(update_fields=['status', 'updated_at'])

    return JsonResponse({'success': True})


@login_required
@module_required('tools')
@require_POST
def api_tools_type_add(request):
    """เพิ่มชนิดเครื่องมือใหม่ (InventoryItem หมวด 'tools') จากโมดูลเครื่องมือโดยตรง"""
    data = json.loads(request.body or '{}')
    material, mat_error = _resolve_inventory_material(data)
    if mat_error:
        return JsonResponse({'error': mat_error}, status=400)
    if material:
        data['code'] = material.material_id
        data['name'] = data.get('name') or material.short_desc
        data['unit'] = data.get('unit') or material.uom or 'ชิ้น'
    if not data.get('code') or not data.get('name'):
        return JsonResponse({'error': 'กรุณากรอกรหัสและชื่อเครื่องมือ'}, status=400)
    if InventoryItem.objects.filter(code=data['code']).exists():
        return JsonResponse({'error': 'รหัสนี้มีอยู่แล้ว'}, status=400)

    item = InventoryItem.objects.create(
        code=data['code'], name=data['name'], category='tools', material=material,
        department=data.get('department', 'maintenance'),
        unit=data.get('unit', 'ชิ้น'),
        location=data.get('location', ''),
    )
    return JsonResponse({'success': True, 'item_id': item.id})


@login_required
@module_required('tools')
@require_POST
def api_tools_unit_add(request):
    """เพิ่มหน่วยเครื่องมือใหม่ (รายชิ้น) ให้กับชนิดเครื่องมือที่มีอยู่"""
    data = json.loads(request.body or '{}')
    item = get_object_or_404(InventoryItem, pk=data.get('item_id'), category='tools')
    unit_code = (data.get('unit_code') or '').strip()
    if not unit_code:
        seq = item.tool_units.count() + 1
        unit_code = f'{item.code}-{seq:03d}'
    if ToolUnit.objects.filter(unit_code=unit_code).exists():
        return JsonResponse({'error': 'รหัสหน่วยนี้มีอยู่แล้ว'}, status=400)

    unit = ToolUnit.objects.create(
        item=item, unit_code=unit_code,
        department=data.get('department') or item.department,
        location=data.get('location', '') or item.location,
        condition_note=data.get('condition_note', ''),
    )
    return JsonResponse({'success': True, 'unit_id': unit.id, 'unit_code': unit.unit_code})


@login_required
@module_required('tools')
@require_POST
def api_tools_unit_update(request, pk):
    """แก้ไขสถานะ/ตำแหน่ง/หมายเหตุของหน่วยเครื่องมือ (แจ้งซ่อม, สูญหาย, ปลดระวาง ฯลฯ)"""
    unit = get_object_or_404(ToolUnit, pk=pk)
    data = json.loads(request.body or '{}')

    status = data.get('status')
    if status:
        if unit.status == 'checked_out' and status != 'checked_out':
            return JsonResponse({'error': 'หน่วยนี้ถูกเบิกออกอยู่ กรุณาคืนก่อนเปลี่ยนสถานะ'}, status=400)
        if status == 'checked_out':
            return JsonResponse({'error': 'กรุณาใช้ปุ่มเบิกเพื่อเปลี่ยนเป็นสถานะนี้'}, status=400)
        unit.status = status
    if 'department' in data and data['department']:
        unit.department = data['department']
    if 'location' in data:
        unit.location = data['location']
    if 'condition_note' in data:
        unit.condition_note = data['condition_note']
    unit.save()
    return JsonResponse({'success': True})


# =====================================================================
# 11) TOOL MAINTENANCE — ประวัติซ่อม + กำหนดการ PM รวมในโมเดลเดียว
# =====================================================================
@login_required
def tools_maintenance_list(request):
    logs = ToolMaintenanceLog.objects.select_related('tool_unit', 'tool_unit__item', 'created_by')
    m_type = request.GET.get('type', '')
    unit_id = request.GET.get('unit', '')
    if m_type:
        logs = logs.filter(maintenance_type=m_type)
    if unit_id:
        logs = logs.filter(tool_unit_id=unit_id)
    context = {
        'logs': logs,
        'f_type': m_type, 'f_unit': unit_id,
        'maintenance_type_choices': ToolMaintenanceLog.MAINTENANCE_TYPE_CHOICES,
        'tool_units': ToolUnit.objects.select_related('item').order_by('item__code', 'unit_code'),
    }
    return render(request, 'myapp/tools/maintenance_list.html', context)


@login_required
@module_required('tools')
def tools_maintenance_add(request):
    tool_units = ToolUnit.objects.select_related('item').exclude(status='retired').order_by('item__code', 'unit_code')
    preselect_unit = request.GET.get('unit')

    if request.method == 'POST':
        unit = get_object_or_404(ToolUnit, pk=request.POST.get('tool_unit'))
        technician = request.POST.get('technician', '').strip()
        maintenance_type = request.POST.get('maintenance_type', 'repair')
        log_date = request.POST.get('date') or timezone.localdate()

        if not technician:
            return render(request, 'myapp/tools/maintenance_form.html', {
                'tool_units': tool_units,
                'maintenance_type_choices': ToolMaintenanceLog.MAINTENANCE_TYPE_CHOICES,
                'today': timezone.localdate(),
                'preselect_unit': str(unit.pk),
                'error': 'กรุณากรอกชื่อผู้ดำเนินการ',
            })

        next_due_date = request.POST.get('next_due_date') or None
        if not next_due_date and maintenance_type == 'pm' and unit.maintenance_interval_days:
            base_date = log_date
            if isinstance(base_date, str):
                base_date = datetime.strptime(base_date, '%Y-%m-%d').date()
            next_due_date = base_date + timedelta(days=unit.maintenance_interval_days)

        ToolMaintenanceLog.objects.create(
            tool_unit=unit,
            maintenance_type=maintenance_type,
            date=log_date,
            technician=technician,
            description=request.POST.get('description', '').strip(),
            cost=request.POST.get('cost') or None,
            next_due_date=next_due_date,
            created_by=request.user,
        )
        return redirect('tools_unit_detail', pk=unit.pk)

    context = {
        'tool_units': tool_units,
        'maintenance_type_choices': ToolMaintenanceLog.MAINTENANCE_TYPE_CHOICES,
        'today': timezone.localdate(),
        'preselect_unit': preselect_unit,
    }
    return render(request, 'myapp/tools/maintenance_form.html', context)


# ==========================================
# Training / Knowledge Center Module Views
# ==========================================

EXAM_PASS_SCORE = 80

ALLOWED_DOCUMENT_EXTENSIONS = {'.pdf', '.doc', '.docx', '.jpg', '.jpeg', '.png'}
ALLOWED_VIDEO_EXTENSIONS = {'.mp4', '.webm', '.mov'}
TRAINING_MATERIAL_MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # 500 MB

# สัดส่วนเป้าหมาย KPI ปี 68/69 แบ่งจากยอดพนักงานของฝ่าย (L1 70%, L2 20%, L3 10% รวม 100%)
TRAINING_TARGET_SPLIT_PERCENT = (70, 20, 10)


def _training_split_targets(total):
    """แบ่งยอดพนักงานเป็นเป้า (L1, L2, L3) ตาม 70/20/10 โดยผลรวมเท่ากับ total เสมอ (largest remainder)"""
    shares = [total * p for p in TRAINING_TARGET_SPLIT_PERCENT]
    targets = [s // 100 for s in shares]
    leftover = total - sum(targets)
    order = sorted(range(3), key=lambda i: (-(shares[i] % 100), i))
    for i in order[:leftover]:
        targets[i] += 1
    return tuple(targets)

# ช่วงเดือนของแผนงาน: (ชื่อช่วง, เดือนที่อยู่ในช่วง)
TRAINING_PLAN_PHASES = [
    ('before', (11, 12)),
    ('during', (1, 2)),
    ('after', (3, 4)),
]


def get_expiring_certs_count(days_ahead=30):
    """นับใบรับรองที่กำลังจะหมดอายุใน N วันข้างหน้า (ยังไม่หมดอายุตอนนี้)"""
    today = timezone.localdate()
    soon = today + timedelta(days=days_ahead)
    records = TrainingRecord.objects.filter(
        status='passed', course__expiry_months__isnull=False
    ).select_related('course')
    count = 0
    for r in records:
        expiry_date = _add_interval(r.date, r.course.expiry_months, 'month')
        if today <= expiry_date <= soon:
            count += 1
    return count


@login_required
def training_employees(request):
    q = request.GET.get('q', '')
    department_filter = request.GET.get('department', '')
    group_filter = request.GET.get('group', '')
    status_filter = request.GET.get('status', 'active')

    employees = employee.objects.all()
    if q:
        employees = employees.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(employeeID__icontains=q))
    if department_filter:
        employees = employees.filter(department=department_filter)
    if group_filter:
        employees = employees.filter(group=group_filter)
    if status_filter == 'active':
        employees = employees.filter(is_active=True)
    elif status_filter == 'inactive':
        employees = employees.filter(is_active=False)

    context = {
        'employees': employees,
        'department_choices': DEPARTMENT_CHOICES,
        'group_choices': employee.objects.exclude(group='').order_by('group').values_list('group', flat=True).distinct(),
        'q': q,
        'department_filter': department_filter,
        'group_filter': group_filter,
        'status_filter': status_filter,
    }
    return render(request, 'myapp/training/employee_list.html', context)


@login_required
@module_required('training')
def training_employee_add(request):
    if request.method == 'POST':
        form = EmployeeForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            return redirect('training_employees')
    else:
        form = EmployeeForm()
    return render(request, 'myapp/training/employee_form.html', {'form': form})


@login_required
@module_required('training')
def training_employee_edit(request, employee_id):
    emp = get_object_or_404(employee, id=employee_id)
    if request.method == 'POST':
        form = EmployeeForm(request.POST, request.FILES, instance=emp)
        if form.is_valid():
            form.save()
            return redirect('training_employees')
    else:
        form = EmployeeForm(instance=emp)
    return render(request, 'myapp/training/employee_form.html', {'form': form, 'employee_obj': emp})


@login_required
@superuser_required
@require_POST
def training_employee_delete(request, employee_id):
    emp = get_object_or_404(employee, id=employee_id)
    emp.is_active = False
    emp.save(update_fields=['is_active'])
    return redirect('training_employees')


@login_required
@module_required('training')
@require_POST
def training_employee_reactivate(request, employee_id):
    emp = get_object_or_404(employee, id=employee_id)
    emp.is_active = True
    emp.save(update_fields=['is_active'])
    return redirect('training_employees')


def _training_kpi_for_employees(emp_qs):
    """คืนค่า KPI 4 ตัว (headcount/coverage, สัดส่วนระดับทักษะ, อัตราผ่านการประเมิน, ชม.ฝึกอบรมเฉลี่ย/คน) สำหรับกลุ่มพนักงานที่ระบุ"""
    total = emp_qs.count()
    emp_ids = list(emp_qs.values_list('id', flat=True))

    finalized_qs = TrainingRecord.objects.filter(employee_id__in=emp_ids).exclude(status='pending')
    finalized_total = finalized_qs.count()
    finalized_passed = finalized_qs.filter(status='passed').count()
    pass_rate = round(finalized_passed / finalized_total * 100, 1) if finalized_total else 0

    passed_qs = TrainingRecord.objects.filter(employee_id__in=emp_ids, status='passed').select_related('course')
    total_hours = sum(float(r.course.duration_days) * 8 for r in passed_qs)
    avg_hours = round(total_hours / total, 1) if total else 0

    best_per_employee = EmployeeSkillLevel.objects.filter(
        employee_id__in=emp_ids
    ).values('employee').annotate(max_level=Max('level'))
    evaluated_count = best_per_employee.count()
    exact_l1 = best_per_employee.filter(max_level=1).count()
    exact_l2 = best_per_employee.filter(max_level=2).count()
    exact_l3 = best_per_employee.filter(max_level=3).count()
    exact_l0 = total - exact_l1 - exact_l2 - exact_l3

    def seg_pct(count):
        return round(count / total * 100, 1) if total else 0

    return {
        'total': total,
        'evaluated_count': evaluated_count,
        'evaluated_pct': round(evaluated_count / total * 100) if total else 0,
        'skill_l0_count': exact_l0,
        'skill_l1_count': exact_l1,
        'skill_l2_count': exact_l2,
        'skill_l3_count': exact_l3,
        'skill_l0_pct': seg_pct(exact_l0),
        'skill_l1_pct': seg_pct(exact_l1),
        'skill_l2_pct': seg_pct(exact_l2),
        'skill_l3_pct': seg_pct(exact_l3),
        'pass_rate': pass_rate,
        'avg_hours': avg_hours,
    }


@login_required
def training_overview(request):
    division_depts = dict(DEPARTMENT_CHOICES)
    eng_codes = [code for code, _ in division_depts.get('ฝ่ายวิศวกรรมจักรกล', [])]
    prod_codes = [code for code, _ in division_depts.get('ฝ่ายผลิต', [])]

    active_qs = employee.objects.filter(is_active=True)
    eng_qs = active_qs.filter(department__in=eng_codes)
    prod_qs = active_qs.filter(department__in=prod_codes)
    unassigned_count = active_qs.exclude(department__in=eng_codes + prod_codes).count()

    eng_kpi = _training_kpi_for_employees(eng_qs)
    prod_kpi = _training_kpi_for_employees(prod_qs)

    # แผนงาน: ช่วงปัจจุบันตามเดือนจริง (เวลาไทย)
    current_month = timezone.localdate().month
    current_phase = next((name for name, months in TRAINING_PLAN_PHASES if current_month in months), None)

    def pct(value, target):
        return min(round(value / target * 100), 100) if target else 0

    def build_division(key, name, qs, kpi):
        """การ์ดเป้าหมาย + กรอบเวลาของฝ่ายเดียว: ข้อ 1 = ยอดพนักงานฝ่าย, ข้อ 2-4 = จำนวนระดับสูงสุดพอดี เทียบเป้า 70/20/10"""
        total = kpi['total']
        t1, t2, t3 = _training_split_targets(total)
        emp_ids = qs.values('id')

        def exam_round_count(attempt_no):
            return TrainingExamScore.objects.filter(
                employee_id__in=emp_ids, attempt_no=attempt_no
            ).values('employee').distinct().count()

        failed_count = TrainingRecord.objects.filter(
            employee_id__in=emp_ids, status='failed'
        ).values('employee').distinct().count()

        return {
            'key': key,
            'name': name,
            'total': total,
            'evaluated': kpi['evaluated_count'],
            'evaluated_pct': pct(kpi['evaluated_count'], total),
            'l1': kpi['skill_l1_count'], 'target_l1': t1, 'l1_pct': pct(kpi['skill_l1_count'], t1),
            'l2': kpi['skill_l2_count'], 'target_l2': t2, 'l2_pct': pct(kpi['skill_l2_count'], t2),
            'l3': kpi['skill_l3_count'], 'target_l3': t3, 'l3_pct': pct(kpi['skill_l3_count'], t3),
            'plan_progress': {
                'pretest': exam_round_count(0),
                'round1': exam_round_count(1),
                'round2': exam_round_count(2),
                'round3': exam_round_count(3),
                'failed': failed_count,
            },
        }

    divisions = [
        build_division('eng', 'ฝ่ายวิศวกรรมจักรกล', eng_qs, eng_kpi),
        build_division('prod', 'ฝ่ายผลิต', prod_qs, prod_kpi),
    ]

    context = {
        'total_employees': active_qs.count(),
        'unassigned_count': unassigned_count,
        'eng_kpi': eng_kpi,
        'prod_kpi': prod_kpi,
        'divisions': divisions,
        'current_phase': current_phase,

        'expiring_soon_count': get_expiring_certs_count(),
    }
    return render(request, 'myapp/training/overview.html', context)


@login_required
def training_exam(request):
    course_filter = request.GET.get('course', '')

    scores_qs = TrainingExamScore.objects.select_related('employee').all()
    if course_filter:
        scores_qs = scores_qs.filter(course_id=course_filter)

    best_per_emp = {}
    for s in scores_qs:
        current = best_per_emp.get(s.employee_id)
        if current is None or s.score > current['score']:
            best_per_emp[s.employee_id] = {'employee': s.employee, 'score': s.score, 'exam_date': s.exam_date}

    ranking = sorted(best_per_emp.values(), key=lambda x: -x['score'])
    for i, row in enumerate(ranking):
        rank = i + 1
        row['rank'] = rank
        row['is_gold'] = rank == 1
        row['is_silver'] = rank == 2
        row['is_bronze'] = rank == 3
        row['passed'] = row['score'] >= EXAM_PASS_SCORE

    recent_course_attempts = TrainingCourseExamAttempt.objects.select_related('employee', 'course').order_by('-submitted_at')
    if course_filter:
        recent_course_attempts = recent_course_attempts.filter(course_id=course_filter)
    recent_course_attempts = recent_course_attempts[:20]

    context = {
        'ranking': ranking,
        'exam_pass_score': EXAM_PASS_SCORE,
        'recent_course_attempts': recent_course_attempts,
        'courses': TrainingCourse.objects.filter(is_active=True).order_by('name'),
        'course_filter': course_filter,
    }
    return render(request, 'myapp/training/exam.html', context)


@login_required
@superuser_required
@require_POST
def training_exam_delete(request, score_id):
    score = get_object_or_404(TrainingExamScore, id=score_id)
    score.delete()
    return redirect('training_exam')


@login_required
def training_matrix(request):
    q = request.GET.get('q', '')
    department_filter = request.GET.get('department', '')
    group_filter = request.GET.get('group', '')

    employees = employee.objects.filter(is_active=True)
    if q:
        employees = employees.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(employeeID__icontains=q))
    if department_filter:
        employees = employees.filter(department=department_filter)
    if group_filter:
        employees = employees.filter(group=group_filter)

    skills = TrainingSkill.objects.all().order_by('display_order')
    level_map = {(l.employee_id, l.skill_id): l.level for l in EmployeeSkillLevel.objects.all()}

    rows = []
    for emp in employees:
        cells = [{'skill_id': sk.id, 'level': level_map.get((emp.id, sk.id), 0)} for sk in skills]
        rows.append({'employee': emp, 'cells': cells})

    context = {
        'skills': skills,
        'rows': rows,
        'department_choices': DEPARTMENT_CHOICES,
        'group_choices': employee.objects.exclude(group='').order_by('group').values_list('group', flat=True).distinct(),
        'q': q,
        'department_filter': department_filter,
        'group_filter': group_filter,
    }
    return render(request, 'myapp/training/matrix.html', context)


@login_required
def training_progress(request):
    employee_filter = request.GET.get('employee', '')
    status_filter = request.GET.get('status', '')
    type_filter = request.GET.get('type', '')

    records = TrainingRecord.objects.select_related('employee', 'course').all()
    if employee_filter:
        records = records.filter(employee_id=employee_filter)
    if status_filter:
        records = records.filter(status=status_filter)
    if type_filter:
        records = records.filter(training_type=type_filter)

    attempts_by_record_id = {
        a.training_record_id: a
        for a in TrainingCourseExamAttempt.objects.filter(training_record__in=records)
    }
    rows = [{'record': r, 'exam_attempt': attempts_by_record_id.get(r.id)} for r in records]

    context = {
        'rows': rows,
        'employees': employee.objects.filter(is_active=True),
        'status_choices': TrainingRecord.STATUS_CHOICES,
        'type_choices': TrainingRecord.TYPE_CHOICES,
        'employee_filter': employee_filter,
        'status_filter': status_filter,
        'type_filter': type_filter,
    }
    return render(request, 'myapp/training/progress.html', context)


@login_required
@module_required('training')
def training_record_add(request):
    if request.method == 'POST':
        form = TrainingRecordForm(request.POST)
        if form.is_valid():
            record = form.save()
            if record.status == 'passed':
                _bump_skill_level_on_pass(record.employee, record.course)
            return redirect('training_progress')
    else:
        form = TrainingRecordForm()
    return render(request, 'myapp/training/record_form.html', {'form': form})


@login_required
@superuser_required
@require_POST
def training_record_delete(request, record_id):
    record = get_object_or_404(TrainingRecord, id=record_id)
    record.delete()
    return redirect('training_progress')


@login_required
@module_required('training')
@require_POST
def training_record_approve(request, record_id):
    record = get_object_or_404(TrainingRecord, id=record_id)
    was_passed = record.status == 'passed'
    record.status = 'passed'
    record.approved_by = request.user
    record.save()
    if not was_passed:
        _bump_skill_level_on_pass(record.employee, record.course)
    return redirect('training_progress')


@login_required
def training_courses(request):
    q = request.GET.get('q', '').strip()
    courses = TrainingCourse.objects.select_related('skill').prefetch_related('materials', 'quiz_questions').all()
    if q:
        courses = courses.filter(name__icontains=q)
    context = {'courses': courses, 'search_query': q}
    return render(request, 'myapp/training/courses.html', context)


@login_required
@module_required('training')
def training_course_add(request):
    if request.method == 'POST':
        form = TrainingCourseForm(request.POST)
        if form.is_valid():
            course = form.save()
            return redirect('training_course_edit', course_id=course.id)
    else:
        form = TrainingCourseForm()
    return render(request, 'myapp/training/course_form.html', {'form': form})


@login_required
@superuser_required
@require_POST
def training_course_delete(request, course_id):
    course = get_object_or_404(TrainingCourse, id=course_id)
    course.delete()
    return redirect('training_courses')


SKILL_LEVEL_UP_PASS_COUNTS = {2: 5, 3: 10}  # level -> จำนวนครั้งสอบผ่านที่ต้องมี (L1 = ผ่านครั้งแรก)


def _bump_skill_level_on_pass(emp, course):
    if not course.skill_id:
        return
    passed_count = TrainingRecord.objects.filter(
        employee=emp, course__skill_id=course.skill_id, status='passed'
    ).count()
    if passed_count >= SKILL_LEVEL_UP_PASS_COUNTS[3]:
        new_level = 3
    elif passed_count >= SKILL_LEVEL_UP_PASS_COUNTS[2]:
        new_level = 2
    elif passed_count >= 1:
        new_level = 1
    else:
        new_level = 0
    level_obj, created = EmployeeSkillLevel.objects.get_or_create(
        employee=emp, skill=course.skill, defaults={'level': new_level})
    if not created and level_obj.level < new_level:
        level_obj.level = new_level
        level_obj.save(update_fields=['level'])


def _build_profile_context(emp):
    skill_levels = EmployeeSkillLevel.objects.filter(employee=emp).select_related('skill').order_by('skill__display_order')
    skill_rows = [{'skill': sl.skill, 'level': sl.level, 'pct': round(sl.level / 3 * 100)} for sl in skill_levels]

    today = timezone.localdate()
    records = TrainingRecord.objects.filter(employee=emp).select_related('course').order_by('-date')
    record_rows = []
    for r in records:
        is_expired = False
        is_expiring_soon = False
        if r.status == 'passed' and r.course.expiry_months:
            expiry_date = _add_interval(r.date, r.course.expiry_months, 'month')
            is_expired = expiry_date < today
            is_expiring_soon = not is_expired and (expiry_date - today).days <= 30
        record_rows.append({'record': r, 'is_expired': is_expired, 'is_expiring_soon': is_expiring_soon})

    exam_scores = TrainingExamScore.objects.filter(employee=emp).order_by('-exam_date')
    best_exam_score = exam_scores.aggregate(m=Max('score'))['m']

    course_exam_attempts = TrainingCourseExamAttempt.objects.filter(employee=emp).select_related('course').order_by('-submitted_at')

    return {
        'employee': emp,
        'skill_rows': skill_rows,
        'record_rows': record_rows,
        'exam_scores': exam_scores,
        'best_exam_score': best_exam_score,
        'course_exam_attempts': course_exam_attempts,
    }


@login_required
def training_profile(request, employee_id):
    emp = get_object_or_404(employee, id=employee_id)
    context = _build_profile_context(emp)
    return render(request, 'myapp/training/profile.html', context)


@login_required
def training_profile_print(request, employee_id):
    emp = get_object_or_404(employee, id=employee_id)
    context = _build_profile_context(emp)
    return render(request, 'myapp/training/profile_print.html', context)


@login_required
def training_certificate(request, record_id):
    record = get_object_or_404(TrainingRecord.objects.select_related('employee', 'course'), id=record_id)
    if record.status != 'passed':
        raise Http404('ยังไม่ผ่านการฝึกอบรม ไม่สามารถออกใบรับรองได้')
    context = {'record': record}
    return render(request, 'myapp/training/certificate.html', context)


def _career_step_sections(step):
    fields = [
        ('ตำแหน่งหน้าที่', step.position_duty),
        ('ขอบเขตหน้าที่', step.scope),
        ('ผลประโยชน์ที่ได้รับ', step.benefits),
        ('หมายเหตุ/อื่นๆ', step.notes),
    ]
    return [{'label': label, 'content': content} for label, content in fields if content]


@login_required
def training_career(request, employee_id=None):
    emp = None
    steps_qs = CareerLadderStep.objects.all()
    step_names = list(steps_qs.values_list('name', flat=True))
    current_step_index = None
    if employee_id:
        emp = get_object_or_404(employee, id=employee_id)
        if emp.group in step_names:
            current_step_index = step_names.index(emp.group)

    steps = [{'id': s.id, 'index': i, 'name': s.name, 'is_current': i == current_step_index, 'sections': _career_step_sections(s)}
             for i, s in enumerate(steps_qs)]

    context = {
        'employee': emp,
        'steps': steps,
        'employees': employee.objects.filter(is_active=True),
    }
    return render(request, 'myapp/training/career.html', context)


@login_required
@module_required('training')
def training_career_step_add(request):
    if request.method == 'POST':
        form = CareerLadderStepForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('training_career')
    else:
        form = CareerLadderStepForm()
    return render(request, 'myapp/training/career_step_form.html', {'form': form})


@login_required
@module_required('training')
def training_career_step_edit(request, step_id):
    step = get_object_or_404(CareerLadderStep, id=step_id)
    if request.method == 'POST':
        form = CareerLadderStepForm(request.POST, instance=step)
        if form.is_valid():
            form.save()
            return redirect('training_career')
    else:
        form = CareerLadderStepForm(instance=step)
    return render(request, 'myapp/training/career_step_form.html', {'form': form, 'step': step})


@login_required
@superuser_required
@require_POST
def training_career_step_delete(request, step_id):
    step = get_object_or_404(CareerLadderStep, id=step_id)
    step.delete()
    return redirect('training_career')


@login_required
def training_gap(request):
    """วิเคราะห์ช่องว่างทักษะรายฝ่าย: นับระดับพอดี (L0 รวมคนที่ยังไม่ประเมิน) เทียบเป้า 70/20/10 เหมือนหน้า Overview; สีการ์ดดูเฉพาะ L0 และ L1"""
    division_depts = dict(DEPARTMENT_CHOICES)
    active_qs = employee.objects.filter(is_active=True)
    division_defs = [
        ('eng', 'ฝ่ายวิศวกรรมจักรกล'),
        ('prod', 'ฝ่ายผลิต'),
    ]
    skills = list(TrainingSkill.objects.all().order_by('display_order'))

    divisions = []
    for key, name in division_defs:
        codes = [code for code, _ in division_depts.get(name, [])]
        emp_qs = active_qs.filter(department__in=codes)
        total = emp_qs.count()
        t1, t2, t3 = _training_split_targets(total)

        level_counts = {}
        for row in EmployeeSkillLevel.objects.filter(
            employee_id__in=emp_qs.values('id')
        ).values('skill', 'level').annotate(c=Count('id')):
            level_counts[(row['skill'], row['level'])] = row['c']

        gap_rows = []
        for sk in skills:
            l1 = level_counts.get((sk.id, 1), 0)
            l2 = level_counts.get((sk.id, 2), 0)
            l3 = level_counts.get((sk.id, 3), 0)
            l0 = total - l1 - l2 - l3  # L0 + ยังไม่ประเมิน

            if total and l0 / total > 0.3:
                severity = 'critical'
                recommendation = f'เร่งจัดอบรมพื้นฐานด้าน {sk.name} ด่วน (ยังไม่ถึง L1 {l0} คน)'
            elif l1 < t1:
                severity = 'warning'
                recommendation = f'วางแผนจัด Workshop เพิ่มเติมสำหรับทักษะ {sk.name} (L1 ยังขาดอีก {t1 - l1} คน)'
            else:
                severity = 'good'
                recommendation = f'ทักษะ {sk.name} อยู่ในเกณฑ์ดี ควรรักษาระดับต่อไป'

            def seg(count):
                return round(count / total * 100, 1) if total else 0

            gap_rows.append({
                'skill': sk, 'severity': severity, 'recommendation': recommendation,
                'l0': l0, 'l1': l1, 'l2': l2, 'l3': l3,
                'l0_pct': seg(l0), 'l1_pct': seg(l1), 'l2_pct': seg(l2), 'l3_pct': seg(l3),
            })

        divisions.append({
            'key': key, 'name': name, 'total': total,
            'target_l1': t1, 'target_l2': t2, 'target_l3': t3,
            'gap_rows': gap_rows,
        })

    return render(request, 'myapp/training/gap.html', {'divisions': divisions})


# ----- คลังหลักสูตร: เอกสาร/วิดีโอการเรียน -----

@login_required
@module_required('training')
def training_course_edit(request, course_id):
    course = get_object_or_404(TrainingCourse, id=course_id)
    if request.method == 'POST':
        form = TrainingCourseForm(request.POST, instance=course)
        if form.is_valid():
            form.save()
            return redirect('training_course_edit', course_id=course.id)
    else:
        form = TrainingCourseForm(instance=course)

    materials = course.materials.all()
    context = {
        'course': course,
        'form': form,
        'documents': [m for m in materials if m.material_type == 'document'],
        'videos': [m for m in materials if m.material_type == 'video'],
        'question_count': course.quiz_questions.filter(is_active=True).count(),
    }
    return render(request, 'myapp/training/course_edit.html', context)


@login_required
@module_required('training')
@require_POST
def training_course_material_upload(request, course_id):
    course = get_object_or_404(TrainingCourse, id=course_id)
    uploaded = request.FILES.get('file')
    material_type = request.POST.get('material_type')
    title = request.POST.get('title', '').strip()

    if not uploaded or material_type not in ('document', 'video'):
        return JsonResponse({'success': False, 'error': 'ข้อมูลไม่ครบถ้วน'})

    ext = os.path.splitext(uploaded.name)[1].lower()
    allowed = ALLOWED_VIDEO_EXTENSIONS if material_type == 'video' else ALLOWED_DOCUMENT_EXTENSIONS
    if ext not in allowed:
        return JsonResponse({'success': False, 'error': f'นามสกุลไฟล์ {ext} ไม่ได้รับอนุญาตสำหรับประเภทนี้'})

    if uploaded.size > TRAINING_MATERIAL_MAX_UPLOAD_BYTES:
        max_mb = TRAINING_MATERIAL_MAX_UPLOAD_BYTES // (1024 * 1024)
        return JsonResponse({'success': False, 'error': f'ไฟล์ใหญ่เกิน {max_mb} MB ({uploaded.size // (1024*1024)} MB)'})

    material = TrainingCourseMaterial.objects.create(
        course=course, material_type=material_type,
        title=title or uploaded.name,
        file=uploaded,
        display_order=course.materials.count(),
    )
    return JsonResponse({
        'success': True,
        'id': material.id,
        'title': material.title,
        'material_type': material.material_type,
        'file_url': material.file.url,
        'is_video': material.material_type == 'video',
    })


@login_required
@superuser_required
@require_POST
def training_course_material_delete(request, material_id):
    material = get_object_or_404(TrainingCourseMaterial, id=material_id)
    course_id = material.course_id
    material.delete()
    return redirect('training_course_edit', course_id=course_id)


# ----- คลังหลักสูตร: คลังคำถามแบบทดสอบ -----

@login_required
@module_required('training')
def training_quiz_manage(request, course_id):
    course = get_object_or_404(TrainingCourse, id=course_id)
    questions = course.quiz_questions.prefetch_related('choices').all()
    context = {'course': course, 'questions': questions}
    return render(request, 'myapp/training/quiz_manage.html', context)


def _validate_correct_choice(formset, correct_index):
    """ตรวจสอบว่าเลือกคำตอบที่ถูกต้องไว้ 1 ข้อ และตัวเลือกนั้นมีข้อความจริง (ไม่ใช่แถวว่างที่ formset จะข้ามไป)"""
    if correct_index is None or not correct_index.isdigit():
        return False
    idx = int(correct_index)
    if idx >= len(formset.forms):
        return False
    return bool(formset.forms[idx].cleaned_data.get('choice_text', '').strip())


def _finalize_choices(formset, correct_index):
    """ตั้งค่า is_correct ตามข้อที่เลือก และเรียงลำดับ display_order ตามลำดับที่ส่งมา (เนื่องจากฟอร์มไม่ให้ผู้ใช้กรอกลำดับเอง)"""
    idx = int(correct_index)
    for i, cform in enumerate(formset.forms):
        if cform.cleaned_data.get('DELETE'):
            continue
        instance = cform.instance
        if instance.pk:
            is_correct = (i == idx)
            instance.is_correct = is_correct
            instance.display_order = i
            instance.save(update_fields=['is_correct', 'display_order'])


@login_required
@module_required('training')
def training_quiz_question_add(request, course_id):
    course = get_object_or_404(TrainingCourse, id=course_id)
    question = TrainingQuizQuestion(course=course)
    formset_error = None
    correct_choice_initial = None

    if request.method == 'POST':
        question_form = TrainingQuizQuestionForm(request.POST)
        formset = TrainingQuizChoiceFormSet(request.POST, instance=question)
        correct_index = request.POST.get('correct_choice')
        correct_choice_initial = int(correct_index) if correct_index and correct_index.isdigit() else None

        if question_form.is_valid() and formset.is_valid():
            if _validate_correct_choice(formset, correct_index):
                question = question_form.save(commit=False)
                question.course = course
                question.display_order = TrainingQuizQuestion.objects.filter(course=course).count()
                question.save()
                formset.instance = question
                formset.save()
                _finalize_choices(formset, correct_index)
                return redirect('training_quiz_manage', course_id=course.id)
            formset_error = 'กรุณาเลือกคำตอบที่ถูกต้อง 1 ข้อ (ตัวเลือกที่เลือกต้องมีข้อความคำตอบ)'
    else:
        question_form = TrainingQuizQuestionForm()
        formset = TrainingQuizChoiceFormSet(instance=question)

    context = {
        'course': course, 'question_form': question_form, 'formset': formset,
        'formset_error': formset_error, 'correct_choice_initial': correct_choice_initial,
    }
    return render(request, 'myapp/training/quiz_question_form.html', context)


@login_required
@module_required('training')
def training_quiz_question_edit(request, question_id):
    question = get_object_or_404(TrainingQuizQuestion, id=question_id)
    course = question.course
    formset_error = None
    correct_choice_initial = None

    if request.method == 'POST':
        question_form = TrainingQuizQuestionForm(request.POST, instance=question)
        formset = TrainingQuizChoiceFormSet(request.POST, instance=question)
        correct_index = request.POST.get('correct_choice')
        correct_choice_initial = int(correct_index) if correct_index and correct_index.isdigit() else None

        if question_form.is_valid() and formset.is_valid():
            if _validate_correct_choice(formset, correct_index):
                question_form.save()
                formset.save()
                _finalize_choices(formset, correct_index)
                return redirect('training_quiz_manage', course_id=course.id)
            formset_error = 'กรุณาเลือกคำตอบที่ถูกต้อง 1 ข้อ (ตัวเลือกที่เลือกต้องมีข้อความคำตอบ)'
    else:
        question_form = TrainingQuizQuestionForm(instance=question)
        formset = TrainingQuizChoiceFormSet(instance=question)
        existing_choices = list(question.choices.all())
        correct_choice_initial = next((i for i, c in enumerate(existing_choices) if c.is_correct), None)

    context = {
        'course': course, 'question': question, 'question_form': question_form, 'formset': formset,
        'formset_error': formset_error, 'correct_choice_initial': correct_choice_initial,
    }
    return render(request, 'myapp/training/quiz_question_form.html', context)


@login_required
@superuser_required
@require_POST
def training_quiz_question_delete(request, question_id):
    question = get_object_or_404(TrainingQuizQuestion, id=question_id)
    course_id = question.course_id
    question.delete()
    return redirect('training_quiz_manage', course_id=course_id)


# ----- โหมด Kiosk: พนักงานดูสื่อการเรียนแล้วสอบทันที -----

EXAM_QUESTION_SAMPLE_SIZE = 10


def _grade_course_exam(questions, submitted_answers):
    """questions: list ของ TrainingQuizQuestion ที่สุ่มมาใช้ในการสอบครั้งนี้ (แต่ละคำถามมีคำตอบที่ถูกเพียง 1 ข้อ)
    submitted_answers: dict {question_id: selected_choice_id หรือ None}
    ถูก = 100% ของข้อนั้น, ผิด = 0%
    """
    total = len(questions)
    fully_correct = 0
    results = []
    for q in questions:
        correct_choice = next((c for c in q.choices.all() if c.is_correct), None)
        selected_id = submitted_answers.get(q.id)
        is_correct = bool(correct_choice and selected_id == correct_choice.id)
        if is_correct:
            fully_correct += 1
        results.append((q, selected_id, is_correct))
    overall_score = round(fully_correct / total * 100, 2) if total else 0
    return overall_score, fully_correct, total, results


@login_required
def training_learn(request, course_id):
    course = get_object_or_404(TrainingCourse, id=course_id)
    context = {
        'course': course,
        'employees': employee.objects.filter(is_active=True),
        'department_choices': DEPARTMENT_CHOICES,
    }
    return render(request, 'myapp/training/learn_picker.html', context)


@login_required
def training_learn_detail(request, course_id, employee_id):
    course = get_object_or_404(TrainingCourse, id=course_id)
    emp = get_object_or_404(employee, id=employee_id)
    materials = course.materials.all()
    context = {
        'course': course,
        'employee': emp,
        'documents': [m for m in materials if m.material_type == 'document'],
        'videos': [m for m in materials if m.material_type == 'video'],
        'has_quiz': course.quiz_questions.filter(is_active=True).exists(),
    }
    return render(request, 'myapp/training/learn_detail.html', context)


@login_required
@require_POST
def training_mark_video_watched(request, course_id, employee_id):
    course = get_object_or_404(TrainingCourse, id=course_id)
    emp = get_object_or_404(employee, id=employee_id)
    record, _ = TrainingRecord.objects.get_or_create(
        employee=emp, course=course, training_type='online',
        defaults={'date': timezone.localdate()},
    )
    record.video_completed_at = timezone.now()
    record.save(update_fields=['video_completed_at'])
    return JsonResponse({'ok': True})


@login_required
def training_exam_take(request, course_id, employee_id):
    course = get_object_or_404(TrainingCourse, id=course_id)
    emp = get_object_or_404(employee, id=employee_id)

    if request.method == 'POST':
        question_ids = [int(v) for v in request.POST.getlist('question_ids') if v.isdigit()]
        questions = list(
            course.quiz_questions.filter(is_active=True, id__in=question_ids).prefetch_related('choices')
        )

        submitted_answers = {}
        for q in questions:
            val = request.POST.get(f'q_{q.id}')
            submitted_answers[q.id] = int(val) if val and val.isdigit() else None

        overall_score, fully_correct, total, results = _grade_course_exam(questions, submitted_answers)

        today = timezone.localdate()
        attempt_no = TrainingCourseExamAttempt.objects.filter(employee=emp, course=course).count() + 1
        attempt = TrainingCourseExamAttempt.objects.create(
            employee=emp, course=course, attempt_no=attempt_no,
            total_questions=total, fully_correct_count=fully_correct, score=overall_score,
            passed=(overall_score >= EXAM_PASS_SCORE),
        )
        for q, selected_id, is_correct in results:
            answer = TrainingCourseExamAnswer.objects.create(
                attempt=attempt, question=q,
                question_score=(100 if is_correct else 0), is_fully_correct=is_correct,
            )
            if selected_id:
                answer.selected_choices.set([selected_id])

        existing_record = TrainingRecord.objects.filter(employee=emp, course=course, training_type='online').first()
        was_passed = existing_record.status == 'passed' if existing_record else False

        record, _ = TrainingRecord.objects.update_or_create(
            employee=emp, course=course, training_type='online',
            defaults={'date': today, 'score': overall_score,
                      'status': 'passed' if attempt.passed else 'failed'},
        )
        attempt.training_record = record
        attempt.save(update_fields=['training_record'])

        if not was_passed and record.status == 'passed':
            _bump_skill_level_on_pass(emp, course)

        return redirect('training_exam_result', course_id=course.id, employee_id=emp.id, attempt_id=attempt.id)

    record = TrainingRecord.objects.filter(employee=emp, course=course, training_type='online').first()
    last_attempt = TrainingCourseExamAttempt.objects.filter(
        employee=emp, course=course
    ).order_by('-submitted_at').first()

    video_ready = bool(
        record and record.video_completed_at and (
            last_attempt is None or record.video_completed_at > last_attempt.submitted_at
        )
    )
    if not video_ready:
        messages.error(request, 'กรุณาดูวิดีโอการเรียนให้ครบก่อนทำแบบทดสอบ')
        return redirect('training_learn_detail', course_id=course.id, employee_id=emp.id)

    all_active_questions = list(course.quiz_questions.filter(is_active=True).prefetch_related('choices'))
    sample_size = min(EXAM_QUESTION_SAMPLE_SIZE, len(all_active_questions))
    questions = random.sample(all_active_questions, sample_size) if sample_size else []

    exam_rows = []
    for q in questions:
        choices = list(q.choices.all())
        random.shuffle(choices)
        exam_rows.append({'question': q, 'choices': choices})

    context = {'course': course, 'employee': emp, 'exam_rows': exam_rows}
    return render(request, 'myapp/training/exam_take.html', context)


@login_required
def training_exam_result(request, course_id, employee_id, attempt_id):
    course = get_object_or_404(TrainingCourse, id=course_id)
    emp = get_object_or_404(employee, id=employee_id)
    attempt = get_object_or_404(TrainingCourseExamAttempt, id=attempt_id, course=course, employee=emp)
    context = {
        'course': course,
        'employee': emp,
        'attempt': attempt,
        'exam_pass_score': EXAM_PASS_SCORE,
    }
    return render(request, 'myapp/training/exam_result.html', context)


@login_required
@module_required('equipment')
def equipment_change_code(request, eq_id):
    equipment = get_object_or_404(Equipment, equipment_id=eq_id)

    if request.method == 'POST':
        new_id = (request.POST.get('new_equipment_id') or '').strip()

        if not new_id:
            messages.error(request, 'กรุณาระบุรหัสเครื่องจักรใหม่')
        elif new_id == eq_id:
            messages.error(request, 'รหัสใหม่ต้องไม่ซ้ำกับรหัสเดิม')
        elif Equipment.objects.filter(equipment_id=new_id).exists():
            messages.error(request, f'รหัสเครื่องจักร "{new_id}" ถูกใช้งานแล้ว')
        else:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute('PRAGMA defer_foreign_keys = 1')

                Equipment.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                PMSchedule.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                EquipmentBOM.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                CBMVisualTest.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                CBMVibration.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                CBMThermoscan.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                CBMOilAnalysis.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                CBMAcoustic.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                PMPlan.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                WorkOrder.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                EquipmentLink.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                EquipmentLink.objects.filter(linked_equipment_id=eq_id).update(linked_equipment_id=new_id)
                MaintenanceLog.objects.filter(equipment_fk_id=eq_id).update(equipment_fk_id=new_id)
                RepairDocument.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)
                InventoryTransaction.objects.filter(equipment_id=eq_id).update(equipment_id=new_id)

            messages.success(request, f'เปลี่ยนรหัสเครื่องจักรจาก "{eq_id}" เป็น "{new_id}" เรียบร้อยแล้ว')
            return redirect('equipment_form_edit', eq_id=new_id)

    return render(request, 'myapp/equipment_change_code.html', {'equipment': equipment})


# ==========================================
# Manual Library Module (คู่มือปฏิบัติงานเครื่องจักร)
# ==========================================

MANUAL_FORMSET_CONFIG = [
    ('safety',         ManualSafetyItemFormSet),
    ('parts',          ManualPartItemFormSet),
    ('precheck',       ManualPrecheckItemFormSet),
    ('steps',          ManualOperatingStepFormSet),
    ('maint_daily',    ManualMaintenanceDailyItemFormSet),
    ('maint_periodic', ManualMaintenancePeriodicItemFormSet),
    ('troubleshoot',   ManualTroubleshootItemFormSet),
    ('specs',          ManualSpecItemFormSet),
]


@login_required
def manual_list(request):
    manuals = Manual.objects.all().order_by('-updated_at')
    return render(request, 'myapp/manual_list.html', {'manuals': manuals})


@login_required
@module_required('general')
def manual_add(request):
    manual = Manual()
    if request.method == 'POST':
        form = ManualForm(request.POST)
        formsets = {key: Cls(request.POST, prefix=key, instance=manual) for key, Cls in MANUAL_FORMSET_CONFIG}
        if form.is_valid() and all(fs.is_valid() for fs in formsets.values()):
            with transaction.atomic():
                manual = form.save(commit=False)
                manual.created_by = request.user
                manual.save()
                for fs in formsets.values():
                    fs.instance = manual
                    fs.save()
            messages.success(request, f'สร้างคู่มือ "{manual.machine_name}" เรียบร้อยแล้ว')
            return redirect('manual_detail', manual_id=manual.id)
    else:
        form = ManualForm()
        formsets = {key: Cls(prefix=key, instance=manual) for key, Cls in MANUAL_FORMSET_CONFIG}

    return render(request, 'myapp/manual_form.html', {
        'form': form, 'formsets': formsets, 'is_edit': False,
    })


@login_required
@module_required('general')
def manual_edit(request, manual_id):
    manual = get_object_or_404(Manual, id=manual_id)
    if request.method == 'POST':
        form = ManualForm(request.POST, instance=manual)
        formsets = {key: Cls(request.POST, prefix=key, instance=manual) for key, Cls in MANUAL_FORMSET_CONFIG}
        if form.is_valid() and all(fs.is_valid() for fs in formsets.values()):
            with transaction.atomic():
                manual = form.save()
                for fs in formsets.values():
                    fs.instance = manual
                    fs.save()
            messages.success(request, f'บันทึกคู่มือ "{manual.machine_name}" เรียบร้อยแล้ว')
            return redirect('manual_detail', manual_id=manual.id)
    else:
        form = ManualForm(instance=manual)
        formsets = {key: Cls(prefix=key, instance=manual) for key, Cls in MANUAL_FORMSET_CONFIG}

    return render(request, 'myapp/manual_form.html', {
        'form': form, 'formsets': formsets, 'is_edit': True, 'manual': manual,
    })


@login_required
def manual_detail(request, manual_id):
    manual = get_object_or_404(Manual, id=manual_id)
    return render(request, 'myapp/manual_detail.html', {'manual': manual})


@login_required
@superuser_required
def manual_delete(request, manual_id):
    manual = get_object_or_404(Manual, id=manual_id)
    if request.method == 'POST':
        name = manual.machine_name
        manual.delete()
        messages.success(request, f'ลบคู่มือ "{name}" เรียบร้อยแล้ว')
    return redirect('manual_list')


# ===== Task Manager Module =====

MACHINE_TASK_VIBRATION_FIELDS = [
    ('amp', 'Amp'),
    ('de_ge', 'DE (gE)'),
    ('de_v', 'DE (V)'),
    ('de_h', 'DE (H)'),
    ('de_a', 'DE (A)'),
    ('de_m', 'DE (M)'),
    ('nde_ge', 'NDE (gE)'),
    ('nde_v', 'NDE (V)'),
    ('nde_h', 'NDE (H)'),
    ('nde_a', 'NDE (A)'),
    ('nde_m', 'NDE (M)'),
    ('temp_de', 'Temp.(DE)'),
    ('temp_frame', 'Temp.(FRAME)'),
    ('temp_nde', 'Temp.(NDE)'),
]


def _process_equipment_options():
    """คืน (active_process_names, active_process_set, equipment_by_process dict) สำหรับ cascade dropdown กระบวนการ→เครื่องจักร"""
    active_names = list(
        ProcessCategory.objects.filter(is_active=True).order_by('name').values_list('name', flat=True)
    )
    active_set = set(active_names)
    equipment_rows = Equipment.objects.filter(is_active=True).order_by('equipment_id').values(
        'equipment_id', 'name', 'process', 'power_kw', 'rpm_input', 'rpm'
    )
    equipment_by_process = {}
    for row in equipment_rows:
        key = row['process'] if row['process'] in active_set else PROCESS_OTHER_BUCKET
        equipment_by_process.setdefault(key, []).append(row)
    return active_names, active_set, equipment_by_process


def _scoped_equipment_for(eq, active_set, equipment_by_process):
    """คืน (effective_process, scoped_equipment_rows) — เครื่องจักรปัจจุบันเลือกได้เสมอ แม้ is_active=False หรือ process ไม่ตรง bucket"""
    proc = eq.process if eq else None
    effective_process = proc if proc in active_set else PROCESS_OTHER_BUCKET
    scoped = list(equipment_by_process.get(effective_process, []))
    if eq and not any(r['equipment_id'] == eq.equipment_id for r in scoped):
        scoped.insert(0, {
            'equipment_id': eq.equipment_id, 'name': eq.name,
            'power_kw': eq.power_kw, 'rpm_input': eq.rpm_input, 'rpm': eq.rpm,
        })
    return effective_process, scoped


@login_required
def task_manager_hub(request):
    def _counts(qs):
        total = qs.count()
        pending = qs.exclude(status='done').count()
        return total, pending

    machine_total, machine_pending = _counts(MachineTask.objects.all())
    cip_total, cip_pending = _counts(WaterCIPTest.objects.all())
    steam_total, steam_pending = _counts(SteamLeakTest.objects.all())
    flushing_total, flushing_pending = _counts(FlushingTest.objects.all())

    cards = [
        {'title': 'เครื่องจักรหมุน / ไฟฟ้า / คอนโทรล', 'subtitle': 'ทดสอบความพร้อมก่อนเดินเครื่อง + Vibration',
         'icon': 'clipboard-check', 'color': 'indigo', 'url': reverse('machine_task_list'),
         'total': machine_total, 'pending': machine_pending},
        {'title': 'ระบบน้ำ (CIP)', 'subtitle': 'Clean in Place — บันทึกค่า pH ต้นทาง/ปลายทาง',
         'icon': 'droplet', 'color': 'sky', 'url': reverse('water_cip_test_list'),
         'total': cip_total, 'pending': cip_pending},
        {'title': 'ระบบไอน้ำ (ตรวจรอยรั่ว)', 'subtitle': 'Checklist ตรวจรอยรั่วไอน้ำรายเครื่องจักร',
         'icon': 'flame', 'color': 'orange', 'url': reverse('steam_leak_test_list'),
         'total': steam_total, 'pending': steam_pending},
        {'title': 'เป่าแป๊ป (Flushing)', 'subtitle': 'เป่าล้างท่อ + ตรวจแผ่นทองแดง',
         'icon': 'wind', 'color': 'cyan', 'url': reverse('flushing_test_list'),
         'total': flushing_total, 'pending': flushing_pending},
    ]
    if _me_can_write(request.user):
        me_total = MEInspection.objects.count()
        me_pending = MEInspection.objects.exclude(status=ME_STATUS_APPROVED).count()
        gear_total, gear_pending = _counts(GearTrialRun.objects.all())
        cards += [
            {'title': 'ใบตรวจสอบซ่อมบำรุงเครื่องจักรหมุน', 'subtitle': 'บันทึกการซ่อม อะไหล่ ค่าวัด และ Vibration พร้อมขั้นตอนอนุมัติ',
             'icon': 'clipboard-check', 'color': 'blue', 'url': reverse('me_inspection_list'),
             'total': me_total, 'pending': me_pending},
            {'title': 'ใบตรวจสอบ Gear Box', 'subtitle': 'ลองเครื่อง No-Load / Load, Vibration และสรุปผล (FM-MM-GB-2026)',
             'icon': 'cog', 'color': 'emerald', 'url': reverse('gear_trial_run_list'),
             'total': gear_total, 'pending': gear_pending},
        ]
    return render(request, 'myapp/task_manager_hub.html', {'cards': cards})


@login_required
def machine_task_list(request):
    tasks = MachineTask.objects.select_related('equipment').all()
    title_filter = request.GET.get('title') or ''
    status_filter = request.GET.get('status') or ''
    if title_filter:
        tasks = tasks.filter(title__icontains=title_filter)
    if status_filter:
        tasks = tasks.filter(status=status_filter)
    tasks = list(tasks)

    active_names, active_set, equipment_by_process = _process_equipment_options()

    for task in tasks:
        task.effective_process, task.scoped_equipment = _scoped_equipment_for(
            task.equipment, active_set, equipment_by_process
        )

    return render(request, 'myapp/machine_task_list.html', {
        'tasks': tasks,
        'form': MachineTaskForm(),
        'process_choices': active_names,
        'status_choices': MachineTask.STATUS_CHOICES,
        'title_filter': title_filter,
        'status_filter': status_filter,
        'title_history': MachineTask.objects.exclude(title='').values_list('title', flat=True).distinct().order_by('title'),
    })


@login_required
@module_required('general')
def machine_task_add(request):
    if request.method == 'POST':
        form = MachineTaskForm(request.POST)
        if form.is_valid():
            task = form.save(commit=False)
            task.updated_by = request.user.username
            task.save()
            messages.success(request, f'เพิ่มงาน "{task.title}" เรียบร้อยแล้ว')
        else:
            messages.error(request, 'เพิ่มงานไม่สำเร็จ กรุณาตรวจสอบข้อมูล')
    return redirect('machine_task_list')


@login_required
@module_required('general')
def machine_task_edit(request, task_id):
    task = get_object_or_404(MachineTask, id=task_id)
    if request.method == 'POST':
        form = MachineTaskForm(request.POST, instance=task)
        if form.is_valid():
            task = form.save(commit=False)
            task.updated_by = request.user.username
            task.save()
            messages.success(request, f'อัปเดตงาน "{task.title}" เรียบร้อยแล้ว')
        else:
            messages.error(request, 'อัปเดตงานไม่สำเร็จ กรุณาตรวจสอบข้อมูล')
    return redirect('machine_task_list')


@login_required
@superuser_required
def machine_task_delete(request, task_id):
    task = get_object_or_404(MachineTask, id=task_id)
    if request.method == 'POST':
        title = task.title
        task.delete()
        messages.success(request, f'ลบงาน "{title}" เรียบร้อยแล้ว')
    return redirect('machine_task_list')


@login_required
def machine_task_detail(request, task_id):
    task = get_object_or_404(MachineTask.objects.select_related('equipment'), id=task_id)
    readings = {r.phase: r for r in task.vibration_readings.all()}
    no_load = readings.get('no_load')
    loaded = readings.get('loaded')

    comparison_rows = [
        {
            'label': label,
            'no_load': getattr(no_load, field, None) if no_load else None,
            'loaded': getattr(loaded, field, None) if loaded else None,
        }
        for field, label in MACHINE_TASK_VIBRATION_FIELDS
    ]

    return render(request, 'myapp/machine_task_detail.html', {
        'task': task,
        'no_load': no_load,
        'loaded': loaded,
        'no_load_form': MachineTaskVibrationForm(instance=no_load),
        'loaded_form': MachineTaskVibrationForm(instance=loaded),
        'comparison_rows': comparison_rows,
        'edit_form': MachineTaskForm(instance=task),
    })


@login_required
@module_required('general')
def machine_task_vibration_save(request, task_id, phase):
    task = get_object_or_404(MachineTask, id=task_id)
    if phase not in dict(MachineTaskVibration.PHASE_CHOICES):
        raise Http404('ไม่พบช่วงการทดสอบที่ระบุ')

    if request.method == 'POST':
        instance = MachineTaskVibration.objects.filter(task=task, phase=phase).first()
        form = MachineTaskVibrationForm(request.POST, instance=instance)
        if form.is_valid():
            reading = form.save(commit=False)
            reading.task = task
            reading.phase = phase
            reading.save()

            phase_label = reading.get_phase_display()
            CBMVibration.objects.create(
                equipment=task.equipment,
                inspection_date=reading.inspection_date,
                inspector=reading.inspector,
                measurement_point=f'[Task Manager] {phase_label} - {task.title}'[:150],
                amp=reading.amp, de_ge=reading.de_ge, de_v=reading.de_v, de_h=reading.de_h,
                de_a=reading.de_a, de_m=reading.de_m, nde_ge=reading.nde_ge, nde_v=reading.nde_v,
                nde_h=reading.nde_h, nde_a=reading.nde_a, nde_m=reading.nde_m,
                temp_de=reading.temp_de, temp_frame=reading.temp_frame, temp_nde=reading.temp_nde,
                status=reading.status,
            )

            if phase == 'no_load' and task.status in ('wait', 'todo'):
                task.status = 'doing'
                task.updated_by = request.user.username
                task.save(update_fields=['status', 'updated_by', 'updated_at'])
            elif phase == 'loaded':
                task.status = 'done'
                task.updated_by = request.user.username
                task.save(update_fields=['status', 'updated_by', 'updated_at'])

            messages.success(request, f'บันทึกข้อมูล {phase_label} เรียบร้อยแล้ว')
        else:
            messages.error(request, 'บันทึกข้อมูลไม่สำเร็จ กรุณาตรวจสอบข้อมูล')

    return redirect('machine_task_detail', task_id=task.id)


# ─── Water CIP Test (ทดสอบระบบน้ำ - Clean in Place) ──────────────────────────

@login_required
def water_cip_test_list(request):
    tests = WaterCIPTest.objects.select_related('start_equipment', 'end_equipment').annotate(
        ph_reading_count=Count('ph_readings'),
    )
    title_filter = request.GET.get('title') or ''
    status_filter = request.GET.get('status') or ''
    if title_filter:
        tests = tests.filter(title__icontains=title_filter)
    if status_filter:
        tests = tests.filter(status=status_filter)

    return render(request, 'myapp/water_cip_test_list.html', {
        'tests': tests,
        'status_choices': WaterCIPTest.STATUS_CHOICES,
        'title_filter': title_filter,
        'status_filter': status_filter,
    })


def _water_cip_test_form_context(request, test):
    active_names, active_set, equipment_by_process = _process_equipment_options()
    start_process, start_scoped = _scoped_equipment_for(
        test.start_equipment if test.pk else None, active_set, equipment_by_process)
    end_process, end_scoped = _scoped_equipment_for(
        test.end_equipment if test.pk else None, active_set, equipment_by_process)
    context_extra = {
        'process_choices': active_names,
        'start_process': start_process,
        'end_process': end_process,
        'start_scoped_equipment': start_scoped,
        'end_scoped_equipment': end_scoped,
    }
    if request.method == 'POST':
        form = WaterCIPTestForm(request.POST, instance=test)
        formset = WaterCIPPhReadingFormSet(request.POST, prefix='ph', instance=test)
    else:
        form = WaterCIPTestForm(instance=test)
        formset = WaterCIPPhReadingFormSet(prefix='ph', instance=test)
    return form, formset, context_extra


@login_required
@module_required('general')
def water_cip_test_add(request):
    test = WaterCIPTest()
    form, formset, context_extra = _water_cip_test_form_context(request, test)
    if request.method == 'POST':
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                test = form.save(commit=False)
                test.updated_by = request.user.username
                test.save()
                formset.instance = test
                formset.save()
            messages.success(request, f'สร้างงานทดสอบระบบน้ำ "{test.title}" เรียบร้อยแล้ว')
            return redirect('water_cip_test_list')
        messages.error(request, 'บันทึกไม่สำเร็จ กรุณาตรวจสอบข้อมูล')

    return render(request, 'myapp/water_cip_test_form.html', {
        'form': form, 'formset': formset, 'is_edit': False, **context_extra,
    })


@login_required
@module_required('general')
def water_cip_test_edit(request, test_id):
    test = get_object_or_404(WaterCIPTest, id=test_id)
    form, formset, context_extra = _water_cip_test_form_context(request, test)
    if request.method == 'POST':
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                test = form.save(commit=False)
                test.updated_by = request.user.username
                test.save()
                formset.instance = test
                formset.save()
            messages.success(request, f'บันทึกงานทดสอบระบบน้ำ "{test.title}" เรียบร้อยแล้ว')
            return redirect('water_cip_test_list')
        messages.error(request, 'บันทึกไม่สำเร็จ กรุณาตรวจสอบข้อมูล')

    return render(request, 'myapp/water_cip_test_form.html', {
        'form': form, 'formset': formset, 'is_edit': True, 'test': test, **context_extra,
    })


@login_required
@superuser_required
def water_cip_test_delete(request, test_id):
    test = get_object_or_404(WaterCIPTest, id=test_id)
    if request.method == 'POST':
        title = test.title
        test.delete()
        messages.success(request, f'ลบงานทดสอบระบบน้ำ "{title}" เรียบร้อยแล้ว')
    return redirect('water_cip_test_list')


# ─── Steam Leak Test (ทดสอบระบบไอน้ำ - ตรวจรอยรั่ว) ──────────────────────────

@login_required
def steam_leak_test_list(request):
    tests = SteamLeakTest.objects.select_related('equipment').annotate(
        check_item_count=Count('check_items'),
        abnormal_count=Count('check_items', filter=Q(check_items__result='abnormal')),
    )
    title_filter = request.GET.get('title') or ''
    status_filter = request.GET.get('status') or ''
    if title_filter:
        tests = tests.filter(title__icontains=title_filter)
    if status_filter:
        tests = tests.filter(status=status_filter)

    return render(request, 'myapp/steam_leak_test_list.html', {
        'tests': tests,
        'status_choices': SteamLeakTest.STATUS_CHOICES,
        'title_filter': title_filter,
        'status_filter': status_filter,
    })


def _steam_leak_test_form_context(request, test):
    active_names, active_set, equipment_by_process = _process_equipment_options()
    effective_process, scoped_equipment = _scoped_equipment_for(
        test.equipment if test.pk else None, active_set, equipment_by_process)
    context_extra = {
        'process_choices': active_names,
        'effective_process': effective_process,
        'scoped_equipment': scoped_equipment,
    }
    if request.method == 'POST':
        form = SteamLeakTestForm(request.POST, instance=test)
        formset = SteamLeakCheckItemFormSet(request.POST, prefix='items', instance=test)
    else:
        form = SteamLeakTestForm(instance=test)
        formset = SteamLeakCheckItemFormSet(prefix='items', instance=test)
    return form, formset, context_extra


@login_required
@module_required('general')
def steam_leak_test_add(request):
    test = SteamLeakTest()
    form, formset, context_extra = _steam_leak_test_form_context(request, test)
    if request.method == 'POST':
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                test = form.save(commit=False)
                test.updated_by = request.user.username
                test.save()
                formset.instance = test
                formset.save()
            messages.success(request, f'สร้างงานตรวจรอยรั่วไอน้ำ "{test.title}" เรียบร้อยแล้ว')
            return redirect('steam_leak_test_list')
        messages.error(request, 'บันทึกไม่สำเร็จ กรุณาตรวจสอบข้อมูล')

    return render(request, 'myapp/steam_leak_test_form.html', {
        'form': form, 'formset': formset, 'is_edit': False, **context_extra,
    })


@login_required
@module_required('general')
def steam_leak_test_edit(request, test_id):
    test = get_object_or_404(SteamLeakTest, id=test_id)
    form, formset, context_extra = _steam_leak_test_form_context(request, test)
    if request.method == 'POST':
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                test = form.save(commit=False)
                test.updated_by = request.user.username
                test.save()
                formset.instance = test
                formset.save()
            messages.success(request, f'บันทึกงานตรวจรอยรั่วไอน้ำ "{test.title}" เรียบร้อยแล้ว')
            return redirect('steam_leak_test_list')
        messages.error(request, 'บันทึกไม่สำเร็จ กรุณาตรวจสอบข้อมูล')

    return render(request, 'myapp/steam_leak_test_form.html', {
        'form': form, 'formset': formset, 'is_edit': True, 'test': test, **context_extra,
    })


@login_required
@superuser_required
def steam_leak_test_delete(request, test_id):
    test = get_object_or_404(SteamLeakTest, id=test_id)
    if request.method == 'POST':
        title = test.title
        test.delete()
        messages.success(request, f'ลบงานตรวจรอยรั่วไอน้ำ "{title}" เรียบร้อยแล้ว')
    return redirect('steam_leak_test_list')


# ─── Flushing Test (ทดสอบเป่าแป๊ป) ────────────────────────────────────────────

@login_required
def flushing_test_list(request):
    tests = FlushingTest.objects.select_related('equipment').prefetch_related('rounds')
    title_filter = request.GET.get('title') or ''
    status_filter = request.GET.get('status') or ''
    if title_filter:
        tests = tests.filter(title__icontains=title_filter)
    if status_filter:
        tests = tests.filter(status=status_filter)
    tests = list(tests)

    for test in tests:
        rounds = list(test.rounds.all())
        test.round_count = len(rounds)
        plate_rounds = [r for r in rounds if r.has_copper_plate]
        test.latest_plate_result = plate_rounds[-1].passed if plate_rounds else None

    return render(request, 'myapp/flushing_test_list.html', {
        'tests': tests,
        'status_choices': FlushingTest.STATUS_CHOICES,
        'title_filter': title_filter,
        'status_filter': status_filter,
    })


def _flushing_test_form_context(request, test):
    active_names, active_set, equipment_by_process = _process_equipment_options()
    effective_process, scoped_equipment = _scoped_equipment_for(
        test.equipment if test.pk else None, active_set, equipment_by_process)
    context_extra = {
        'process_choices': active_names,
        'effective_process': effective_process,
        'scoped_equipment': scoped_equipment,
    }
    if request.method == 'POST':
        form = FlushingTestForm(request.POST, instance=test)
        formset = FlushingRoundFormSet(request.POST, prefix='rounds', instance=test)
    else:
        form = FlushingTestForm(instance=test)
        formset = FlushingRoundFormSet(prefix='rounds', instance=test)
    return form, formset, context_extra


@login_required
@module_required('general')
def flushing_test_add(request):
    test = FlushingTest()
    form, formset, context_extra = _flushing_test_form_context(request, test)
    if request.method == 'POST':
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                test = form.save(commit=False)
                test.updated_by = request.user.username
                test.save()
                formset.instance = test
                formset.save()
            messages.success(request, f'สร้างงานเป่าแป๊ป "{test.title}" เรียบร้อยแล้ว')
            return redirect('flushing_test_list')
        messages.error(request, 'บันทึกไม่สำเร็จ กรุณาตรวจสอบข้อมูล')

    return render(request, 'myapp/flushing_test_form.html', {
        'form': form, 'formset': formset, 'is_edit': False, **context_extra,
    })


@login_required
@module_required('general')
def flushing_test_edit(request, test_id):
    test = get_object_or_404(FlushingTest, id=test_id)
    form, formset, context_extra = _flushing_test_form_context(request, test)
    if request.method == 'POST':
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                test = form.save(commit=False)
                test.updated_by = request.user.username
                test.save()
                formset.instance = test
                formset.save()
            messages.success(request, f'บันทึกงานเป่าแป๊ป "{test.title}" เรียบร้อยแล้ว')
            return redirect('flushing_test_list')
        messages.error(request, 'บันทึกไม่สำเร็จ กรุณาตรวจสอบข้อมูล')

    return render(request, 'myapp/flushing_test_form.html', {
        'form': form, 'formset': formset, 'is_edit': True, 'test': test, **context_extra,
    })


@login_required
@superuser_required
def flushing_test_delete(request, test_id):
    test = get_object_or_404(FlushingTest, id=test_id)
    if request.method == 'POST':
        title = test.title
        test.delete()
        messages.success(request, f'ลบงานเป่าแป๊ป "{title}" เรียบร้อยแล้ว')
    return redirect('flushing_test_list')


# ==========================================
# 8. Vehicle Service Booking Views (ระบบจองรถบริการ)
# ==========================================

@login_required
def vehicle_list(request):
    vehicles = Vehicle.objects.all().order_by('vehicle_type', 'code')
    return render(request, 'myapp/vehicle/vehicle_list.html', {'vehicles': vehicles})


@login_required
def vehicle_add(request):
    if request.method == 'POST':
        form = VehicleForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'เพิ่มรถบริการเรียบร้อยแล้ว')
            return redirect('vehicle_list')
    else:
        form = VehicleForm()
    return render(request, 'myapp/vehicle/vehicle_form.html', {'form': form, 'is_edit': False})


@login_required
def vehicle_edit(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    if request.method == 'POST':
        form = VehicleForm(request.POST, instance=vehicle)
        if form.is_valid():
            form.save()
            messages.success(request, 'แก้ไขข้อมูลรถบริการเรียบร้อยแล้ว')
            return redirect('vehicle_list')
    else:
        form = VehicleForm(instance=vehicle)
    return render(request, 'myapp/vehicle/vehicle_form.html', {'form': form, 'is_edit': True, 'vehicle': vehicle})


@login_required
@require_POST
def vehicle_delete(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    code = vehicle.code
    vehicle.delete()
    messages.success(request, f'ลบรถ {code} เรียบร้อยแล้ว')
    return redirect('vehicle_list')


@login_required
@require_POST
def vehicle_toggle_active(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    vehicle.is_active = not vehicle.is_active
    vehicle.save(update_fields=['is_active', 'updated_at'])
    status_text = "เปิดใช้งาน" if vehicle.is_active else "ปิดใช้งาน (เลิกใช้)"
    messages.success(request, f'เปลี่ยนสถานะการใช้งานรถ {vehicle.code} เป็น {status_text} แล้ว')
    return redirect('vehicle_list')


@login_required
@require_POST
def vehicle_toggle_readiness(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    if vehicle.readiness_status == 'ready':
        messages.info(request, 'กรุณาระบุเหตุผลที่ไม่พร้อมทำงานในหน้าแก้ไข')
        return redirect('vehicle_edit', pk=pk)
    vehicle.readiness_status = 'ready'
    vehicle.not_ready_reason = ''
    vehicle.save(update_fields=['readiness_status', 'not_ready_reason', 'updated_at'])
    messages.success(request, f'เปลี่ยนสถานะรถ {vehicle.code} เป็นพร้อมทำงานแล้ว')
    return redirect('vehicle_status_dashboard')


@login_required
def vehicle_booking_add(request):
    next_url = request.POST.get('next') or request.GET.get('next') or ''
    if request.method == 'POST':
        form = VehicleBookingForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'บันทึกการจองรถบริการเรียบร้อยแล้ว')
            return redirect(next_url or 'vehicle_status_dashboard')
    else:
        form = VehicleBookingForm(initial={'date_needed': timezone.localdate()})
    return render(request, 'myapp/vehicle/booking_form.html', {'form': form, 'is_edit': False, 'next_url': next_url})


@login_required
def vehicle_booking_edit(request, pk):
    booking = get_object_or_404(VehicleBooking, pk=pk)
    next_url = request.POST.get('next') or request.GET.get('next') or ''
    if request.method == 'POST':
        form = VehicleBookingForm(request.POST, instance=booking)
        if form.is_valid():
            form.save()
            messages.success(request, 'แก้ไขการจองรถบริการเรียบร้อยแล้ว')
            return redirect(next_url or 'vehicle_status_dashboard')
    else:
        form = VehicleBookingForm(instance=booking)
    return render(request, 'myapp/vehicle/booking_form.html',
                  {'form': form, 'is_edit': True, 'booking': booking, 'next_url': next_url})


@login_required
@require_POST
def vehicle_booking_delete(request, pk):
    booking = get_object_or_404(VehicleBooking, pk=pk)
    booking.delete()
    messages.success(request, 'ลบรายการจองเรียบร้อยแล้ว')
    next_url = request.POST.get('next') or ''
    return redirect(next_url or 'vehicle_status_dashboard')


@login_required
def vehicle_status_dashboard(request):
    w = _vehicle_booking_window_and_filters(request)
    bookings = w['bookings']
    today = w['today']
    week_offset = w['week_offset']
    window_start = w['window_start']
    window_end = w['window_end']
    division_filter = w['division_filter']
    department_filter = w['department_filter']
    vtype_filter = w['vtype_filter']
    vehicle_filter = w['vehicle_filter']
    selected_vehicle = w['selected_vehicle']

    vehicle_rows = []
    for vtype_code, vtype_label in VEHICLE_TYPE_CHOICES:
        type_vehicles = Vehicle.objects.filter(vehicle_type=vtype_code).order_by('code')
        if type_vehicles.count() == 0:
            continue
        active_qs = type_vehicles.filter(is_active=True)
        not_ready_list = list(active_qs.filter(readiness_status='not_ready').values('code', 'not_ready_reason'))
        vehicle_rows.append({
            'vehicle_type': vtype_code,
            'vehicle_type_label': vtype_label,
            'capacity': active_qs.count(),
            'ready_count': active_qs.filter(readiness_status='ready').count(),
            'not_ready_count': len(not_ready_list),
            'not_ready_list': not_ready_list,
            'inactive_count': type_vehicles.filter(is_active=False).count(),
            'has_not_ready': len(not_ready_list) > 0,
            'vehicles': list(type_vehicles),
        })

    booking_rows = []
    for b in bookings:
        booking_rows.append({
            'obj': b,
            'is_today': b.date_needed == today,
            'is_past': b.date_needed < today,
        })

    current_path = request.path
    query_params = request.GET.copy()

    def _week_link(offset):
        params = query_params.copy()
        params['week'] = offset
        return f"{current_path}?{params.urlencode()}"

    clear_vehicle_params = query_params.copy()
    clear_vehicle_params.pop('vehicle', None)
    clear_vehicle_link = f"{current_path}?{clear_vehicle_params.urlencode()}" if clear_vehicle_params else current_path

    context = {
        'vehicle_rows': vehicle_rows,
        'booking_rows': booking_rows,
        'window_start': window_start,
        'window_end': window_end,
        'week_offset': week_offset,
        'is_current_window': week_offset == 0,
        'prev_week_link': _week_link(week_offset - 1),
        'next_week_link': _week_link(week_offset + 1),
        'current_week_link': _week_link(0),
        'division_choices': VEHICLE_DIVISION_CHOICES,
        'vehicle_type_choices': VEHICLE_TYPE_CHOICES,
        'division_filter': division_filter,
        'department_filter': department_filter,
        'vtype_filter': vtype_filter,
        'vehicle_filter': vehicle_filter,
        'selected_vehicle': selected_vehicle,
        'clear_vehicle_link': clear_vehicle_link,
        'today': today,
        'next_url': request.get_full_path(),
    }
    return render(request, 'myapp/vehicle/status_dashboard.html', context)


def _vehicle_booking_window_and_filters(request):
    """แยก logic คำนวณช่วงสัปดาห์ + filter ให้ dashboard และ export ใช้ร่วมกัน"""
    today = timezone.localdate()
    monday_this_week = today - timedelta(days=today.weekday())
    try:
        week_offset = int(request.GET.get('week', 0) or 0)
    except ValueError:
        week_offset = 0
    window_start = monday_this_week + timedelta(weeks=week_offset)
    window_end = window_start + timedelta(weeks=1) - timedelta(days=1)

    division_filter = request.GET.get('division', '')
    department_filter = request.GET.get('department', '').strip()
    vtype_filter = request.GET.get('vehicle_type', '')

    vehicle_filter_raw = request.GET.get('vehicle', '')
    try:
        vehicle_filter = int(vehicle_filter_raw) if vehicle_filter_raw else None
    except ValueError:
        vehicle_filter = None
    selected_vehicle = Vehicle.objects.filter(pk=vehicle_filter).first() if vehicle_filter else None

    bookings = VehicleBooking.objects.filter(date_needed__gte=window_start, date_needed__lte=window_end)
    if division_filter:
        bookings = bookings.filter(division=division_filter)
    if department_filter:
        bookings = bookings.filter(department__icontains=department_filter)
    if vtype_filter:
        bookings = bookings.filter(vehicle_type=vtype_filter)
    if selected_vehicle:
        bookings = bookings.filter(vehicle=selected_vehicle)
    bookings = bookings.select_related('vehicle').order_by('date_needed', 'start_time')

    return {
        'bookings': bookings,
        'today': today,
        'week_offset': week_offset,
        'window_start': window_start,
        'window_end': window_end,
        'division_filter': division_filter,
        'department_filter': department_filter,
        'vtype_filter': vtype_filter,
        'vehicle_filter': vehicle_filter,
        'selected_vehicle': selected_vehicle,
    }


@login_required
def vehicle_booking_export_excel(request):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    w = _vehicle_booking_window_and_filters(request)
    bookings, window_start, window_end = w['bookings'], w['window_start'], w['window_end']

    wb = Workbook()
    ws = wb.active
    ws.title = 'รายการจองรถบริการ'

    headers = ['วันที่', 'เวลาเริ่ม', 'เวลาเสร็จ', 'ประเภทการจอง', 'ฝ่าย', 'แผนก',
               'ชื่อผู้ขอใช้', 'ประเภทเครื่องจักร', 'รถคันที่ใช้งาน', 'ลักษณะงาน', 'สถานที่', 'เบอร์ติดต่อ', 'หมายเหตุ']
    ws.append(headers)
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='4F46E5', end_color='4F46E5', fill_type='solid')
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center')

    for b in bookings:
        ws.append([
            b.date_needed.strftime('%d/%m/%Y'),
            b.start_time.strftime('%H:%M'),
            b.end_time.strftime('%H:%M'),
            b.get_booking_type_display(),
            b.division,
            b.department,
            b.requester_name,
            b.vehicle_type,
            b.vehicle.code if b.vehicle else '-',
            b.job_description,
            b.location,
            b.contact_number,
            b.notes or '',
        ])

    for col_cells in ws.columns:
        length = max((len(str(c.value)) if c.value else 0) for c in col_cells)
        ws.column_dimensions[col_cells[0].column_letter].width = min(max(length + 2, 10), 40)

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    filename = f'vehicle_bookings_{window_start}_{window_end}.xlsx'
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    wb.save(response)
    return response


@login_required
def vehicle_manual(request):
    return render(request, 'myapp/vehicle/manual.html')


# ==========================================
# 9. Energy Tracking Module — Electricity (Phase 1)
# ==========================================

def _electricity_date_range(request, default_days=30):
    """แยก days/start/end จาก GET params ตาม convention เดียวกับ boiler view"""
    from datetime import date as date_cls
    days_param = request.GET.get('days', str(default_days))
    start_str = request.GET.get('start', '')
    end_str = request.GET.get('end', '')
    today = timezone.localdate()

    is_custom = bool(start_str and end_str)
    if is_custom:
        try:
            start_date = date_cls.fromisoformat(start_str)
            end_date = date_cls.fromisoformat(end_str)
        except ValueError:
            start_date = today - timedelta(days=default_days - 1)
            end_date = today
            is_custom = False
    else:
        try:
            days = int(days_param)
        except ValueError:
            days = default_days
        end_date = today
        start_date = today - timedelta(days=days - 1)
    return start_date, end_date, days_param, is_custom


def _electricity_pct_change(curr, prev):
    if curr is None or prev is None or prev == 0:
        return {'delta_pct': None, 'direction': 'flat'}
    delta = curr - prev
    pct = round(float(delta) / float(prev) * 100, 1)
    if delta > 0:
        direction = 'up'
    elif delta < 0:
        direction = 'down'
    else:
        direction = 'flat'
    return {'delta_pct': abs(pct), 'direction': direction}


def _electricity_period_comparison(meters_qs):
    """สรุปรายเดือน 6 เดือนล่าสุด + เทียบเดือนก่อน (MoM) + เทียบเดือนเดียวกันปีก่อน (YoY)
    ใช้ร่วมกันทั้ง plant dashboard และ meter dashboard"""
    from datetime import date as date_cls

    today = timezone.localdate()
    target_daily_total = sum((m.target_kwh_effective or 0) for m in meters_qs)

    month_keys = []
    y, m = today.year, today.month
    for i in range(5, -1, -1):
        mm = m - i
        yy = y
        while mm <= 0:
            mm += 12
            yy -= 1
        month_keys.append((yy, mm))

    monthly_summary = []
    month_actuals = {}
    for (yy, mm) in month_keys:
        days_in_month = calendar.monthrange(yy, mm)[1]
        start = date_cls(yy, mm, 1)
        end = date_cls(yy, mm, days_in_month)
        if end > today:
            end = today
        if end < start:
            actual_total = 0
            elapsed_days = 0
        else:
            usage_map = electricity_usage_series(meters_qs, start, end)
            actual_total = sum(usage_map.values()) if usage_map else 0
            elapsed_days = (end - start).days + 1
        target_total = target_daily_total * elapsed_days
        month_actuals[(yy, mm)] = actual_total
        monthly_summary.append({
            'label': f"{calendar.month_abbr[mm]} {yy}",
            'actual_kwh': round(float(actual_total), 2),
            'target_kwh': round(float(target_total), 2),
            'pct_of_target': round(float(actual_total) / float(target_total) * 100, 1) if target_total else None,
            'over_target': actual_total > target_total if target_total else False,
        })

    curr_key = month_keys[-1]
    prev_key = month_keys[-2]
    curr_val = month_actuals.get(curr_key)
    prev_val = month_actuals.get(prev_key)
    mom = _electricity_pct_change(curr_val, prev_val)

    yy, mm = curr_key
    last_year = yy - 1
    days_in_month = calendar.monthrange(last_year, mm)[1]
    start = date_cls(last_year, mm, 1)
    end = date_cls(last_year, mm, days_in_month)
    yoy_usage_map = electricity_usage_series(meters_qs, start, end)
    yoy_val = sum(yoy_usage_map.values()) if yoy_usage_map else None
    yoy = _electricity_pct_change(curr_val, yoy_val)

    return {
        'monthly_summary': monthly_summary,
        'mom': mom,
        'yoy': yoy,
    }


@login_required
def electricity_meter_list(request):
    plant_filter = request.GET.get('plant', '')
    meters = ElectricityMeter.objects.all().order_by('plant', 'name')
    if plant_filter:
        meters = meters.filter(plant=plant_filter)
    return render(request, 'myapp/electricity_meter_list.html', {
        'meters': meters,
        'plant_choices': PLANT_CHOICES,
        'selected_plant': plant_filter,
    })


@login_required
@module_required('energy')
def electricity_meter_form(request, meter_id=None):
    meter = get_object_or_404(ElectricityMeter, pk=meter_id) if meter_id else None
    if request.method == 'POST':
        form = ElectricityMeterForm(request.POST, instance=meter)
        if form.is_valid():
            obj = form.save(commit=False)
            if meter is None:
                obj.created_by = request.user
            obj.updated_by = request.user
            obj.save()
            form.save_m2m()
            messages.success(request, 'บันทึกข้อมูลมิเตอร์เรียบร้อยแล้ว')
            return redirect('electricity_meter_list')
    else:
        form = ElectricityMeterForm(instance=meter)
    return render(request, 'myapp/electricity_meter_form.html', {
        'form': form, 'is_edit': meter is not None, 'meter': meter,
        'process_choices': list(ProcessCategory.objects.filter(is_active=True).order_by('name').values_list('name', flat=True)),
    })


@login_required
@module_required('energy')
@require_POST
def electricity_meter_toggle_active(request, meter_id):
    meter = get_object_or_404(ElectricityMeter, pk=meter_id)
    meter.is_active = not meter.is_active
    meter.updated_by = request.user
    meter.save(update_fields=['is_active', 'updated_by', 'updated_at'])
    messages.success(request, f'{"เปิด" if meter.is_active else "ปิด"}ใช้งานมิเตอร์ {meter.meter_code} แล้ว')
    return redirect('electricity_meter_list')


@login_required
@module_required('energy')
def electricity_reading_add(request, meter_id=None):
    from datetime import date as date_cls
    initial = {'date': timezone.localdate()}
    if meter_id:
        initial['meter'] = meter_id
    if request.method == 'POST':
        form = ElectricityReadingForm(request.POST)
        if form.is_valid():
            reading = form.save(commit=False)
            reading.recorded_by = request.user
            reading.save()
            messages.success(request, 'บันทึกค่ามิเตอร์เรียบร้อยแล้ว')
            if meter_id:
                return redirect('electricity_meter_dashboard', meter_id=meter_id)
            return redirect('electricity_reading_list')
    else:
        form = ElectricityReadingForm(initial=initial)
    return render(request, 'myapp/electricity_reading_form.html', {'form': form})


@login_required
def electricity_reading_list(request):
    meter_filter = request.GET.get('meter', '')
    readings = ElectricityReading.objects.select_related('meter').order_by('-date')
    if meter_filter:
        readings = readings.filter(meter_id=meter_filter)
    readings = readings[:200]
    return render(request, 'myapp/electricity_reading_list.html', {
        'readings': readings,
        'meters': ElectricityMeter.objects.all().order_by('plant', 'name'),
        'selected_meter': meter_filter,
    })


@login_required
def electricity_plant_dashboard(request):
    default_plant = request.GET.get('plant') or PLANT_CHOICES[0][0]
    valid_plants = [p[0] for p in PLANT_CHOICES]
    selected_plant = default_plant if default_plant in valid_plants else PLANT_CHOICES[0][0]

    start_date, end_date, days_param, is_custom = _electricity_date_range(request)

    meters = ElectricityMeter.objects.filter(plant=selected_plant, is_active=True)
    usage_map = electricity_usage_series(meters, start_date, end_date)

    date_list = [start_date + timedelta(days=i) for i in range((end_date - start_date).days + 1)]
    chart_dates = [d.strftime('%d/%m') for d in date_list]
    chart_actual = [float(usage_map[d]) if d in usage_map else None for d in date_list]

    target_daily_total = sum((m.target_kwh_effective or 0) for m in meters)
    chart_target = [float(target_daily_total)] * len(date_list)

    period_actual_total = sum(usage_map.values()) if usage_map else 0
    period_target_total = target_daily_total * len(date_list)
    over_target = period_actual_total > period_target_total if period_target_total else False

    comparison = _electricity_period_comparison(meters)

    context = {
        'plant_choices': PLANT_CHOICES,
        'selected_plant': selected_plant,
        'meters': meters,
        'selected_days': days_param,
        'start_date': start_date.strftime('%Y-%m-%d'),
        'end_date': end_date.strftime('%Y-%m-%d'),
        'is_custom': is_custom,
        'period_actual_total': round(float(period_actual_total), 2),
        'period_target_total': round(float(period_target_total), 2),
        'over_target': over_target,
        'target_daily_total': round(float(target_daily_total), 2),
        'monthly_summary': comparison['monthly_summary'],
        'mom': comparison['mom'],
        'yoy': comparison['yoy'],
        'chart_dates': json.dumps(chart_dates, cls=DjangoJSONEncoder),
        'chart_actual': json.dumps(chart_actual, cls=DjangoJSONEncoder),
        'chart_target': json.dumps(chart_target, cls=DjangoJSONEncoder),
    }
    return render(request, 'myapp/electricity_plant_dashboard.html', context)


@login_required
def electricity_meter_dashboard(request, meter_id):
    meter = get_object_or_404(ElectricityMeter, pk=meter_id)
    start_date, end_date, days_param, is_custom = _electricity_date_range(request)

    meters_qs = ElectricityMeter.objects.filter(pk=meter.pk)
    usage_map = electricity_usage_series(meters_qs, start_date, end_date)

    date_list = [start_date + timedelta(days=i) for i in range((end_date - start_date).days + 1)]
    chart_dates = [d.strftime('%d/%m') for d in date_list]
    chart_actual = [float(usage_map[d]) if d in usage_map else None for d in date_list]

    target_daily = meter.target_kwh_effective or 0
    chart_target = [float(target_daily)] * len(date_list)

    period_actual_total = sum(usage_map.values()) if usage_map else 0
    period_target_total = target_daily * len(date_list)
    over_target = period_actual_total > period_target_total if period_target_total else False

    comparison = _electricity_period_comparison(meters_qs)

    context = {
        'meter': meter,
        'other_meters': ElectricityMeter.objects.filter(is_active=True).exclude(pk=meter.pk).order_by('plant', 'name'),
        'selected_days': days_param,
        'start_date': start_date.strftime('%Y-%m-%d'),
        'end_date': end_date.strftime('%Y-%m-%d'),
        'is_custom': is_custom,
        'period_actual_total': round(float(period_actual_total), 2),
        'period_target_total': round(float(period_target_total), 2),
        'over_target': over_target,
        'target_daily_total': round(float(target_daily), 2),
        'monthly_summary': comparison['monthly_summary'],
        'mom': comparison['mom'],
        'yoy': comparison['yoy'],
        'chart_dates': json.dumps(chart_dates, cls=DjangoJSONEncoder),
        'chart_actual': json.dumps(chart_actual, cls=DjangoJSONEncoder),
        'chart_target': json.dumps(chart_target, cls=DjangoJSONEncoder),
    }
    return render(request, 'myapp/electricity_meter_dashboard.html', context)




# ===== ME Inspection — ใบตรวจสอบซ่อมบำรุงเครื่องจักรหมุน (ย้ายจากฟอร์ม ME V.2 บน Google Apps Script) =====

ME_WRITE_MODULES = ('maintenance', 'cbm')
ME_LIST_PAGE_SIZE = 50
ME_EQUIPMENT_SEARCH_LIMIT = 30
ME_TAB_LABELS = [
    'ข้อมูลพื้นฐาน & อะไหล่', 'พิกัดงานสวม (ISO Fits)', 'ความสมมาตรเพลา & แรงดัน',
    'Alignment', 'Vibration (ISO 10816)', 'ความพร้อมเครื่องจักร (10 ข้อ)', 'สถานะงาน & ลายเซ็น',
]
ME_BASIC_FIELDS = ['record_date', 'repair_group', 'department', 'brand', 'model_no', 'flow_m3h', 'head_m', 'motor_kw', 'rpm']
# การ์ดอะไหล่ใน Tab 1: (หัวข้อ, [(field, ป้ายสั้น)])
ME_PART_GROUPS = [
    ('ลูกปืน DE (ฝั่งขับ / ด้านคัปปลิ้ง)', [('bearing_de_no', 'เบอร์'), ('bearing_de_action', 'การเปลี่ยน')]),
    ('ลูกปืน NDE (ฝั่งใบพัด)', [('bearing_nde_no', 'เบอร์'), ('bearing_nde_action', 'การเปลี่ยน')]),
    ('ออยซีล DE', [('oil_seal_de_no', 'เบอร์'), ('oil_seal_de_action', 'การเปลี่ยน')]),
    ('ออยซีล NDE', [('oil_seal_nde_no', 'เบอร์'), ('oil_seal_nde_action', 'การเปลี่ยน')]),
    ('อุปกรณ์กันรั่ว (ปะเก็น / แมคซีล)', [('seal_device_type', 'ชนิด'), ('seal_device_model', 'รุ่น'), ('seal_device_action', 'การเปลี่ยน')]),
    ('สารหล่อลื่น', [('lube_type', 'ชนิด'), ('lube_grade', 'เบอร์'), ('lube_volume', 'ปริมาตร'), ('lube_action', 'การเปลี่ยน')]),
    ('ปลอกเพลา (Sleeve)', [('sleeve_od_mm', 'OD (mm)'), ('sleeve_id_mm', 'ID (mm)'), ('sleeve_len_mm', 'L (mm)'), ('sleeve_action', 'การเปลี่ยน')]),
    ('คัปปลิ้ง (Coupling)', [('coupling_type', 'ชนิด'), ('coupling_model', 'รุ่น'), ('coupling_action', 'การเปลี่ยน')]),
    ('ตาแมวดูระดับน้ำมัน (Sight glass)', [('sight_glass_size', 'ขนาด'), ('sight_glass_action', 'การเปลี่ยน')]),
]
ME_CONDITION_PARTS = [
    ('impeller', 'ใบพัดปั๊ม'), ('cover', 'ฝาชน'), ('casing', 'เสื้อปั๊ม'),
    ('bearing_housing', 'เสื้อลูกปืน'), ('shaft', 'เพลา'),
]
# ทุกช่อง "ไม่เปลี่ยน/เปลี่ยน" ของอะไหล่และชิ้นส่วน — ใบงานใหม่ตั้งเป็น "ไม่เปลี่ยน" ไว้ก่อน (ตามฟอร์มเดิม) และ dashboard ใช้นับการเปลี่ยนอะไหล่
ME_PART_ACTION_FIELDS = [name for _, fields in ME_PART_GROUPS for name, _ in fields if name.endswith('_action')] + [
    f'{key}_action' for key, _ in ME_CONDITION_PARTS]
# Smart memory — ช่องที่ดึงจากใบงานล่าสุดของเครื่องเดียวกัน (สเปคอะไหล่และขนาดพิกัด ไม่รวมผลตรวจ)
ME_MEMORY_FIELDS = [
    'bearing_de_no', 'bearing_nde_no', 'oil_seal_de_no', 'oil_seal_nde_no',
    'seal_device_type', 'seal_device_model', 'lube_type', 'lube_grade', 'lube_volume',
    'sleeve_od_mm', 'sleeve_id_mm', 'sleeve_len_mm', 'coupling_type', 'coupling_model', 'sight_glass_size',
    'housing_de_nominal', 'housing_nde_nominal', 'shaft_de_nominal', 'shaft_nde_nominal',
    'shaft_key_nominal', 'key_h', 'key_l', 'key_b', 'key_t1', 'key_b1',
    'bore_type', 'bore_nominal', 'bore_t2', 'bore_b2',
]


# ใครแก้ใบงานได้ในแต่ละสถานะ — () = superuser เท่านั้น
ME_STAGE_EDIT_MODULES = {
    ME_STATUS_REPAIRING: ('maintenance', 'cbm'),
    ME_STATUS_WAIT_CBM: ('cbm',),
    ME_STATUS_WAIT_APPROVAL: (),
    ME_STATUS_APPROVED: (),
}
# ลายเซ็นที่เซ็น/ล้างได้ในแต่ละสถานะ (superuser เซ็นได้ทุกช่อง)
ME_STAGE_SIGNATURE = {
    ME_STATUS_REPAIRING: 'tech',
    ME_STATUS_WAIT_CBM: 'cbm',
    ME_STATUS_WAIT_APPROVAL: 'head',
}
# (สถานะปัจจุบัน, ปุ่ม) → (สถานะใหม่, โมดูลที่มีสิทธิ์ทำ, ลายเซ็นที่ต้องมีก่อน, ป้ายปุ่ม)
# สิทธิ์โมดูลของผู้เซ็นแต่ละช่อง — () = superuser เท่านั้น
ME_SIGNATURE_MODULES = {'tech': ('maintenance',), 'cbm': ('cbm',), 'head': ()}
ME_TRANSITIONS = {
    (ME_STATUS_REPAIRING, 'forward'): (ME_STATUS_WAIT_CBM, ('maintenance',), 'tech', 'ส่งตรวจ CBM'),
    (ME_STATUS_WAIT_CBM, 'forward'): (ME_STATUS_WAIT_APPROVAL, ('cbm',), 'cbm', 'ส่งหัวหน้าอนุมัติ'),
    (ME_STATUS_WAIT_APPROVAL, 'forward'): (ME_STATUS_APPROVED, (), 'head', 'อนุมัติใบงาน'),
    (ME_STATUS_WAIT_CBM, 'back'): (ME_STATUS_REPAIRING, ('cbm',), None, 'ส่งกลับให้ช่างแก้ไข'),
    (ME_STATUS_WAIT_APPROVAL, 'back'): (ME_STATUS_WAIT_CBM, (), None, 'ส่งกลับให้ CBM ตรวจใหม่'),
    (ME_STATUS_APPROVED, 'reopen'): (ME_STATUS_WAIT_APPROVAL, (), None, 'เปิดใบงานกลับมาแก้ไข'),
}
# การ์ดความพร้อม 10 ข้อ: (field, หัวข้อ, รูปประกอบใน includes/me_svg_readiness.html)
ME_READINESS_ITEMS = [
    ('ready_adjust_bolt_pump', 'Adjust bolt ปั๊ม/เกียร์', 'adjust_bolt'),
    ('ready_adjust_bolt_motor', 'Adjust bolt มอเตอร์', 'adjust_bolt'),
    ('ready_base', 'แท่นเครื่องจักร', 'baseplate'),
    ('ready_bolt_mark', 'น็อตยึดแท่นทำมาร์ค', 'bolt_mark'),
    ('ready_rotation_mark', 'สัญลักษณ์ทิศทางหมุน', 'rotation'),
    ('ready_coupling_guard', 'ฝาครอบคัปปลิ้ง', 'coupling_guard'),
    ('ready_air_breather', 'Air breather', 'air_breather'),
    ('ready_oil_seal', 'Oil seal', 'oil_seal'),
    ('ready_oil_level_gauge', 'Oil level gauge (ตาแมว)', 'sight_glass'),
    ('ready_oil_level', 'ระดับน้ำมันเครื่องจักร', 'level_gauge'),
]
ME_SIGNATURE_LABELS = {'tech': 'ช่างผู้บันทึก', 'cbm': 'ผู้ตรวจ CBM', 'head': 'หัวหน้าผู้อนุมัติ'}


def _me_has_module_perm(user, modules):
    """เงื่อนไขเดียวกับ module_required_any — modules ว่าง = superuser เท่านั้น"""
    if user.is_superuser:
        return True
    return user.is_staff and any(user.has_perm(f'myapp.write_{m}') for m in modules)


def _me_can_write(user):
    return _me_has_module_perm(user, ME_WRITE_MODULES)


def _me_can_edit(user, status):
    return _me_has_module_perm(user, ME_STAGE_EDIT_MODULES[status])


def _me_signable_roles(user, status):
    if user.is_superuser:
        return list(ME_SIGNATURE_ROLES)
    role = ME_STAGE_SIGNATURE.get(status)
    if role and _me_can_edit(user, status) and _me_has_module_perm(user, ME_SIGNATURE_MODULES[role]):
        return [role]
    return []


def _me_available_actions(user, status):
    """ปุ่มเปลี่ยนสถานะที่ผู้ใช้กดได้ (action, ป้าย, ต้องเซ็นก่อนไหม)"""
    return [
        (action, label, signature)
        for (from_status, action), (_, modules, signature, label) in ME_TRANSITIONS.items()
        if from_status == status and _me_has_module_perm(user, modules)
    ]


def _me_save_submission(request, form, previous_status):
    """บันทึกฟอร์ม + ลายเซ็น + เปลี่ยนสถานะตามปุ่มที่กด; คืน (inspection, ข้อความ) หรือ (None, None) ถ้าไม่ผ่าน (error อยู่ในฟอร์ม)"""
    user = request.user
    action = request.POST.get('action', 'save')
    inspection = form.save(commit=False)
    signable = _me_signable_roles(user, previous_status)

    def will_have_signature(role):
        if role in signable and form.cleaned_data.get(f'{role}_signature_data'):
            return True
        if role in signable and form.cleaned_data.get(f'{role}_signature_clear'):
            return False
        return bool(getattr(inspection, f'{role}_signature'))

    message = 'บันทึกใบตรวจเช็ค ME-{pk} เรียบร้อย'
    if action != 'save':
        transition = ME_TRANSITIONS.get((previous_status, action))
        if transition is None or not _me_has_module_perm(user, transition[1]):
            form.add_error(None, 'คุณไม่มีสิทธิ์เปลี่ยนสถานะใบงานนี้ หรือสถานะใบงานเปลี่ยนไปแล้ว')
            return None, None
        new_status, _, required_signature, label = transition
        if required_signature and not will_have_signature(required_signature):
            form.add_error(None, f'ต้องมีลายเซ็น{ME_SIGNATURE_LABELS[required_signature]}ก่อน "{label}"')
            return None, None
        inspection.status = new_status
        if new_status == ME_STATUS_APPROVED:
            inspection.approved_at = timezone.now()
        elif previous_status == ME_STATUS_APPROVED:
            inspection.approved_at = None
        message = f'{label} (ME-{{pk}}) เรียบร้อย'

    for role in signable:
        new_file = form.cleaned_data.get(f'{role}_signature_data')
        if new_file:
            getattr(inspection, f'{role}_signature').save(new_file.name, new_file, save=False)
        elif form.cleaned_data.get(f'{role}_signature_clear'):
            setattr(inspection, f'{role}_signature', None)
    if not inspection.created_by:
        inspection.created_by = user.username
    inspection.updated_by = user.username
    inspection.apply_computed_results()
    inspection.save()
    return inspection, message.format(pk=inspection.pk)


def _me_decimal_or_none(value):
    """สเปคใน Equipment บางช่องเป็นข้อความ (เช่น capacity '120 m3/hr') — เอาเฉพาะที่แปลงเป็นตัวเลขได้"""
    if value in (None, ''):
        return None
    try:
        return Decimal(str(value).replace(',', '').strip())
    except InvalidOperation:
        return None


def _me_equipment_snapshot(eq):
    """ค่าเริ่มต้นของ snapshot สเปคเครื่องจักรในใบงาน — คีย์ตรงกับ field ของ MEInspectionForm"""
    return {
        'department': eq.process or eq.location or '',
        'brand': eq.manufacturer or '',
        'model_no': eq.model or '',
        'flow_m3h': _me_decimal_or_none(eq.capacity),
        'head_m': _me_decimal_or_none(eq.head_size),
        'motor_kw': eq.power_kw,
        'rpm': _me_decimal_or_none(eq.rpm) or eq.rpm_input,
    }


ME_FIT_TITLES = {
    'housing_de': 'เสื้อลูกปืน DE (ขนาดรู)', 'housing_nde': 'เสื้อลูกปืน NDE (ขนาดรู)',
    'shaft_de': 'เพลาด้าน DE (ตำแหน่งลูกปืน)', 'shaft_nde': 'เพลาด้าน NDE (ตำแหน่งลูกปืน)',
}
ME_VIB_SECTIONS = [
    # (หัวข้อ, ช่องกระแส, [(ป้ายแถว, prefix ของช่อง H/V/A, มีอุณหภูมิไหม)])
    ('เดินเครื่องตัวเปล่า (No-load)', 'vib_noload_current', [
        ('มอเตอร์ DE', 'vib_noload_motor_de', False), ('มอเตอร์ NDE', 'vib_noload_motor_nde', False)]),
    ('เดินเครื่องจริง (On-load)', 'vib_onload_current', [
        ('มอเตอร์ DE', 'vib_onload_motor_de', False), ('มอเตอร์ NDE', 'vib_onload_motor_nde', False),
        ('ปั๊ม DE', 'vib_onload_pump_de', True), ('ปั๊ม NDE', 'vib_onload_pump_nde', True)]),
]


def _me_tolerance_js_context():
    """เกณฑ์จาก models.py ส่งให้ JS ในหน้าฟอร์ม เพื่อให้สีบนจอใช้ตัวเลขชุดเดียวกับที่ server ตัดสิน"""
    return {
        'runout': ME_RUNOUT_LIMIT_MM, 'align': ME_ALIGNMENT_LIMIT,
        'vib_kw': ME_VIB_LARGE_MOTOR_KW, 'vib_large': ME_VIB_LIMITS_LARGE, 'vib_small': ME_VIB_LIMITS_SMALL,
        'temp': ME_TEMP_LIMITS_C, 'slack': ME_ISO_FIT_SLACK_MM,
        'bands': ME_ISO_FIT_BANDS, 'key_fit': ME_SHAFT_KEY_FIT, 'bore_fit': ME_BORE_FIT,
    }


def _me_measure_context(form):
    """จัดกลุ่มช่องค่าวัด Tab 2–5 ให้ template วนลูปได้"""
    return {
        'fit_cards': [
            {'key': prefix, 'title': ME_FIT_TITLES[prefix], 'code': code,
             'fields': [form[f'{prefix}_{part}'] for part in ('nominal', 'm1', 'm2')]}
            for prefix, code in ME_ISO_FIT_POINTS
        ],
        'key_dims': [form[f'key_{k}'] for k in ('h', 'l', 'b', 't1', 'b1')],
        'runout_rows': [(deg, [form[f'runout_{deg}_p{p}'] for p in range(1, 5)]) for deg in ME_RUNOUT_ANGLES],
        'pressure_rows': [(f'ครั้งที่ {i} — ผล', form[f'pressure_{i}_result'], form[f'pressure_{i}_reason']) for i in (1, 2, 3)],
        'align_phases': [
            (phase_label, [(f'{axis.upper()} {kind.capitalize()}', form[f'align_{phase}_{axis}_{kind}'])
                           for axis in ('v', 'h') for kind in ('offset', 'angle')])
            for phase, phase_label in (('before', 'ก่อนปรับตั้ง'), ('after', 'หลังปรับตั้ง'))
        ],
        'vib_sections': [
            (title, form[current], [
                (label, [form[f'{prefix}_{ax}'] for ax in 'hva'], form[f'{prefix}_temp'] if has_temp else None)
                for label, prefix, has_temp in rows])
            for title, current, rows in ME_VIB_SECTIONS
        ],
        'tol': _me_tolerance_js_context(),
    }


def _me_form_context(form, user, inspection=None):
    eq = None
    if inspection is not None:
        eq = inspection.equipment
    elif form.is_bound:
        eq = Equipment.objects.filter(pk=form.data.get('equipment')).first()
    elif form.initial.get('equipment'):
        eq = form.initial['equipment']
    status = inspection.status if inspection else ME_STATUS_REPAIRING
    can_edit = _me_can_edit(user, status)
    signable = _me_signable_roles(user, status) if can_edit else []
    return {
        'form': form,
        'inspection': inspection,
        'is_edit': inspection is not None,
        'can_edit': can_edit,
        'status': status,
        'status_steps': [(code, label, code == status) for code, label in ME_STATUS_CHOICES],
        'workflow_actions': _me_available_actions(user, status) if can_edit else [],
        'can_delete': inspection is not None and user.is_superuser,
        # ค่าแรกของ choices แต่ละข้อคือค่า "ปกติ" (ใช้กับปุ่ม "ปกติทั้งหมด")
        'readiness_cards': [
            (title, form[name], svg, MEInspection._meta.get_field(name).choices[0][0])
            for name, title, svg in ME_READINESS_ITEMS
        ],
        'signature_cards': [
            (role, ME_SIGNATURE_LABELS[role], form[f'{role}_name'], form[f'{role}_signature_data'],
             form[f'{role}_signature_clear'], getattr(inspection, f'{role}_signature') if inspection else None,
             role in signable)
            for role in ME_SIGNATURE_ROLES
        ],
        'selected_equipment': eq,
        'tab_labels': ME_TAB_LABELS,
        'basic_fields': [form[name] for name in ME_BASIC_FIELDS],
        'part_groups': [(title, [(form[name], label) for name, label in fields]) for title, fields in ME_PART_GROUPS],
        'condition_parts': [(label, form[f'{key}_action'], form[f'{key}_reason']) for key, label in ME_CONDITION_PARTS],
        **_me_measure_context(form),
        'photo_fields': [
            (form['photo_before'], inspection.photo_before if inspection else None, 'รูปก่อนซ่อม / สภาพความเสียหาย (Before)'),
            (form['photo_after'], inspection.photo_after if inspection else None, 'รูปหลังซ่อม / ติดตั้งเสร็จ (After)'),
        ],
        'process_choices': list(ProcessCategory.objects.filter(is_active=True).order_by('name').values_list('name', flat=True)),
    }


def _me_filtered(request):
    """ตัวกรองหน้าประวัติใบงาน ME — คืน (queryset, ค่าตัวกรอง, ข้อความ error ของวันที่ที่อ่านไม่ได้)"""
    qs = MEInspection.objects.select_related('equipment')
    filters = {key: request.GET.get(key, '').strip()
               for key in ('q', 'process', 'group', 'status', 'date_from', 'date_to')}
    if filters['q']:
        q = filters['q']
        qs = qs.filter(Q(equipment__equipment_id__icontains=q) | Q(equipment__name__icontains=q) |
                       Q(department__icontains=q) | Q(remark__icontains=q) |
                       Q(tech_name__icontains=q) | Q(cbm_name__icontains=q))
    if filters['process']:
        qs = qs.filter(department=filters['process'])
    if filters['group']:
        qs = qs.filter(repair_group=filters['group'])
    if filters['status']:
        qs = qs.filter(status=filters['status'])
    bad_dates = []
    for key, lookup in (('date_from', 'record_date__gte'), ('date_to', 'record_date__lte')):
        if filters[key]:
            try:
                parsed = parse_date(filters[key])
            except ValueError:  # รูปแบบถูกแต่วันไม่มีจริง เช่น 2026-02-30
                parsed = None
            if parsed:
                qs = qs.filter(**{lookup: parsed})
            else:
                bad_dates.append(filters[key])
                filters[key] = ''
    return qs, filters, bad_dates


@login_required
def me_inspection_list(request):
    qs, filters, bad_dates = _me_filtered(request)
    if bad_dates:
        messages.error(request, 'รูปแบบวันที่ในตัวกรองไม่ถูกต้อง: ' + ', '.join(bad_dates))
    page_obj = Paginator(qs, ME_LIST_PAGE_SIZE).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'myapp/me_inspection_list.html', {
        'page_obj': page_obj,
        'filters': filters,
        'querystring': params.urlencode(),
        'process_choices': list(MEInspection.objects.exclude(department__isnull=True).exclude(department='')
                                .order_by('department').values_list('department', flat=True).distinct()),
        'group_choices': ME_REPAIR_GROUP_CHOICES,
        'status_choices': ME_STATUS_CHOICES,
        'can_write': _me_can_write(request.user),
    })


@login_required
@module_required_any(*ME_WRITE_MODULES)
def me_inspection_add(request):
    if request.method == 'POST':
        form = MEInspectionForm(request.POST, request.FILES)
        if form.is_valid():
            inspection, message = _me_save_submission(request, form, ME_STATUS_REPAIRING)
            if inspection:
                messages.success(request, message)
                return redirect('me_inspection_edit', inspection_id=inspection.pk)
        messages.error(request, 'กรุณาตรวจสอบข้อมูลที่กรอก')
    else:
        initial = {'record_date': timezone.localdate(), **{name: 'keep' for name in ME_PART_ACTION_FIELDS}}
        eq = Equipment.objects.filter(pk=request.GET.get('equipment')).first() if request.GET.get('equipment') else None
        if eq:
            initial.update(_me_equipment_snapshot(eq), equipment=eq)
        form = MEInspectionForm(initial=initial)
    return render(request, 'myapp/me_inspection_form.html', _me_form_context(form, request.user))


@login_required
def me_inspection_edit(request, inspection_id):
    inspection = get_object_or_404(MEInspection.objects.select_related('equipment'), pk=inspection_id)
    previous_status = inspection.status
    if request.method == 'POST':
        if not _me_can_edit(request.user, previous_status):
            raise PermissionDenied
        form = MEInspectionForm(request.POST, request.FILES, instance=inspection)
        if form.is_valid():
            saved, message = _me_save_submission(request, form, previous_status)
            if saved:
                messages.success(request, message)
                return redirect('me_inspection_edit', inspection_id=saved.pk)
        messages.error(request, 'กรุณาตรวจสอบข้อมูลที่กรอก')
    else:
        form = MEInspectionForm(instance=inspection)
    return render(request, 'myapp/me_inspection_form.html', _me_form_context(form, request.user, inspection))


# กลุ่มอะไหล่หลักที่นับใน dashboard (ตามฟอร์มเดิม): (ป้าย, ช่องการเปลี่ยนที่นับรวม)
ME_SPARE_CATEGORIES = [
    ('ลูกปืน DE/NDE', ['bearing_de_action', 'bearing_nde_action']),
    ('ออยซีล DE/NDE', ['oil_seal_de_action', 'oil_seal_nde_action']),
    ('แมคซีล/ปะเก็น', ['seal_device_action']),
    ('ปลอกเพลา', ['sleeve_action']),
    ('ใบพัดปั๊ม', ['impeller_action']),
    ('เพลา', ['shaft_action']),
]
ME_DASHBOARD_MAX_DEPTS = 12  # เกินนี้รวมเป็น "อื่นๆ"
ME_TREND_MOTOR_FIELDS = [f'vib_onload_motor_{end}_{ax}' for end in ('de', 'nde') for ax in 'hva']
ME_TREND_PUMP_FIELDS = [f'vib_onload_pump_{end}_{ax}' for end in ('de', 'nde') for ax in 'hva']


def _me_any_replaced(fields):
    q = Q()
    for f in fields:
        q |= Q(**{f: 'replace'})
    return q


def _me_max_or_none(obj, fields):
    values = [getattr(obj, f) for f in fields if getattr(obj, f) is not None]
    return max(values) if values else None


@login_required
def me_inspection_dashboard(request):
    qs, filters, bad_dates = _me_filtered(request)
    if bad_dates:
        messages.error(request, 'รูปแบบวันที่ในตัวกรองไม่ถูกต้อง: ' + ', '.join(bad_dates))
    total = qs.count()
    active_equipment = Equipment.objects.filter(is_active=True).count()
    # นับเฉพาะเครื่องที่ยังใช้งาน ให้ตรงกับตัวหาร (ไม่งั้นเกิน 100% ได้เมื่อมีเครื่องปลดระวางที่เคยตรวจ)
    inspected_equipment = qs.filter(equipment__is_active=True).values('equipment').distinct().count()
    alert_q = Q(runout_result=ME_TOL_FAIL) | Q(vib_result=ME_TOL_FAIL)
    for f in ME_ALIGN_FIELDS:
        if '_after_' in f:
            alert_q |= Q(**{f'{f}_result': ME_TOL_FAIL})
    kpis = {
        'total': total,
        'coverage': round(inspected_equipment * 100 / active_equipment, 1) if active_equipment else None,
        'inspected_equipment': inspected_equipment,
        'active_equipment': active_equipment,
        'approved': qs.filter(status=ME_STATUS_APPROVED).count(),
        # ใบงานที่เปลี่ยนอะไหล่อย่างน้อย 1 รายการ — นับทุกช่องการเปลี่ยน ไม่ใช่แค่ 6 กลุ่มในกราฟ
        'replaced': qs.filter(_me_any_replaced(ME_PART_ACTION_FIELDS)).count(),
        'cbm_alert': qs.filter(alert_q).count(),
    }

    dept_rows = [((r['department'] or 'ไม่ระบุ'), r['n'])
                 for r in qs.values('department').annotate(n=Count('id')).order_by('-n', 'department')]
    if len(dept_rows) > ME_DASHBOARD_MAX_DEPTS:
        head = dept_rows[:ME_DASHBOARD_MAX_DEPTS - 1]
        dept_rows = head + [('อื่นๆ', sum(n for _, n in dept_rows[ME_DASHBOARD_MAX_DEPTS - 1:]))]
    group_counts = dict(qs.values_list('repair_group').annotate(n=Count('id')))
    group_rows = [(label, group_counts.get(code, 0)) for code, label in ME_REPAIR_GROUP_CHOICES]
    if group_counts.get(None):
        group_rows.append(('ไม่ระบุ', group_counts[None]))
    spare_rows = [(label, qs.filter(_me_any_replaced(fields)).count()) for label, fields in ME_SPARE_CATEGORIES]

    # แนวโน้ม vibration on-load ของเครื่องที่เลือก — ค่าสูงสุดของ H/V/A ทั้ง DE/NDE ต่อใบงาน
    trend_equipment = Equipment.objects.filter(pk=request.GET.get('equipment')).first() if request.GET.get('equipment') else None
    trend_rows = []
    if trend_equipment:
        for obj in qs.filter(equipment=trend_equipment).order_by('record_date', 'id'):
            motor, pump = _me_max_or_none(obj, ME_TREND_MOTOR_FIELDS), _me_max_or_none(obj, ME_TREND_PUMP_FIELDS)
            if motor is not None or pump is not None:
                trend_rows.append((obj.record_date, motor, pump))
    return render(request, 'myapp/me_inspection_dashboard.html', {
        'filters': filters,
        'kpis': kpis,
        'bar_charts': [
            ('meDeptChart', 'ใบตรวจเช็คตามแผนก', dept_rows),
            ('meGroupChart', 'ใบตรวจเช็คตามกลุ่มซ่อม', group_rows),
            ('meSpareChart', 'ใบตรวจเช็คที่เปลี่ยนอะไหล่ (แยกชนิด)', spare_rows),
        ],
        'trend_equipment': trend_equipment,
        'trend_rows': trend_rows,
        'trend_choices': Equipment.objects.filter(me_inspections__isnull=False).distinct().order_by('name'),
    })


def _me_display(obj, name):
    """ค่าของช่องสำหรับหน้าพิมพ์: ป้ายภาษาไทยของ choice, ตัวเลขตัดศูนย์ท้าย, วันที่ d/m/Y, ว่าง = '-'"""
    value = getattr(obj, name)
    if value is None or value == '':
        return '-'
    if obj._meta.get_field(name).choices:
        return getattr(obj, f'get_{name}_display')()
    if isinstance(value, Decimal):
        return f'{value.normalize():f}'
    if isinstance(value, date):
        return value.strftime('%d/%m/%Y')
    return str(value)


def _me_print_sections(obj):
    """หัวข้อในหน้าพิมพ์แบบรายการ: [(หัวข้อ, [(ป้าย, ค่า, ผล pass/warn/fail หรือ None)])]"""
    d = lambda name: _me_display(obj, name)
    by_cbm = lambda inspector, when: f'ผู้ตรวจ: {d(inspector)} · วันที่: {d(when)}'
    parts = [(title, ' · '.join(f'{label} {d(name)}' for name, label in fields), None) for title, fields in ME_PART_GROUPS]
    parts += [(label, f'{d(f"{key}_action")} · สาเหตุ: {d(f"{key}_reason")}', None) for key, label in ME_CONDITION_PARTS]
    fits = [(by_cbm('fit_inspector', 'fit_date'), '', None)]
    for prefix, code in ME_ISO_FIT_POINTS:
        fits.append((f'{ME_FIT_TITLES[prefix]} ({code})',
                     f'ขนาด {d(prefix + "_nominal")} · 0°–180° {d(prefix + "_m1")} · 90°–270° {d(prefix + "_m2")}',
                     getattr(obj, f'{prefix}_result')))
    fits += [
        (f'เพลา & ลิ่ม ({ME_SHAFT_KEY_FIT})',
         f'ขนาด {d("shaft_key_nominal")} · 0°–180° {d("shaft_key_m1")} · 90°–270° {d("shaft_key_m2")} · สาเหตุ: {d("shaft_key_reason")}',
         obj.shaft_key_result),
        ('ขนาดลิ่ม', f'h {d("key_h")} · L {d("key_l")} · b {d("key_b")} · t1 {d("key_t1")} · b1 {d("key_b1")}', None),
        ('รูสวม', f'{d("bore_type")} · ขนาด {d("bore_nominal")} · t2 {d("bore_t2")} · b2 {d("bore_b2")} · สาเหตุ: {d("bore_reason")}',
         obj.bore_result),
    ]
    pressure = [(by_cbm('pressure_inspector', 'pressure_date'), '', None)] + [
        (f'ครั้งที่ {i}', f'สาเหตุ: {d(f"pressure_{i}_reason")}', getattr(obj, f'pressure_{i}_result')) for i in (1, 2, 3)]
    align = [(by_cbm('align_inspector', 'align_date'), '', None)] + [
        (f'{"ก่อน" if "_before_" in f else "หลัง"}ปรับตั้ง {f.split("_")[2].upper()} {f.split("_")[3].capitalize()}',
         d(f), getattr(obj, f'{f}_result'))
        for f in ME_ALIGN_FIELDS]
    readiness = [(f'{i}. {title}', d(name), None) for i, (name, title, _) in enumerate(ME_READINESS_ITEMS, start=1)]
    return [
        ('1. อะไหล่และสภาพชิ้นส่วน', parts),
        ('2. พิกัดงานสวม (ISO 286)', fits),
        ('4. ทดสอบแรงดัน', pressure),
        ('5. Alignment (เกณฑ์ ±0.06)', align),
        ('7. ความพร้อมเครื่องจักร', readiness),
    ]


@login_required
def me_inspection_print(request, inspection_id):
    obj = get_object_or_404(MEInspection.objects.select_related('equipment'), pk=inspection_id)
    sections = _me_print_sections(obj)
    return render(request, 'myapp/me_inspection_print.html', {
        'inspection': obj,
        # ข้อมูลพื้นฐานแถวละ 2 คู่ (ป้าย, ค่า)
        'basic_pairs': [
            [(obj._meta.get_field(name).verbose_name, _me_display(obj, name)) for name in ME_BASIC_FIELDS[i:i + 2]]
            for i in range(0, len(ME_BASIC_FIELDS), 2)
        ],
        'sections_before_runout': sections[:2],
        'sections_after_runout': sections[2:4],
        'readiness_section': sections[4],
        'runout_rows': [(deg, [_me_display(obj, f'runout_{deg}_p{p}') for p in range(1, 5)]) for deg in ME_RUNOUT_ANGLES],
        'runout_by': f'ผู้ตรวจ: {_me_display(obj, "runout_inspector")} · วันที่: {_me_display(obj, "runout_date")}',
        'vib_by': f'ผู้ตรวจ: {_me_display(obj, "vib_inspector")} · วันที่: {_me_display(obj, "vib_date")}',
        'vib_sections': [
            (title, _me_display(obj, current), [
                (label, [_me_display(obj, f'{prefix}_{ax}') for ax in 'hva'],
                 _me_display(obj, f'{prefix}_temp') if has_temp else '')
                for label, prefix, has_temp in rows])
            for title, current, rows in ME_VIB_SECTIONS
        ],
        'signatures': [(ME_SIGNATURE_LABELS[role], _me_display(obj, f'{role}_name'), getattr(obj, f'{role}_signature'))
                       for role in ME_SIGNATURE_ROLES],
    })


@login_required
@superuser_required
@require_POST
def me_inspection_delete(request, inspection_id):
    inspection = get_object_or_404(MEInspection, pk=inspection_id)
    label = f'ME-{inspection.pk} ({inspection.equipment_id})'
    inspection.delete()
    messages.success(request, f'ลบใบตรวจเช็ค {label} เรียบร้อย')
    return redirect('me_inspection_list')


@login_required
def me_equipment_search_api(request):
    """ค้นหาเครื่องจักร active สำหรับช่องเลือกเครื่องจักรในฟอร์ม ME (ตามรหัสหรือชื่อ + กรองตามกระบวนการ)"""
    q = request.GET.get('q', '').strip()
    process = request.GET.get('process', '').strip()
    qs = Equipment.objects.filter(is_active=True)
    if q:
        qs = qs.filter(Q(equipment_id__icontains=q) | Q(name__icontains=q))
    if process:
        qs = qs.filter(process=process)
    data = []
    for eq in qs.order_by('name', 'equipment_id')[:ME_EQUIPMENT_SEARCH_LIMIT]:
        snap = _me_equipment_snapshot(eq)
        data.append({
            'id': eq.equipment_id,
            'name': eq.name,
            'process': eq.process or '',
            'location': eq.location or '',
            'department': snap['department'],
            'brand': snap['brand'],
            'model': snap['model_no'],
            'flow': str(snap['flow_m3h']) if snap['flow_m3h'] is not None else '',
            'head': str(snap['head_m']) if snap['head_m'] is not None else '',
            'kw': str(snap['motor_kw']) if snap['motor_kw'] is not None else '',
            'rpm': str(snap['rpm']) if snap['rpm'] is not None else '',
        })
    return JsonResponse({'data': data})


def _me_replaced_parts(inspection):
    """รายการอะไหล่หลักที่ใบงานนี้เปลี่ยน (ใช้ใน banner smart memory)"""
    replaced = []
    if inspection.bearing_de_action == 'replace':
        replaced.append('ลูกปืน DE')
    if inspection.bearing_nde_action == 'replace':
        replaced.append('ลูกปืน NDE')
    if 'replace' in (inspection.oil_seal_de_action, inspection.oil_seal_nde_action):
        replaced.append('ออยซีล')
    if inspection.seal_device_action == 'replace':
        replaced.append(inspection.get_seal_device_type_display() if inspection.seal_device_type else 'แมคซีล/ปะเก็น')
    if inspection.sleeve_action == 'replace':
        replaced.append('ปลอกเพลา')
    if inspection.impeller_action == 'replace':
        replaced.append('ใบพัดปั๊ม')
    return replaced


@login_required
def me_inspection_last_api(request, eq_id):
    """Smart memory: สเปคอะไหล่/ขนาดพิกัดจากใบงานล่าสุดของเครื่องจักรเดียวกัน ({"data": null} ถ้ายังไม่เคยมี)"""
    qs = MEInspection.objects.filter(equipment_id=eq_id)
    exclude_id = request.GET.get('exclude', '')
    if exclude_id.isdigit():
        qs = qs.exclude(pk=int(exclude_id))
    last = qs.order_by('-record_date', '-id').first()
    if last is None:
        return JsonResponse({'data': None})
    fields = {}
    for name in ME_MEMORY_FIELDS:
        value = getattr(last, name)
        if value not in (None, ''):
            fields[name] = str(value)
    return JsonResponse({'data': {
        'inspection_id': last.pk,
        'record_date': last.record_date.isoformat(),
        'repair_group': last.repair_group or '',
        'replaced': _me_replaced_parts(last),
        'fields': fields,
    }})



# ===== Material Master — รหัสวัสดุ SAP =====

def _material_filters(request):
    """อ่านตัวกรองจาก query string -> (queryset, ค่าตัวกรอง)"""
    q = request.GET.get('q', '').strip()
    f_type = request.GET.get('type', '')
    f_group = request.GET.get('group', '').strip()
    f_uom = request.GET.get('uom', '').strip()
    f_status = request.GET.get('status', '')
    qs = MaterialMaster.objects.all()
    if q:
        qs = qs.filter(Q(material_id__icontains=q) | Q(short_desc__icontains=q) | Q(po_text__icontains=q))
    if f_type:
        qs = qs.filter(material_type=f_type)
    if f_group:
        qs = qs.filter(material_group=f_group)
    if f_uom:
        qs = qs.filter(uom=f_uom)
    if f_status:
        qs = qs.filter(status=f_status)
    return qs, {'q': q, 'type': f_type, 'group': f_group, 'uom': f_uom, 'status': f_status}


@login_required
def material_list(request):
    qs, filters = _material_filters(request)
    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    query = request.GET.copy()
    query.pop('page', None)
    return render(request, 'myapp/material_list.html', {
        'page': page,
        'filters': filters,
        'total': page.paginator.count,
        'type_choices': MaterialMaster.TYPE_CHOICES,
        'status_choices': MaterialMaster.STATUS_CHOICES,
        'group_choices': MaterialMaster.objects.exclude(material_group='')
                         .values_list('material_group', flat=True).distinct().order_by('material_group'),
        'uom_choices': MaterialMaster.objects.exclude(uom='')
                       .values_list('uom', flat=True).distinct().order_by('uom'),
        'query_string': query.urlencode(),
        'can_write': request.user.is_superuser or (request.user.is_staff and request.user.has_perm('myapp.write_materials')),
    })


@login_required
def material_detail(request, pk):
    material = get_object_or_404(MaterialMaster, pk=pk)
    return render(request, 'myapp/material_detail.html', {
        'material': material,
        'bom_lines': material.bom_lines.select_related('equipment').order_by('equipment__equipment_id'),
        'inventory_item': InventoryItem.objects.filter(material=material).first(),
        'can_write': request.user.is_superuser or (request.user.is_staff and request.user.has_perm('myapp.write_materials')),
    })


@login_required
def api_material_search(request):
    """ค้นหา Material สำหรับช่องค้นหาในฟอร์ม BOM / Inventory / เครื่องมือ — 20 อันดับแรก (เฉพาะที่ใช้งาน)"""
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'data': []})
    qs = MaterialMaster.objects.filter(status='active').filter(
        Q(material_id__icontains=q) | Q(short_desc__icontains=q) | Q(po_text__icontains=q)
    ).order_by('material_id')[:20]
    return JsonResponse({'data': [
        {'id': m.id, 'material_id': m.material_id, 'short_desc': m.short_desc, 'po_text': m.po_text,
         'uom': m.uom, 'material_type': m.material_type}
        for m in qs
    ]})


def _normalize_material_desc(text):
    """ตัวพิมพ์ใหญ่ ตัดจุด และยุบช่องว่าง เพื่อเทียบชื่อ"""
    return ' '.join((text or '').upper().replace('.', '').split())


def _find_similar_materials(desc, exclude_pk=None, limit=10):
    """หา Material ที่ชื่อย่อคล้ายกับ desc — icontains คำสำคัญ 2-3 คำ (ผู้สมัครไม่เกิน 200) แล้วเรียงด้วย SequenceMatcher"""
    from difflib import SequenceMatcher
    norm = _normalize_material_desc(desc)
    words = [w for w in norm.split() if len(w) >= 2][:3]
    if not words:
        return []
    qs = MaterialMaster.objects.all()
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    for w in words:
        qs = qs.filter(short_desc__icontains=w)
    scored = []
    for m in qs[:200]:
        ratio = SequenceMatcher(None, norm, _normalize_material_desc(m.short_desc)).ratio()
        if ratio >= 0.6:
            scored.append((ratio, m))
    scored.sort(key=lambda x: (-x[0], x[1].material_id))
    return [m for _, m in scored[:limit]]


@login_required
def api_material_similar(request):
    """ตัวช่วยตรวจชื่อคล้ายในฟอร์มเพิ่ม/แก้ Material"""
    desc = request.GET.get('desc', '').strip()
    exclude = request.GET.get('exclude')
    exclude_pk = int(exclude) if exclude and exclude.isdigit() else None
    return JsonResponse({'data': [
        {'id': m.id, 'material_id': m.material_id, 'short_desc': m.short_desc, 'status': m.status}
        for m in _find_similar_materials(desc, exclude_pk)
    ]})


def _material_form_view(request, material=None):
    """ใช้ร่วมกันระหว่าง material_add / material_edit
       ชื่อคล้ายรหัสเดิม -> แสดงคำเตือนและไม่บันทึก จนกว่าผู้ใช้ติ๊กยืนยัน (ไม่บล็อกถาวร)"""
    is_edit = material is not None
    similar = []
    if request.method == 'POST':
        form = MaterialMasterForm(request.POST, instance=material)
        if form.is_valid():
            desc = form.cleaned_data['short_desc']
            desc_changed = not is_edit or _normalize_material_desc(desc) != _normalize_material_desc(material.short_desc)
            confirmed = request.POST.get('confirm_similar') == '1'
            if desc_changed:
                similar = _find_similar_materials(desc, material.pk if is_edit else None)
            if similar and not confirmed:
                messages.warning(request, 'พบชื่อคล้ายรหัสที่มีอยู่แล้ว กรุณาตรวจสอบ แล้วติ๊กยืนยันก่อนบันทึก')
            else:
                obj = form.save(commit=False)
                if not is_edit:
                    obj.source = 'lamy_form'
                    obj.created_by = request.user
                obj.updated_by = request.user
                obj.save()
                messages.success(request, f'{"แก้ไข" if is_edit else "เพิ่ม"} Material {obj.material_id} เรียบร้อยแล้ว')
                return redirect('material_detail', pk=obj.pk)
    else:
        form = MaterialMasterForm(instance=material)
    return render(request, 'myapp/material_form.html', {
        'form': form, 'material': material, 'is_edit': is_edit, 'similar': similar,
    })


@login_required
@module_required('materials')
def material_add(request):
    return _material_form_view(request)


@login_required
@module_required('materials')
def material_edit(request, pk):
    return _material_form_view(request, get_object_or_404(MaterialMaster, pk=pk))


@login_required
def training_p101_trainer(request):
    """ต้นแบบบทเรียน P-101 Maintenance Trainer — เนื้อหาสถิตทั้งหมดอยู่ในเทมเพลต ไม่มีการอ่าน/เขียนฐานข้อมูล"""
    return render(request, 'myapp/training/p101_trainer.html')



# ===== Gear Trial Run — ใบตรวจสอบ Gear Box (ย้ายจากฟอร์ม Google Apps Script FM-MM-GB-2026) =====

GEAR_WRITE_MODULES = ME_WRITE_MODULES
GEAR_LIST_PAGE_SIZE = 50
GEAR_TAB_LABELS = ['ข้อมูลทั่วไป & เนมเพลท', 'ตรวจก่อนเดินเครื่อง', 'ลองเดิน No-Load / Load', 'Vibration', 'ตรวจหลังหยุด & สรุปผล']
GEAR_BASIC_FIELDS = ['department', 'test_date', 'purpose', 'work_order_no', 'status', 'ambient_temp']
GEAR_NAMEPLATE_FIELDS = ['gb_brand', 'gb_model', 'gb_ratio', 'gb_oil_type', 'gb_oil_volume',
                         'motor_kw', 'motor_rpm', 'motor_fla', 'motor_voltage']
GEAR_SUMMARY_FIELDS = ['final_result', 'next_oil_change_date', 'tester_name', 'inspector_name', 'approver_name']
# ค่าเริ่มต้นตอนสร้างใบใหม่ (ไม่ hardcode ใน model)
GEAR_FORM_INITIAL = {
    'motor_voltage': Decimal('380'),
    'approver_name': 'จักรกฤษณ์ ตันเจริญ',
    **{f'pre_2_{i}_value': default for i, (_, _, default) in enumerate(GEAR_PRE_ITEMS, start=1) if default},
    **{f'pre_2_{i}_status': 'pass' for i in range(1, len(GEAR_PRE_ITEMS) + 1)},
    **{f'post_4_{i}_value': default for i, (_, _, default) in enumerate(GEAR_POST_ITEMS, start=1) if default},
    **{f'post_4_{i}_status': 'pass' for i in range(1, len(GEAR_POST_ITEMS) + 1)},
    **{f'{prefix}_status': 'normal' for prefix, _, _ in GEAR_RUN_PHASES},
}


def _gear_equipment_snapshot(eq):
    """ค่าเริ่มต้นของ snapshot เนมเพลทจากทะเบียนเครื่องจักร — คีย์ตรงกับ field ของ GearTrialRunForm"""
    return {
        'department': eq.process or eq.location or '',
        'gb_brand': eq.manufacturer or '',
        'gb_model': eq.model or '',
        'motor_kw': eq.power_kw,
        'motor_rpm': _me_decimal_or_none(eq.rpm) or eq.rpm_input,
    }


def _gear_filtered(request):
    """ตัวกรองหน้าประวัติ/Dashboard ใบตรวจสอบ Gear Box — คืน (queryset, ค่าตัวกรอง, วันที่ที่อ่านไม่ได้)"""
    qs = GearTrialRun.objects.select_related('equipment')
    filters = {key: request.GET.get(key, '').strip()
               for key in ('q', 'department', 'result', 'status', 'date_from', 'date_to')}
    if filters['q']:
        q = filters['q']
        qs = qs.filter(Q(equipment__equipment_id__icontains=q) | Q(equipment__name__icontains=q) |
                       Q(work_order_no__icontains=q) | Q(department__icontains=q))
    if filters['department']:
        qs = qs.filter(department=filters['department'])
    if filters['result']:
        qs = qs.filter(final_result=filters['result'])
    if filters['status']:
        qs = qs.filter(status=filters['status'])
    bad_dates = []
    for key, lookup in (('date_from', 'test_date__gte'), ('date_to', 'test_date__lte')):
        if filters[key]:
            try:
                parsed = parse_date(filters[key])
            except ValueError:  # รูปแบบถูกแต่วันไม่มีจริง เช่น 2026-02-30
                parsed = None
            if parsed:
                qs = qs.filter(**{lookup: parsed})
            else:
                bad_dates.append(filters[key])
                filters[key] = ''
    return qs, filters, bad_dates


def _gear_is_locked(trial):
    """ใบที่ปิดเป็น "เสร็จสิ้น" แล้วถูกล็อก — ให้เปิดแก้ได้เฉพาะ superuser (เปลี่ยนสถานะกลับเพื่อแก้ต่อได้)"""
    return trial is not None and trial.status == GEAR_STATUS_DONE


def _gear_can_edit(user, trial=None):
    if not _me_can_write(user):
        return False
    return user.is_superuser or not _gear_is_locked(trial)


def _gear_form_context(form, user, trial=None):
    eq = None
    if trial is not None:
        eq = trial.equipment
    elif form.is_bound:
        eq = Equipment.objects.filter(pk=form.data.get('equipment')).first()
    elif form.initial.get('equipment'):
        eq = form.initial['equipment']
    run_rows = [
        (label, [form[f'{prefix}_{key}'] for prefix, _, _ in GEAR_RUN_PHASES])
        for key, label in (('volt', 'แรงดัน (V)'), ('amp', 'กระแส (A)')) + tuple(
            (k, f'{lbl} (°C)') for k, lbl in GEAR_RUN_TEMP_KEYS)
    ]
    return {
        'form': form,
        'trial': trial,
        'is_edit': trial is not None,
        'can_edit': _gear_can_edit(user, trial),
        'locked': _me_can_write(user) and not _gear_can_edit(user, trial),
        'can_delete': trial is not None and user.is_superuser,
        'selected_equipment': eq,
        'tab_labels': GEAR_TAB_LABELS,
        'basic_fields': [form[n] for n in GEAR_BASIC_FIELDS],
        'nameplate_fields': [form[n] for n in GEAR_NAMEPLATE_FIELDS],
        'pre_rows': [(i, title, standard, form[f'pre_2_{i}_value'], form[f'pre_2_{i}_status'])
                     for i, (title, standard, _) in enumerate(GEAR_PRE_ITEMS, start=1)],
        'run_phases': [(label, loaded) for _, label, loaded in GEAR_RUN_PHASES],
        'run_rows': run_rows,
        'run_status_row': [form[f'{prefix}_status'] for prefix, _, _ in GEAR_RUN_PHASES],
        'vib_rows': [(p, label, [form[f'vib_{p}_{ax}'] for ax in 'vha'], form[f'vib_{p}_ge'])
                     for p, label in GEAR_VIB_POINTS],
        # แถว "โหลด (%)" ช่างกรอกเอง มีเฉพาะช่วง Load (ช่วง No-Load เป็น 0% เสมอ → None)
        'load_pct_row': [form[f'{prefix}_pct'] if loaded else None for prefix, _, loaded in GEAR_RUN_PHASES],
        'post_rows': [(i, title, standard, form[f'post_4_{i}_value'], form[f'post_4_{i}_status'])
                      for i, (title, standard, _) in enumerate(GEAR_POST_ITEMS, start=1)],
        'summary_fields': [form[n] for n in GEAR_SUMMARY_FIELDS],
        'process_choices': list(Equipment.objects.filter(is_active=True).exclude(process__isnull=True)
                                .exclude(process='').order_by('process').values_list('process', flat=True).distinct()),
        # เกณฑ์ประเมินชุดเดียวกับ helper ฝั่ง server ส่งให้ JS ระบายสีทันที
        'thresholds': {'temp_warn': GEAR_TEMP_WARN, 'temp_fail': GEAR_TEMP_FAIL,
                       'amp_warn': GEAR_AMP_WARN_RATIO, 'amp_fail': GEAR_AMP_FAIL_RATIO,
                       'vib_small': GEAR_VIB_LIMITS_SMALL, 'vib_large': GEAR_VIB_LIMITS_LARGE,
                       'vib_xl': GEAR_VIB_LIMITS_XL, 'vib_kw_cutoff': GEAR_VIB_KW_CUTOFF,
                       'vib_kw_cutoff_xl': GEAR_VIB_KW_CUTOFF_XL,
                       'vib_xl_enabled': GEAR_VIB_XL_ENABLED},
    }


@login_required
def gear_trial_run_list(request):
    qs, filters, bad_dates = _gear_filtered(request)
    if bad_dates:
        messages.error(request, 'รูปแบบวันที่ในตัวกรองไม่ถูกต้อง: ' + ', '.join(bad_dates))
    page_obj = Paginator(qs, GEAR_LIST_PAGE_SIZE).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'myapp/gear_trial_run_list.html', {
        'page_obj': page_obj,
        'filters': filters,
        'querystring': params.urlencode(),
        'department_choices': list(GearTrialRun.objects.exclude(department__isnull=True).exclude(department='')
                                   .order_by('department').values_list('department', flat=True).distinct()),
        'result_choices': GEAR_RESULT_CHOICES,
        'status_choices': GEAR_STATUS_CHOICES,
        'can_write': _me_can_write(request.user),
        'can_delete': request.user.is_superuser,
    })


@login_required
@module_required_any(*GEAR_WRITE_MODULES)
def gear_trial_run_add(request):
    if request.method == 'POST':
        form = GearTrialRunForm(request.POST)
        if form.is_valid():
            trial = form.save(commit=False)
            trial.created_by = request.user
            trial.save()
            messages.success(request, f'บันทึกใบตรวจสอบ Gear Box GT-{trial.pk} เรียบร้อย')
            return redirect('gear_trial_run_edit', trial_id=trial.pk)
        messages.error(request, 'กรุณาตรวจสอบข้อมูลที่กรอก')
    else:
        initial = {'test_date': timezone.localdate(), **GEAR_FORM_INITIAL}
        eq = Equipment.objects.filter(pk=request.GET.get('equipment')).first() if request.GET.get('equipment') else None
        if eq:
            initial.update(_gear_equipment_snapshot(eq), equipment=eq)
        form = GearTrialRunForm(initial=initial)
    return render(request, 'myapp/gear_trial_run_form.html', _gear_form_context(form, request.user))


@login_required
def gear_trial_run_edit(request, trial_id):
    trial = get_object_or_404(GearTrialRun.objects.select_related('equipment'), pk=trial_id)
    if request.method == 'POST':
        # ตรวจก่อนสร้างฟอร์ม (ModelForm แก้ค่าใน instance ตั้งแต่ is_valid) — ใบที่ปิดแล้วแก้ได้เฉพาะ superuser
        if not _gear_can_edit(request.user, trial):
            raise PermissionDenied
        form = GearTrialRunForm(request.POST, instance=trial)
        if form.is_valid():
            form.save()
            messages.success(request, f'บันทึกใบตรวจสอบ Gear Box GT-{trial.pk} เรียบร้อย')
            return redirect('gear_trial_run_edit', trial_id=trial.pk)
        messages.error(request, 'กรุณาตรวจสอบข้อมูลที่กรอก')
    else:
        form = GearTrialRunForm(instance=trial)
    return render(request, 'myapp/gear_trial_run_form.html', _gear_form_context(form, request.user, trial))


GEAR_MEMORY_FIELDS = ['gb_brand', 'gb_model', 'gb_ratio', 'gb_oil_type', 'gb_oil_volume',
                      'motor_kw', 'motor_rpm', 'motor_fla', 'motor_voltage']


@login_required
def gear_trial_run_last_api(request, eq_id):
    """Smart memory: ค่าเนมเพลทจากใบตรวจสอบ Gear Boxล่าสุดของเครื่องเดียวกัน ({"data": null} ถ้ายังไม่เคยมี)"""
    qs = GearTrialRun.objects.filter(equipment_id=eq_id)
    exclude_id = request.GET.get('exclude', '')
    if exclude_id.isdigit():
        qs = qs.exclude(pk=int(exclude_id))
    last = qs.order_by('-test_date', '-id').first()
    if last is None:
        return JsonResponse({'data': None})
    fields = {name: str(getattr(last, name)) for name in GEAR_MEMORY_FIELDS
              if getattr(last, name) not in (None, '')}
    return JsonResponse({'data': {
        'trial_id': last.pk,
        'test_date': last.test_date.isoformat(),
        'fields': fields,
    }})


GEAR_DASHBOARD_TABLE_LIMIT = 50
GEAR_DASHBOARD_MAX_DEPTS = 12  # เกินนี้รวมเป็น "อื่นๆ"


@login_required
def gear_trial_run_dashboard(request):
    qs, filters, bad_dates = _gear_filtered(request)
    if bad_dates:
        messages.error(request, 'รูปแบบวันที่ในตัวกรองไม่ถูกต้อง: ' + ', '.join(bad_dates))
    qs = qs.filter(status=GEAR_STATUS_DONE)  # นับเฉพาะใบที่ปิดแล้ว
    result_counts = dict(qs.values_list('final_result').annotate(n=Count('id')))
    result_rows = [(label, result_counts.get(code, 0)) for code, label in GEAR_RESULT_CHOICES]
    kpis = {
        'total': qs.count(),
        'approved': result_counts.get('approved', 0),
        'conditional': result_counts.get('conditional', 0),
        'rejected': result_counts.get('rejected', 0),
    }
    dept_rows = [((r['department'] or 'ไม่ระบุ'), r['n'])
                 for r in qs.values('department').annotate(n=Count('id')).order_by('-n', 'department')]
    if len(dept_rows) > GEAR_DASHBOARD_MAX_DEPTS:
        head = dept_rows[:GEAR_DASHBOARD_MAX_DEPTS - 1]
        dept_rows = head + [('อื่นๆ', sum(n for _, n in dept_rows[GEAR_DASHBOARD_MAX_DEPTS - 1:]))]
    table_rows = []
    for trial in qs[:GEAR_DASHBOARD_TABLE_LIMIT]:
        max_vib, max_sump = trial.max_vibration(), trial.max_sump_temp()
        table_rows.append({
            'trial': trial,
            'load_amp': _gear_cell(trial.ld_30m_amp)[0],
            'fla': _gear_cell(trial.motor_fla)[0],
            'max_vib': max_vib,
            'vib_level': gear_eval_vib(max_vib, motor_kw=trial.motor_kw),
            'max_sump': max_sump,
            'sump_level': gear_eval_temp(max_sump),
        })
    return render(request, 'myapp/gear_trial_run_dashboard.html', {
        'filters': filters,
        'kpis': kpis,
        'result_rows': result_rows,
        'dept_rows': dept_rows,
        'table_rows': table_rows,
        'table_limit': GEAR_DASHBOARD_TABLE_LIMIT,
        'vib_small': GEAR_VIB_LIMITS_SMALL, 'vib_large': GEAR_VIB_LIMITS_LARGE, 'vib_xl': GEAR_VIB_LIMITS_XL,
        'vib_kw_cutoff': GEAR_VIB_KW_CUTOFF, 'vib_kw_cutoff_xl': GEAR_VIB_KW_CUTOFF_XL,
        'vib_xl_enabled': GEAR_VIB_XL_ENABLED,
        'temp_warn': GEAR_TEMP_WARN, 'temp_fail': GEAR_TEMP_FAIL,
        'department_choices': list(GearTrialRun.objects.filter(status=GEAR_STATUS_DONE)
                                   .exclude(department__isnull=True).exclude(department='')
                                   .order_by('department').values_list('department', flat=True).distinct()),
    })


def _gear_cell(value, level=None):
    """ช่องค่าในหน้าพิมพ์: (ข้อความที่แสดง, ระดับผลประเมินสำหรับระบายสี)"""
    if value is None or value == '':
        return ('-', None)
    if isinstance(value, Decimal):
        value = f'{value.normalize():f}'
    return (str(value), level)


@login_required
def gear_trial_run_print(request, trial_id):
    obj = get_object_or_404(GearTrialRun.objects.select_related('equipment', 'created_by'), pk=trial_id)

    def show(name):
        return _me_display(obj, name)

    def pairs(names):
        return [[(obj._meta.get_field(n).verbose_name, show(n)) for n in names[i:i + 2]] for i in range(0, len(names), 2)]

    fla = obj.motor_fla
    vib_warn, vib_fail = gear_vib_limits(obj.motor_kw)
    run_rows = []
    for key, label in (('volt', 'แรงดัน (V)'), ('amp', 'กระแส (A)')):
        cells = []
        for prefix, _, _ in GEAR_RUN_PHASES:
            value = getattr(obj, f'{prefix}_{key}')
            cells.append(_gear_cell(value, gear_eval_amp(value, fla) if key == 'amp' else None))
        run_rows.append((label, cells))
    run_rows.append(('โหลด (%)', [
        _gear_cell(getattr(obj, f'{prefix}_pct'), None) if loaded else ('-', None)
        for prefix, _, loaded in GEAR_RUN_PHASES]))
    for key, label in GEAR_RUN_TEMP_KEYS:
        run_rows.append((f'{label} (°C)', [
            _gear_cell(getattr(obj, f'{prefix}_{key}'), gear_eval_temp(getattr(obj, f'{prefix}_{key}')))
            for prefix, _, _ in GEAR_RUN_PHASES]))
    run_rows.append(('ผลช่วงนี้', [(show(f'{prefix}_status'), None) for prefix, _, _ in GEAR_RUN_PHASES]))

    vib_rows = []
    for p, label in GEAR_VIB_POINTS:
        cells = [_gear_cell(getattr(obj, f'vib_{p}_{ax}'),
                            gear_eval_vib(getattr(obj, f'vib_{p}_{ax}'), motor_kw=obj.motor_kw)) for ax in 'vha']
        vib_rows.append((label, cells, show(f'vib_{p}_ge'),
                         gear_eval_vib(*[getattr(obj, f'vib_{p}_{ax}') for ax in 'vha'], motor_kw=obj.motor_kw)))
    return render(request, 'myapp/gear_trial_run_print.html', {
        'trial': obj,
        'basic_pairs': pairs(GEAR_BASIC_FIELDS),
        'nameplate_pairs': pairs(GEAR_NAMEPLATE_FIELDS),
        'pre_rows': [(i, title, standard, show(f'pre_2_{i}_value'), show(f'pre_2_{i}_status'))
                     for i, (title, standard, _) in enumerate(GEAR_PRE_ITEMS, start=1)],
        'run_phases': [label for _, label, _ in GEAR_RUN_PHASES],
        'run_rows': run_rows,
        'vib_rows': vib_rows,
        'post_rows': [(i, title, standard, show(f'post_4_{i}_value'), show(f'post_4_{i}_status'))
                      for i, (title, standard, _) in enumerate(GEAR_POST_ITEMS, start=1)],
        'summary_pairs': pairs(['final_result', 'next_oil_change_date']),
        'signatures': [('ผู้ทดสอบ', show('tester_name')), ('ผู้ตรวจสอบ', show('inspector_name')),
                       ('ผู้อนุมัติ', show('approver_name'))],
        'vib_warn': vib_warn, 'vib_fail': vib_fail,
        'temp_warn': GEAR_TEMP_WARN, 'temp_fail': GEAR_TEMP_FAIL,
    })


@login_required
@superuser_required
@require_POST
def gear_trial_run_delete(request, trial_id):
    trial = get_object_or_404(GearTrialRun, pk=trial_id)
    label = f'GT-{trial.pk} ({trial.equipment_id})'
    trial.delete()
    messages.success(request, f'ลบใบตรวจสอบ Gear Box {label} เรียบร้อย')
    return redirect('gear_trial_run_list')


# ==========================================
# 10. Tractor Module — แทรกเตอร์ดันเชื้อเพลิง
# ==========================================
from .forms import (TractorWorkStartForm, TractorWorkEndForm, TractorShiftSwapForm,
                    TractorRefuelForm, TractorCleaningForm)


def tractor_required(view_func):
    """เพิ่ม/แก้ไขข้อมูลแทรกเตอร์ — ต้องมี write_tractor (หรือ superuser)
       ไม่บังคับ is_staff เพราะผู้ใช้ภายนอกไม่ใช่ staff (ต่างจาก module_required)"""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        user = request.user
        if not (user.is_superuser or user.has_perm('myapp.write_tractor')):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return _wrapped


def _t_time(v):
    return v.strftime('%H:%M') if v else ''


from .templatetags.tractor_extras import hours_to_hm as _t_hm  # noqa: E402


def _t_num(v):
    return '' if v is None else float(v)


def _t_date(v):
    return v.strftime('%d/%m/%Y')


# ลำดับ/ชื่อ/คอลัมน์ของบันทึกแต่ละประเภท — ใช้ร่วมกันทั้งหน้ากรอก ประวัติ และ Excel
TRACTOR_KINDS = {
    'start': {
        'model': TractorWorkStart, 'form': TractorWorkStartForm, 'title': 'เริ่มทำงาน', 'icon': 'play-circle',
        'desc': 'ลงข้อมูลตอนเริ่มทำงานใหม่หรือขึ้นทำงานทดแทนคันอื่น', 'time_field': 'start_time',
        'columns': [
            ('วันที่', lambda o: _t_date(o.date)), ('เบอร์', lambda o: str(o.unit)),
            ('กะ', lambda o: o.get_shift_display()), ('คนขับ', lambda o: o.driver_name),
            ('เวลาเริ่ม', lambda o: _t_time(o.start_time)), ('มิเตอร์เริ่ม', lambda o: _t_num(o.start_meter)),
        ],
    },
    'end': {
        'model': TractorWorkEnd, 'form': TractorWorkEndForm, 'title': 'เลิกทำงาน', 'icon': 'stop-circle',
        'desc': 'ลงข้อมูลตอนเลิกทำงานหรือลงก่อนเวลา', 'time_field': 'end_time',
        'columns': [
            ('วันที่', lambda o: _t_date(o.date)), ('เบอร์', lambda o: str(o.unit)),
            ('กะ', lambda o: o.get_shift_display()), ('คนขับ', lambda o: o.driver_name),
            ('เวลาเลิก', lambda o: _t_time(o.end_time)), ('มิเตอร์เลิก', lambda o: _t_num(o.end_meter)),
            ('ชม.จากมิเตอร์', lambda o: _t_hm(o.engine_hours)),
            ('ชม.บำรุงรักษา', lambda o: _t_hm(o.maintenance_hours)),
            ('ชม.สุทธิ', lambda o: _t_hm(o.net_hours)),
            ('ชม.จากมิเตอร์ (ทศนิยม)', lambda o: _t_num(o.engine_hours)),
            ('ชม.บำรุงรักษา (ทศนิยม)', lambda o: _t_num(o.maintenance_hours)),
            ('ชม.สุทธิ (ทศนิยม)', lambda o: _t_num(o.net_hours)),
        ],
        # คอลัมน์ตัวเลขทศนิยมไว้ให้ Excel รวมยอด; หน้าประวัติแสดงเฉพาะ ชม./นาที
        'excel_only': ('ชม.จากมิเตอร์ (ทศนิยม)', 'ชม.บำรุงรักษา (ทศนิยม)', 'ชม.สุทธิ (ทศนิยม)'),
    },
    'swap': {
        'model': TractorShiftSwap, 'form': TractorShiftSwapForm, 'title': 'ขึ้นสลับทำงาน', 'icon': 'repeat',
        'desc': 'ลงข้อมูลตอนสลับ / เปลี่ยนรถที่ทำงาน', 'time_field': 'swap_time',
        'columns': [
            ('วันที่', lambda o: _t_date(o.date)), ('คันใหม่', lambda o: str(o.unit)),
            ('ไปแทนคัน', lambda o: str(o.replaced_unit)), ('กะ', lambda o: o.get_shift_display()),
            ('คนขับ', lambda o: o.driver_name), ('เวลา', lambda o: _t_time(o.swap_time)),
        ],
    },
    'refuel': {
        'model': TractorRefuel, 'form': TractorRefuelForm, 'title': 'เติมน้ำมัน', 'icon': 'fuel',
        'desc': 'ลงข้อมูลตอนนำรถไปเติมน้ำมัน', 'time_field': 'time',
        'columns': [
            ('วันที่', lambda o: _t_date(o.date)), ('เวลา', lambda o: _t_time(o.time)),
            ('เบอร์', lambda o: str(o.unit)), ('ผู้เติม', lambda o: o.fueler_name),
            ('ช่วง', lambda o: o.get_period_display()), ('ลิตร', lambda o: _t_num(o.liters)),
        ],
    },
    'cleaning': {
        'model': TractorCleaning, 'form': TractorCleaningForm, 'title': 'ทำความสะอาด/เช็คความพร้อม', 'icon': 'spray-can',
        'desc': 'ลงข้อมูลตอนเป่าทำความสะอาดรถตามรอบการทำงาน', 'time_field': 'time',
        'columns': [
            ('วันที่', lambda o: _t_date(o.date)), ('เวลาลงมา', lambda o: _t_time(o.time)),
            ('เบอร์', lambda o: str(o.unit)), ('กะ', lambda o: o.get_shift_display()),
            ('คนขับ', lambda o: o.driver_name),
            ('เช็กลิสต์', lambda o: f'{o.checks_done()}/{len(TRACTOR_CLEANING_CHECKS)}'),
            ('ความพร้อม', lambda o: 'พร้อม' if o.is_ready else 'ไม่พร้อม'),
            ('เวลาขึ้นกลับ', lambda o: _t_time(o.return_time)),
            ('หมายเหตุ', lambda o: o.notes or ''),
        ],
    },
}


def _can_edit_tractor_entry(user, obj):
    """superuser แก้ได้เสมอ; คนอื่นแก้ได้เฉพาะรายการของตัวเองภายใน TRACTOR_EDIT_WINDOW_HOURS ชม.หลังบันทึก"""
    if user.is_superuser:
        return True
    if obj.created_by_id != user.id:
        return False
    return timezone.now() - obj.created_at < timedelta(hours=TRACTOR_EDIT_WINDOW_HOURS)


def _tractor_default_shift_and_date():
    """เดากะจากเวลาปัจจุบัน (เวลาไทย); กะดึกหลังเที่ยงคืนยังนับเป็นวันที่เริ่มกะ (เมื่อวาน)"""
    now = timezone.localtime()
    if 6 <= now.hour < 18:
        return 'day', now.date()
    if now.hour < 6:
        return 'night', now.date() - timedelta(days=1)
    return 'night', now.date()


def _tractor_initial(request, cfg):
    shift, shift_date = _tractor_default_shift_and_date()
    now_t = timezone.localtime().time().replace(second=0, microsecond=0)
    initial = {'date': shift_date if cfg['model'] is not TractorRefuel else timezone.localdate(),
               cfg['time_field']: now_t}
    if cfg['model'] is not TractorRefuel:
        initial['shift'] = shift
    name = request.user.get_full_name() or request.user.username
    initial['fueler_name' if cfg['model'] is TractorRefuel else 'driver_name'] = name
    if cfg['model'] is TractorRefuel:
        initial['period'] = 'morning' if timezone.localtime().hour < 12 else 'evening'
    return initial


@login_required
@tractor_required
def tractor_home(request):
    cutoff = timezone.now() - timedelta(hours=TRACTOR_EDIT_WINDOW_HOURS)
    recent = []
    for key, cfg in TRACTOR_KINDS.items():
        for obj in cfg['model'].objects.filter(created_by=request.user, created_at__gte=cutoff).select_related('unit'):
            recent.append({'kind': key, 'title': cfg['title'], 'obj': obj, 'created_at': obj.created_at})
    recent.sort(key=lambda r: r['created_at'], reverse=True)
    return render(request, 'myapp/tractor_home.html', {
        'kinds': [(k, c) for k, c in TRACTOR_KINDS.items()],
        'recent': recent[:10],
        'edit_window_hours': TRACTOR_EDIT_WINDOW_HOURS,
    })


@login_required
@tractor_required
def tractor_add(request, kind):
    cfg = TRACTOR_KINDS.get(kind)
    if not cfg:
        raise Http404
    if request.method == 'POST':
        form = cfg['form'](request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.created_by = request.user
            obj.save()
            messages.success(request, f'บันทึก "{cfg["title"]}" เรียบร้อยแล้ว')
            return redirect('tractor_home')
    else:
        form = cfg['form'](initial=_tractor_initial(request, cfg))
    return render(request, 'myapp/tractor_form.html', {
        'form': form, 'kind': kind, 'cfg': cfg, 'is_edit': False,
        'cleaning_checks': [f for f, _ in TRACTOR_CLEANING_CHECKS] if kind == 'cleaning' else [],
    })


@login_required
@tractor_required
def tractor_edit(request, kind, pk):
    cfg = TRACTOR_KINDS.get(kind)
    if not cfg:
        raise Http404
    obj = get_object_or_404(cfg['model'], pk=pk)
    if not _can_edit_tractor_entry(request.user, obj):
        raise PermissionDenied
    if request.method == 'POST':
        form = cfg['form'](request.POST, instance=obj)
        if form.is_valid():
            form.save()
            messages.success(request, f'แก้ไข "{cfg["title"]}" เรียบร้อยแล้ว')
            return redirect(f"{reverse('tractor_list')}?kind={kind}")
    else:
        form = cfg['form'](instance=obj)
    return render(request, 'myapp/tractor_form.html', {
        'form': form, 'kind': kind, 'cfg': cfg, 'is_edit': True,
        'cleaning_checks': [f for f, _ in TRACTOR_CLEANING_CHECKS] if kind == 'cleaning' else [],
    })


def _tractor_unit_filter(request):
    try:
        return int(request.GET.get('unit', ''))
    except ValueError:
        return None


@login_required
def tractor_list(request):
    kind = request.GET.get('kind', 'start')
    if kind not in TRACTOR_KINDS:
        kind = 'start'
    cfg = TRACTOR_KINDS[kind]
    start_date, end_date, days_param, is_custom = _electricity_date_range(request, default_days=7)
    unit_id = _tractor_unit_filter(request)

    qs = cfg['model'].objects.filter(date__range=(start_date, end_date)).select_related('unit', 'created_by')
    if unit_id:
        qs = qs.filter(unit_id=unit_id)
    limit = 500
    objs = list(qs[:limit + 1])
    truncated = len(objs) > limit
    rows = [{
        'obj': o,
        'cells': [fn(o) for h, fn in cfg['columns'] if h not in cfg.get('excel_only', ())],
        'can_edit': _can_edit_tractor_entry(request.user, o) if (request.user.is_superuser or request.user.has_perm('myapp.write_tractor')) else False,
        'by': (o.created_by.get_full_name() or o.created_by.username) if o.created_by else '-',
        'at': timezone.localtime(o.created_at).strftime('%d/%m/%Y %H:%M'),
    } for o in objs[:limit]]
    return render(request, 'myapp/tractor_list.html', {
        'kinds': [(k, c['title']) for k, c in TRACTOR_KINDS.items()],
        'kind': kind, 'cfg': cfg, 'headers': [h for h, _ in cfg['columns'] if h not in cfg.get('excel_only', ())], 'rows': rows,
        'truncated': truncated, 'limit': limit,
        'units': TractorUnit.objects.order_by('number'), 'selected_unit': unit_id,
        'selected_days': days_param, 'is_custom': is_custom,
        'start_date': start_date.strftime('%Y-%m-%d'), 'end_date': end_date.strftime('%Y-%m-%d'),
    })


def _tractor_unit_summary(start_date, end_date, unit_id=None, shift=None):
    """สรุปต่อรถในช่วงวันที่: ชั่วโมง/น้ำมัน/ลิตรต่อชั่วโมง/ความพร้อมล่าสุด
       shift กรองเฉพาะบันทึกที่มีกะ (เลิกงาน/ทำความสะอาด); บันทึกเติมน้ำมันไม่มีกะจึงไม่ถูกกรอง"""
    ends = TractorWorkEnd.objects.filter(date__range=(start_date, end_date))
    refuels = TractorRefuel.objects.filter(date__range=(start_date, end_date))
    if shift:
        ends = ends.filter(shift=shift)
    if unit_id:
        ends = ends.filter(unit_id=unit_id)
        refuels = refuels.filter(unit_id=unit_id)
    end_agg = {r['unit_id']: r for r in ends.values('unit_id').annotate(
        net=Sum('net_hours'), maint=Sum('maintenance_hours'), eng=Sum('engine_hours'), n=Count('id'))}
    fuel_agg = {r['unit_id']: r['liters'] for r in refuels.values('unit_id').annotate(liters=Sum('liters'))}

    units = TractorUnit.objects.filter(is_active=True)
    if unit_id:
        units = units.filter(pk=unit_id)
    summary = []
    for unit in units.order_by('number'):
        e = end_agg.get(unit.pk, {})
        net = e.get('net') or Decimal('0')
        liters = fuel_agg.get(unit.pk) or Decimal('0')
        latest = TractorCleaning.objects.filter(unit=unit).order_by('-date', '-time', '-id').first()
        summary.append({
            'unit': unit, 'shifts': e.get('n', 0), 'net': net,
            'maint': e.get('maint') or Decimal('0'), 'engine': e.get('eng') or Decimal('0'),
            'liters': liters,
            'lph': (liters / net) if net and liters else None,
            'ready': None if latest is None else latest.is_ready,
            'ready_date': latest.date if latest else None,
        })
    return summary


@login_required
def tractor_dashboard(request):
    start_date, end_date, days_param, is_custom = _electricity_date_range(request, default_days=7)
    unit_id = _tractor_unit_filter(request)
    shift = request.GET.get('shift') if request.GET.get('shift') in ('day', 'night') else ''

    summary = _tractor_unit_summary(start_date, end_date, unit_id, shift or None)
    total_net = sum((s['net'] for s in summary), Decimal('0'))
    total_maint = sum((s['maint'] for s in summary), Decimal('0'))
    total_liters = sum((s['liters'] for s in summary), Decimal('0'))
    fleet_lph = (total_liters / total_net) if total_net and total_liters else None
    for s in summary:
        # ธงเตือนคำนวณใน view (template เทียบตัวเลขไม่ได้): สิ้นเปลืองกว่าค่าเฉลี่ยกองรถเกิน 25%
        s['lph_alert'] = bool(fleet_lph and s['lph'] and s['lph'] > fleet_lph * Decimal('1.25'))
        s['net_f'] = float(s['net'])
        s['liters_f'] = float(s['liters'])
        s['lph_f'] = float(s['lph']) if s['lph'] is not None else None
    ready_count = sum(1 for s in summary if s['ready'] is True)
    not_ready_count = sum(1 for s in summary if s['ready'] is False)
    no_report_count = sum(1 for s in summary if s['ready'] is None)

    # ชั่วโมงรายวัน / น้ำมันรายวัน
    ends = TractorWorkEnd.objects.filter(date__range=(start_date, end_date))
    refuels = TractorRefuel.objects.filter(date__range=(start_date, end_date))
    if shift:
        ends = ends.filter(shift=shift)
    if unit_id:
        ends = ends.filter(unit_id=unit_id)
        refuels = refuels.filter(unit_id=unit_id)
    hours_by_day = {r['date']: r['v'] for r in ends.values('date').annotate(v=Sum('net_hours'))}
    liters_by_day = {r['date']: r['v'] for r in refuels.values('date').annotate(v=Sum('liters'))}
    date_list = [start_date + timedelta(days=i) for i in range((end_date - start_date).days + 1)]

    # เริ่มงานแล้วยังไม่มีบันทึกเลิกงานของรถ/วัน/กะเดียวกัน (ดูเฉพาะเมื่อวาน-วันนี้ กันรายการเก่าค้างตลอดไป)
    today = timezone.localdate()
    open_shifts = []
    for st in TractorWorkStart.objects.filter(date__gte=today - timedelta(days=1)).select_related('unit').order_by('-date', 'unit__number'):
        if not TractorWorkEnd.objects.filter(unit=st.unit, date=st.date, shift=st.shift).exists():
            open_shifts.append(st)

    return render(request, 'myapp/tractor_dashboard.html', {
        'summary': summary,
        'total_net': round(float(total_net), 2), 'total_maint': round(float(total_maint), 2),
        'total_liters': round(float(total_liters), 2),
        'fleet_lph': round(float(fleet_lph), 2) if fleet_lph else None,
        'ready_count': ready_count, 'not_ready_count': not_ready_count, 'no_report_count': no_report_count,
        'open_shifts': open_shifts,
        'units': TractorUnit.objects.order_by('number'), 'selected_unit': unit_id, 'selected_shift': shift,
        'selected_days': days_param, 'is_custom': is_custom,
        'start_date': start_date.strftime('%Y-%m-%d'), 'end_date': end_date.strftime('%Y-%m-%d'),
        'chart_units': json.dumps([f'เบอร์ {s["unit"].number}' for s in summary], cls=DjangoJSONEncoder),
        'chart_unit_hours': json.dumps([s['net_f'] for s in summary], cls=DjangoJSONEncoder),
        'chart_dates': json.dumps([d.strftime('%d/%m') for d in date_list], cls=DjangoJSONEncoder),
        'chart_day_hours': json.dumps([float(hours_by_day[d]) if d in hours_by_day else None for d in date_list], cls=DjangoJSONEncoder),
        'chart_day_liters': json.dumps([float(liters_by_day[d]) if d in liters_by_day else None for d in date_list], cls=DjangoJSONEncoder),
        'can_write': request.user.is_superuser or request.user.has_perm('myapp.write_tractor'),
    })


def _xl_safe(value):
    """กัน Excel formula injection — ข้อความที่ผู้ใช้ภายนอกกรอกอาจขึ้นต้นด้วย = + - @"""
    if isinstance(value, str) and value[:1] in ('=', '+', '-', '@'):
        return "'" + value
    return value


@login_required
def tractor_export_excel(request):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    start_date, end_date, days_param, is_custom = _electricity_date_range(request, default_days=30)
    unit_id = _tractor_unit_filter(request)

    wb = Workbook()
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='4F46E5', end_color='4F46E5', fill_type='solid')

    def finish(ws):
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center')
        for col_cells in ws.columns:
            length = max((len(str(c.value)) if c.value is not None else 0) for c in col_cells)
            ws.column_dimensions[col_cells[0].column_letter].width = min(max(length + 2, 10), 40)

    ws = wb.active
    ws.title = 'สรุปต่อรถ'
    ws.append(['เบอร์', 'จำนวนกะที่เลิกงาน', 'ชม.จากมิเตอร์ (ทศนิยม)', 'ชม.บำรุงรักษา (ทศนิยม)', 'ชม.สุทธิ (ทศนิยม)',
               'ชม.สุทธิ (ชม. นาที)', 'น้ำมัน (ลิตร)', 'ลิตร/ชม. (ทศนิยม)', 'ความพร้อมล่าสุด', 'วันที่เช็กล่าสุด'])
    for s in _tractor_unit_summary(start_date, end_date, unit_id):
        ws.append([s['unit'].number, s['shifts'], float(s['engine']), float(s['maint']), float(s['net']), _t_hm(s['net']),
                   float(s['liters']), round(float(s['lph']), 2) if s['lph'] else '',
                   {True: 'พร้อม', False: 'ไม่พร้อม', None: 'ไม่มีรายงาน'}[s['ready']],
                   _t_date(s['ready_date']) if s['ready_date'] else ''])
    finish(ws)

    for key, cfg in TRACTOR_KINDS.items():
        ws = wb.create_sheet(cfg['title'].replace('/', '-')[:31])
        ws.append([h for h, _ in cfg['columns']] + ['ผู้บันทึก', 'บันทึกเมื่อ'])
        qs = cfg['model'].objects.filter(date__range=(start_date, end_date)).select_related('unit', 'created_by')
        if unit_id:
            qs = qs.filter(unit_id=unit_id)
        for o in qs.order_by('date', 'id'):
            ws.append([_xl_safe(fn(o)) for _, fn in cfg['columns']] + [
                _xl_safe((o.created_by.get_full_name() or o.created_by.username) if o.created_by else '-'),
                timezone.localtime(o.created_at).strftime('%d/%m/%Y %H:%M'),
            ])
        finish(ws)

    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="tractor_{start_date}_{end_date}.xlsx"'
    wb.save(response)
    return response
