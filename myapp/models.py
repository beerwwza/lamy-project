from django.db import models
from django.db.models import Sum, Q
from django.contrib.auth.models import User
from django.utils import timezone
from decimal import Decimal
from datetime import timedelta

# ==========================================
# 1. User & Employee Management Models
# ==========================================

# แผนก — ใช้ร่วมกันทั้งพนักงาน (employee) และเอกสารงานซ่อม (RepairDocument)
# จัดกลุ่มตามฝ่าย: ฝ่ายวิศวกรรมจักรกล (เดิม) และฝ่ายผลิต (หม้อต้ม/หม้อเคี่ยว/หม้อปั่น/รีไฟน์/ผลิตน้ำ)
DEPARTMENT_CHOICES = [
    ('ฝ่ายวิศวกรรมจักรกล', [
        ('ลูกหีบ',              'ลูกหีบ (Mill)'),
        ('หม้อน้ำ',             'หม้อน้ำ (Boiler)'),
        ('ซ่อมบำรุงเครื่องกล', 'ซ่อมบำรุงเครื่องกล (Mechanical)'),
        ('โรงกลึง',             'โรงกลึง (Lathe)'),
    ]),
    ('ฝ่ายผลิต', [
        ('หม้อต้ม',   'หม้อต้ม (Evaporator)'),
        ('หม้อเคี่ยว', 'หม้อเคี่ยว (Vacuum Pan)'),
        ('หม้อปั่น',  'หม้อปั่น (Centrifuge)'),
        ('รีไฟน์',    'รีไฟน์ (Refine)'),
        ('ผลิตน้ำ',   'ผลิตน้ำ (Water Production)'),
    ]),
]

# รายการแผนกแบบแบน (value, label) — ใช้เมื่อต้องวนลูปนับ/แสดงผลโดยไม่มีการจัดกลุ่ม เช่น dept_counts, filter tabs
DEPARTMENT_CHOICES_FLAT = [choice for _, choices in DEPARTMENT_CHOICES for choice in choices]

class Job(models.Model):
    fullname = models.CharField(max_length=255)
    tel = models.IntegerField(null=True,blank=True)
    position = models.CharField(max_length=255)

    def __str__(self):
        return self.fullname

class employee(models.Model):
    first_name = models.CharField(max_length=150, default='', verbose_name="ชื่อ")
    last_name = models.CharField(max_length=150, blank=True, default='', verbose_name="นามสกุล")
    employeeID = models.CharField(max_length=10, verbose_name="รหัสพนักงาน")
    tell = models.CharField(max_length=12, blank=True, verbose_name="เบอร์โทรศัพท์")
    group = models.CharField(max_length=100, blank=True, verbose_name="กลุ่มงาน")
    department = models.CharField(max_length=50, choices=DEPARTMENT_CHOICES, blank=True, default='', verbose_name="แผนก")
    is_active = models.BooleanField(default=True, verbose_name="ยังทำงานอยู่")
    photo = models.ImageField(upload_to='employee_photos/', blank=True, null=True, verbose_name="รูปภาพพนักงาน")

    class Meta:
        ordering = ['first_name', 'last_name']

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def __str__(self):
        return self.full_name
    
class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    employeeID = models.CharField(max_length=50, blank=True, null=True) # รหัสพนักงาน
    tel = models.CharField(max_length=20, blank=True, null=True)        # เบอร์โทรศัพท์
    group = models.CharField(max_length=100, blank=True, null=True)     # ฝ่าย
    department = models.CharField(max_length=100, blank=True, null=True)# แผนก

    def __str__(self):
        return self.user.username

    class Meta:
        permissions = [
            ('write_boiler', 'เขียนข้อมูล: หม้อไอน้ำ (Boiler)'),
            ('write_equipment', 'เขียนข้อมูล: เครื่องจักร/อะไหล่/PM/ใบสั่งงาน'),
            ('write_cbm', 'เขียนข้อมูล: ตรวจสภาพเครื่องจักร (CBM)'),
            ('write_maintenance', 'เขียนข้อมูล: แจ้งซ่อม/บันทึกปัญหาเครื่องจักร'),
            ('write_mill', 'เขียนข้อมูล: ลูกหีบ/การผลิต (Mill)'),
            ('write_docs', 'เขียนข้อมูล: คลังเอกสารงานซ่อม'),
            ('write_inventory', 'เขียนข้อมูล: คลังพัสดุ (Inventory)'),
            ('write_tools', 'เขียนข้อมูล: เครื่องมือ (Tools)'),
            ('write_training', 'เขียนข้อมูล: ศูนย์การเรียนรู้ (Training)'),
            ('write_general', 'เขียนข้อมูล: งานทั่วไป (คู่มือ/งานมอบหมาย/จองรถ/โรงกลึง)'),
            ('write_energy', 'เขียนข้อมูล: พลังงาน (ไฟฟ้า/ไอน้ำ)'),
            ('write_materials', 'เขียนข้อมูล: Material Master (รหัสวัสดุ SAP)'),
            ('write_tractor', 'เขียนข้อมูล: แทรกเตอร์ดันเชื้อเพลิง (Tractor)'),
        ]

# ==========================================
# 2. Boiler & Machine Operation Logs
# ==========================================

class BoilerOperationLog(models.Model):
    # Main Fields (1-30 + Date/Time)
    jt_date = models.DateField(verbose_name="วันที่")
    jt_time = models.TimeField(verbose_name="เวลา")
    
    jt_steam_flow = models.FloatField(verbose_name="1) ไอน้ำจ่าย (T/H)", blank=True, null=True)
    jt_steam_pressure = models.FloatField(verbose_name="2) ความดันไอน้ำ (bar)", blank=True, null=True)
    jt_o2_gas = models.FloatField(verbose_name="3) O2 แก๊สออกจากเตา (%)", blank=True, null=True)
    
    jt_feeder_speed = models.FloatField(verbose_name="4) เครื่องป้อนกากอ้อย (%)", blank=True, null=True)
    jt_damper_fdf = models.FloatField(verbose_name="5) แดมป์เปอร์ พัดลมเป่า FDF", blank=True, null=True)
    jt_damper_idf = models.FloatField(verbose_name="6) แดมป์เปอร์ พัดลมดูด IDF", blank=True, null=True)
    jt_amp_oaf = models.FloatField(verbose_name="7) แอมป์ พัดลมเป่าเย็น OAF", blank=True, null=True)
    jt_amp_fdf = models.FloatField(verbose_name="8) แอมป์ พัดลมเป่า FDF", blank=True, null=True)
    jt_amp_idf = models.FloatField(verbose_name="9) แอมป์ พัดลมดูด IDF", blank=True, null=True)
    
    jt_drum_level = models.FloatField(verbose_name="10) ระดับน้ำหม้อบน", blank=True, null=True)
    jt_feed_water_valve = models.FloatField(verbose_name="11) วาล์วน้ำป้อน", blank=True, null=True)
    jt_feed_water_flow = models.FloatField(verbose_name="12) ปริมาตรน้ำป้อน", blank=True, null=True)
    jt_deaerator_level = models.FloatField(verbose_name="13) ระดับน้ำถังดีแอร์", blank=True, null=True)
    jt_deaerator_valve = models.FloatField(verbose_name="14) วาล์วน้ำถังดีแอร์", blank=True, null=True)
    
    jt_ph_boiler = models.FloatField(verbose_name="15) pH น้ำในเตา", blank=True, null=True)
    jt_tds_boiler = models.FloatField(verbose_name="16) TDS น้ำในเตา", blank=True, null=True)
    
    jt_temp_steam = models.FloatField(verbose_name="17) อุณหภูมิไอน้ำ", blank=True, null=True)
    jt_temp_deaerator = models.FloatField(verbose_name="18) อุณหภูมิน้ำถังดีแอร์", blank=True, null=True)
    jt_temp_feed_water_eco = models.FloatField(verbose_name="19) อุณหภูมิน้ำป้อนออกอีโค", blank=True, null=True)
    jt_temp_air_out_ah = models.FloatField(verbose_name="20) อากาศออกแอร์ฮีทเตอร์", blank=True, null=True)
    jt_temp_gas_in_ah = models.FloatField(verbose_name="21) แก๊สเข้าแอร์ฮีทเตอร์", blank=True, null=True)
    jt_temp_gas_in_eco = models.FloatField(verbose_name="22) แก๊สเข้าอีโค", blank=True, null=True)
    jt_temp_gas_stack = models.FloatField(verbose_name="23) แก๊สออกปล่อง", blank=True, null=True)
    
    jt_press_furnace = models.FloatField(verbose_name="24) ความดันในเตา", blank=True, null=True)
    jt_press_gas_out_ah = models.FloatField(verbose_name="25) ความดันแก๊สออกแอร์ฮีทเตอร์", blank=True, null=True)
    jt_press_gas_out_eco = models.FloatField(verbose_name="26) ความดันแก๊สออกจากโค", blank=True, null=True) # Typo in CSV: โค -> Eco? Assume Eco
    jt_press_gas_out_dc = models.FloatField(verbose_name="27) ความดันแก๊สออก DC", blank=True, null=True)
    
    jt_inlet_wet_scrubber = models.FloatField(verbose_name="28) Inlet wet scrubber", blank=True, null=True)
    jt_outlet_wet_scrubber = models.FloatField(verbose_name="29) Outlet wet scrubber", blank=True, null=True)
    jt_inlet_stack = models.FloatField(verbose_name="30) Inlet stack", blank=True, null=True)
    
    # Remark & Sums
    jt_problem_cause = models.TextField(verbose_name="ปัญหาและสาเหตุ", blank=True, null=True)
    
    jt_sum_steam = models.FloatField(verbose_name="SUM ไอจ่าย", blank=True, null=True)
    jt_sum_feed_water = models.FloatField(verbose_name="SUM น้ำป้อน", blank=True, null=True)
    
    # CEM
    jt_cem_so2 = models.FloatField(verbose_name="Continous Emissions Monitoring (SO2)", blank=True, null=True)
    jt_cem_no2 = models.FloatField(verbose_name="Continous Emissions Monitoring (NO2)", blank=True, null=True)
    jt_cem_nox = models.FloatField(verbose_name="Continous Emissions Monitoring (NOX)", blank=True, null=True)
    jt_cem_co = models.FloatField(verbose_name="Continous Emissions Monitoring (CO)", blank=True, null=True)
    jt_cem_dust = models.FloatField(verbose_name="Continous Emissions Monitoring (Dust)", blank=True, null=True)
    jt_cem_o2 = models.FloatField(verbose_name="Continous Emissions Monitoring (O2)", blank=True, null=True)

    is_active = models.BooleanField(default=True, verbose_name="สถานะใช้งาน (Active)")
    jt_created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"JT Log {self.jt_date} {self.jt_time}"


# Updated YoshimineLog based on new Excel Structure
class YoshimineLog(models.Model):
    yos_date = models.DateField(verbose_name="วันที่")
    yos_time = models.TimeField(verbose_name="เวลา")
    
    # Steam
    yos_main_steam_flow = models.FloatField(verbose_name="Main Steam Flow", blank=True, null=True)
    yos_main_steam_pressure = models.FloatField(verbose_name="Main Steam Pressure", blank=True, null=True)
    yos_main_steam_temp = models.FloatField(verbose_name="Main Steam Outlet Temp", blank=True, null=True)
    yos_desuperheat_valve = models.FloatField(verbose_name="De-Superheat Flow Control Valve", blank=True, null=True)
    yos_desuperheat_in_temp = models.FloatField(verbose_name=".De-Superheat Inlet Temp", blank=True, null=True)
    yos_desuperheat_out_temp = models.FloatField(verbose_name="De-Superheat Outlet Temp", blank=True, null=True)
    
    # Water & Drum
    yos_drum_level = models.FloatField(verbose_name="Drum Level", blank=True, null=True)
    yos_drum_pressure = models.FloatField(verbose_name="Drum Pressure", blank=True, null=True)
    yos_feed_water_flow = models.FloatField(verbose_name="Feed Water Flow", blank=True, null=True)
    yos_feed_water_pressure = models.FloatField(verbose_name="Feed Water Pressure", blank=True, null=True)
    yos_feed_water_in_temp = models.FloatField(verbose_name="Feed Water Inlet Temp", blank=True, null=True)
    yos_eco_out_temp = models.FloatField(verbose_name="Eco Outlet Temp", blank=True, null=True)
    
    # Blowdown
    yos_blowdown_flow = models.FloatField(verbose_name=".Blow Down Flow", blank=True, null=True)
    yos_cbd_valve = models.FloatField(verbose_name="Continous Blow Down Flow Control Valve", blank=True, null=True)
    
    # Air
    yos_ins_air_pressure = models.FloatField(verbose_name="Ins. Air Pressure", blank=True, null=True)
    yos_main_feeder = models.FloatField(verbose_name="Main Feeder", blank=True, null=True)
    yos_bd_ah1_in_temp = models.FloatField(verbose_name="Blow Down Air Preheater#1 Inlet Temp", blank=True, null=True)
    yos_bd_ah1_in_press = models.FloatField(verbose_name="Blow Down Air Preheater#1 Inlet Pressure", blank=True, null=True)
    yos_bd_ah1_out_temp = models.FloatField(verbose_name="Blow Down Air Preheater#1 Outlet Temp", blank=True, null=True)
    yos_ah1_air_out_press = models.FloatField(verbose_name="A/H# 1 Air Outlet Pressure", blank=True, null=True)
    yos_ah1_air_out_temp = models.FloatField(verbose_name="A/H# 1 Air Outlet Temp", blank=True, null=True)
    yos_ah2_air_out_temp = models.FloatField(verbose_name="A/H# 2 Air Outlet Temp", blank=True, null=True)
    yos_sh_out_gas_temp = models.FloatField(verbose_name="1st sH Outlet Gas Temp", blank=True, null=True)
    yos_under_grate_press = models.FloatField(verbose_name="Under Grate Air Pressure", blank=True, null=True)
    
    # Furnace & Gas
    yos_furnace_pressure = models.FloatField(verbose_name="Furnace Pressure", blank=True, null=True)
    yos_gas_exit_temp = models.FloatField(verbose_name="Gas Exit Temp", blank=True, null=True)
    yos_gas_exit_press = models.FloatField(verbose_name="Gas Exit Pressure", blank=True, null=True)
    yos_eco_out_gas_temp = models.FloatField(verbose_name="Eco Outlet Gas Temp", blank=True, null=True)
    yos_eco_out_gas_press = models.FloatField(verbose_name="Eco Outlet Gas Pressure", blank=True, null=True)
    yos_ah2_gas_out_temp = models.FloatField(verbose_name="A/H#2 Gas Outlet Temp", blank=True, null=True)
    yos_ah2_gas_out_press = models.FloatField(verbose_name="A/H#2 Gas Outlet Pressure", blank=True, null=True)
    yos_dc_gas_out_temp = models.FloatField(verbose_name="D/C Gas Outlet Temp", blank=True, null=True) #stack_temp
    yos_dc_gas_out_press = models.FloatField(verbose_name="D/C Gas Outlet Pressure", blank=True, null=True)
    yos_esp_gas_out_press = models.FloatField(verbose_name="Esp Gas Outlet Pressure", blank=True, null=True)
    yos_ah1_gas_out_press = models.FloatField(verbose_name="A/H#1 Gas Outlet Pressure", blank=True, null=True)
    
    # Dampers
    yos_sf_damper = models.FloatField(verbose_name="SF. Damper แดมป์เปอร์ลมเป่ากากอ้อย", blank=True, null=True)
    yos_sf_air_press = models.FloatField(verbose_name="SF. Air Pressure", blank=True, null=True)
    yos_fdf2_air_press = models.FloatField(verbose_name="2nd FDF. Air Pressure", blank=True, null=True)
    yos_under_gate_damper = models.FloatField(verbose_name="Under Gate Damper", blank=True, null=True)
    yos_idf_damper = models.FloatField(verbose_name="IDF. Damper", blank=True, null=True)
    
    # ESP
    yos_esp_c1_volt = models.FloatField(verbose_name="Esp Cell1 Voltage", blank=True, null=True)
    yos_esp_c1_curr = models.FloatField(verbose_name="Esp Cell1 Current", blank=True, null=True)
    yos_esp_c2_volt = models.FloatField(verbose_name="Esp Cell2 Voltage", blank=True, null=True)
    yos_esp_c2_curr = models.FloatField(verbose_name="Esp Cell2 Current", blank=True, null=True)
    
    # Sums
    yos_steam_sum = models.FloatField(verbose_name="Steam Sum", blank=True, null=True)
    yos_feed_water_sum = models.FloatField(verbose_name="Feed Water Sum", blank=True, null=True)
    
    # CEM
    yos_cem_so2 = models.FloatField(verbose_name="Continous Emissions Monitoring (SO2)", blank=True, null=True)
    yos_cem_no2 = models.FloatField(verbose_name="Continous Emissions Monitoring (NO2)", blank=True, null=True)
    yos_cem_nox = models.FloatField(verbose_name="Continous Emissions Monitoring (NOX)", blank=True, null=True)
    yos_cem_co = models.FloatField(verbose_name="Continous Emissions Monitoring (CO)", blank=True, null=True)
    yos_cem_dust = models.FloatField(verbose_name="Continous Emissions Monitoring (Dust)", blank=True, null=True)
    yos_cem_o2 = models.FloatField(verbose_name="Continous Emissions Monitoring (O2)", blank=True, null=True)
    
    # Tanks
    yos_steam_transform_level = models.FloatField(verbose_name="Steam Tremformer Level", blank=True, null=True)
    yos_steam_transform_valve = models.FloatField(verbose_name="Steam Tremformer Control valve", blank=True, null=True)
    yos_condensate_tank_level = models.FloatField(verbose_name="Condensate Tank Level", blank=True, null=True)
    yos_header_temp = models.FloatField(verbose_name="Header Temp", blank=True, null=True)
    
    # Deaerator
    yos_dea_level = models.FloatField(verbose_name="Deaerator Level", blank=True, null=True)
    yos_dea_pressure = models.FloatField(verbose_name="Deaerator Pressure", blank=True, null=True)
    yos_dea_valve = models.FloatField(verbose_name="Deaerator Control valve", blank=True, null=True)
    
    yos_oxygen = models.FloatField(verbose_name="Oxygen (O2)", blank=True, null=True)
    yos_remark = models.TextField(verbose_name="หมายเหตุ", blank=True, null=True)
    
    is_active = models.BooleanField(default=True, verbose_name="สถานะใช้งาน (Active)")
    yos_created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Yoshimine Log {self.yos_date} {self.yos_time}"

class Banpong1Log(models.Model):
    bp1_date = models.DateField(verbose_name="วันที่")
    bp1_time = models.TimeField(verbose_name="เวลา")
    
    # --- Group 1: Steam & De-superheat ---
    bp1_main_steam_flow = models.FloatField(verbose_name="Main Steam Flow", blank=True, null=True)
    bp1_main_steam_pressure = models.FloatField(verbose_name="Main Steam Pressure", blank=True, null=True)
    bp1_main_steam_temp = models.FloatField(verbose_name="Main Steam Outlet Temp", blank=True, null=True)
    bp1_desuperheat_valve = models.FloatField(verbose_name="De-Superheat Flow Control Valve", blank=True, null=True)
    bp1_desuperheat_in_temp = models.FloatField(verbose_name="De-Superheat Inlet Temp.", blank=True, null=True)
    bp1_desuperheat_out_temp = models.FloatField(verbose_name="De-Superheat Outlet Temp.", blank=True, null=True)
    
    # --- Group 2: Feed water, Drum, Eco, Blowdown ---
    bp1_drum_level = models.FloatField(verbose_name="Drum Level", blank=True, null=True)
    bp1_drum_pressure = models.FloatField(verbose_name="Drum Pressure", blank=True, null=True)
    bp1_feed_water_flow = models.FloatField(verbose_name="Feed Water Flow", blank=True, null=True)
    bp1_feed_water_pressure = models.FloatField(verbose_name="Feed Water Pressure", blank=True, null=True)
    bp1_feed_water_in_temp = models.FloatField(verbose_name="Feed Water Inlet Temp.", blank=True, null=True)
    bp1_eco_out_temp = models.FloatField(verbose_name="Eco Outlet Temp", blank=True, null=True)
    bp1_eco_out_pressure = models.FloatField(verbose_name="Eco Outlet Pressure", blank=True, null=True)
    bp1_bd_flow = models.FloatField(verbose_name="Blow Down Flow", blank=True, null=True)
    bp1_cbd_valve = models.FloatField(verbose_name="Continous Blow Down Flow Control Valve", blank=True, null=True)
    
    # --- Group 3: Air, Damper, FAN, FDF, IDF, SDF, Feeder ---
    bp1_ins_air_pressure = models.FloatField(verbose_name="Ins. Air Pressure", blank=True, null=True)
    bp1_main_feeder = models.FloatField(verbose_name="Main Feeder", blank=True, null=True)
    bp1_bd_ah1_in_temp = models.FloatField(verbose_name="Blow Down Air Preheater#1 Inlet Temp", blank=True, null=True)
    bp1_bd_ah1_in_press = models.FloatField(verbose_name="Blow Down Air Preheater#1 Inlet Pressure", blank=True, null=True)
    bp1_bd_ah1_out_temp = models.FloatField(verbose_name="Blow Down Air Preheater#1 Outlet Temp", blank=True, null=True)
    bp1_bd_ah1_out_press = models.FloatField(verbose_name="Blow Down Air Preheater#1 Outlet Pressure", blank=True, null=True)
    bp1_ah1_air_out_press = models.FloatField(verbose_name="A/H# 1 Air Outlet Pressure", blank=True, null=True)
    bp1_ah1_air_out_temp = models.FloatField(verbose_name="A/H# 1 Air Outlet Temp", blank=True, null=True)
    bp1_ah2_air_out_temp = models.FloatField(verbose_name="A/H# 2 Air Outlet Temp", blank=True, null=True)
    bp1_under_grate_air_temp = models.FloatField(verbose_name="Under Grate Air Temp", blank=True, null=True)
    bp1_under_grate_air_press = models.FloatField(verbose_name="Under Grate Air Pressure", blank=True, null=True)
    bp1_furnace_pressure = models.FloatField(verbose_name="Furnace Pressure", blank=True, null=True)
    bp1_gas_exit_temp = models.FloatField(verbose_name="Gas Exit Temp", blank=True, null=True)
    bp1_gas_exit_pressure = models.FloatField(verbose_name="Gas Exit Pressure", blank=True, null=True)
    bp1_eco_out_gas_temp = models.FloatField(verbose_name="Eco Outlet Gas Temp", blank=True, null=True)
    bp1_eco_out_gas_press = models.FloatField(verbose_name="Eco Outlet Gas Pressure", blank=True, null=True)
    bp1_ah2_gas_out_temp = models.FloatField(verbose_name="A/H#2 Gas Outlet Temp", blank=True, null=True)
    bp1_ah2_gas_out_press = models.FloatField(verbose_name="A/H#2 Gas Outlet Pressure", blank=True, null=True)
    bp1_dc_gas_out_temp = models.FloatField(verbose_name="D/C Gas Outlet Temp", blank=True, null=True)
    bp1_dc_gas_out_press = models.FloatField(verbose_name="D/C Gas Outlet Pressure", blank=True, null=True)
    bp1_esp_gas_in_temp = models.FloatField(verbose_name="Esp Gas Inlet Pressure", blank=True, null=True) # Wait, CSV says "Esp Gas Inlet Pressure" but value might be Temp? Model field should match header exactly
    bp1_esp_gas_out_temp = models.FloatField(verbose_name="Esp Gas Outlet Temp", blank=True, null=True)
    bp1_esp_gas_out_press = models.FloatField(verbose_name="Esp Gas Outlet Pressure", blank=True, null=True)
    bp1_ah1_gas_out_temp = models.FloatField(verbose_name="A/H#1 Gas Outlet Temp", blank=True, null=True) #stack temp
    bp1_ah1_gas_out_press = models.FloatField(verbose_name="A/H#1 Gas Outlet Pressure", blank=True, null=True)
    bp1_fdf_damper = models.FloatField(verbose_name="FDF. Damper", blank=True, null=True)
    bp1_faf_damper = models.FloatField(verbose_name="FAF. Damper", blank=True, null=True)
    bp1_faf_air_press = models.FloatField(verbose_name="FAF. Air Pressure", blank=True, null=True)
    bp1_fdf2_damper = models.FloatField(verbose_name="2nd FDF. Damper", blank=True, null=True)
    bp1_fdf2_air_press = models.FloatField(verbose_name="2nd FDF. Air Pressure", blank=True, null=True)
    bp1_under_gate_damper = models.FloatField(verbose_name="Under Gate Damper", blank=True, null=True)
    bp1_idf_damper = models.FloatField(verbose_name="IDF. Damper", blank=True, null=True)
    
    # --- Group 5: ESP ---
    bp1_esp_c1_volt = models.FloatField(verbose_name="Esp Cell1 Voltage", blank=True, null=True)
    bp1_esp_c1_curr = models.FloatField(verbose_name="Esp Cell1 Current", blank=True, null=True)
    bp1_esp_c2_volt = models.FloatField(verbose_name="Esp Cell2 Voltage", blank=True, null=True)
    bp1_esp_c2_curr = models.FloatField(verbose_name="Esp Cell2 Current", blank=True, null=True)
    bp1_esp_c3_volt = models.FloatField(verbose_name="Esp Cell3 Voltage", blank=True, null=True)
    bp1_esp_c3_curr = models.FloatField(verbose_name="Esp Cell3 Current", blank=True, null=True)
    
    # Sums
    bp1_steam_sum = models.FloatField(verbose_name="Steam Sum", blank=True, null=True)
    bp1_feed_water_sum = models.FloatField(verbose_name="Feed Water Sum", blank=True, null=True)
    bp1_blowdown_sum = models.FloatField(verbose_name="Sum Blow Down", blank=True, null=True)
    
    # CEM
    bp1_cem_so2 = models.FloatField(verbose_name="Continous Emissions Monitoring (SO2)", blank=True, null=True)
    bp1_cem_no2 = models.FloatField(verbose_name="Continous Emissions Monitoring (NO2)", blank=True, null=True)
    bp1_cem_nox = models.FloatField(verbose_name="Continous Emissions Monitoring (NOX)", blank=True, null=True)
    bp1_cem_co = models.FloatField(verbose_name="Comtinous Emissions Monitoring (CO)", blank=True, null=True) # Typo in CSV
    bp1_cem_tsp = models.FloatField(verbose_name="Continous Emissions Monitoring (TSP)", blank=True, null=True)
    bp1_cem_o2 = models.FloatField(verbose_name="Continous Emissions Monitoring (O2)", blank=True, null=True)

    bp1_remark = models.TextField(verbose_name="หมายเหตุ", blank=True, null=True)
    
    is_active = models.BooleanField(default=True, verbose_name="สถานะใช้งาน (Active)")
    bp1_created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Banpong1 Log {self.bp1_date} {self.bp1_time}"

class ChengchenLog(models.Model):
    ch_date = models.DateField(verbose_name="วันที่")
    ch_time = models.TimeField(verbose_name="เวลา")
    
    # Steam & Combustion (1-3)
    ch_steam_flow = models.FloatField(verbose_name="1) ไอน้ำจ่าย", blank=True, null=True)
    ch_steam_pressure = models.FloatField(verbose_name="2) แรงดันไอน้ำ", blank=True, null=True)
    ch_o2_percent = models.FloatField(verbose_name="3) O2 ภายในเตา", blank=True, null=True)

    # Control & Fans (4-9)
    ch_feeder_control = models.FloatField(verbose_name="4) คอลโทรลเครื่องป้อนกากอ้อย", blank=True, null=True)
    ch_fdf_damper = models.FloatField(verbose_name="5) แดมเปอร์ พัดลมเป่า (FDF)", blank=True, null=True)
    ch_idf_damper = models.FloatField(verbose_name="6) แดมเปอร์ พัดลมดูด (IDF)", blank=True, null=True)
    ch_fdf_amp = models.FloatField(verbose_name="7) แอมป์ พัดลมเป่า (FDF)", blank=True, null=True)
    ch_saf_amp_left = models.FloatField(verbose_name="8) แอมป์ พัดลมช่วย SAF ซ้าย", blank=True, null=True)
    ch_saf_amp_right = models.FloatField(verbose_name="8) แอมป์ พัดลมช่วย SAF ขวา", blank=True, null=True)
    ch_idf_amp = models.FloatField(verbose_name="9) แอมป์ พัดลมดูด (IDF)", blank=True, null=True)

    # Water System (10-14)
    ch_drum_level = models.FloatField(verbose_name="10) ระดับน้ำหม้อบน", blank=True, null=True)
    ch_feed_water_valve = models.FloatField(verbose_name="11) คอลโทรลวาล์วน้ำป้อน", blank=True, null=True)
    ch_feed_water_flow = models.FloatField(verbose_name="12) ปริมาตรน้ำป้อน", blank=True, null=True)
    ch_ph_water = models.FloatField(verbose_name="13) pH น้ำในเตา", blank=True, null=True)
    ch_tds_water = models.FloatField(verbose_name="14) TDS น้ำในเตา", blank=True, null=True)

    # Temperature (15-21)
    ch_steam_temp = models.FloatField(verbose_name="15) อุณหภูมิไอน้ำ", blank=True, null=True)
    ch_dea_temp = models.FloatField(verbose_name="16) อุณหภูมิน้ำถังดีแอร์", blank=True, null=True)
    ch_eco_out_temp = models.FloatField(verbose_name="17) อุณหภูมิน้ำป้อนออกอีโค", blank=True, null=True)
    ch_air_heater_out_temp = models.FloatField(verbose_name="18) อากาศออกแอร์ฮีทเตอร์", blank=True, null=True)
    ch_gas_furnace_ah_temp = models.FloatField(verbose_name="19) แก๊สออกจากเตาเข้าแอร์ฮีทเตอร์", blank=True, null=True)
    ch_gas_in_eco_temp = models.FloatField(verbose_name="20) แก๊สเข้าอีโค", blank=True, null=True)
    ch_stack_temp = models.FloatField(verbose_name="21) แก๊สออกปล่อง", blank=True, null=True)

    # Pressure (22-24)
    ch_furnace_pressure = models.FloatField(verbose_name="22) ความดันในเตา", blank=True, null=True)
    ch_gas_out_eco_pressure = models.FloatField(verbose_name="23) ความดันแก๊สออกจากอีโค", blank=True, null=True)
    ch_gas_out_dc_pressure = models.FloatField(verbose_name="24) ความดันแก๊สออก DC", blank=True, null=True)
    
    # Scrubbers (25-27)
    ch_inlet_wet_scrubber_press = models.FloatField(verbose_name="25) Inlet wet scrubber gas pressure", blank=True, null=True)
    ch_outlet_wet_scrubber_press = models.FloatField(verbose_name="26) Outlet wet scrubber gas pressure", blank=True, null=True)
    ch_inlet_stack_press = models.FloatField(verbose_name="27) Inlet stack gas pressure", blank=True, null=True)

    ch_remark = models.TextField(verbose_name="ปัญหาสาเหตุ/การแก้ไข", blank=True, null=True)
    
    is_active = models.BooleanField(default=True, verbose_name="สถานะใช้งาน (Active)")
    ch_created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Chengchen Log {self.ch_date} {self.ch_time}"
    
class TakumaLog(models.Model):
    tk_date = models.DateField(verbose_name="วันที่")
    tk_time = models.TimeField(verbose_name="เวลา")
    
    # Steam & Combustion (1-3)
    tk_steam_flow = models.FloatField(verbose_name="1) ไอน้ำจ่าย", blank=True, null=True)
    tk_steam_pressure = models.FloatField(verbose_name="2) แรงดันไอน้ำ", blank=True, null=True)
    tk_o2_percent = models.FloatField(verbose_name="3) O2 ภายในเตา", blank=True, null=True)
    
    # Control & Fans (4-9)
    tk_feeder_control = models.FloatField(verbose_name="4) เครื่องป้อนกากอ้อย", blank=True, null=True)
    tk_fdf_damper = models.FloatField(verbose_name="5) แดมเปอร์ พัดลมเป่า (FDF)", blank=True, null=True)
    tk_idf_damper = models.FloatField(verbose_name="6) แดมเปอร์ พัดลมดูด (IDF)", blank=True, null=True)
    tk_fdf_amp = models.FloatField(verbose_name="7) แอมป์ พัดลมเป่า (FDF)", blank=True, null=True)
    tk_saf_amp_left = models.FloatField(verbose_name="8) แอมป์ พัดลมช่วย SAF ซ้าย", blank=True, null=True)
    tk_saf_amp_right = models.FloatField(verbose_name="8) แอมป์ พัดลมช่วย SAF ขวา", blank=True, null=True)
    tk_idf_amp = models.FloatField(verbose_name="9) แอมป์ พัดลมดูด (IDF)", blank=True, null=True)
    
    # Water System (10-14)
    tk_drum_level = models.FloatField(verbose_name="10) ระดับน้ำหม้อบน", blank=True, null=True)
    tk_feed_water_valve = models.FloatField(verbose_name="11) คอลโทรลวาล์วน้ำป้อน", blank=True, null=True)
    tk_feed_water_flow = models.FloatField(verbose_name="12) ปริมาตรน้ำป้อน", blank=True, null=True)
    tk_ph_water = models.FloatField(verbose_name="13) pH น้ำในเตา", blank=True, null=True)
    tk_tds_water = models.FloatField(verbose_name="14) TDS น้ำในเตา", blank=True, null=True)
    
    # Temperature (15-19)
    tk_steam_temp = models.FloatField(verbose_name="15) อุณหภูมิไอน้ำ", blank=True, null=True)
    tk_dea_temp = models.FloatField(verbose_name="16) อุณหภูมิน้ำถังดีแอร์", blank=True, null=True)
    tk_air_heater_out_temp = models.FloatField(verbose_name="17) อากาศออกแอร์ฮีทเตอร์", blank=True, null=True)
    tk_gas_furnace_ah_temp = models.FloatField(verbose_name="18) แก๊สออกจากเตาเข้าแอร์ฮีทเตอร์", blank=True, null=True)
    tk_stack_temp = models.FloatField(verbose_name="19) แก๊สออกปล่อง", blank=True, null=True)
    
    # Pressure (20-21)
    tk_furnace_pressure = models.FloatField(verbose_name="20) ความดันในเตา", blank=True, null=True)
    tk_gas_out_dc_pressure = models.FloatField(verbose_name="21) ความดันแก๊สออก DC", blank=True, null=True)
    
    # Scrubbers (22-24)
    tk_inlet_wet_scrubber_press = models.FloatField(verbose_name="22) Inlet wet scrubber gas pressure", blank=True, null=True)
    tk_outlet_wet_scrubber_press = models.FloatField(verbose_name="23) Outlet wet scrubber gas pressure", blank=True, null=True)
    tk_inlet_stack_press = models.FloatField(verbose_name="24) Inlet stack gas pressure", blank=True, null=True)

    tk_remark = models.TextField(verbose_name="ปัญหาสาเหตุ / การแก้ไข", blank=True, null=True)
    
    is_active = models.BooleanField(default=True, verbose_name="สถานะใช้งาน (Active)")
    tk_created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Takuma Log {self.tk_date} {self.tk_time}"

class Banpong2Log(models.Model):
    bp2_date = models.DateField(verbose_name="วันที่")
    bp2_time = models.TimeField(verbose_name="เวลา")

    # --- Group 1: Steam & De-superheat ---
    bp2_main_steam_flow = models.FloatField(verbose_name="Main Steam Flow", blank=True, null=True)
    bp2_main_steam_pressure = models.FloatField(verbose_name="Main Steam Pressure", blank=True, null=True)
    bp2_main_steam_temp = models.FloatField(verbose_name="Main Steam Outlet Temp", blank=True, null=True)
    bp2_desuperheat_valve = models.FloatField(verbose_name="De-Superheat Flow Control Valve", blank=True, null=True)
    bp2_desuperheat_in_temp = models.FloatField(verbose_name="De-Superheat Inlet Temp", blank=True, null=True)
    bp2_desuperheat_out_temp = models.FloatField(verbose_name="De-Superheat Outlet Temp", blank=True, null=True)

    # --- Group 2: Feed water, Drum, Eco, Blowdown ---
    # Note: Deaerator fields not found in Banpong2 CSV, skipping per file content
    bp2_drum_level = models.FloatField(verbose_name="Drum Level", blank=True, null=True)
    bp2_drum_pressure = models.FloatField(verbose_name="Drum Pressure", blank=True, null=True)
    bp2_feed_water_flow = models.FloatField(verbose_name="Feed Water Flow", blank=True, null=True)
    bp2_feed_water_pressure = models.FloatField(verbose_name="Feed Water Pressure", blank=True, null=True)
    bp2_feed_water_in_temp = models.FloatField(verbose_name="Feed Water Inlet Temp", blank=True, null=True)
    bp2_eco_out_temp = models.FloatField(verbose_name="Eco Outlet Temp (Water)", blank=True, null=True)
    bp2_eco_out_pressure = models.FloatField(verbose_name="Eco Outlet Pressure", blank=True, null=True)
    bp2_bd_flow = models.FloatField(verbose_name="Blow Down Flow", blank=True, null=True)
    bp2_cbd_valve = models.FloatField(verbose_name="Continuous Blow Down Valve", blank=True, null=True)

    # --- Group 3: Air, Damper, FAN, FDF, IDF, SDF, Feeder ---
    # General & Feeder
    bp2_main_feeder = models.FloatField(verbose_name="Main Feeder", blank=True, null=True)
    bp2_ins_air_pressure = models.FloatField(verbose_name="Ins. Air Pressure", blank=True, null=True)
    
    # Air Temps & Pressures (Air Side)
    # Mapping "Blow Down Air Preheater" columns here
    bp2_bd_ah1_in_press = models.FloatField(verbose_name="AH#1 Inlet Pressure (Blow Down?)", blank=True, null=True)
    bp2_bd_ah1_out_temp = models.FloatField(verbose_name="AH#1 Outlet Temp", blank=True, null=True)
    bp2_bd_ah1_out_press = models.FloatField(verbose_name="AH#1 Outlet Pressure", blank=True, null=True)
    
    bp2_ah1_air_out_press = models.FloatField(verbose_name="AH#1 Air Outlet Pressure", blank=True, null=True)
    bp2_ah1_air_out_temp = models.FloatField(verbose_name="AH#1 Air Outlet Temp", blank=True, null=True)
    bp2_ah2_air_out_press = models.FloatField(verbose_name="AH#2 Air Outlet Pressure", blank=True, null=True)
    
    bp2_under_grate_air_temp = models.FloatField(verbose_name="Under Grate Air Temp", blank=True, null=True)
    bp2_under_grate_air_press = models.FloatField(verbose_name="Under Grate Air Pressure", blank=True, null=True)

    # Fans & Dampers
    bp2_fdf_damper = models.FloatField(verbose_name="FDF Damper", blank=True, null=True)
    bp2_faf_damper = models.FloatField(verbose_name="FAF Damper (SDF)", blank=True, null=True) # Mapping FAF to SDF
    bp2_faf_air_press = models.FloatField(verbose_name="FAF Air Pressure", blank=True, null=True)
    bp2_fdf2_damper = models.FloatField(verbose_name="2nd FDF Damper", blank=True, null=True)
    bp2_fdf2_air_press = models.FloatField(verbose_name="2nd FDF Air Pressure", blank=True, null=True)
    bp2_under_gate_damper = models.FloatField(verbose_name="Under Grate Damper", blank=True, null=True)
    bp2_idf_damper = models.FloatField(verbose_name="IDF Damper", blank=True, null=True)

    # --- Group 4: Gas, Stack, Furnace ---
    bp2_furnace_pressure = models.FloatField(verbose_name="Furnace Pressure", blank=True, null=True)
    bp2_gas_exit_temp = models.FloatField(verbose_name="Gas Exit Temp", blank=True, null=True)
    bp2_gas_exit_pressure = models.FloatField(verbose_name="Gas Exit Pressure", blank=True, null=True)
    
    bp2_eco_out_gas_temp = models.FloatField(verbose_name="Eco Outlet Gas Temp", blank=True, null=True)
    bp2_eco_out_gas_press = models.FloatField(verbose_name="Eco Outlet Gas Pressure", blank=True, null=True)
    
    bp2_ah2_gas_out_temp = models.FloatField(verbose_name="AH#2 Gas Outlet Temp", blank=True, null=True)
    bp2_ah2_gas_out_press = models.FloatField(verbose_name="AH#2 Gas Outlet Pressure", blank=True, null=True)
    
    bp2_dc_gas_out_temp = models.FloatField(verbose_name="D/C Gas Outlet Temp", blank=True, null=True)
    bp2_dc_gas_out_press = models.FloatField(verbose_name="D/C Gas Outlet Pressure", blank=True, null=True)
    
    bp2_esp_gas_in_temp = models.FloatField(verbose_name="ESP Gas Inlet Temp", blank=True, null=True)
    bp2_esp_gas_in_press = models.FloatField(verbose_name="ESP Gas Inlet Pressure", blank=True, null=True)
    
    bp2_ah1_gas_out_temp = models.FloatField(verbose_name="AH#1 Gas Outlet Temp", blank=True, null=True) #Stack_Temp
    bp2_ah1_gas_out_press = models.FloatField(verbose_name="AH#1 Gas Outlet Pressure", blank=True, null=True)

    # --- Group 5: ESP ---
    bp2_esp_c1_volt = models.FloatField(verbose_name="ESP Cell 1 Voltage", blank=True, null=True)
    bp2_esp_c1_curr = models.FloatField(verbose_name="ESP Cell 1 Current", blank=True, null=True)
    bp2_esp_c2_volt = models.FloatField(verbose_name="ESP Cell 2 Voltage", blank=True, null=True)
    bp2_esp_c2_curr = models.FloatField(verbose_name="ESP Cell 2 Current", blank=True, null=True)
    bp2_esp_c3_volt = models.FloatField(verbose_name="ESP Cell 3 Voltage", blank=True, null=True)
    bp2_esp_c3_curr = models.FloatField(verbose_name="ESP Cell 3 Current", blank=True, null=True)

    bp2_remark = models.TextField(verbose_name="หมายเหตุ", blank=True, null=True)
    
    is_active = models.BooleanField(default=True, verbose_name="สถานะใช้งาน (Active)")
    bp2_created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Banpong2 Log {self.bp2_date} {self.bp2_time}"

# 4. NEW: Boiler Daily KPI (ตามรายการใหม่ 13 ข้อ)
# ==========================================

class BoilerDailyKPI(models.Model):
    # 1. Date
    date = models.DateField(verbose_name="1. วันที่")
    
    # Downtime & Loss (2-6)
    downtime_a = models.FloatField(verbose_name="2. % Downtime A", default=0)
    downtime_b = models.FloatField(verbose_name="3. % Downtime B", default=0)
    downtime_sugar_melt = models.FloatField(verbose_name="4. % Downtime ละลายน้ำตาล", default=0)
    reduced_cap_a = models.FloatField(verbose_name="5. % ลดกำลังการหีบ A", default=0)
    reduced_cap_b = models.FloatField(verbose_name="6. % ลดกำลังการหีบ B", default=0)
    
    # 20 Bar System (7-9)
    pressure_20bar = models.FloatField(verbose_name="7. แรงดันไอน้ำ Header 20 bar (bar)", default=0)
    flow_20bar = models.FloatField(verbose_name="8. จ่ายไอน้ำ 20 bar (ton/hr)", default=0)
    total_steam_20bar = models.FloatField(verbose_name="9. ผลรวมการผลิตไอน้ำ 20 bar (ton/day)", default=0)
    
    # 40 Bar System (10-12)
    pressure_40bar = models.FloatField(verbose_name="10. แรงดันไอน้ำ Header 40 bar (bar)", default=0)
    flow_40bar = models.FloatField(verbose_name="11. จ่ายไอน้ำ 40 bar (ton/hr)", default=0)
    total_steam_40bar = models.FloatField(verbose_name="12. ผลรวมการผลิตไอน้ำ 40 bar (ton/day)", default=0)
    
    # Consumption (13)
    shredder_consumption = models.FloatField(verbose_name="13. ปริมาณการใช้เครื่องตีใบอ้อย (ton/day)", default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"KPI {self.date}"

# ==========================================
# 3. NEW: Maintenance Dashboard Models
# ==========================================

class MaintenanceLog(models.Model):
    CATEGORY_CHOICES = [
        ('สึกหรอ', 'สึกหรอตามสภาพ'),
        ('แม็คซีล', 'แม็คซีล (Mechanical Seal)'),
        ('Bearing', 'สารหล่อลื่น-Bearing'),
        ('สายพาน', 'สายพานหย่อน-ขาด-Alingment'),
        ('สิ่งแวดล้อม', 'สิ่งแวดล้อม (รั่วไหล)'),
        ('อุบัติเหตุ', 'อุบัติเหตุ'),
        ('แปลกปลอม', 'สิ่งแปลกปลอม'),
        ('ไฟฟ้า', 'ไฟฟ้า/Instrument'),
        ('อื่นๆ', 'อื่นๆ'),
    ]

    date = models.DateField(verbose_name="วันที่")
    machine = models.CharField(max_length=255, verbose_name="เครื่องจักร")
    equipment_fk = models.ForeignKey(
        'Equipment',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='maintenance_logs',
        verbose_name="เครื่องจักร (FK)"
    )
    dept = models.CharField(max_length=100, verbose_name="แผนก", default="ไม่ระบุ")
    problem = models.TextField(verbose_name="ปัญหาที่เกิด")
    cause = models.TextField(verbose_name="สาเหตุ", blank=True, null=True)
    solution = models.TextField(verbose_name="การแก้ไข", blank=True, null=True)
    
    # Downtime & Stats
    downtime_stop = models.FloatField(default=0, verbose_name="เสียเวลาหยุดหีบ (ชม.)")
    downtime_reduced = models.FloatField(default=0, verbose_name="ลดรอบ (ชม.)")
    downtime_non_stop = models.FloatField(default=0, verbose_name="เสียเวลาไม่หยุดหีบ (ชม.)")
    downtime_dissolve = models.FloatField(default=0, verbose_name="เสียเวลาหยุดละลาย (ชม.)")
    
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default='อื่นๆ', verbose_name="หัวข้อ")
    is_leak = models.BooleanField(default=False, verbose_name="รั่วไหลหรือไม่")
    
    # Spare Parts
    spare_part = models.CharField(max_length=255, default="-", verbose_name="อะไหล่ที่เปลี่ยน")
    qty = models.FloatField(default=0, verbose_name="จำนวน")
    unit = models.CharField(max_length=50, default="ชิ้น", verbose_name="หน่วย")
    
    # People
    reporter = models.CharField(max_length=100, verbose_name="ผู้แจ้ง", default="-")
    resolver = models.CharField(max_length=100, verbose_name="ผู้แก้ไข", default="-")
    
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.date} - {self.machine}"

class KPIMetric(models.Model):
    name = models.CharField(max_length=255, verbose_name="หัวข้อ KPI")
    category = models.CharField(max_length=100, verbose_name="หมวดหมู่") # Quality, Safety, Cost, etc.
    target = models.FloatField(verbose_name="เป้าหมาย")
    unit = models.CharField(max_length=50, verbose_name="หน่วย")
    weight = models.FloatField(verbose_name="น้ำหนัก")
    actual = models.FloatField(verbose_name="ผลลัพธ์ (Actual)")
    score = models.IntegerField(verbose_name="คะแนนที่ได้ (1-4)", default=0)
    
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name
    
    @property
    def weighted_score(self):
        return self.weight * self.score
    
class MillReport(models.Model):
    # ตัวเลือกสำหรับสายการผลิต (Line)
    LINE_CHOICES = [
        ('A', 'Line A'),
        ('B', 'Line B'),
    ]

    # --- General Info ---
    date = models.DateField(verbose_name="วันที่")
    line = models.CharField(max_length=1, choices=LINE_CHOICES, verbose_name="สายการผลิต")

    # --- Production Data ---
    # แก้ไข: เพิ่ม blank=True, null=True เพื่อให้ฟอร์มไม่ error หากไม่ได้กรอกข้อมูลบางช่อง
    cane_weight = models.FloatField(default=0, blank=True, null=True, verbose_name="น้ำหนักอ้อย/วัน")
    target_crushing = models.FloatField(default=0, blank=True, null=True, verbose_name="เป้าหีบอ้อย/วัน")
    #reduced_capacity_hours = models.FloatField(default=0, blank=True, null=True, verbose_name="ชั่วโมงลดกำลังการผลิต")

    # --- KPIs: Extraction ---
    first_mill_extraction = models.FloatField(default=0, blank=True, null=True, verbose_name="1st Mill Extraction")
    reduced_pol_extraction = models.FloatField(default=0, blank=True, null=True, verbose_name="Reduced Pol Extraction")
    trash = models.FloatField(default=0, blank=True, null=True, verbose_name="trash")

    # --- KPIs: Quality ---
    cane_preparation_index = models.FloatField(default=0, blank=True, null=True, verbose_name="Cane Preparation Index")
    purity_drop = models.FloatField(default=0, blank=True, null=True, verbose_name="Purity Drop")
    bagasse_moisture = models.FloatField(default=0, blank=True, null=True, verbose_name="Bagasse Moisture")
    pol_bagasse = models.FloatField(default=0, blank=True, null=True, verbose_name="Pol % Bagasse")

    # --- KPIs: Process ---
    imbibition_cane = models.FloatField(default=0, blank=True, null=True, verbose_name="Imbibition % Cane")
    imbibition_fiber = models.FloatField(default=0, blank=True, null=True, verbose_name="Imbibition % Fiber")
    loss_bagasse = models.FloatField(default=0, blank=True, null=True, verbose_name="Loss in Bagasse")
    ccs = models.FloatField(default=0, blank=True, null=True, verbose_name="ccs")

    # Meta
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='mill_reports_created', verbose_name="ผู้บันทึก"
    )
    updated_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='mill_reports_updated', verbose_name="ผู้แก้ไขล่าสุด"
    )

    class Meta:
        ordering = ['-date', '-created_at']
        verbose_name = "รายงานลูกหีบ (Mill Report)"
        verbose_name_plural = "รายงานลูกหีบ (Mill Reports)"

    def __str__(self):
        return f"{self.date} - Line {self.line}"

LATHE_STATUS_CHOICES = [
    ('Pending', 'รอรับงาน'),
    ('In Progress', 'กำลังทำ'),
    ('Done', 'เสร็จสิ้น'),
    ('Rejected', 'ไม่รับ'),
]
LATHE_PRIORITY_CHOICES = [
    ('Breakdown', 'A: เครื่องจักรหยุด (Breakdown)'),
    ('Urgent', 'B: ด่วน (Urgent) - ภายใน 24 ชม.'),
    ('Normal', 'C: ปกติ (Normal) - ตามคิวงาน'),
]
LATHE_PLAN_STATUS_CHOICES = [
    ('Accepted', 'รับงาน'),
    ('Rejected', 'ไม่รับงาน'),
]
LATHE_QC_CHOICES = [
    ('Pass', 'ผ่าน (Pass)'),
    ('Fail', 'ไม่ผ่าน (Fail)'),
]
LATHE_JOB_TYPE_CHOICES = [
    ('ทำใหม่', 'ทำใหม่ (New)'),
    ('ซ่อมแซม', 'ซ่อมแซม (Repair)'),
    ('ดัดแปลง', 'ดัดแปลง (Modify)'),
]


class LatheJob(models.Model):
    job_no = models.CharField(max_length=50, unique=True, verbose_name="เลขที่ใบงาน")
    date = models.DateField(null=True, blank=True, verbose_name="วันที่แจ้ง")
    requester = models.CharField(max_length=100, null=True, blank=True, verbose_name="ชื่อผู้ขอ")
    dept = models.CharField(max_length=100, null=True, blank=True, verbose_name="แผนก")
    tel = models.CharField(max_length=50, null=True, blank=True, verbose_name="เบอร์โทร")
    machine = models.CharField(max_length=100, null=True, blank=True, verbose_name="เครื่องจักรที่ใช้ผลิต")
    cust_machine = models.CharField(max_length=100, null=True, blank=True, verbose_name="เครื่องจักรลูกค้า")
    topic = models.TextField(null=True, blank=True, verbose_name="รายละเอียดงาน")
    job_type = models.CharField(max_length=100, null=True, blank=True, verbose_name="ประเภทงาน")
    priority = models.CharField(max_length=50, null=True, blank=True, choices=LATHE_PRIORITY_CHOICES, verbose_name="ความเร่งด่วน")
    req_date = models.DateField(null=True, blank=True, verbose_name="วันที่ต้องการใช้ของ")
    plan_status = models.CharField(max_length=50, null=True, blank=True, choices=LATHE_PLAN_STATUS_CHOICES, verbose_name="สถานะพิจารณา")
    plan_reject_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name="เหตุผลไม่รับ")
    plan_due_date = models.DateField(null=True, blank=True, verbose_name="กำหนดส่ง")
    maker = models.CharField(max_length=100, null=True, blank=True, verbose_name="ผู้รับผิดชอบ")
    job_value = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=0, verbose_name="มูลค่าชิ้นงาน (บาท)")
    labor_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=0, verbose_name="ค่าแรง")
    material_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=0, verbose_name="ค่าวัสดุ")
    machine_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=0, verbose_name="ค่าเครื่องจักร")
    service_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, default=0, verbose_name="ค่าดำเนินการ")
    hours = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, default=0, verbose_name="เวลาทำงานรวม (ชม.)")
    pieces = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, default=1, verbose_name="จำนวน (ชิ้น)")
    qc_result = models.CharField(max_length=50, null=True, blank=True, choices=LATHE_QC_CHOICES, verbose_name="ผล QC")
    qc_note = models.CharField(max_length=255, null=True, blank=True, verbose_name="หมายเหตุ QC")
    receiver = models.CharField(max_length=100, null=True, blank=True, verbose_name="ผู้รับงาน")
    status = models.CharField(max_length=50, default='Pending', choices=LATHE_STATUS_CHOICES, verbose_name="สถานะงาน")
    attachment = models.CharField(max_length=255, null=True, blank=True, verbose_name="Google Drive File ID")
    attachment_name = models.CharField(max_length=255, null=True, blank=True, verbose_name="ชื่อไฟล์แนบ")
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)
    updated_by = models.CharField(max_length=150, null=True, blank=True)

    class Meta:
        verbose_name = "ใบสั่งงานโรงกลึง"
        verbose_name_plural = "ใบสั่งงานโรงกลึง"
        ordering = ['-date', '-id']

    def __str__(self):
        return self.job_no

    @property
    def job_type_list(self):
        return [t for t in (self.job_type or '').split(',') if t]

    @property
    def attachment_url(self):
        return f"https://drive.google.com/file/d/{self.attachment}/view" if self.attachment else None

# ==========================================
# 5. NEW: Equipment Data Models
# ==========================================

class Equipment(models.Model):
    # Identification
    equipment_id = models.CharField(max_length=50, primary_key=True, verbose_name="รหัสเครื่องจักร")
    name = models.CharField(max_length=255, verbose_name="ชื่อเครื่องจักร")
    location = models.CharField(max_length=255, blank=True, null=True, verbose_name="ตำแหน่งที่ตั้ง")
    process = models.CharField(max_length=255, blank=True, null=True, verbose_name="กระบวนการ")
    belongs_to = models.CharField(max_length=255, blank=True, null=True, verbose_name="สังกัดเครื่องจักรหลัก")
    
    # Technical Data
    model = models.CharField(max_length=100, blank=True, null=True, verbose_name="รุ่น")
    manufacturer = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้ผลิต")
    serial_no = models.CharField(max_length=100, blank=True, null=True, verbose_name="หมายเลขเครื่อง")
    capacity = models.CharField(max_length=100, blank=True, null=True, verbose_name="ความจุ/อัตราไหล")
    head_size = models.CharField(max_length=100, blank=True, null=True, verbose_name="ระยะส่ง/ขนาด")
    power_kw = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True, verbose_name="Power (kW)")
    rpm_input = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True, verbose_name="ความเร็วรอบเข้า (RPM)")
    rpm = models.CharField(max_length=50, blank=True, null=True, verbose_name="ความเร็วรอบออก (RPM)")
    
    # Drive & Electrical
    motor = models.CharField(max_length=255, blank=True, null=True, verbose_name="มอเตอร์ขับเคลื่อน")
    panel = models.CharField(max_length=255, blank=True, null=True, verbose_name="ตู้คอนโทรล")
    starter = models.CharField(max_length=255, blank=True, null=True, verbose_name="ชุดสตาร์ท")
    breaker = models.CharField(max_length=255, blank=True, null=True, verbose_name="เบรกเกอร์")
    drive_type = models.CharField(max_length=255, blank=True, null=True, verbose_name="ประเภทการส่งกำลัง")
    
    # Purchase & Warranty
    installation_date = models.DateField(blank=True, null=True, verbose_name="วันที่ติดตั้ง")
    warranty_exp = models.DateField(blank=True, null=True, verbose_name="วันหมดประกัน")
    purchase_price = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True, verbose_name="ราคาซื้อ")
    replacement_cost = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True, verbose_name="ราคาซ่อมทดแทน")
    
    # Maintenance Status
    PRIORITY_CHOICES = [
        ('1', '1 - CRITICAL (กระทบการผลิตโดยตรง)'),
        ('2', '2 - ESSENTIAL'),
        ('3', '3 - GENERAL'),
    ]
    priority_level = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='3', verbose_name="ระดับความสำคัญ")
    mtbf = models.FloatField(default=0, verbose_name="MTBF (ชม.)")
    mttr = models.FloatField(default=0, verbose_name="MTTR (ชม.)")
    acc_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="ค่าใช้จ่ายสะสม")
    
    # Image & Attachments
    image = models.ImageField(upload_to='equipment_images/', blank=True, null=True, verbose_name="รูปภาพเครื่องจักร")
    image_file_id = models.CharField(max_length=255, blank=True, null=True, verbose_name="รหัสไฟล์รูป Google Drive")
    attachment_file_id = models.CharField(max_length=255, null=True, blank=True, verbose_name="รหัสไฟล์ Google Drive")
    attachment_file_name = models.CharField(max_length=255, null=True, blank=True, verbose_name="ชื่อไฟล์แนบ")
    
    updated_by = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้แก้ไขล่าสุด")
    is_active = models.BooleanField(default=True, verbose_name="สถานะใช้งาน")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.equipment_id} - {self.name}"

    def update_reliability_metrics(self):
        from django.db.models import Sum
        from django.db.models.functions import Coalesce
        logs = self.maintenance_logs.all()
        n = logs.count()
        if n == 0:
            return
        agg = logs.aggregate(
            total_stop=Coalesce(Sum('downtime_stop'), 0.0),
        )
        total_down = agg['total_stop']
        self.mttr = round(total_down / n, 2)
        if self.installation_date:
            operating_hours = (timezone.localdate() - self.installation_date).days * 24
            uptime = max(operating_hours - total_down, 0)
            self.mtbf = round(uptime / n, 2)
        self.save(update_fields=['mtbf', 'mttr'])

    class Meta:
        verbose_name = "เครื่องจักร"
        verbose_name_plural = "เครื่องจักรทั้งหมด"


class PMSchedule(models.Model):
    FREQUENCY_CHOICES = [
        ('daily',     'รายวัน'),
        ('weekly',    'รายสัปดาห์'),
        ('monthly',   'รายเดือน'),
        ('quarterly', 'รายไตรมาส (3 เดือน)'),
        ('biannual',  'ราย 6 เดือน'),
        ('annual',    'รายปี'),
        ('hours',     'ตามชั่วโมงใช้งาน'),
    ]

    equipment           = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='pm_schedules', verbose_name="เครื่องจักร")
    task_name           = models.CharField(max_length=255, verbose_name="งาน PM")
    frequency_type      = models.CharField(max_length=20, choices=FREQUENCY_CHOICES, default='monthly', verbose_name="ความถี่")
    frequency_value     = models.IntegerField(default=1, verbose_name="ค่าความถี่")
    last_completed_date = models.DateField(null=True, blank=True, verbose_name="ทำ PM ล่าสุด")
    next_due_date       = models.DateField(null=True, blank=True, verbose_name="กำหนดทำ PM ครั้งต่อไป")
    assigned_to         = models.CharField(max_length=100, blank=True, verbose_name="ผู้รับผิดชอบ")
    instructions        = models.TextField(blank=True, verbose_name="คำแนะนำ / ขั้นตอน")
    estimated_hours     = models.FloatField(default=1.0, verbose_name="เวลาที่ใช้ (ชม.)")
    is_active           = models.BooleanField(default=True, verbose_name="ใช้งาน")
    created_at          = models.DateTimeField(auto_now_add=True)
    updated_at          = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.equipment_id} — {self.task_name}"

    @property
    def pm_status(self):
        if not self.next_due_date:
            return 'unscheduled'
        today = timezone.localdate()
        if self.next_due_date < today:
            return 'overdue'
        if self.next_due_date <= today + timedelta(days=7):
            return 'due_soon'
        return 'ok'

    def calculate_next_due(self):
        from dateutil.relativedelta import relativedelta
        base = self.last_completed_date or timezone.localdate()
        val  = self.frequency_value or 1
        freq = self.frequency_type
        if freq == 'daily':
            self.next_due_date = base + timedelta(days=val)
        elif freq == 'weekly':
            self.next_due_date = base + timedelta(weeks=val)
        elif freq == 'monthly':
            self.next_due_date = base + relativedelta(months=val)
        elif freq == 'quarterly':
            self.next_due_date = base + relativedelta(months=3 * val)
        elif freq == 'biannual':
            self.next_due_date = base + relativedelta(months=6 * val)
        elif freq == 'annual':
            self.next_due_date = base + relativedelta(years=val)

    class Meta:
        ordering = ['next_due_date', 'task_name']
        verbose_name = "แผน PM"
        verbose_name_plural = "แผน PM ทั้งหมด"


class EquipmentBOM(models.Model):
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='boms', verbose_name="เครื่องจักร")
    part_no = models.CharField(max_length=100, verbose_name="รหัสอะไหล่ (Part No.)")
    part_name = models.CharField(max_length=255, verbose_name="ชื่ออะไหล่ (Description)")
    qty = models.IntegerField(default=1, verbose_name="จำนวนที่ใช้ (Qty)")
    location = models.CharField(max_length=100, blank=True, null=True, verbose_name="สถานที่เก็บ (Store/Bin)")
    stock_qty = models.IntegerField(default=0, verbose_name="ยอดคงคลัง") # for demo
    material = models.ForeignKey(
        'MaterialMaster', null=True, blank=True, on_delete=models.PROTECT,
        related_name='bom_lines', verbose_name="Material Master",
    )  # ว่างได้ = แถวเก่าที่ยังไม่ผูกรหัส SAP

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.part_no} - {self.part_name}"

class EquipmentLink(models.Model):
    equipment = models.ForeignKey(
        Equipment, on_delete=models.CASCADE,
        related_name='links', verbose_name="เครื่องจักร"
    )
    label = models.CharField(max_length=100, verbose_name="หัวข้อ")
    linked_equipment_id = models.CharField(
        max_length=50, blank=True, null=True,
        verbose_name="รหัสเครื่องจักรที่เชื่อม"
    )
    order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = "ชิ้นส่วนที่เชื่อมโยง"

    def __str__(self):
        return f"{self.label} → {self.linked_equipment_id or '-'}"


class CBMVisualTest(models.Model):
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='cbm_visual_tests', verbose_name="เครื่องจักร")
    inspection_date = models.DateField(verbose_name="วันที่ตรวจสอบ")
    inspector = models.CharField(max_length=100, verbose_name="ผู้ตรวจสอบ")
    
    CONDITION_CHOICES = [
        ('good', 'ปกติ (Good - No Action)'),
        ('fair', 'เฝ้าระวัง (Fair - Monitor)'),
        ('poor', 'ผิดปกติ (Poor - Action Required)'),
    ]
    overall_condition = models.CharField(max_length=20, choices=CONDITION_CHOICES, default='good', verbose_name="สภาพโดยรวม")
    remark = models.TextField(blank=True, null=True, verbose_name="รายละเอียด/ข้อเสนอแนะ")
    image_file_id = models.CharField(max_length=255, blank=True, null=True, verbose_name="รหัสไฟล์รูปถ่าย (Google Drive)")
    
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Visual Test - {self.equipment.equipment_id} ({self.inspection_date})"

class CBMVibration(models.Model):
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='cbm_vibrations', verbose_name="เครื่องจักร")
    inspection_date = models.DateField(verbose_name="วันที่ตรวจสอบ")
    inspector = models.CharField(max_length=100, verbose_name="ผู้ตรวจสอบ")
    
    measurement_point = models.CharField(max_length=150, verbose_name="หมายเหตุ (Note)")
    amp = models.FloatField(blank=True, null=True, verbose_name="Amp")
    de_ge = models.FloatField(blank=True, null=True, verbose_name="DE (gE)")
    de_v = models.FloatField(blank=True, null=True, verbose_name="DE (V)")
    de_h = models.FloatField(blank=True, null=True, verbose_name="DE (H)")
    de_a = models.FloatField(blank=True, null=True, verbose_name="DE (A)")
    de_m = models.FloatField(blank=True, null=True, verbose_name="DE (M)")
    nde_ge = models.FloatField(blank=True, null=True, verbose_name="NDE (gE)")
    nde_v = models.FloatField(blank=True, null=True, verbose_name="NDE (V)")
    nde_h = models.FloatField(blank=True, null=True, verbose_name="NDE (H)")
    nde_a = models.FloatField(blank=True, null=True, verbose_name="NDE (A)")
    nde_m = models.FloatField(blank=True, null=True, verbose_name="NDE (M)")
    temp_de = models.FloatField(blank=True, null=True, verbose_name="Temp.(DE)")
    temp_frame = models.FloatField(blank=True, null=True, verbose_name="Temp.(FRAME)")
    temp_nde = models.FloatField(blank=True, null=True, verbose_name="Temp.(NDE)")
    
    STATUS_CHOICES = [
        ('normal', 'Normal (อยู่ในเกณฑ์มาตรฐาน ISO)'),
        ('warning', 'Warning (เฝ้าระวัง/เริ่มมีปัญหา)'),
        ('alarm', 'Alarm (อันตราย/ต้องวางแผนซ่อม)'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='normal', verbose_name="สถานะการประเมิน")
    
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Vibration - {self.equipment.equipment_id} ({self.inspection_date})"

class CBMThermoscan(models.Model):
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='cbm_thermoscans', verbose_name="เครื่องจักร")
    inspection_date = models.DateField(verbose_name="วันที่ถ่ายภาพ")
    inspector = models.CharField(max_length=100, verbose_name="ผู้ตรวจสอบ")
    
    location_target = models.CharField(max_length=150, verbose_name="จุดที่ถ่าย (Location Target)")
    max_temp = models.FloatField(blank=True, null=True, verbose_name="อุณหภูมิสูงสุด (Max Temp °C)")
    ambient_temp = models.FloatField(blank=True, null=True, verbose_name="อุณหภูมิแวดล้อม (Ambient °C)")
    delta_t = models.FloatField(blank=True, null=True, verbose_name="ผลต่าง (Delta T °C)")
    
    image_file_id = models.CharField(max_length=255, blank=True, null=True, verbose_name="รหัสไฟล์ภาพถ่าย IR (Google Drive)")
    
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Thermoscan - {self.equipment.equipment_id} ({self.inspection_date})"

class CBMOilAnalysis(models.Model):
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='cbm_oil_analyses', verbose_name="เครื่องจักร")
    collection_date = models.DateField(verbose_name="วันที่เก็บตัวอย่าง")
    inspector = models.CharField(max_length=100, verbose_name="ผู้ตรวจสอบ")
    
    oil_type = models.CharField(max_length=100, blank=True, null=True, verbose_name="ชนิดน้ำมัน")
    viscosity = models.FloatField(blank=True, null=True, verbose_name="ความหนืด @40°C (cSt)")
    water_content = models.FloatField(blank=True, null=True, verbose_name="ปริมาณน้ำเจือปน (%)")
    wear_particle = models.CharField(max_length=100, blank=True, null=True, verbose_name="ระดับอนุภาคความสึกหรอ (ISO Code)")
    
    
    oil_remark = models.TextField(blank=True, null=True, verbose_name="หมายเหตุสถานะปัจจุบันของน้ำมัน")
    lab_report_file_id = models.CharField(max_length=255, blank=True, null=True, verbose_name="รหัสไฟล์ Lab Report (Google Drive)")
    
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Oil Analysis - {self.equipment.equipment_id} ({self.collection_date})"

class CBMAcoustic(models.Model):
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='cbm_acoustics', verbose_name="เครื่องจักร")
    inspection_date = models.DateField(verbose_name="วันที่ตรวจสอบ")
    inspector = models.CharField(max_length=100, verbose_name="ผู้ตรวจสอบ")
    
    inspection_point = models.CharField(max_length=150, blank=True, null=True, verbose_name="จุดตรวจสอบ")
    decibel = models.FloatField(blank=True, null=True, verbose_name="ระดับเสียง (dB/RMS)")
    
    PATTERN_CHOICES = [
        ('normal', 'เสียงราบเรียบปกติ (Smooth)'),
        ('hissing', 'เสียงฟู่/รั่ว (Hissing)'),
        ('rubbing', 'เสียงเสียดสีต่อเนื่อง (Rubbing)'),
        ('impacting', 'เสียงกระแทก/แตกหัก (Impacting/Clicking)'),
    ]
    sound_pattern = models.CharField(max_length=20, choices=PATTERN_CHOICES, default='normal', verbose_name="ลักษณะเสียงที่พบ")
    
    audio_file_id = models.CharField(max_length=255, blank=True, null=True, verbose_name="รหัสไฟล์บันทึกเสียง (Google Drive)")
    
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Acoustic - {self.equipment.equipment_id} ({self.inspection_date})"

class RepairDocument(models.Model):
    """เอกสารงานซ่อม — เชื่อมโยงกับเครื่องจักร, PO, Google Drive"""

    DEPT_CHOICES = DEPARTMENT_CHOICES
    DOC_TYPE_CHOICES = [
        ('repair',     'รายงานการซ่อม'),
        ('inspection', 'รายงานการตรวจสอบ (Inspection)'),
        ('drawing',    'Drawing'),
        ('manual',     'คู่มือ'),
        ('ebook',      'E-book'),
        ('general',    'อื่นๆ ทั่วไป'),
    ]

    # ── Core Fields ──────────────────────────────────────────
    title        = models.CharField(max_length=255, verbose_name='ชื่อเอกสาร')
    equipment    = models.ForeignKey(
        'Equipment', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='repair_documents', verbose_name='เครื่องจักร'
    )
    department   = models.CharField(max_length=50,  choices=DEPT_CHOICES,     verbose_name='แผนก')
    doc_type     = models.CharField(max_length=20,  choices=DOC_TYPE_CHOICES, verbose_name='ประเภทเอกสาร')
    description  = models.TextField(blank=True, null=True, verbose_name='คำอธิบาย')

    # ── Budget ───────────────────────────────────────────────
    po_number    = models.CharField(max_length=100, blank=True, null=True, verbose_name='เลข PO / Budget Code')
    budget_year  = models.IntegerField(default=2568,  verbose_name='ปีงบประมาณ')
    budget_amount= models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, verbose_name='งบประมาณ (บาท)'
    )

    # ── Google Drive ─────────────────────────────────────────
    drive_file_id   = models.CharField(max_length=255, blank=True, null=True, verbose_name='Google Drive File ID')
    drive_file_name = models.CharField(max_length=255, blank=True, null=True, verbose_name='ชื่อไฟล์ใน Drive')

    # ── Meta ─────────────────────────────────────────────────
    uploaded_by  = models.ForeignKey(
        'auth.User', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='uploaded_documents', verbose_name='ผู้อัปโหลด'
    )
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        ordering     = ['-created_at']
        verbose_name = 'เอกสารงานซ่อม'
        verbose_name_plural = 'เอกสารงานซ่อม'

    def __str__(self):
        return f'{self.title} ({self.equipment_id or "-"})'

    @property
    def drive_url(self):
        if self.drive_file_id:
            return f'https://drive.google.com/file/d/{self.drive_file_id}/view'
        return None

    @property
    def drive_folder_path(self):
        eq_id = self.equipment.equipment_id if self.equipment else 'UNASSIGNED'
        return f'LAMY / {self.budget_year} / {eq_id}'
    
class InventoryItem(models.Model):
    """รายการสต็อกแต่ละชิ้น — ครอบคลุมทั้ง 4 หมวด"""

    CATEGORY_CHOICES = [
        ('tools',       'เครื่องมือช่าง'),
        ('spares',      'อะไหล่เครื่องจักร'),
        ('consumables', 'วัสดุสิ้นเปลือง'),
        ('lubricants',  'น้ำมัน/สารเคมี'),
        ('steel',       'เหล็กรูปพรรณ'),
    ]

    DEPARTMENT_CHOICES = [
        ('mill_a',      'ลูกหีบ A'),
        ('mill_b',      'ลูกหีบ B'),
        ('boiler_20',   'หม้อน้ำ 20 bar'),
        ('boiler_40',   'หม้อน้ำ 40 bar'),
        ('maintenance', 'ซ่อมบำรุงเครื่องกล'),
        ('lathe',       'โรงกลึง'),
    ]

    code        = models.CharField(max_length=30, unique=True, verbose_name="รหัสสินค้า")
    name        = models.CharField(max_length=255, verbose_name="ชื่อรายการ")
    category    = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='consumables', verbose_name="หมวดหมู่")
    department  = models.CharField(max_length=20, choices=DEPARTMENT_CHOICES, default='maintenance', verbose_name="แผนก")
    unit        = models.CharField(max_length=20, default='ชิ้น', verbose_name="หน่วยนับ")

    stock       = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="ยอดคงเหลือ")
    min_stock   = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="สต็อกขั้นต่ำ")
    max_stock   = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="สต็อกสูงสุด")

    location    = models.CharField(max_length=100, blank=True, verbose_name="ที่จัดเก็บ")
    unit_price  = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="ราคา/หน่วย")
    image       = models.ImageField(upload_to='inventory_images/', blank=True, null=True, verbose_name="รูปภาพสินค้า")

    # เชื่อมอะไหล่เข้ากับ BOM ของเครื่องจักร (optional — ตาม requirement "เชื่อมบางส่วน")
    linked_bom  = models.ForeignKey('EquipmentBOM', null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='inventory_items', verbose_name="ผูกกับ BOM อะไหล่")

    # ผูกกับรหัสวัสดุ SAP (optional — รายการเดิมที่ยังไม่ผูกใช้งานได้ตามปกติ) · 1 Material = 1 รายการคลัง
    material    = models.OneToOneField('MaterialMaster', null=True, blank=True, on_delete=models.PROTECT,
                                       related_name='inventory_item', verbose_name="Material Master")

    is_active   = models.BooleanField(default=True, verbose_name="สถานะใช้งาน")
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['code']
        verbose_name = "รายการคลัง (Inventory Item)"
        verbose_name_plural = "รายการคลัง (Inventory Items)"

    def __str__(self):
        return f"{self.code} - {self.name}"

    @property
    def is_low_stock(self):
        """True ถ้ายอดคงเหลือ <= สต็อกขั้นต่ำ (ยกเว้นหมวดเครื่องมือช่าง — ไม่ต้องแจ้งเตือน)"""
        if self.category == 'tools':
            return False
        return any(s.stock <= s.min_stock for s in self.stocks.all())

    @property
    def outstanding_issued(self):
        """ยอดที่เบิกออกไปแล้วแต่ยังไม่ถูกคืน (Σissue − Σreturn ของทั้งรายการ)"""
        agg = self.transactions.aggregate(
            issued=Sum('quantity', filter=Q(tx_type='issue')),
            returned=Sum('quantity', filter=Q(tx_type='return')),
        )
        return (agg['issued'] or Decimal(0)) - (agg['returned'] or Decimal(0))

    def outstanding_issued_for(self, department):
        """ยอดเบิกที่ยังไม่คืน เฉพาะแผนกนั้น"""
        agg = self.transactions.filter(department=department).aggregate(
            issued=Sum('quantity', filter=Q(tx_type='issue')),
            returned=Sum('quantity', filter=Q(tx_type='return')),
        )
        return (agg['issued'] or Decimal(0)) - (agg['returned'] or Decimal(0))

    def stock_in(self, department):
        """ยอดคงเหลือของแผนกนั้น (ไม่มีแถว = 0) — เครื่องมือไม่อยู่ในสมุดสต็อก (ดูโมดูลเครื่องมือ)"""
        row = self.stocks.filter(department=department).first()
        return row.stock if row else Decimal(0)

    @property
    def stock_value(self):
        """มูลค่าคงคลังรวมทุกแผนก = ยอดรวม x ราคา/หน่วย"""
        return self.stock * self.unit_price

    @property
    def stock_percent(self):
        """% เทียบสต็อกสูงสุด (ใช้วาด progress bar)"""
        if self.max_stock and self.max_stock > 0:
            return min(100, round((self.stock / self.max_stock) * 100))
        return 0


class InventoryStock(models.Model):
    """ยอดคงเหลือของรายการหนึ่ง ๆ แยกตามแผนก — 1 รายการ/MatID มีได้หลายแผนก แต่ละแผนกถือยอดของตัวเอง
       (InventoryItem.stock = ยอดรวมแคชของทุกแผนก · min/max/location ระดับรายการเลิกใช้ ให้ใช้ของแถวนี้)"""

    item       = models.ForeignKey(InventoryItem, on_delete=models.CASCADE,
                                   related_name='stocks', verbose_name="รายการ")
    department = models.CharField(max_length=20, choices=InventoryItem.DEPARTMENT_CHOICES, verbose_name="แผนก")
    stock      = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="ยอดคงเหลือ")
    min_stock  = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="สต็อกขั้นต่ำ")
    max_stock  = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="สต็อกสูงสุด")
    location   = models.CharField(max_length=100, blank=True, verbose_name="ที่จัดเก็บ")

    class Meta:
        unique_together = [('item', 'department')]
        ordering = ['item__code', 'department']
        verbose_name = "สต็อกรายแผนก (Inventory Stock)"
        verbose_name_plural = "สต็อกรายแผนก (Inventory Stocks)"

    def __str__(self):
        return f"{self.item.code} @ {self.department}: {self.stock}"

    @property
    def is_low_stock(self):
        """True ถ้ายอด <= สต็อกขั้นต่ำ (ยกเว้นหมวดเครื่องมือช่าง)"""
        if self.item.category == 'tools':
            return False
        return self.stock <= self.min_stock

    @property
    def stock_value(self):
        return self.stock * self.item.unit_price

    @property
    def stock_percent(self):
        if self.max_stock and self.max_stock > 0:
            return min(100, round((self.stock / self.max_stock) * 100))
        return 0


class InventoryTransaction(models.Model):
    """บันทึกการเคลื่อนไหวทุกประเภท: รับเข้า / เบิกออก / คืน / ปรับยอด
       ทุกครั้งที่ save() จะอัปเดต stock ของ InventoryItem อัตโนมัติ"""

    TX_TYPES = [
        ('receive',     'รับเข้า'),
        ('issue',       'เบิกออก'),
        ('return',      'คืน'),
        ('adjust',      'ปรับยอด'),
        ('loan_out',    'ยืมออก (ข้ามแผนก)'),
        ('loan_return', 'คืนของยืม (ข้ามแผนก)'),
    ]

    item          = models.ForeignKey(InventoryItem, on_delete=models.PROTECT,
                                      related_name='transactions', verbose_name="รายการ")
    tx_type       = models.CharField(max_length=12, choices=TX_TYPES, verbose_name="ประเภท")
    quantity      = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="จำนวน")
    department    = models.CharField(max_length=20, choices=InventoryItem.DEPARTMENT_CHOICES, verbose_name="แผนก")
    to_department = models.CharField(max_length=20, choices=InventoryItem.DEPARTMENT_CHOICES, null=True, blank=True,
                                     verbose_name="แผนกผู้ยืม")
    due_date      = models.DateField(null=True, blank=True, verbose_name="กำหนดคืน (กรณียืมข้ามแผนก)")
    work_group    = models.CharField(max_length=100, blank=True, verbose_name="กลุ่มงาน")

    # เฉพาะ tx_type='adjust' (นับ/ปรับยอดสต็อก): เหตุผล + ยอดในระบบก่อนปรับ เพื่อตรวจย้อนหลังได้
    ADJUST_REASONS = [
        ('count_diff',  'นับสต็อกพบส่วนต่าง'),
        ('damaged',     'ชำรุดเสียหาย'),
        ('lost',        'สูญหาย'),
        ('entry_error', 'บันทึกผิดพลาด'),
        ('other',       'อื่น ๆ (ระบุในหมายเหตุ)'),
    ]
    reason        = models.CharField(max_length=30, blank=True, choices=ADJUST_REASONS, verbose_name="เหตุผลการปรับยอด")
    qty_before    = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                        verbose_name="ยอดในระบบก่อนปรับ")

    # เชื่อมกับเครื่องจักรที่เบิกไปใช้ (Machine List) — เพื่อเก็บประวัติ/งบซ่อมของเครื่องจักรนั้น
    equipment     = models.ForeignKey('Equipment', null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name='inventory_txs', verbose_name="รหัสเครื่องจักร")

    employee_name = models.CharField(max_length=100, blank=True, verbose_name="ชื่อพนักงาน")
    po_number     = models.CharField(max_length=50, blank=True, verbose_name="เลขที่ PO")
    supplier      = models.CharField(max_length=200, blank=True, verbose_name="ผู้ขาย")
    note          = models.TextField(blank=True, verbose_name="หมายเหตุ")

    # เชื่อมกับหน่วยเครื่องมือรายชิ้น (เฉพาะรายการหมวด 'tools' ที่เบิก/คืนผ่านโมดูลเครื่องมือ)
    tool_unit     = models.ForeignKey('ToolUnit', null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name='transactions', verbose_name="หน่วยเครื่องมือ")

    # เชื่อมกับใบแจ้งซ่อม (ตาม requirement: เบิกอะไหล่แล้ว link ไป Maintenance Log ได้)
    maintenance_log = models.ForeignKey('MaintenanceLog', null=True, blank=True,
                                        on_delete=models.SET_NULL, related_name='inventory_txs',
                                        verbose_name="ใบแจ้งซ่อมที่เกี่ยวข้อง")

    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='inventory_txs', verbose_name="ผู้บันทึก")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="วันที่ทำรายการ")

    class Meta:
        ordering = ['-created_at']
        verbose_name = "ประวัติเคลื่อนไหวคลัง (Transaction)"
        verbose_name_plural = "ประวัติเคลื่อนไหวคลัง (Transactions)"

    def __str__(self):
        return f"{self.get_tx_type_display()} {self.item.code} x{self.quantity}"

    @property
    def signed_quantity(self):
        """จำนวนพร้อมเครื่องหมายตามผลต่อสต็อก (+ เพิ่ม / - ลด) — ใช้แสดงในประวัติ"""
        return self._delta()

    def _delta(self):
        """ผลต่อ stock ของ transaction นี้ (+ เพิ่ม / - ลด)"""
        q = Decimal(self.quantity)
        if self.tx_type in ('receive', 'return', 'loan_return'):
            return q
        if self.tx_type in ('issue', 'loan_out'):
            return -q
        if self.tx_type == 'adjust':
            return q  # ปรับยอด: ส่งค่าบวก/ลบเข้ามาได้
        return Decimal(0)

    def save(self, *args, **kwargs):
        """บันทึก transaction แล้วอัปเดต stock ของ item ทันที
           NOTE: เรียก save() ครั้งเดียวต่อรายการเท่านั้น (อย่าแก้ qty แล้ว save ซ้ำ
           เพราะจะบวก/ลบ stock ซ้ำ — ถ้าต้องแก้ ใช้ adjust transaction ใหม่แทน)"""
        is_new = self._state.adding
        super().save(*args, **kwargs)
        if is_new:
            item = self.item
            # เครื่องมือไม่อยู่ในสมุดสต็อก (ใช้ ToolUnit/ToolCheckout) — แถวเก่าที่มีอยู่เป็นแค่ประวัติ ไม่อัปเดตยอด
            if item.category != 'tools':
                row, _ = InventoryStock.objects.get_or_create(item=item, department=self.department)
                row.stock = (row.stock or Decimal(0)) + self._delta()
                row.save(update_fields=['stock'])
                item.stock = InventoryStock.objects.filter(item=item).aggregate(s=Sum('stock'))['s'] or Decimal(0)
                item.save(update_fields=['stock', 'updated_at'])
            if self.tx_type == 'issue' and self.equipment_id:
                eq = self.equipment
                eq.acc_cost = (eq.acc_cost or Decimal(0)) + Decimal(self.quantity) * (self.item.unit_price or Decimal(0))
                eq.save(update_fields=['acc_cost'])


class ToolUnit(models.Model):
    """หน่วยเครื่องมือรายชิ้น — แก้ปัญหาเครื่องมือชนิดเดียวกันมีหลายชิ้น (เช่น ประแจกระแทก 5 ตัว)
       โดยให้แต่ละชิ้นมีรหัสและสถานะของตัวเอง แยกจาก InventoryItem.stock ที่เป็นแค่ยอดรวม"""

    STATUS_CHOICES = [
        ('available',    'พร้อมใช้งาน'),
        ('checked_out',  'ถูกเบิกออก'),
        ('maintenance',  'ซ่อมบำรุง'),
        ('lost',         'สูญหาย'),
        ('retired',      'ปลดระวาง'),
    ]

    item        = models.ForeignKey(InventoryItem, on_delete=models.CASCADE,
                                    limit_choices_to={'category': 'tools'},
                                    related_name='tool_units', verbose_name="ชนิดเครื่องมือ")
    unit_code   = models.CharField(max_length=30, unique=True, verbose_name="รหัสหน่วย")
    status      = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available', verbose_name="สถานะ")
    # แผนกเจ้าของจริงรายชิ้น — แยกจาก item.department ซึ่งเป็นเพียงค่า default ตอนสร้างหน่วยใหม่
    # (ตาม requirement: เครื่องมือชนิดเดียวกันอาจถูกครอบครองคนละแผนกได้ ไม่ต้องสร้างรหัสชนิดซ้ำ)
    department  = models.CharField(max_length=20, choices=InventoryItem.DEPARTMENT_CHOICES, default='maintenance',
                                   verbose_name="แผนกเจ้าของ")
    location    = models.CharField(max_length=100, blank=True, verbose_name="ตำแหน่งที่เก็บ")
    condition_note = models.TextField(blank=True, verbose_name="หมายเหตุสภาพ")

    next_maintenance_due = models.DateField(null=True, blank=True, verbose_name="กำหนดบำรุงรักษาครั้งถัดไป")
    maintenance_interval_days = models.PositiveIntegerField(null=True, blank=True, verbose_name="ความถี่บำรุงรักษา (วัน)")

    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['item__code', 'unit_code']
        verbose_name = "หน่วยเครื่องมือ (Tool Unit)"
        verbose_name_plural = "หน่วยเครื่องมือ (Tool Units)"

    def __str__(self):
        return f"{self.unit_code} ({self.item.name})"

    @property
    def latest_readiness_check(self):
        return self.readiness_checks.order_by('-check_date', '-created_at').first()

    @property
    def maintenance_status(self):
        """สถานะกำหนดบำรุงรักษา: unscheduled / overdue / due_soon (≤7 วัน) / ok"""
        if not self.next_maintenance_due:
            return 'unscheduled'
        today = timezone.localdate()
        if self.next_maintenance_due < today:
            return 'overdue'
        if self.next_maintenance_due <= today + timedelta(days=7):
            return 'due_soon'
        return 'ok'


class ToolReadinessCheck(models.Model):
    """เช็คลิสต์ตรวจสอบความพร้อมเครื่องมือช่าง (category='tools') ก่อนเบิกใช้งาน
       เป็น log แบบ standalone — ไม่ผูกเป็นเงื่อนไขบังคับกับการเบิก (api_tools_checkout จะเตือนแต่ไม่บล็อก)"""

    STATUS_CHOICES = [
        ('ready',     'พร้อมใช้งาน'),
        ('not_ready', 'ไม่พร้อมใช้งาน'),
    ]

    item        = models.ForeignKey(InventoryItem, on_delete=models.PROTECT,
                                    limit_choices_to={'category': 'tools'},
                                    related_name='readiness_checks', verbose_name="เครื่องมือ")
    tool_unit   = models.ForeignKey(ToolUnit, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='readiness_checks', verbose_name="หน่วยเครื่องมือ")
    check_date  = models.DateField(verbose_name="วันที่ตรวจสอบ")
    inspector   = models.CharField(max_length=100, verbose_name="ผู้ตรวจสอบ")

    condition_ok     = models.BooleanField(default=True, verbose_name="สภาพเครื่องมือ (ไม่ชำรุด)")
    calibration_ok   = models.BooleanField(default=True, verbose_name="สอบเทียบ/ปรับตั้งถูกต้อง")
    completeness_ok  = models.BooleanField(default=True, verbose_name="อุปกรณ์/อะไหล่ประกอบครบชุด")
    safety_ok        = models.BooleanField(default=True, verbose_name="ทำความสะอาดเรียบร้อย")

    overall_status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='ready',
                                      verbose_name="สรุปผล")
    note = models.TextField(blank=True, verbose_name="หมายเหตุ")

    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='tool_readiness_checks', verbose_name="ผู้บันทึก")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-check_date', '-created_at']
        verbose_name = "ตรวจสอบความพร้อมเครื่องมือ (Tool Readiness Check)"
        verbose_name_plural = "ตรวจสอบความพร้อมเครื่องมือ (Tool Readiness Checks)"

    def __str__(self):
        return f"{self.item.code} - {self.check_date} - {self.get_overall_status_display()}"


class ToolCheckout(models.Model):
    """ประวัติเบิก/คืนเครื่องมือรายชิ้น — return_date เป็น NULL หมายถึงยังไม่คืน (ยังอยู่นอกคลัง)
       due_date ที่เลยกำหนดและยังไม่คืน = เกินกำหนด (overdue, คำนวณใน view)"""

    tool_unit     = models.ForeignKey(ToolUnit, on_delete=models.CASCADE,
                                      related_name='checkouts', verbose_name="หน่วยเครื่องมือ")
    borrower_name = models.CharField(max_length=100, verbose_name="ผู้เบิก")
    department    = models.CharField(max_length=20, choices=InventoryItem.DEPARTMENT_CHOICES,
                                     null=True, blank=True, verbose_name="แผนก")
    checkout_date = models.DateField(verbose_name="วันที่เบิก")
    due_date      = models.DateField(null=True, blank=True, verbose_name="กำหนดคืน")
    return_date   = models.DateField(null=True, blank=True, verbose_name="วันที่คืน")
    note          = models.TextField(blank=True, verbose_name="หมายเหตุ")

    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='tool_checkouts', verbose_name="ผู้บันทึก")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-checkout_date', '-created_at']
        verbose_name = "การเบิก-คืนเครื่องมือ (Tool Checkout)"
        verbose_name_plural = "การเบิก-คืนเครื่องมือ (Tool Checkouts)"

    def __str__(self):
        status = "คืนแล้ว" if self.return_date else "ยังไม่คืน"
        return f"{self.tool_unit.unit_code} - {self.borrower_name} ({status})"

    @property
    def is_overdue(self):
        return bool(self.due_date and not self.return_date and self.due_date < timezone.localdate())


class ToolMaintenanceLog(models.Model):
    """บันทึกซ่อมบำรุงเครื่องมือรายชิ้น — รวมประวัติซ่อมและกำหนดการ PM ไว้ในโมเดลเดียว
       เมื่อระบุ next_due_date จะ sync เข้า ToolUnit.next_maintenance_due ให้อัตโนมัติ"""

    MAINTENANCE_TYPE_CHOICES = [
        ('repair', 'ซ่อม'),
        ('pm',     'บำรุงรักษาเชิงป้องกัน (PM)'),
    ]

    tool_unit         = models.ForeignKey(ToolUnit, on_delete=models.CASCADE,
                                          related_name='maintenance_logs', verbose_name="หน่วยเครื่องมือ")
    maintenance_type  = models.CharField(max_length=10, choices=MAINTENANCE_TYPE_CHOICES, default='repair', verbose_name="ประเภท")
    date              = models.DateField(verbose_name="วันที่ดำเนินการ")
    technician        = models.CharField(max_length=100, verbose_name="ผู้ดำเนินการ")
    description       = models.TextField(blank=True, verbose_name="รายละเอียด")
    cost              = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, verbose_name="ค่าใช้จ่าย")
    next_due_date     = models.DateField(null=True, blank=True, verbose_name="กำหนดครั้งถัดไป")

    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='tool_maintenance_logs', verbose_name="ผู้บันทึก")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']
        verbose_name = "บันทึกซ่อมบำรุงเครื่องมือ (Tool Maintenance Log)"
        verbose_name_plural = "บันทึกซ่อมบำรุงเครื่องมือ (Tool Maintenance Logs)"

    def __str__(self):
        return f"{self.tool_unit.unit_code} - {self.get_maintenance_type_display()} ({self.date})"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.next_due_date:
            self.tool_unit.next_maintenance_due = self.next_due_date
            self.tool_unit.save(update_fields=['next_maintenance_due', 'updated_at'])


# ==========================================
# 6. NEW: PM Plan & Work Order Models
# ==========================================

class PMPlan(models.Model):
    INTERVAL_UNIT_CHOICES = [
        ('day', 'วัน'),
        ('week', 'สัปดาห์'),
        ('month', 'เดือน'),
    ]
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='pm_plans', verbose_name="เครื่องจักร")
    pm_code = models.CharField(max_length=50, verbose_name="รหัสแผน PM")
    title = models.CharField(max_length=255, verbose_name="ชื่อแผน/รายละเอียด")
    interval_value = models.PositiveIntegerField(default=1, verbose_name="ทุกๆ")
    interval_unit = models.CharField(max_length=10, choices=INTERVAL_UNIT_CHOICES, default='month', verbose_name="หน่วยความถี่")
    time_of_day = models.TimeField(null=True, blank=True, verbose_name="เวลาที่ทำ")
    start_date = models.DateField(verbose_name="วันที่เริ่มแผน")
    last_completed_date = models.DateField(null=True, blank=True, verbose_name="วันที่ทำ PM ล่าสุด")
    assigned_team = models.CharField(max_length=100, blank=True, null=True, verbose_name="ทีมผู้รับผิดชอบ")
    is_active = models.BooleanField(default=True, verbose_name="ใช้งานอยู่")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['pm_code']
        verbose_name = "แผนบำรุงรักษาเชิงป้องกัน"
        verbose_name_plural = "แผนบำรุงรักษาเชิงป้องกัน"

    def __str__(self):
        return f"{self.pm_code} - {self.title}"


class PMPlanItem(models.Model):
    plan = models.ForeignKey(PMPlan, on_delete=models.CASCADE, related_name='items', verbose_name="แผน PM")
    description = models.CharField(max_length=255, verbose_name="รายการที่ต้องทำ")
    order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = "รายการตรวจใน PM"
        verbose_name_plural = "รายการตรวจใน PM"

    def __str__(self):
        return self.description


class WorkOrder(models.Model):
    STATUS_CHOICES = [
        ('pending', 'รอดำเนินการ'),
        ('in_progress', 'กำลังดำเนินการ'),
        ('completed', 'ปิดงาน'),
    ]
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='work_orders', verbose_name="เครื่องจักร")
    wo_no = models.CharField(max_length=50, unique=True, verbose_name="เลขที่ใบสั่งซ่อม")
    problem_title = models.CharField(max_length=255, verbose_name="อาการ/ปัญหา")
    description = models.TextField(blank=True, null=True, verbose_name="รายละเอียดเพิ่มเติม")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="สถานะงาน")
    current_action = models.CharField(max_length=255, blank=True, null=True, verbose_name="การดำเนินการปัจจุบัน")
    progress_percent = models.PositiveIntegerField(default=0, verbose_name="ความคืบหน้า (%)")
    reporter = models.CharField(max_length=100, verbose_name="ผู้แจ้ง")
    reporter_dept = models.CharField(max_length=100, blank=True, null=True, verbose_name="แผนกผู้แจ้ง")
    report_date = models.DateField(verbose_name="วันที่แจ้ง")
    mechanic = models.CharField(max_length=100, blank=True, null=True, verbose_name="ช่างผู้รับผิดชอบ")
    completed_date = models.DateField(null=True, blank=True, verbose_name="วันที่ปิดงาน")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-report_date', '-created_at']
        verbose_name = "ใบสั่งซ่อม"
        verbose_name_plural = "ใบสั่งซ่อม"

    def __str__(self):
        return self.wo_no


class PMPlanCompletion(models.Model):
    plan = models.ForeignKey(PMPlan, on_delete=models.CASCADE, related_name='completions', verbose_name="แผน PM")
    completed_date = models.DateField(verbose_name="วันที่ทำ PM")
    completed_by = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้ทำ PM")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-completed_date', '-created_at']
        verbose_name = "ประวัติการทำ PM"
        verbose_name_plural = "ประวัติการทำ PM"

    def __str__(self):
        return f"{self.plan.pm_code} - {self.completed_date}"


# ==========================================
# N. Training / Knowledge Center Module
# ==========================================

class TrainingSkill(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name="ชื่อทักษะ")
    description = models.TextField(null=True, blank=True, verbose_name="คำอธิบาย")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับการแสดงผล")

    class Meta:
        verbose_name = "ทักษะ (Skill Bible)"
        verbose_name_plural = "ทักษะ (Skill Bible)"
        ordering = ['display_order', 'name']

    def __str__(self):
        return self.name


class EmployeeSkillLevel(models.Model):
    LEVEL_CHOICES = [
        (0, 'L0 - ยังไม่ผ่าน'),
        (1, 'L1 - เบื้องต้น'),
        (2, 'L2 - ปฏิบัติงานได้'),
        (3, 'L3 - ผู้เชี่ยวชาญ'),
    ]
    employee = models.ForeignKey(employee, on_delete=models.CASCADE, related_name='skill_levels', verbose_name="พนักงาน")
    skill = models.ForeignKey(TrainingSkill, on_delete=models.CASCADE, related_name='employee_levels', verbose_name="ทักษะ")
    level = models.PositiveSmallIntegerField(choices=LEVEL_CHOICES, default=0, verbose_name="ระดับ")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "ระดับทักษะพนักงาน"
        verbose_name_plural = "ระดับทักษะพนักงาน"
        unique_together = ('employee', 'skill')
        ordering = ['employee__first_name', 'employee__last_name', 'skill__display_order']

    def __str__(self):
        return f"{self.employee.full_name} - {self.skill.name}: L{self.level}"


class TrainingCourse(models.Model):
    name = models.CharField(max_length=255, verbose_name="ชื่อหลักสูตร")
    skill = models.ForeignKey(TrainingSkill, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name='courses', verbose_name="ทักษะที่เกี่ยวข้อง")
    description = models.TextField(null=True, blank=True, verbose_name="รายละเอียด")
    duration_days = models.DecimalField(max_digits=4, decimal_places=1, default=1, verbose_name="ระยะเวลา (วัน)")
    cost_per_person = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="ค่าใช้จ่ายต่อคน (บาท)")
    expiry_months = models.PositiveIntegerField(null=True, blank=True, verbose_name="อายุใบรับรอง (เดือน) - เว้นว่างถ้าไม่หมดอายุ")
    is_active = models.BooleanField(default=True, verbose_name="เปิดใช้งาน")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "หลักสูตรฝึกอบรม"
        verbose_name_plural = "หลักสูตรฝึกอบรม"
        ordering = ['name']

    def __str__(self):
        return self.name


class TrainingRecord(models.Model):
    TYPE_CHOICES = [
        ('classroom', 'ในห้องเรียน'),
        ('ojt', 'OJT (หน้างานจริง)'),
        ('online', 'ออนไลน์'),
    ]
    STATUS_CHOICES = [
        ('passed', 'ผ่าน'),
        ('pending', 'รอประเมิน'),
        ('failed', 'ไม่ผ่าน'),
    ]
    employee = models.ForeignKey(employee, on_delete=models.CASCADE, related_name='training_records', verbose_name="พนักงาน")
    course = models.ForeignKey(TrainingCourse, on_delete=models.CASCADE, related_name='records', verbose_name="หลักสูตร")
    date = models.DateField(verbose_name="วันที่อบรม")
    training_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='classroom', verbose_name="ประเภทการอบรม")
    score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="คะแนน")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="สถานะ")
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="อนุมัติโดย")
    notes = models.TextField(null=True, blank=True, verbose_name="หมายเหตุ")
    video_completed_at = models.DateTimeField(null=True, blank=True, verbose_name="วันที่ดูวีดีโอครบ (พร้อมสอบ)")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "ประวัติการฝึกอบรม"
        verbose_name_plural = "ประวัติการฝึกอบรม"
        ordering = ['-date']

    def __str__(self):
        return f"{self.employee.full_name} - {self.course.name} ({self.date})"


class TrainingExamScore(models.Model):
    employee = models.ForeignKey(employee, on_delete=models.CASCADE, related_name='exam_scores', verbose_name="พนักงาน")
    course = models.ForeignKey(TrainingCourse, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='exam_scores', verbose_name="หลักสูตร")
    attempt_no = models.PositiveSmallIntegerField(default=1, verbose_name="ครั้งที่สอบ (0=Pre-test)")
    score = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="คะแนน")
    exam_date = models.DateField(verbose_name="วันที่สอบ")
    notes = models.TextField(null=True, blank=True, verbose_name="หมายเหตุ")

    class Meta:
        verbose_name = "คะแนนสอบ Skill Bible"
        verbose_name_plural = "คะแนนสอบ Skill Bible"
        ordering = ['employee__first_name', 'employee__last_name', 'attempt_no']

    def __str__(self):
        return f"{self.employee.full_name} - รอบ {self.attempt_no}: {self.score}"


class TrainingCourseMaterial(models.Model):
    MATERIAL_TYPE_CHOICES = [
        ('document', 'เอกสาร'),
        ('video', 'วิดีโอ'),
    ]
    course = models.ForeignKey(TrainingCourse, on_delete=models.CASCADE, related_name='materials', verbose_name="หลักสูตร")
    material_type = models.CharField(max_length=20, choices=MATERIAL_TYPE_CHOICES, verbose_name="ประเภทไฟล์")
    title = models.CharField(max_length=255, verbose_name="ชื่อไฟล์/หัวข้อ")
    file = models.FileField(upload_to='training/materials/%Y/%m/', verbose_name="ไฟล์")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับการแสดงผล")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "เอกสาร/วิดีโอการเรียน"
        verbose_name_plural = "เอกสาร/วิดีโอการเรียน"
        ordering = ['course', 'material_type', 'display_order']

    def __str__(self):
        return f"{self.course.name} - {self.title}"


class TrainingQuizQuestion(models.Model):
    course = models.ForeignKey(TrainingCourse, on_delete=models.CASCADE, related_name='quiz_questions', verbose_name="หลักสูตร")
    question_text = models.TextField(verbose_name="คำถาม")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับคำถาม")
    is_active = models.BooleanField(default=True, verbose_name="เปิดใช้งาน")

    class Meta:
        verbose_name = "คำถามแบบทดสอบ"
        verbose_name_plural = "คำถามแบบทดสอบ"
        ordering = ['course', 'display_order']

    def __str__(self):
        return f"{self.course.name} - {self.question_text[:50]}"


class TrainingQuizChoice(models.Model):
    question = models.ForeignKey(TrainingQuizQuestion, on_delete=models.CASCADE, related_name='choices', verbose_name="คำถาม")
    choice_text = models.CharField(max_length=500, verbose_name="ตัวเลือก")
    is_correct = models.BooleanField(default=False, verbose_name="คำตอบถูกต้อง")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับตัวเลือก")

    class Meta:
        verbose_name = "ตัวเลือกคำถาม"
        verbose_name_plural = "ตัวเลือกคำถาม"
        ordering = ['question', 'display_order']

    def __str__(self):
        return self.choice_text


class TrainingCourseExamAttempt(models.Model):
    employee = models.ForeignKey(employee, on_delete=models.CASCADE, related_name='course_exam_attempts', verbose_name="พนักงาน")
    course = models.ForeignKey(TrainingCourse, on_delete=models.CASCADE, related_name='exam_attempts', verbose_name="หลักสูตร")
    attempt_no = models.PositiveSmallIntegerField(default=1, verbose_name="ครั้งที่สอบ")
    total_questions = models.PositiveSmallIntegerField(verbose_name="จำนวนข้อทั้งหมด")
    fully_correct_count = models.PositiveSmallIntegerField(verbose_name="จำนวนข้อที่ถูกต้องเต็ม 100%")
    score = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="คะแนนเฉลี่ย (%)")
    passed = models.BooleanField(verbose_name="ผ่าน/ไม่ผ่าน")
    training_record = models.ForeignKey(TrainingRecord, on_delete=models.SET_NULL, null=True, blank=True,
                                         related_name='course_exam_attempts', verbose_name="ประวัติการฝึกอบรมที่เกี่ยวข้อง")
    submitted_at = models.DateTimeField(auto_now_add=True, verbose_name="วันที่ส่งคำตอบ")

    class Meta:
        verbose_name = "ผลสอบออนไลน์รายหลักสูตร"
        verbose_name_plural = "ผลสอบออนไลน์รายหลักสูตร"
        ordering = ['-submitted_at']

    def __str__(self):
        return f"{self.employee.full_name} - {self.course.name} (รอบ {self.attempt_no}): {self.score}%"


class TrainingCourseExamAnswer(models.Model):
    attempt = models.ForeignKey(TrainingCourseExamAttempt, on_delete=models.CASCADE, related_name='answers', verbose_name="ครั้งที่สอบ")
    question = models.ForeignKey(TrainingQuizQuestion, on_delete=models.CASCADE, related_name='answers', verbose_name="คำถาม")
    selected_choices = models.ManyToManyField(TrainingQuizChoice, related_name='selected_in_answers', verbose_name="ตัวเลือกที่เลือก")
    question_score = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="คะแนนข้อนี้ (%)")
    is_fully_correct = models.BooleanField(verbose_name="ถูกต้องเต็มข้อ")

    class Meta:
        verbose_name = "คำตอบรายข้อ"
        verbose_name_plural = "คำตอบรายข้อ"
        ordering = ['attempt', 'question__display_order']

    def __str__(self):
        return f"{self.attempt} - {self.question_id}"


class CareerLadderStep(models.Model):
    name = models.CharField(max_length=100, verbose_name="ชื่อขั้น")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")
    position_duty = models.TextField(null=True, blank=True, verbose_name="ตำแหน่งหน้าที่")
    scope = models.TextField(null=True, blank=True, verbose_name="ขอบเขตหน้าที่")
    benefits = models.TextField(null=True, blank=True, verbose_name="ผลประโยชน์ที่ได้รับ")
    notes = models.TextField(null=True, blank=True, verbose_name="หมายเหตุ/อื่นๆ")

    class Meta:
        verbose_name = "ขั้นบันไดอาชีพ"
        verbose_name_plural = "ขั้นบันไดอาชีพ"
        ordering = ['display_order', 'id']

    def __str__(self):
        return self.name


# ==========================================
# N. Manual Library Module (คู่มือปฏิบัติงานเครื่องจักร)
# ==========================================

class Manual(models.Model):
    """คู่มือปฏิบัติงานเครื่องจักร — ไม่ผูกกับ Equipment โดยตรง (กรอกชื่อเครื่องจักรอิสระ)"""

    machine_name = models.CharField(max_length=255, verbose_name="ชื่อเครื่องจักร")
    model_number = models.CharField(max_length=100, blank=True, default='', verbose_name="รุ่น/Model")
    department   = models.CharField(max_length=50, choices=DEPARTMENT_CHOICES, verbose_name="แผนก")
    prepared_by  = models.CharField(max_length=150, blank=True, default='', verbose_name="ผู้จัดทำ")
    doc_no       = models.CharField(max_length=100, blank=True, default='', verbose_name="เลขที่เอกสาร")
    revision     = models.CharField(max_length=20, blank=True, default='', verbose_name="ฉบับแก้ไข (Rev.)")
    doc_date     = models.DateField(null=True, blank=True, verbose_name="วันที่จัดทำ")

    created_by = models.ForeignKey(
        'auth.User', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='manuals', verbose_name="ผู้สร้าง"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "คู่มือปฏิบัติงานเครื่องจักร"
        verbose_name_plural = "คู่มือปฏิบัติงานเครื่องจักร"
        ordering = ['-updated_at']

    def __str__(self):
        return self.machine_name or f"Manual #{self.pk}"


class ManualSafetyItem(models.Model):
    """ข้อควรระวังด้านความปลอดภัย"""
    manual = models.ForeignKey(Manual, on_delete=models.CASCADE, related_name='safety_items', verbose_name="คู่มือ")
    task    = models.TextField(blank=True, null=True, verbose_name="ขั้นตอนการปฏิบัติงาน")
    hazard  = models.TextField(blank=True, null=True, verbose_name="อันตรายที่อาจเกิดขึ้น")
    measure = models.TextField(blank=True, null=True, verbose_name="มาตรการป้องกันอันตราย")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")

    class Meta:
        verbose_name = "ข้อควรระวังด้านความปลอดภัย"
        verbose_name_plural = "ข้อควรระวังด้านความปลอดภัย"
        ordering = ['manual', 'display_order']

    def __str__(self):
        return (self.task or '')[:50]


class ManualPartItem(models.Model):
    """รายชื่อชิ้นส่วนของเครื่องจักร"""
    manual = models.ForeignKey(Manual, on_delete=models.CASCADE, related_name='part_items', verbose_name="คู่มือ")
    label_th = models.CharField(max_length=200, blank=True, null=True, verbose_name="ชื่อชิ้นส่วน (ไทย)")
    label_en = models.CharField(max_length=200, blank=True, null=True, verbose_name="ชื่อชิ้นส่วน (English)")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")

    class Meta:
        verbose_name = "ชื่อชิ้นส่วน"
        verbose_name_plural = "ชื่อชิ้นส่วน"
        ordering = ['manual', 'display_order']

    def __str__(self):
        return (self.label_th or self.label_en or '')[:50]


class ManualPrecheckItem(models.Model):
    """รายการตรวจสอบก่อนใช้งาน"""
    manual = models.ForeignKey(Manual, on_delete=models.CASCADE, related_name='precheck_items', verbose_name="คู่มือ")
    point  = models.TextField(blank=True, null=True, verbose_name="จุดตรวจสอบ")
    detail = models.TextField(blank=True, null=True, verbose_name="รายละเอียดการตรวจสอบ")
    fix    = models.TextField(blank=True, null=True, verbose_name="การแก้ไข")
    note   = models.TextField(blank=True, null=True, verbose_name="หมายเหตุ")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")

    class Meta:
        verbose_name = "รายการตรวจสอบก่อนใช้งาน"
        verbose_name_plural = "รายการตรวจสอบก่อนใช้งาน"
        ordering = ['manual', 'display_order']

    def __str__(self):
        return (self.point or '')[:50]


class ManualOperatingStep(models.Model):
    """ขั้นตอนการใช้งานเครื่องจักร"""
    manual = models.ForeignKey(Manual, on_delete=models.CASCADE, related_name='operating_steps', verbose_name="คู่มือ")
    title       = models.CharField(max_length=255, blank=True, null=True, verbose_name="หัวข้อขั้นตอน")
    description = models.TextField(blank=True, null=True, verbose_name="รายละเอียดขั้นตอน")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")

    class Meta:
        verbose_name = "ขั้นตอนการใช้งาน"
        verbose_name_plural = "ขั้นตอนการใช้งาน"
        ordering = ['manual', 'display_order']

    def __str__(self):
        return (self.title or '')[:50]


class ManualMaintenanceDailyItem(models.Model):
    """การบำรุงรักษาประจำวัน"""
    manual = models.ForeignKey(Manual, on_delete=models.CASCADE, related_name='maintenance_daily_items', verbose_name="คู่มือ")
    point  = models.TextField(blank=True, null=True, verbose_name="จุดตรวจสอบ")
    detail = models.TextField(blank=True, null=True, verbose_name="รายละเอียดการตรวจ")
    fix    = models.TextField(blank=True, null=True, verbose_name="การแก้ไข")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")

    class Meta:
        verbose_name = "การบำรุงรักษาประจำวัน"
        verbose_name_plural = "การบำรุงรักษาประจำวัน"
        ordering = ['manual', 'display_order']

    def __str__(self):
        return (self.point or '')[:50]


class ManualMaintenancePeriodicItem(models.Model):
    """การบำรุงรักษาตามคาบเวลา"""
    manual = models.ForeignKey(Manual, on_delete=models.CASCADE, related_name='maintenance_periodic_items', verbose_name="คู่มือ")
    item     = models.CharField(max_length=255, blank=True, null=True, verbose_name="รายการ")
    interval = models.CharField(max_length=100, blank=True, null=True, verbose_name="รอบเวลา")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")

    class Meta:
        verbose_name = "การบำรุงรักษาตามคาบเวลา"
        verbose_name_plural = "การบำรุงรักษาตามคาบเวลา"
        ordering = ['manual', 'display_order']

    def __str__(self):
        return (self.item or '')[:50]


class ManualTroubleshootItem(models.Model):
    """การแก้ไขปัญหาเบื้องต้น"""
    manual = models.ForeignKey(Manual, on_delete=models.CASCADE, related_name='troubleshoot_items', verbose_name="คู่มือ")
    problem  = models.TextField(blank=True, null=True, verbose_name="ปัญหา")
    cause    = models.TextField(blank=True, null=True, verbose_name="สาเหตุ")
    solution = models.TextField(blank=True, null=True, verbose_name="วิธีแก้ไข")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")

    class Meta:
        verbose_name = "การแก้ไขปัญหาเบื้องต้น"
        verbose_name_plural = "การแก้ไขปัญหาเบื้องต้น"
        ordering = ['manual', 'display_order']

    def __str__(self):
        return (self.problem or '')[:50]


class ManualSpecItem(models.Model):
    """ข้อมูลจำเพาะของเครื่องจักร"""
    manual = models.ForeignKey(Manual, on_delete=models.CASCADE, related_name='spec_items', verbose_name="คู่มือ")
    label = models.CharField(max_length=255, blank=True, null=True, verbose_name="รายการ")
    value = models.CharField(max_length=255, blank=True, null=True, verbose_name="ค่า")
    display_order = models.PositiveIntegerField(default=0, verbose_name="ลำดับ")

    class Meta:
        verbose_name = "ข้อมูลจำเพาะ"
        verbose_name_plural = "ข้อมูลจำเพาะ"
        ordering = ['manual', 'display_order']

    def __str__(self):
        return (self.label or '')[:50]


class MachineTask(models.Model):
    STATUS_CHOICES = [
        ('wait', 'Wait'),
        ('todo', 'Alignment'),
        ('doing', 'Ready'),
        ('done', 'Finish'),
    ]
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='machine_tasks', verbose_name="เครื่องจักร")
    title = models.CharField(max_length=255, verbose_name="ชื่องาน")
    assignee = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้รับผิดชอบ")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='wait', verbose_name="สถานะ")
    note = models.TextField(blank=True, null=True, verbose_name="หมายเหตุ/ปัญหา")

    start_test_date = models.DateField(null=True, blank=True, verbose_name="วันที่จะเริ่มทดสอบ")
    actual_current = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, verbose_name="กระแสใช้งานจริง (A)")

    rotation_direction_ok = models.BooleanField(default=False, verbose_name="ทิศทางการหมุนถูกต้อง")
    control_local_ok = models.BooleanField(default=False, verbose_name="Local")
    control_dcs_ok = models.BooleanField(default=False, verbose_name="DCS")
    control_remote_ok = models.BooleanField(default=False, verbose_name="Remote")

    participant_motor = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้ร่วมทดสอบ - มอเตอร์")
    participant_electrical = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้ร่วมทดสอบ - ไฟฟ้า")
    participant_control = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้ร่วมทดสอบ - คอนโทรล")
    participant_maintenance = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้ร่วมทดสอบ - ซ่อมบำรุง")
    participant_user = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้ร่วมทดสอบ - ผู้ใช้งาน")

    updated_by = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้แก้ไขล่าสุด")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "งานเตรียมความพร้อมเครื่องจักร"
        verbose_name_plural = "งานเตรียมความพร้อมเครื่องจักร"

    def __str__(self):
        return f"{self.title} - {self.equipment.equipment_id}"


class MachineTaskVibration(models.Model):
    PHASE_CHOICES = [
        ('no_load', 'เดินเครื่องตัวเปล่า'),
        ('loaded', 'เดินเครื่องจริง'),
    ]
    STATUS_CHOICES = [
        ('normal', 'Normal (อยู่ในเกณฑ์มาตรฐาน ISO)'),
        ('warning', 'Warning (เฝ้าระวัง/เริ่มมีปัญหา)'),
        ('alarm', 'Alarm (อันตราย/ต้องวางแผนซ่อม)'),
    ]
    task = models.ForeignKey(MachineTask, on_delete=models.CASCADE, related_name='vibration_readings', verbose_name="งาน")
    phase = models.CharField(max_length=10, choices=PHASE_CHOICES, verbose_name="ช่วงการทดสอบ")
    inspection_date = models.DateField(verbose_name="วันที่ตรวจสอบ")
    inspector = models.CharField(max_length=100, verbose_name="ผู้ตรวจสอบ")
    amp = models.FloatField(blank=True, null=True, verbose_name="Amp")
    de_ge = models.FloatField(blank=True, null=True, verbose_name="DE (gE)")
    de_v = models.FloatField(blank=True, null=True, verbose_name="DE (V)")
    de_h = models.FloatField(blank=True, null=True, verbose_name="DE (H)")
    de_a = models.FloatField(blank=True, null=True, verbose_name="DE (A)")
    de_m = models.FloatField(blank=True, null=True, verbose_name="DE (M)")
    nde_ge = models.FloatField(blank=True, null=True, verbose_name="NDE (gE)")
    nde_v = models.FloatField(blank=True, null=True, verbose_name="NDE (V)")
    nde_h = models.FloatField(blank=True, null=True, verbose_name="NDE (H)")
    nde_a = models.FloatField(blank=True, null=True, verbose_name="NDE (A)")
    nde_m = models.FloatField(blank=True, null=True, verbose_name="NDE (M)")
    temp_de = models.FloatField(blank=True, null=True, verbose_name="Temp.(DE)")
    temp_frame = models.FloatField(blank=True, null=True, verbose_name="Temp.(FRAME)")
    temp_nde = models.FloatField(blank=True, null=True, verbose_name="Temp.(NDE)")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='normal', verbose_name="สถานะการประเมิน")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('task', 'phase')
        ordering = ['phase']
        verbose_name = "ข้อมูล Vibration งานเตรียมความพร้อม"
        verbose_name_plural = "ข้อมูล Vibration งานเตรียมความพร้อม"

    def __str__(self):
        return f"{self.task.title} - {self.get_phase_display()}"


class ProcessCategory(models.Model):
    name = models.CharField(max_length=255, unique=True, blank=False, verbose_name="ชื่อกระบวนการ")
    is_active = models.BooleanField(default=True, verbose_name="ใช้งานอยู่")

    class Meta:
        verbose_name = "กระบวนการ (Process Category)"
        verbose_name_plural = "กระบวนการ (Process Category)"
        ordering = ['name']

    def __str__(self):
        return self.name


class WaterCIPTest(models.Model):
    STATUS_CHOICES = [
        ('wait', 'รอดำเนินการ'),
        ('todo', 'เตรียมการ'),
        ('doing', 'กำลังทดสอบ'),
        ('done', 'เสร็จสิ้น'),
    ]
    start_equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE,
        related_name='cip_tests_start', verbose_name="เครื่องจักรต้นทาง")
    end_equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE,
        related_name='cip_tests_end', verbose_name="เครื่องจักรปลายทาง")
    title = models.CharField(max_length=255, verbose_name="ชื่องาน")
    assignee = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้รับผิดชอบ")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='wait', verbose_name="สถานะ")
    note = models.TextField(blank=True, null=True, verbose_name="หมายเหตุ/ปัญหา")

    test_date = models.DateField(null=True, blank=True, verbose_name="วันที่ทดสอบ")
    start_time = models.TimeField(null=True, blank=True, verbose_name="เวลาเริ่มบันทึก")
    end_time = models.TimeField(null=True, blank=True, verbose_name="เวลาสิ้นสุดบันทึก")

    updated_by = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้แก้ไขล่าสุด")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "ทดสอบระบบน้ำ (CIP)"
        verbose_name_plural = "ทดสอบระบบน้ำ (CIP)"

    def __str__(self):
        return f"{self.title} ({self.start_equipment.equipment_id} → {self.end_equipment.equipment_id})"


class WaterCIPPhReading(models.Model):
    test = models.ForeignKey(WaterCIPTest, on_delete=models.CASCADE, related_name='ph_readings', verbose_name="งานทดสอบ")
    reading_time = models.TimeField(null=True, blank=True, verbose_name="เวลาที่บันทึก")
    ph_value = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, verbose_name="ค่า pH")
    point_label = models.CharField(max_length=100, blank=True, null=True, verbose_name="จุดที่วัด (ถ้ามี)")
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['test', 'display_order']
        verbose_name = "ค่า pH การทดสอบระบบน้ำ"
        verbose_name_plural = "ค่า pH การทดสอบระบบน้ำ"

    def __str__(self):
        return f"{self.test.title} - pH {self.ph_value}"


class SteamLeakTest(models.Model):
    STATUS_CHOICES = WaterCIPTest.STATUS_CHOICES
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE,
        related_name='steam_leak_tests', verbose_name="เครื่องจักร")
    title = models.CharField(max_length=255, verbose_name="ชื่องาน")
    assignee = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้รับผิดชอบ")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='wait', verbose_name="สถานะ")
    note = models.TextField(blank=True, null=True, verbose_name="หมายเหตุ/ปัญหา")

    inspection_date = models.DateField(null=True, blank=True, verbose_name="วันที่ตรวจสอบ")

    updated_by = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้แก้ไขล่าสุด")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "ทดสอบระบบไอน้ำ (ตรวจรอยรั่ว)"
        verbose_name_plural = "ทดสอบระบบไอน้ำ (ตรวจรอยรั่ว)"

    def __str__(self):
        return f"{self.title} - {self.equipment.equipment_id}"


class SteamLeakCheckItem(models.Model):
    RESULT_CHOICES = [
        ('normal', 'ปกติ'),
        ('abnormal', 'ผิดปกติ'),
    ]
    test = models.ForeignKey(SteamLeakTest, on_delete=models.CASCADE, related_name='check_items', verbose_name="งานทดสอบ")
    check_topic = models.CharField(max_length=255, verbose_name="หัวข้อตรวจสอบ")
    check_item = models.CharField(max_length=255, verbose_name="รายการตรวจสอบ")
    standard = models.CharField(max_length=255, blank=True, null=True, verbose_name="มาตรฐานการตรวจสอบ")
    result = models.CharField(max_length=10, choices=RESULT_CHOICES, default='normal', verbose_name="ผลตรวจสอบ")
    cause = models.TextField(blank=True, null=True, verbose_name="สาเหตุ (หากผิดปกติ)")
    corrective_action = models.TextField(blank=True, null=True, verbose_name="วิธีการแก้ไข")
    fix_due_date = models.DateField(blank=True, null=True, verbose_name="วันที่กำหนดแก้ไขเสร็จ")
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['test', 'display_order']
        verbose_name = "รายการตรวจรอยรั่วไอน้ำ"
        verbose_name_plural = "รายการตรวจรอยรั่วไอน้ำ"

    def __str__(self):
        return f"{self.check_topic} - {self.check_item}"


class FlushingTest(models.Model):
    STATUS_CHOICES = WaterCIPTest.STATUS_CHOICES
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE,
        related_name='flushing_tests', verbose_name="ท่อ/เครื่องจักร")
    title = models.CharField(max_length=255, verbose_name="ชื่องาน")
    assignee = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้รับผิดชอบ")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='wait', verbose_name="สถานะ")
    note = models.TextField(blank=True, null=True, verbose_name="หมายเหตุ/ปัญหา")

    test_date = models.DateField(null=True, blank=True, verbose_name="วันที่ทดสอบ")
    pipe_surface_temp_c = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True,
        verbose_name="อุณหภูมิผิวท่อที่วัดได้ (°C)")

    updated_by = models.CharField(max_length=100, blank=True, null=True, verbose_name="ผู้แก้ไขล่าสุด")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "ทดสอบเป่าแป๊ป (Flushing)"
        verbose_name_plural = "ทดสอบเป่าแป๊ป (Flushing)"

    def __str__(self):
        return f"{self.title} - {self.equipment.equipment_id}"


class FlushingRound(models.Model):
    # เกณฑ์ 0.3mm เป็นตัวกรองว่านับจุดไหน ไม่ใช่ค่าที่ต้องเทียบแยกจากจำนวนจุด — ผู้ใช้กรอกแค่จำนวนจุดที่เกินขนาดนี้
    OVERSIZED_SPOT_LIMIT = 3  # จุด/cm²

    test = models.ForeignKey(FlushingTest, on_delete=models.CASCADE, related_name='rounds', verbose_name="งานทดสอบ")
    round_no = models.PositiveIntegerField(null=True, blank=True, verbose_name="ครั้งที่เป่า")
    has_copper_plate = models.BooleanField(default=True, verbose_name="ใส่แผ่นทองแดง")
    start_time = models.TimeField(null=True, blank=True, verbose_name="เวลาเริ่มเป่า")
    end_time = models.TimeField(null=True, blank=True, verbose_name="เวลาเป่าเสร็จ")
    blow_pressure_bar = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True,
        verbose_name="แรงดันที่ใช้เป่า (bar)")
    oversized_spot_count = models.PositiveIntegerField(null=True, blank=True,
        verbose_name="จำนวนจุดขนาด > 0.3 mm ที่พบ (จุด/cm²)")
    note = models.CharField(max_length=255, blank=True, null=True, verbose_name="หมายเหตุรอบนี้")
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['test', 'display_order']
        verbose_name = "รอบการเป่าแป๊ป"
        verbose_name_plural = "รอบการเป่าแป๊ป"

    @property
    def passed(self):
        """None = ยังตัดสินไม่ได้ (ไม่ใส่แผ่น หรือยังไม่กรอกจำนวนจุด), True/False = ผ่าน/ไม่ผ่านเกณฑ์"""
        if not self.has_copper_plate or self.oversized_spot_count is None:
            return None
        return self.oversized_spot_count <= self.OVERSIZED_SPOT_LIMIT

    def __str__(self):
        return f"{self.test.title} - ครั้งที่ {self.round_no or '-'}"


# ==========================================
# 8. Vehicle Service Booking Module (ระบบจองรถบริการ)
# ==========================================

VEHICLE_TYPE_CHOICES = [
    ('รถเครน 25 ตัน', 'รถเครน 25 ตัน'),
    ('รถเครน 35 ตัน', 'รถเครน 35 ตัน'),
    ('รถเครน 45 ตัน', 'รถเครน 45 ตัน'),
    ('รถเครน >45 ตัน', 'รถเครน >45 ตัน'),
    ('รถเฮี๊ยบ', 'รถเฮี๊ยบ'),
    ('รถตัก', 'รถตัก'),
    ('รถน้ำ', 'รถน้ำ'),
    ('รถสิบล้อ(ดั๊มพ์+มีฝาท้าย)', 'รถสิบล้อ(ดั๊มพ์+มีฝาท้าย)'),
    ('รถสิบล้อ(ดั๊มพ์+ไม่มีฝาท้าย)', 'รถสิบล้อ(ดั๊มพ์+ไม่มีฝาท้าย)'),
    ('รถแบ็คโฮ', 'รถแบ็คโฮ'),
    ('รถไถ', 'รถไถ'),
    ('โฟล์คลิฟ', 'โฟล์คลิฟ'),
    ('รถห่างปลา', 'รถห่างปลา'),
]

VEHICLE_DIVISION_CHOICES = [
    ('ผลิต', 'ผลิต'),
    ('วิศวกรรมจักรกล', 'วิศวกรรมจักรกล'),
    ('วิศวกรรมไฟฟ้า', 'วิศวกรรมไฟฟ้า'),
]

VEHICLE_READINESS_CHOICES = [
    ('ready', 'พร้อมทำงาน'),
    ('not_ready', 'ไม่พร้อมทำงาน'),
]

BOOKING_TYPE_CHOICES = [
    ('planned', 'จองรถในแผนงานประจำสัปดาห์'),
    ('urgent', 'จองรถนอกแผน (งานด่วน)'),
]


class Vehicle(models.Model):
    code = models.CharField(max_length=50, unique=True, verbose_name="รหัส/ทะเบียนรถ")
    vehicle_type = models.CharField(max_length=50, choices=VEHICLE_TYPE_CHOICES, verbose_name="ประเภทเครื่องจักร")
    readiness_status = models.CharField(max_length=10, choices=VEHICLE_READINESS_CHOICES,
                                         default='ready', verbose_name="สถานะความพร้อม")
    not_ready_reason = models.CharField(max_length=255, blank=True, null=True,
                                         verbose_name="เหตุผลที่ไม่พร้อมทำงาน")
    is_active = models.BooleanField(default=True, verbose_name="สถานะใช้งาน")
    notes = models.TextField(blank=True, null=True, verbose_name="หมายเหตุ")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "รถบริการ"
        verbose_name_plural = "ทะเบียนรถบริการ"
        ordering = ['vehicle_type', 'code']

    def __str__(self):
        return f"{self.code} ({self.get_vehicle_type_display()})"


class VehicleBooking(models.Model):
    booking_type = models.CharField(max_length=10, choices=BOOKING_TYPE_CHOICES,
                                     default='planned', verbose_name="ประเภทการจอง")
    division = models.CharField(max_length=20, choices=VEHICLE_DIVISION_CHOICES, verbose_name="ฝ่าย")
    department = models.CharField(max_length=100, verbose_name="แผนก")
    requester_name = models.CharField(max_length=100, verbose_name="ชื่อผู้ขอใช้")
    date_needed = models.DateField(verbose_name="วันที่ต้องการใช้งาน")
    start_time = models.TimeField(verbose_name="เวลาเริ่ม")
    end_time = models.TimeField(verbose_name="เวลาเสร็จ")
    vehicle_type = models.CharField(max_length=50, choices=VEHICLE_TYPE_CHOICES, verbose_name="ประเภทเครื่องจักร")
    vehicle = models.ForeignKey('Vehicle', on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='bookings', verbose_name="รถคันที่ใช้งาน (ถ้าระบุ)")
    job_description = models.CharField(max_length=100, verbose_name="ลักษณะงาน")
    location = models.CharField(max_length=255, verbose_name="สถานที่")
    contact_number = models.CharField(max_length=20, verbose_name="เบอร์ติดต่อ")
    notes = models.TextField(blank=True, null=True, verbose_name="หมายเหตุ")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "การจองรถบริการ"
        verbose_name_plural = "รายการจองรถบริการ"
        ordering = ['date_needed', 'start_time']

    def __str__(self):
        return f"{self.vehicle_type} - {self.date_needed} {self.start_time}-{self.end_time} ({self.requester_name})"


# ==========================================
# 9. NEW: Energy Tracking Module — Electricity (Phase 1)
# ==========================================

# module-level ไม่ผูกกับ class เพื่อให้โมดูลไอน้ำ (เฟสถัดไป) import ใช้ร่วมกันได้
PLANT_CHOICES = [
    ('ESC-A', 'ESC-A'),
    ('ESC-B', 'ESC-B'),
]


class ElectricityMeter(models.Model):
    meter_code = models.CharField(max_length=50, unique=True, verbose_name="รหัสมิเตอร์")
    name = models.CharField(max_length=255, verbose_name="ชื่อมิเตอร์")
    plant = models.CharField(max_length=10, choices=PLANT_CHOICES, verbose_name="Plant")
    location = models.CharField(max_length=255, blank=True, null=True, verbose_name="สถานที่ตั้ง")
    equipment = models.ManyToManyField(
        'Equipment', blank=True, related_name='electricity_meters',
        verbose_name="เครื่องจักรที่ผูกกับมิเตอร์นี้"
    )
    assumed_operating_hours = models.DecimalField(
        max_digits=5, decimal_places=2, default=24.00, blank=True, null=True,
        verbose_name="ชั่วโมงทำงานที่ใช้คำนวณ (ชม./วัน)"
    )
    target_kwh_override = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True,
        verbose_name="กำหนด kWh(Max) เอง (ถ้าไม่กำหนด ระบบคำนวณอัตโนมัติ)"
    )
    is_active = models.BooleanField(default=True, verbose_name="สถานะใช้งาน")
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='electricity_meters_created', verbose_name="ผู้สร้าง")
    updated_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='electricity_meters_updated', verbose_name="ผู้แก้ไขล่าสุด")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "มิเตอร์ไฟฟ้า"
        verbose_name_plural = "มิเตอร์ไฟฟ้าทั้งหมด"
        ordering = ['plant', 'name']

    def __str__(self):
        return f"{self.meter_code} - {self.name}"

    @property
    def target_kwh_auto(self):
        total_kw = self.equipment.filter(power_kw__isnull=False).aggregate(
            total=models.Sum('power_kw')
        )['total'] or 0
        hours = self.assumed_operating_hours or 0
        return total_kw * hours

    @property
    def target_kwh_effective(self):
        if self.target_kwh_override is not None:
            return self.target_kwh_override
        return self.target_kwh_auto


class ElectricityReading(models.Model):
    meter = models.ForeignKey(ElectricityMeter, on_delete=models.PROTECT, related_name='readings',
                               verbose_name="มิเตอร์")
    date = models.DateField(verbose_name="วันที่")
    reading_kwh = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="เลขมิเตอร์สะสม (kWh)")
    is_meter_reset = models.BooleanField(default=False, verbose_name="เปลี่ยน/รีเซ็ตมิเตอร์วันนี้")
    note = models.CharField(max_length=255, blank=True, null=True, verbose_name="หมายเหตุ")
    recorded_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name='electricity_readings', verbose_name="ผู้บันทึก")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "ค่ามิเตอร์ไฟฟ้ารายวัน"
        verbose_name_plural = "ค่ามิเตอร์ไฟฟ้ารายวันทั้งหมด"
        ordering = ['-date']
        constraints = [
            models.UniqueConstraint(fields=['meter', 'date'], name='uniq_electricity_reading_meter_date')
        ]

    def __str__(self):
        return f"{self.meter.meter_code} - {self.date}"

    @property
    def previous_reading(self):
        return ElectricityReading.objects.filter(
            meter_id=self.meter_id, date__lt=self.date
        ).order_by('-date').first()

    @property
    def usage_kwh(self):
        if self.is_meter_reset:
            return None
        prev = self.previous_reading
        if prev is None:
            return None
        return self.reading_kwh - prev.reading_kwh

    @property
    def is_anomalous(self):
        usage = self.usage_kwh
        return usage is not None and usage < 0


def electricity_usage_series(meters_qs, start_date, end_date):
    """คืนค่า {date: total_usage_kwh} รวมทุกมิเตอร์ใน meters_qs ช่วง start_date..end_date
    (วันที่ไม่มี key = ไม่มีข้อมูลใช้งานของมิเตอร์ใดเลยในวันนั้น — ให้ template แสดงเป็นช่องว่าง ไม่ใช่ 0)
    ใช้ query เดียวต่อกลุ่มมิเตอร์แทนการเรียก .usage_kwh ทีละแถว เพื่อกัน N+1 query ในหน้า dashboard"""
    meter_ids = list(meters_qs.values_list('id', flat=True))
    daily_totals = {}
    if not meter_ids:
        return daily_totals

    readings = ElectricityReading.objects.filter(
        meter_id__in=meter_ids, date__lte=end_date
    ).order_by('meter_id', 'date')

    prev_by_meter = {}
    for r in readings:
        prev = prev_by_meter.get(r.meter_id)
        usage = None
        if not r.is_meter_reset and prev is not None:
            usage = r.reading_kwh - prev.reading_kwh
        prev_by_meter[r.meter_id] = r
        if start_date <= r.date <= end_date and usage is not None:
            daily_totals[r.date] = daily_totals.get(r.date, 0) + usage
    return daily_totals



# ==========================================
# ME Inspection — ใบตรวจสอบซ่อมบำรุงเครื่องจักรหมุน (ย้ายจากฟอร์ม ME V.2 บน Google Apps Script)
# ==========================================

ME_TOL_PASS, ME_TOL_WARN, ME_TOL_FAIL = 'pass', 'warn', 'fail'
ME_TOL_STATUS_CHOICES = [
    (ME_TOL_PASS, 'ผ่าน'),
    (ME_TOL_WARN, 'เฝ้าระวัง'),
    (ME_TOL_FAIL, 'ไม่ผ่าน'),
]
ME_PASS_FAIL_CHOICES = [(ME_TOL_PASS, 'ผ่าน'), (ME_TOL_FAIL, 'ไม่ผ่าน')]
ME_PART_ACTION_CHOICES = [('keep', 'ไม่เปลี่ยน'), ('replace', 'เปลี่ยน')]
ME_PART_ACTION_OR_NONE_CHOICES = ME_PART_ACTION_CHOICES + [('none', 'ไม่มี')]
ME_REPAIR_GROUP_CHOICES = [('G1', 'G1'), ('G2', 'G2'), ('G3', 'G3'), ('G4', 'G4'), ('CBM', 'CBM')]
ME_SEAL_DEVICE_CHOICES = [('gasket', 'ปะเก็น'), ('mech_seal', 'แมคซีล')]
ME_LUBE_TYPE_CHOICES = [('grease', 'จาระบี'), ('oil', 'น้ำมัน')]
ME_COUPLING_TYPE_CHOICES = [
    ('disc', 'ดิสคัปปลิ้ง'), ('bush', 'บูชคัปปลิ้ง'), ('chain', 'โซ่คัปปลิ้ง'),
    ('jaw', 'จอว์คัปปลิ้ง'), ('flex', 'เฟล็กคัปปลิ้ง'),
]
ME_BORE_TYPE_CHOICES = [('coupling', 'คัปปลิ้ง'), ('sprocket', 'สป๊อกเก็ต'), ('pulley', 'พูลเลย์')]

ME_STATUS_REPAIRING, ME_STATUS_WAIT_CBM, ME_STATUS_WAIT_APPROVAL, ME_STATUS_APPROVED = (
    'repairing', 'wait_cbm', 'wait_approval', 'approved')
ME_STATUS_CHOICES = [
    (ME_STATUS_REPAIRING, 'กำลังซ่อม (G1-G4)'),
    (ME_STATUS_WAIT_CBM, 'รอตรวจ CBM'),
    (ME_STATUS_WAIT_APPROVAL, 'รอหัวหน้าอนุมัติ'),
    (ME_STATUS_APPROVED, 'เสร็จสมบูรณ์ (อนุมัติแล้ว)'),
]

# ความพร้อมเครื่องจักร 10 ข้อ — ค่าแรกของแต่ละชุดคือค่า "ปกติ" (ใช้กับปุ่ม "ปกติทั้งหมด")
ME_READY_ADJUST_BOLT_CHOICES = [('ok', 'มี แบบถูกต้อง'), ('wrong', 'มี แบบไม่ถูกต้อง'), ('none', 'ไม่มี')]
ME_READY_BASE_CHOICES = [('ok', 'ปกติ'), ('damaged', 'ไม่ปกติ/ชำรุด')]
ME_READY_YES_NO_CHOICES = [('yes', 'มี'), ('no', 'ไม่มี')]
ME_READY_COUPLING_GUARD_CHOICES = [('yes', 'มี'), ('no', 'ไม่มี'), ('not_installed', 'มี แต่ยังไม่ติดตั้ง')]
ME_READY_AIR_BREATHER_CHOICES = [('blue', 'มี สีน้ำเงิน'), ('pink', 'มี สีชมพู'), ('none', 'ไม่มี')]
ME_READY_OIL_SEAL_CHOICES = [('no_leak', 'ไม่รั่ว'), ('leak', 'รั่ว')]
ME_READY_OIL_LEVEL_GAUGE_CHOICES = [('yes', 'มี'), ('no', 'ไม่มี'), ('grease', 'จาระบี')]
ME_READY_OIL_LEVEL_CHOICES = [('ok', 'ปกติ'), ('abnormal', 'ผิดปกติ')]

# เกณฑ์เดียวกับฟอร์มเดิม (JS) — ต้องแก้คู่กับ JS ในหน้าฟอร์ม ME ทุกครั้ง
ME_RUNOUT_LIMIT_MM = 0.05
ME_ALIGNMENT_LIMIT = 0.06
ME_VIB_LARGE_MOTOR_KW = 15          # มอเตอร์ > 15 kW ใช้เกณฑ์ของเครื่องขนาดกลาง
ME_VIB_LIMITS_LARGE = (2.8, 4.5)    # (pass ไม่เกิน, warn ไม่เกิน) mm/s
ME_VIB_LIMITS_SMALL = (1.8, 2.8)
ME_TEMP_LIMITS_C = (70, 85)
ME_ISO_FIT_SLACK_MM = 0.0001        # เผื่อปัดเศษทศนิยมแบบเดียวกับฟอร์มเดิม

# ISO 286 — ค่าเบี่ยง (µm) ต่อช่วงขนาด nominal (mm); เกิน 400 mm ใช้ช่วงสุดท้าย (ยกมาจากฟอร์มเดิมตรง ๆ)
ME_ISO_FIT_BANDS = [
    (18,  {'K7': (-12, 6),  'H7': (0, 18), 'j7': (-5, 13), 'k7': (1, 19), 'm7': (7, 25),  'h7': (-18, 0), 'g7': (-24, -6)}),
    (30,  {'K7': (-15, 6),  'H7': (0, 21), 'j7': (-5, 16), 'k7': (2, 23), 'm7': (8, 29),  'h7': (-21, 0), 'g7': (-28, -7)}),
    (50,  {'K7': (-18, 7),  'H7': (0, 25), 'j7': (-5, 20), 'k7': (2, 27), 'm7': (9, 34),  'h7': (-25, 0), 'g7': (-34, -9)}),
    (80,  {'K7': (-21, 9),  'H7': (0, 30), 'j7': (-6, 24), 'k7': (2, 32), 'm7': (11, 41), 'h7': (-30, 0), 'g7': (-40, -10)}),
    (120, {'K7': (-25, 10), 'H7': (0, 35), 'j7': (-6, 29), 'k7': (3, 38), 'm7': (13, 48), 'h7': (-35, 0), 'g7': (-47, -12)}),
    (180, {'K7': (-28, 12), 'H7': (0, 40), 'j7': (-7, 33), 'k7': (3, 43), 'm7': (15, 55), 'h7': (-40, 0), 'g7': (-54, -14)}),
    (250, {'K7': (-33, 13), 'H7': (0, 46), 'j7': (-7, 39), 'k7': (4, 50), 'm7': (17, 63), 'h7': (-46, 0), 'g7': (-61, -15)}),
    (315, {'K7': (-36, 16), 'H7': (0, 52), 'j7': (-7, 45), 'k7': (4, 56), 'm7': (20, 72), 'h7': (-52, 0), 'g7': (-69, -17)}),
    (400, {'K7': (-40, 17), 'H7': (0, 57), 'j7': (-7, 50), 'k7': (4, 61), 'm7': (21, 78), 'h7': (-57, 0), 'g7': (-75, -18)}),
]


def _me_num(value):
    """แปลง Decimal/float/str เป็น float; ว่างหรือแปลงไม่ได้คืน None"""
    if value is None or value == '':
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def me_runout_status(value):
    v = _me_num(value)
    if v is None:
        return None
    return ME_TOL_PASS if abs(v) <= ME_RUNOUT_LIMIT_MM else ME_TOL_FAIL


def me_alignment_status(value):
    v = _me_num(value)
    if v is None:
        return None
    return ME_TOL_PASS if abs(v) <= ME_ALIGNMENT_LIMIT else ME_TOL_FAIL


def _me_three_level(v, limits):
    pass_max, warn_max = limits
    if v <= pass_max:
        return ME_TOL_PASS
    if v <= warn_max:
        return ME_TOL_WARN
    return ME_TOL_FAIL


def me_vibration_status(value, motor_kw):
    v = _me_num(value)
    if v is None:
        return None
    kw = _me_num(motor_kw) or 0
    return _me_three_level(v, ME_VIB_LIMITS_LARGE if kw > ME_VIB_LARGE_MOTOR_KW else ME_VIB_LIMITS_SMALL)


def me_temp_status(value):
    v = _me_num(value)
    if v is None:
        return None
    return _me_three_level(v, ME_TEMP_LIMITS_C)


def me_iso_tolerance_um(nominal_mm, fit_code):
    """คืน (ค่าเบี่ยงล่าง, ค่าเบี่ยงบน) หน่วย µm ของพิกัด ISO 286; nominal ว่างหรือ ≤ 0 หรือรหัสไม่รู้จักคืน None"""
    d = _me_num(nominal_mm)
    if d is None or d <= 0:
        return None
    band = next((b for limit, b in ME_ISO_FIT_BANDS if d <= limit), ME_ISO_FIT_BANDS[-1][1])
    return band.get(fit_code)


def me_iso_fit(nominal_mm, m1, m2, fit_code):
    """ประเมินขนาดที่วัดได้ 2 ทิศ (0-180°, 90-270°) เทียบพิกัด ISO
    คืน None ถ้าประเมินไม่ได้ ไม่งั้นคืน dict: min_mm, max_mm, average, ovality (None ถ้าวัดไม่ครบ 2 ค่า), status"""
    tol = me_iso_tolerance_um(nominal_mm, fit_code)
    if tol is None:
        return None
    d = _me_num(nominal_mm)
    min_mm, max_mm = d + tol[0] / 1000, d + tol[1] / 1000
    readings = [v for v in (_me_num(m1), _me_num(m2)) if v is not None]
    statuses = [
        ME_TOL_PASS if min_mm - ME_ISO_FIT_SLACK_MM <= v <= max_mm + ME_ISO_FIT_SLACK_MM else ME_TOL_FAIL
        for v in readings
    ]
    both = len(readings) == 2
    return {
        'min_mm': min_mm,
        'max_mm': max_mm,
        'average': (readings[0] + readings[1]) / 2 if both else None,
        'ovality': abs(readings[0] - readings[1]) if both else None,
        'status': me_worst_status(statuses),
    }


def me_worst_status(statuses):
    """ผลรวมของกลุ่ม = แย่สุด (fail > warn > pass); ไม่นับค่าว่าง, ไม่มีค่าเลยคืน None"""
    found = {s for s in statuses if s}
    for s in (ME_TOL_FAIL, ME_TOL_WARN, ME_TOL_PASS):
        if s in found:
            return s
    return None


# กลุ่มช่องค่าวัดที่ระบบคำนวณผลเอง (ใช้ทั้งฝั่ง server และส่งให้ JS ในหน้าฟอร์ม)
ME_ISO_FIT_POINTS = [('housing_de', 'K7'), ('housing_nde', 'K7'), ('shaft_de', 'k7'), ('shaft_nde', 'k7')]
ME_SHAFT_KEY_FIT = 'h7'
ME_BORE_FIT = 'H7'  # แสดงเป็นคำแนะนำเท่านั้น ผลรูสวมกรอกเอง
ME_RUNOUT_ANGLES = (0, 90, 180, 270)
ME_RUNOUT_FIELDS = [f'runout_{deg}_p{p}' for deg in ME_RUNOUT_ANGLES for p in range(1, 5)]
ME_ALIGN_FIELDS = [f'align_{phase}_{axis}_{kind}'
                   for phase in ('before', 'after') for axis in ('v', 'h') for kind in ('offset', 'angle')]
ME_VIB_FIELDS = (
    [f'vib_noload_motor_{end}_{ax}' for end in ('de', 'nde') for ax in 'hva']
    + [f'vib_onload_motor_{end}_{ax}' for end in ('de', 'nde') for ax in 'hva']
    + [f'vib_onload_pump_{end}_{ax}' for end in ('de', 'nde') for ax in 'hva']
)
ME_TEMP_FIELDS = ['vib_onload_pump_de_temp', 'vib_onload_pump_nde_temp']


def _me_dec3(label):
    """ขนาดเชิงกล (mm) ต้องละเอียดระดับ µm สำหรับพิกัด ISO จึงใช้ 3 ตำแหน่ง"""
    return models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True, verbose_name=label)


def _me_dec2(label):
    return models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, verbose_name=label)


def _me_ready(label, choices):
    return models.CharField(max_length=20, choices=choices, null=True, blank=True, verbose_name=label)


class MEInspection(models.Model):
    # --- A. ข้อมูลพื้นฐาน (Tab 1) — สเปคเป็น snapshot ณ วันตรวจ แก้ได้โดยไม่กระทบทะเบียนเครื่องจักร ---
    equipment = models.ForeignKey(Equipment, on_delete=models.PROTECT, related_name='me_inspections', verbose_name='เครื่องจักร')
    department = models.CharField(max_length=255, null=True, blank=True, verbose_name='แผนก')
    record_date = models.DateField(default=timezone.localdate, verbose_name='วันที่บันทึก')
    repair_group = models.CharField(max_length=10, choices=ME_REPAIR_GROUP_CHOICES, null=True, blank=True, verbose_name='กลุ่มซ่อม')
    status = models.CharField(max_length=20, choices=ME_STATUS_CHOICES, default=ME_STATUS_REPAIRING, verbose_name='สถานะใบงาน')
    brand = models.CharField(max_length=100, null=True, blank=True, verbose_name='ยี่ห้อ')
    model_no = models.CharField(max_length=100, null=True, blank=True, verbose_name='รุ่น')
    flow_m3h = _me_dec2('Flow (m³/hr)')
    head_m = _me_dec2('Head (m)')
    motor_kw = _me_dec2('Motor (kW)')
    rpm = _me_dec2('รอบ (rpm)')
    remark = models.TextField(null=True, blank=True, verbose_name='บันทึกเพิ่มเติม')
    photo_before = models.ImageField(upload_to='me_inspection/photos/', null=True, blank=True, verbose_name='รูปก่อนซ่อม')
    photo_after = models.ImageField(upload_to='me_inspection/photos/', null=True, blank=True, verbose_name='รูปหลังซ่อม')

    # --- B. อะไหล่ (Tab 1) ---
    bearing_de_no = models.CharField(max_length=100, null=True, blank=True, verbose_name='ลูกปืน DE เบอร์')
    bearing_de_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='ลูกปืน DE')
    bearing_nde_no = models.CharField(max_length=100, null=True, blank=True, verbose_name='ลูกปืน NDE เบอร์')
    bearing_nde_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='ลูกปืน NDE')
    oil_seal_de_no = models.CharField(max_length=100, null=True, blank=True, verbose_name='ออยซีล DE เบอร์')
    oil_seal_de_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='ออยซีล DE')
    oil_seal_nde_no = models.CharField(max_length=100, null=True, blank=True, verbose_name='ออยซีล NDE เบอร์')
    oil_seal_nde_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='ออยซีล NDE')
    seal_device_type = models.CharField(max_length=20, choices=ME_SEAL_DEVICE_CHOICES, null=True, blank=True, verbose_name='อุปกรณ์กันรั่ว ชนิด')
    seal_device_model = models.CharField(max_length=100, null=True, blank=True, verbose_name='อุปกรณ์กันรั่ว รุ่น')
    seal_device_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='อุปกรณ์กันรั่ว')
    lube_type = models.CharField(max_length=20, choices=ME_LUBE_TYPE_CHOICES, null=True, blank=True, verbose_name='สารหล่อลื่น ชนิด')
    lube_grade = models.CharField(max_length=100, null=True, blank=True, verbose_name='สารหล่อลื่น เบอร์')
    lube_volume = models.CharField(max_length=50, null=True, blank=True, verbose_name='สารหล่อลื่น ปริมาตร')
    lube_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='สารหล่อลื่น')
    sleeve_od_mm = _me_dec3('ปลอก OD (mm)')
    sleeve_id_mm = _me_dec3('ปลอก ID (mm)')
    sleeve_len_mm = _me_dec3('ปลอก L (mm)')
    sleeve_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='ปลอก')
    coupling_type = models.CharField(max_length=20, choices=ME_COUPLING_TYPE_CHOICES, null=True, blank=True, verbose_name='คัปปลิ้ง ชนิด')
    coupling_model = models.CharField(max_length=100, null=True, blank=True, verbose_name='คัปปลิ้ง รุ่น')
    coupling_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='คัปปลิ้ง')
    sight_glass_size = models.CharField(max_length=50, null=True, blank=True, verbose_name='ตาแมว ขนาด')
    sight_glass_action = models.CharField(max_length=10, choices=ME_PART_ACTION_OR_NONE_CHOICES, null=True, blank=True, verbose_name='ตาแมว')
    impeller_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='ใบพัดปั๊ม')
    impeller_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name='ใบพัดปั๊ม สาเหตุ')
    cover_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='ฝาชน')
    cover_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name='ฝาชน สาเหตุ')
    casing_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='เสื้อปั๊ม')
    casing_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name='เสื้อปั๊ม สาเหตุ')
    bearing_housing_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='เสื้อลูกปืน')
    bearing_housing_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name='เสื้อลูกปืน สาเหตุ')
    shaft_action = models.CharField(max_length=10, choices=ME_PART_ACTION_CHOICES, null=True, blank=True, verbose_name='เพลา')
    shaft_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name='เพลา สาเหตุ')

    # --- C. พิกัดงานสวม ISO Fits (Tab 2) ---
    fit_inspector = models.CharField(max_length=100, null=True, blank=True, verbose_name='CBM งานสวม ผู้ตรวจสอบ')
    fit_date = models.DateField(null=True, blank=True, verbose_name='CBM งานสวม วันที่')
    housing_de_nominal = _me_dec3('เสื้อลูกปืน DE ขนาดพื้นฐาน (mm)')
    housing_de_m1 = _me_dec3('เสื้อลูกปืน DE 0-180 (mm)')
    housing_de_m2 = _me_dec3('เสื้อลูกปืน DE 90-270 (mm)')
    housing_de_result = models.CharField(max_length=10, choices=ME_TOL_STATUS_CHOICES, null=True, blank=True, verbose_name='เสื้อลูกปืน DE ผล K7')
    housing_nde_nominal = _me_dec3('เสื้อลูกปืน NDE ขนาดพื้นฐาน (mm)')
    housing_nde_m1 = _me_dec3('เสื้อลูกปืน NDE 0-180 (mm)')
    housing_nde_m2 = _me_dec3('เสื้อลูกปืน NDE 90-270 (mm)')
    housing_nde_result = models.CharField(max_length=10, choices=ME_TOL_STATUS_CHOICES, null=True, blank=True, verbose_name='เสื้อลูกปืน NDE ผล K7')
    shaft_de_nominal = _me_dec3('เพลา DE ขนาดพื้นฐาน (mm)')
    shaft_de_m1 = _me_dec3('เพลา DE 0-180 (mm)')
    shaft_de_m2 = _me_dec3('เพลา DE 90-270 (mm)')
    shaft_de_result = models.CharField(max_length=10, choices=ME_TOL_STATUS_CHOICES, null=True, blank=True, verbose_name='เพลา DE ผล k7')
    shaft_nde_nominal = _me_dec3('เพลา NDE ขนาดพื้นฐาน (mm)')
    shaft_nde_m1 = _me_dec3('เพลา NDE 0-180 (mm)')
    shaft_nde_m2 = _me_dec3('เพลา NDE 90-270 (mm)')
    shaft_nde_result = models.CharField(max_length=10, choices=ME_TOL_STATUS_CHOICES, null=True, blank=True, verbose_name='เพลา NDE ผล k7')
    shaft_key_nominal = _me_dec3('เพลาและลิ่ม ขนาดพื้นฐาน (mm)')
    shaft_key_m1 = _me_dec3('เพลาและลิ่ม 0-180 (mm)')
    shaft_key_m2 = _me_dec3('เพลาและลิ่ม 90-270 (mm)')
    shaft_key_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='เพลาและลิ่ม ผลการตรวจ')
    shaft_key_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name='เพลาและลิ่ม สาเหตุ')
    key_h = _me_dec3('ลิ่ม h')
    key_l = _me_dec3('ลิ่ม L')
    key_b = _me_dec3('ลิ่ม b')
    key_t1 = _me_dec3('ลิ่ม t1')
    key_b1 = _me_dec3('ลิ่ม b1')
    bore_type = models.CharField(max_length=20, choices=ME_BORE_TYPE_CHOICES, null=True, blank=True, verbose_name='รูสวม ชนิด')
    bore_nominal = _me_dec3('รูสวม ขนาด (mm)')
    bore_t2 = _me_dec3('รูสวม t2')
    bore_b2 = _me_dec3('รูสวม b2')
    bore_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='รูสวม ผลการตรวจ')
    bore_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name='รูสวม สาเหตุ')

    # --- D. ความสมมาตรเพลา & แรงดัน (Tab 3) ---
    runout_inspector = models.CharField(max_length=100, null=True, blank=True, verbose_name='CBM สมมาตรเพลา ผู้ตรวจสอบ')
    runout_date = models.DateField(null=True, blank=True, verbose_name='CBM สมมาตรเพลา วันที่')
    runout_0_p1 = _me_dec3('สมมาตร 0° ตำแหน่ง 1 (mm)')
    runout_0_p2 = _me_dec3('สมมาตร 0° ตำแหน่ง 2 (mm)')
    runout_0_p3 = _me_dec3('สมมาตร 0° ตำแหน่ง 3 (mm)')
    runout_0_p4 = _me_dec3('สมมาตร 0° ตำแหน่ง 4 (mm)')
    runout_90_p1 = _me_dec3('สมมาตร 90° ตำแหน่ง 1 (mm)')
    runout_90_p2 = _me_dec3('สมมาตร 90° ตำแหน่ง 2 (mm)')
    runout_90_p3 = _me_dec3('สมมาตร 90° ตำแหน่ง 3 (mm)')
    runout_90_p4 = _me_dec3('สมมาตร 90° ตำแหน่ง 4 (mm)')
    runout_180_p1 = _me_dec3('สมมาตร 180° ตำแหน่ง 1 (mm)')
    runout_180_p2 = _me_dec3('สมมาตร 180° ตำแหน่ง 2 (mm)')
    runout_180_p3 = _me_dec3('สมมาตร 180° ตำแหน่ง 3 (mm)')
    runout_180_p4 = _me_dec3('สมมาตร 180° ตำแหน่ง 4 (mm)')
    runout_270_p1 = _me_dec3('สมมาตร 270° ตำแหน่ง 1 (mm)')
    runout_270_p2 = _me_dec3('สมมาตร 270° ตำแหน่ง 2 (mm)')
    runout_270_p3 = _me_dec3('สมมาตร 270° ตำแหน่ง 3 (mm)')
    runout_270_p4 = _me_dec3('สมมาตร 270° ตำแหน่ง 4 (mm)')
    runout_result = models.CharField(max_length=10, choices=ME_TOL_STATUS_CHOICES, null=True, blank=True, verbose_name='สมมาตรเพลา ผลรวม')
    pressure_inspector = models.CharField(max_length=100, null=True, blank=True, verbose_name='CBM แรงดัน ผู้ตรวจสอบ')
    pressure_date = models.DateField(null=True, blank=True, verbose_name='CBM แรงดัน วันที่')
    pressure_1_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='แรงดัน ครั้งที่ 1 ผล')
    pressure_1_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name='แรงดัน ครั้งที่ 1 สาเหตุ')
    pressure_2_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='แรงดัน ครั้งที่ 2 ผล')
    pressure_2_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name='แรงดัน ครั้งที่ 2 สาเหตุ')
    pressure_3_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='แรงดัน ครั้งที่ 3 ผล')
    pressure_3_reason = models.CharField(max_length=255, null=True, blank=True, verbose_name='แรงดัน ครั้งที่ 3 สาเหตุ')

    # --- E. Alignment (Tab 4) ---
    align_inspector = models.CharField(max_length=100, null=True, blank=True, verbose_name='CBM Alignment ผู้ตรวจสอบ')
    align_date = models.DateField(null=True, blank=True, verbose_name='CBM Alignment วันที่')
    align_before_v_offset = _me_dec3('Alignment ก่อน V Offset')
    align_before_v_offset_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='Alignment ก่อน V Offset ผล')
    align_before_v_angle = _me_dec3('Alignment ก่อน V Angle')
    align_before_v_angle_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='Alignment ก่อน V Angle ผล')
    align_before_h_offset = _me_dec3('Alignment ก่อน H Offset')
    align_before_h_offset_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='Alignment ก่อน H Offset ผล')
    align_before_h_angle = _me_dec3('Alignment ก่อน H Angle')
    align_before_h_angle_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='Alignment ก่อน H Angle ผล')
    align_after_v_offset = _me_dec3('Alignment หลัง V Offset')
    align_after_v_offset_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='Alignment หลัง V Offset ผล')
    align_after_v_angle = _me_dec3('Alignment หลัง V Angle')
    align_after_v_angle_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='Alignment หลัง V Angle ผล')
    align_after_h_offset = _me_dec3('Alignment หลัง H Offset')
    align_after_h_offset_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='Alignment หลัง H Offset ผล')
    align_after_h_angle = _me_dec3('Alignment หลัง H Angle')
    align_after_h_angle_result = models.CharField(max_length=10, choices=ME_PASS_FAIL_CHOICES, null=True, blank=True, verbose_name='Alignment หลัง H Angle ผล')

    # --- F. Vibration ISO 10816 (Tab 5) — mm/s, °C, A ---
    vib_inspector = models.CharField(max_length=100, null=True, blank=True, verbose_name='CBM Vibration ผู้ตรวจสอบ')
    vib_date = models.DateField(null=True, blank=True, verbose_name='CBM Vibration วันที่')
    vib_noload_motor_de_h = _me_dec2('No-load มอเตอร์ DE H')
    vib_noload_motor_de_v = _me_dec2('No-load มอเตอร์ DE V')
    vib_noload_motor_de_a = _me_dec2('No-load มอเตอร์ DE A')
    vib_noload_motor_nde_h = _me_dec2('No-load มอเตอร์ NDE H')
    vib_noload_motor_nde_v = _me_dec2('No-load มอเตอร์ NDE V')
    vib_noload_motor_nde_a = _me_dec2('No-load มอเตอร์ NDE A')
    vib_noload_current = _me_dec2('No-load กระแส (A)')
    vib_onload_motor_de_h = _me_dec2('On-load มอเตอร์ DE H')
    vib_onload_motor_de_v = _me_dec2('On-load มอเตอร์ DE V')
    vib_onload_motor_de_a = _me_dec2('On-load มอเตอร์ DE A')
    vib_onload_motor_nde_h = _me_dec2('On-load มอเตอร์ NDE H')
    vib_onload_motor_nde_v = _me_dec2('On-load มอเตอร์ NDE V')
    vib_onload_motor_nde_a = _me_dec2('On-load มอเตอร์ NDE A')
    vib_onload_pump_de_h = _me_dec2('On-load ปั๊ม DE H')
    vib_onload_pump_de_v = _me_dec2('On-load ปั๊ม DE V')
    vib_onload_pump_de_a = _me_dec2('On-load ปั๊ม DE A')
    vib_onload_pump_de_temp = _me_dec2('On-load ปั๊ม DE อุณหภูมิ (°C)')
    vib_onload_pump_nde_h = _me_dec2('On-load ปั๊ม NDE H')
    vib_onload_pump_nde_v = _me_dec2('On-load ปั๊ม NDE V')
    vib_onload_pump_nde_a = _me_dec2('On-load ปั๊ม NDE A')
    vib_onload_pump_nde_temp = _me_dec2('On-load ปั๊ม NDE อุณหภูมิ (°C)')
    vib_onload_current = _me_dec2('On-load กระแส (A)')
    vib_result = models.CharField(max_length=10, choices=ME_TOL_STATUS_CHOICES, null=True, blank=True, verbose_name='Vibration ผลรวม')

    # --- G. ความพร้อมเครื่องจักร 10 ข้อ (Tab 6) ---
    ready_adjust_bolt_pump = _me_ready('Adjust bolt ปั๊ม/เกียร์', ME_READY_ADJUST_BOLT_CHOICES)
    ready_adjust_bolt_motor = _me_ready('Adjust bolt มอเตอร์', ME_READY_ADJUST_BOLT_CHOICES)
    ready_base = _me_ready('แท่นเครื่องจักร', ME_READY_BASE_CHOICES)
    ready_bolt_mark = _me_ready('น็อตยึดแท่นทำมาร์ค', ME_READY_YES_NO_CHOICES)
    ready_rotation_mark = _me_ready('สัญลักษณ์ทิศทางหมุน', ME_READY_YES_NO_CHOICES)
    ready_coupling_guard = _me_ready('ฝาครอบคัปปลิ้ง', ME_READY_COUPLING_GUARD_CHOICES)
    ready_air_breather = _me_ready('Air breather', ME_READY_AIR_BREATHER_CHOICES)
    ready_oil_seal = _me_ready('Oil seal', ME_READY_OIL_SEAL_CHOICES)
    ready_oil_level_gauge = _me_ready('Oil level gauge', ME_READY_OIL_LEVEL_GAUGE_CHOICES)
    ready_oil_level = _me_ready('ระดับน้ำมันเครื่องจักร', ME_READY_OIL_LEVEL_CHOICES)

    # --- H. ลายเซ็น & audit (Tab 7) ---
    tech_name = models.CharField(max_length=100, null=True, blank=True, verbose_name='ชื่อผู้บันทึก (ช่าง)')
    tech_signature = models.ImageField(upload_to='me_inspection/signatures/', null=True, blank=True, verbose_name='ลายเซ็นช่าง')
    cbm_name = models.CharField(max_length=100, null=True, blank=True, verbose_name='ชื่อผู้ตรวจ CBM')
    cbm_signature = models.ImageField(upload_to='me_inspection/signatures/', null=True, blank=True, verbose_name='ลายเซ็น CBM')
    head_name = models.CharField(max_length=100, null=True, blank=True, verbose_name='ชื่อผู้อนุมัติ (หัวหน้า)')
    head_signature = models.ImageField(upload_to='me_inspection/signatures/', null=True, blank=True, verbose_name='ลายเซ็นหัวหน้า')
    created_by = models.CharField(max_length=100, null=True, blank=True, verbose_name='ผู้สร้าง')
    updated_by = models.CharField(max_length=100, null=True, blank=True, verbose_name='ผู้แก้ไขล่าสุด')
    approved_at = models.DateTimeField(null=True, blank=True, verbose_name='วันเวลาที่อนุมัติ')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-record_date', '-id']
        verbose_name = 'ใบตรวจสอบซ่อมบำรุงเครื่องจักรหมุน'
        verbose_name_plural = 'ใบตรวจสอบซ่อมบำรุงเครื่องจักรหมุน'

    def __str__(self):
        return f'ME-{self.pk} {self.equipment_id} ({self.record_date})'

    def apply_computed_results(self):
        """คำนวณผลผ่าน/ไม่ผ่านจากค่าวัดด้วยเกณฑ์กลาง — เรียกก่อน save ทุกครั้ง (ค่าที่ client ส่งมาไม่นับ)"""
        for prefix, code in ME_ISO_FIT_POINTS:
            fit = me_iso_fit(getattr(self, f'{prefix}_nominal'), getattr(self, f'{prefix}_m1'),
                             getattr(self, f'{prefix}_m2'), code)
            setattr(self, f'{prefix}_result', fit['status'] if fit else None)
        # เพลาและลิ่ม: วัดครบ 2 ทิศเมื่อไหร่ระบบตัดสินเอง ไม่ครบให้ใช้ผลที่ผู้ตรวจเลือก
        if self.shaft_key_m1 is not None and self.shaft_key_m2 is not None:
            fit = me_iso_fit(self.shaft_key_nominal, self.shaft_key_m1, self.shaft_key_m2, ME_SHAFT_KEY_FIT)
            if fit and fit['status']:
                self.shaft_key_result = fit['status']
        self.runout_result = me_worst_status(me_runout_status(getattr(self, f)) for f in ME_RUNOUT_FIELDS)
        for f in ME_ALIGN_FIELDS:
            setattr(self, f'{f}_result', me_alignment_status(getattr(self, f)))
        self.vib_result = me_worst_status(
            [me_vibration_status(getattr(self, f), self.motor_kw) for f in ME_VIB_FIELDS]
            + [me_temp_status(getattr(self, f)) for f in ME_TEMP_FIELDS])


# ===== Material Master — ตารางรหัสวัสดุกลาง (SAP Material ID) =====

class MaterialMaster(models.Model):
    """รหัสวัสดุ/อะไหล่จาก SAP — ให้ BOM, Inventory และเครื่องมือผูก FK เข้ามาใช้ร่วมกัน"""

    STATUS_CHOICES = [
        ('active', 'ใช้งาน'),
        ('inactive', 'เลิกใช้'),
    ]
    TYPE_CHOICES = [
        ('ZSP', 'ZSP อะไหล่'),
        ('ZOS', 'ZOS วัสดุอื่น'),
    ]
    SOURCE_CHOICES = [
        ('sap_import', 'นำเข้าจาก SAP (Excel)'),
        ('lamy_form', 'เพิ่มผ่านฟอร์ม LAMY'),
    ]

    material_id = models.CharField(max_length=20, unique=True, db_index=True, verbose_name="Material ID (SAP)")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='active', verbose_name="สถานะ")
    plant = models.CharField(max_length=10, default='1010', verbose_name="Plant")
    material_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='ZSP', verbose_name="ประเภท")
    uom = models.CharField(max_length=20, blank=True, verbose_name="หน่วยนับ")
    material_group = models.CharField(max_length=30, blank=True, verbose_name="Material Group")
    purchasing_group = models.CharField(max_length=30, blank=True, verbose_name="Purchasing Group")
    short_desc = models.CharField(max_length=100, verbose_name="ชื่อย่อ (Material Description)")
    po_text = models.TextField(blank=True, verbose_name="ชื่อเต็ม (PO Text)")
    sap_last_change = models.DateField(null=True, blank=True, verbose_name="SAP แก้ไขล่าสุด")
    source = models.CharField(max_length=15, choices=SOURCE_CHOICES, default='lamy_form', verbose_name="แหล่งที่มา")
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='materials_created', verbose_name="ผู้เพิ่ม")
    updated_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='materials_updated', verbose_name="ผู้แก้ไขล่าสุด")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Material Master"
        verbose_name_plural = "Material Master"
        ordering = ['material_id']

    def __str__(self):
        return f"{self.material_id} - {self.short_desc}"



# ===== Gear Trial Run — ใบตรวจเช็คและบันทึกผลการลองเครื่อง Gearbox & Gearmotor (FM-MM-GB-2026) =====

GEAR_TEMP_WARN = 75        # °C: เกินค่านี้ = เฝ้าระวัง
GEAR_TEMP_FAIL = 85        # °C: เกินค่านี้ = เกินเกณฑ์
GEAR_AMP_WARN_RATIO = 0.95  # สัดส่วนของ FLA: เกินค่านี้ = เฝ้าระวัง
GEAR_AMP_FAIL_RATIO = 1.0   # สัดส่วนของ FLA: เกินค่านี้ = เกินเกณฑ์
# Vibration (mm/s) แยกตามขนาดมอเตอร์ — ใช้กฎเดียวกับใบตรวจ ME (มอเตอร์ > 15 kW ใช้เกณฑ์ชุดใหญ่)
# เกินค่าแรก = เฝ้าระวัง, เกินค่าหลัง = เกินเกณฑ์; ไม่ทราบขนาดมอเตอร์ใช้เกณฑ์ตามใบต้นฉบับ (2.8 / 4.5)
GEAR_VIB_KW_CUTOFF = ME_VIB_LARGE_MOTOR_KW
GEAR_VIB_LIMITS_SMALL = ME_VIB_LIMITS_SMALL   # มอเตอร์ <= 15 kW: (1.8, 2.8)
GEAR_VIB_WARN = 2.8        # เกณฑ์ชุดใหญ่ (มอเตอร์ > 15 kW หรือไม่ทราบขนาด): เกินค่านี้ = เฝ้าระวัง
GEAR_VIB_FAIL = 4.5        # เกินค่านี้ = เกินเกณฑ์
GEAR_VIB_LIMITS_LARGE = (GEAR_VIB_WARN, GEAR_VIB_FAIL)
# มอเตอร์ > 300 kW: ISO 10816-3 กลุ่ม 1 (ฐานแข็ง) ขอบโซน B/C = 4.5 และ C/D = 7.1 mm/s RMS
GEAR_VIB_KW_CUTOFF_XL = 300
GEAR_VIB_LIMITS_XL = (4.5, 7.1)
# ปิดชุดที่สามไว้ก่อน (รอวิศวกร/Agent กำหนดขอบเขต): False = มอเตอร์ > 300 kW ใช้ชุดกลาง; เปิดกลับโดยตั้งเป็น True
GEAR_VIB_XL_ENABLED = False

# ช่วงค่าที่เป็นไปได้ทางกายภาพ (ตรวจตอนกรอกฟอร์ม กันพิมพ์ผิด ไม่ใช่เกณฑ์ผ่าน/ไม่ผ่านของเครื่อง)
GEAR_RANGE_TEMP_C = (-10, 200)
GEAR_RANGE_VOLT = (0, 1000)
GEAR_RANGE_VIB = (0, 100)
GEAR_RANGE_LOAD_PCT = (0, 150)
GEAR_AMP_MAX_FLA_MULTIPLE = 10  # กระแสเกินกี่เท่าของ FLA ถือว่าน่าจะพิมพ์ผิด

GEAR_EVAL_PASS, GEAR_EVAL_WARN, GEAR_EVAL_FAIL = 'pass', 'warn', 'fail'

GEAR_STATUS_TESTING, GEAR_STATUS_DONE = 'testing', 'done'
GEAR_STATUS_CHOICES = [(GEAR_STATUS_TESTING, 'กำลังทดสอบ'), (GEAR_STATUS_DONE, 'เสร็จสิ้น')]
GEAR_PURPOSE_CHOICES = [
    ('annual', 'การลองเครื่องประจำปี (Annual Trial Run)'), ('overhaul', 'ซ่อมบำรุงใหญ่ (Overhaul)'),
    ('new_install', 'ติดตั้งใหม่ (New Installation)'), ('parts_change', 'เปลี่ยนอะไหล่ (Part Replacement)'),
]
GEAR_PRE_STATUS_CHOICES = [('pass', 'ผ่าน'), ('fail', 'ไม่ผ่าน'), ('na', 'N/A')]
GEAR_RUN_STATUS_CHOICES = [('normal', 'ปกติ'), ('abnormal', 'ผิดปกติ')]
GEAR_RESULT_CHOICES = [
    ('approved', 'ผ่านเกณฑ์สมบูรณ์ (Approved for Operation)'),
    ('conditional', 'ผ่านแบบมีเงื่อนไข (Conditional Pass - ต้องเฝ้าระวัง/เก็บงาน)'),
    ('rejected', 'ไม่ผ่านเกณฑ์ (Rejected - ห้ามเดินเครื่อง ต้องแก้ไขใหม่)'),
]
GEAR_ROTATION_CHOICES = [
    ('ตามเข็มนาฬิกา (CW) - ตรงลูกศร', 'ตามเข็ม (CW) - ตรงลูกศร'),
    ('ทวนเข็มนาฬิกา (CCW) - ตรงลูกศร', 'ทวนเข็ม (CCW) - ตรงลูกศร'),
]

# รายการตรวจจากใบต้นฉบับ FM-MM-GB-2026: (ชื่อรายการ, เกณฑ์มาตรฐาน, ค่าเริ่มต้นของช่องผล "" = ว่าง)
GEAR_PRE_ITEMS = [
    ('ระดับและชนิดน้ำมันเกียร์', 'ระดับกึ่งกลาง Sight Glass / ตรงเบอร์', ''),
    ('การรั่วซึมของน้ำมันก่อนเดินเครื่อง (Static Leakage)',
     'ไม่มีรอยรั่วซึมตามซีลเพลา, รอยต่อเสื้อเกียร์, ปลั๊กถ่าย และตาแมว', 'แห้งสนิท ไม่พบรอยซึม'),
    ('จุกอุดระบายอากาศ (Breather Plug)',
     'ถอดจุกอุดพลาสติก / รูระบายอากาศไม่ตัน (*ห้ามลืมเด็ดขาด*)', 'ถอดจุกอุดแล้ว / รูระบายสะอาด'),
    ('ค่าความร่วมศูนย์เพลา (Input Alignment: Motor-Gear)', 'Offset ≤ 0.05 mm, Angular ≤ 0.04/100mm', ''),
    ('ค่าความร่วมศูนย์เพลา (Output Alignment: Gear-Driven)', 'Offset ≤ 0.05 mm, Angular ≤ 0.04/100mm', ''),
    ('การหมุนเพลาด้วยมือ (Manual Turn)', 'หมุนคล่องตัว ไม่สะดุด ไม่มีเสียงขบผิดปกติ', ''),
    ('ทิศทางการหมุน (Bump Test - ปลดคัปปลิ้ง)', 'หมุนตรงตามลูกศรหน้าเครื่อง / ชุด Backstop', ''),
    ('การ์ดครอบคัปปลิ้งและความปลอดภัยรอบพื้นที่', 'ติดตั้งแน่นหนา / เก็บเครื่องมือออกจากจุดหมุน',
     'ติดตั้งการ์ดเรียบร้อย พื้นที่ปลอดภัย'),
]
GEAR_POST_ITEMS = [
    ('การรั่วซึมของน้ำมันหลังเดินเครื่อง (Oil Leakage)',
     'ไม่มีรอยรั่วซึมตาม Oil Seal, รอยต่อเสื้อเกียร์, จุดต่อท่อ', 'แห้งสนิท ไม่พบรอยรั่วซึม'),
    ('เศษโลหะที่ปลั๊กแม่เหล็ก (Magnetic Plug)', 'ไม่มีเศษโลหะชิ้นใหญ่หรือเกล็ดโลหะหลุดร่อน',
     'ปกติ (ไม่พบเศษโลหะผิดปกติ)'),
    ('การกวดขันโบลท์ซ้ำ (Hot/Post-Run Re-Torque)', 'โบลท์ฐานเครื่องและคัปปลิ้งแน่นครบทุกตัวหลังเครื่องเย็นตัว',
     'ทวนความแน่นครบทุกจุดแล้ว'),
]
GEAR_ROTATION_ITEM_NO = 7  # ข้อ 2.7 เลือกทิศทาง CW/CCW แทนการพิมพ์ข้อความ

# ช่วงเวลาลองเดิน: (prefix, ป้าย, เป็นช่วงมีโหลดหรือไม่)
GEAR_RUN_PHASES = [
    ('nl_0m', 'No-Load 0 นาที', False), ('nl_15m', 'No-Load 15 นาที', False), ('nl_30m', 'No-Load 30 นาที', False),
    ('ld_15m', 'Load 15 นาที', True), ('ld_30m', 'Load 30 นาที', True),
]
GEAR_RUN_TEMP_KEYS = [('m_de', 'มอเตอร์ DE'), ('m_nde', 'มอเตอร์ NDE'), ('gb_in', 'เกียร์ Input'),
                      ('gb_int', 'เกียร์ Intermediate'), ('gb_out', 'เกียร์ Output'), ('sump', 'Oil Sump')]
GEAR_VIB_POINTS = [('m_nde', 'มอเตอร์ NDE'), ('m_de', 'มอเตอร์ DE'), ('gb_in', 'เกียร์ Input'),
                   ('gb_int', 'เกียร์ Intermediate'), ('gb_out', 'เกียร์ Output')]
GEAR_VIB_FIELDS = [f'vib_{p}_{ax}' for p, _ in GEAR_VIB_POINTS for ax in 'vha']
GEAR_SUMP_FIELDS = [f'{ph}_sump' for ph, _, _ in GEAR_RUN_PHASES]


def gear_eval_temp(value):
    """ประเมินอุณหภูมิ (°C): pass/warn/fail, ว่างคืน None"""
    v = _me_num(value)
    if v is None:
        return None
    if v > GEAR_TEMP_FAIL:
        return GEAR_EVAL_FAIL
    return GEAR_EVAL_WARN if v > GEAR_TEMP_WARN else GEAR_EVAL_PASS


def gear_eval_amp(value, fla):
    """ประเมินกระแสเทียบ FLA; ไม่มีค่ากระแสหรือ FLA (หรือ FLA <= 0) คืน None"""
    v, f = _me_num(value), _me_num(fla)
    if v is None or f is None or f <= 0:
        return None
    if v > f * GEAR_AMP_FAIL_RATIO:
        return GEAR_EVAL_FAIL
    return GEAR_EVAL_WARN if v > f * GEAR_AMP_WARN_RATIO else GEAR_EVAL_PASS


def gear_vib_limits(motor_kw):
    """(warn, fail) ของ vibration ตามกำลังมอเตอร์: <= 15 kW ชุดเล็ก, 15-300 kW ชุดใหญ่, > 300 kW ชุดใหญ่มาก (เมื่อ GEAR_VIB_XL_ENABLED; ปิดอยู่ใช้ชุดใหญ่);
    ไม่ทราบขนาด = ชุดใหญ่ตามใบต้นฉบับ"""
    kw = _me_num(motor_kw)
    if kw is None:
        return GEAR_VIB_LIMITS_LARGE
    if kw <= GEAR_VIB_KW_CUTOFF:
        return GEAR_VIB_LIMITS_SMALL
    if GEAR_VIB_XL_ENABLED and kw > GEAR_VIB_KW_CUTOFF_XL:
        return GEAR_VIB_LIMITS_XL
    return GEAR_VIB_LIMITS_LARGE


def gear_eval_vib(*values, motor_kw=None):
    """ประเมิน vibration (mm/s) จากค่าสูงสุดของ V/H/A ที่กรอก เทียบเกณฑ์ตามขนาดมอเตอร์; ไม่มีค่าเลยคืน None"""
    nums = [n for n in (_me_num(v) for v in values) if n is not None]
    if not nums:
        return None
    warn, fail = gear_vib_limits(motor_kw)
    top = max(nums)
    if top > fail:
        return GEAR_EVAL_FAIL
    return GEAR_EVAL_WARN if top > warn else GEAR_EVAL_PASS


def _gear_dec2(label):
    return models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, verbose_name=label)


def _gear_char(label, length=100):
    return models.CharField(max_length=length, null=True, blank=True, verbose_name=label)


def _gear_choice(label, choices, length=20):
    return models.CharField(max_length=length, choices=choices, null=True, blank=True, verbose_name=label)


class GearTrialRun(models.Model):
    # --- ส่วน 1: ข้อมูลทั่วไป — สเปคเป็น snapshot ณ วันทดสอบ แก้ได้โดยไม่กระทบทะเบียนเครื่องจักร ---
    equipment = models.ForeignKey(Equipment, on_delete=models.PROTECT, related_name='gear_trial_runs', verbose_name='เครื่องจักร')
    department = _gear_char('แผนก', 255)
    test_date = models.DateField(default=timezone.localdate, verbose_name='วันที่ทดสอบ')
    purpose = _gear_choice('วัตถุประสงค์', GEAR_PURPOSE_CHOICES)
    work_order_no = _gear_char('เลขที่ใบสั่งงาน (WO)', 50)
    status = models.CharField(max_length=20, choices=GEAR_STATUS_CHOICES, default=GEAR_STATUS_TESTING, verbose_name='สถานะใบ')
    ambient_temp = _gear_dec2('อุณหภูมิแวดล้อม (°C)')

    # --- เนมเพลท (snapshot) ---
    gb_brand = _gear_char('เกียร์ ยี่ห้อ')
    gb_model = _gear_char('เกียร์ รุ่น')
    gb_ratio = _gear_char('อัตราทด', 50)
    gb_oil_type = _gear_char('น้ำมันเกียร์ ชนิด')
    gb_oil_volume = _gear_char('น้ำมันเกียร์ ปริมาตร', 50)
    motor_kw = _gear_dec2('มอเตอร์ (kW)')
    motor_rpm = _gear_dec2('มอเตอร์ รอบ (rpm)')
    motor_fla = _gear_dec2('มอเตอร์ FLA (A)')
    motor_voltage = _gear_dec2('แรงดันมอเตอร์ (V)')


    # --- ส่วน 2: ตรวจก่อนเดินเครื่อง (8 ข้อ) ---
    pre_2_1_value = _gear_char('ก่อนเดิน ข้อ 2.1 ค่า/ผลตรวจ', 255)
    pre_2_1_status = _gear_choice('ก่อนเดิน ข้อ 2.1', GEAR_PRE_STATUS_CHOICES)
    pre_2_2_value = _gear_char('ก่อนเดิน ข้อ 2.2 ค่า/ผลตรวจ', 255)
    pre_2_2_status = _gear_choice('ก่อนเดิน ข้อ 2.2', GEAR_PRE_STATUS_CHOICES)
    pre_2_3_value = _gear_char('ก่อนเดิน ข้อ 2.3 ค่า/ผลตรวจ', 255)
    pre_2_3_status = _gear_choice('ก่อนเดิน ข้อ 2.3', GEAR_PRE_STATUS_CHOICES)
    pre_2_4_value = _gear_char('ก่อนเดิน ข้อ 2.4 ค่า/ผลตรวจ', 255)
    pre_2_4_status = _gear_choice('ก่อนเดิน ข้อ 2.4', GEAR_PRE_STATUS_CHOICES)
    pre_2_5_value = _gear_char('ก่อนเดิน ข้อ 2.5 ค่า/ผลตรวจ', 255)
    pre_2_5_status = _gear_choice('ก่อนเดิน ข้อ 2.5', GEAR_PRE_STATUS_CHOICES)
    pre_2_6_value = _gear_char('ก่อนเดิน ข้อ 2.6 ค่า/ผลตรวจ', 255)
    pre_2_6_status = _gear_choice('ก่อนเดิน ข้อ 2.6', GEAR_PRE_STATUS_CHOICES)
    pre_2_7_value = _gear_char('ก่อนเดิน ข้อ 2.7 ค่า/ผลตรวจ', 255)
    pre_2_7_status = _gear_choice('ก่อนเดิน ข้อ 2.7', GEAR_PRE_STATUS_CHOICES)
    pre_2_8_value = _gear_char('ก่อนเดิน ข้อ 2.8 ค่า/ผลตรวจ', 255)
    pre_2_8_status = _gear_choice('ก่อนเดิน ข้อ 2.8', GEAR_PRE_STATUS_CHOICES)

    # --- ส่วน 3.1: ลองเดิน No-Load / Load ---
    nl_0m_volt = _gear_dec2('No-Load 0 นาที แรงดัน (V)')
    nl_0m_amp = _gear_dec2('No-Load 0 นาที กระแส (A)')
    nl_0m_m_de = _gear_dec2('No-Load 0 นาที มอเตอร์ DE (°C)')
    nl_0m_m_nde = _gear_dec2('No-Load 0 นาที มอเตอร์ NDE (°C)')
    nl_0m_gb_in = _gear_dec2('No-Load 0 นาที เกียร์ Input (°C)')
    nl_0m_gb_int = _gear_dec2('No-Load 0 นาที เกียร์ Intermediate (°C)')
    nl_0m_gb_out = _gear_dec2('No-Load 0 นาที เกียร์ Output (°C)')
    nl_0m_sump = _gear_dec2('No-Load 0 นาที Oil Sump (°C)')
    nl_0m_status = _gear_choice('No-Load 0 นาที ผล', GEAR_RUN_STATUS_CHOICES)
    nl_15m_volt = _gear_dec2('No-Load 15 นาที แรงดัน (V)')
    nl_15m_amp = _gear_dec2('No-Load 15 นาที กระแส (A)')
    nl_15m_m_de = _gear_dec2('No-Load 15 นาที มอเตอร์ DE (°C)')
    nl_15m_m_nde = _gear_dec2('No-Load 15 นาที มอเตอร์ NDE (°C)')
    nl_15m_gb_in = _gear_dec2('No-Load 15 นาที เกียร์ Input (°C)')
    nl_15m_gb_int = _gear_dec2('No-Load 15 นาที เกียร์ Intermediate (°C)')
    nl_15m_gb_out = _gear_dec2('No-Load 15 นาที เกียร์ Output (°C)')
    nl_15m_sump = _gear_dec2('No-Load 15 นาที Oil Sump (°C)')
    nl_15m_status = _gear_choice('No-Load 15 นาที ผล', GEAR_RUN_STATUS_CHOICES)
    nl_30m_volt = _gear_dec2('No-Load 30 นาที แรงดัน (V)')
    nl_30m_amp = _gear_dec2('No-Load 30 นาที กระแส (A)')
    nl_30m_m_de = _gear_dec2('No-Load 30 นาที มอเตอร์ DE (°C)')
    nl_30m_m_nde = _gear_dec2('No-Load 30 นาที มอเตอร์ NDE (°C)')
    nl_30m_gb_in = _gear_dec2('No-Load 30 นาที เกียร์ Input (°C)')
    nl_30m_gb_int = _gear_dec2('No-Load 30 นาที เกียร์ Intermediate (°C)')
    nl_30m_gb_out = _gear_dec2('No-Load 30 นาที เกียร์ Output (°C)')
    nl_30m_sump = _gear_dec2('No-Load 30 นาที Oil Sump (°C)')
    nl_30m_status = _gear_choice('No-Load 30 นาที ผล', GEAR_RUN_STATUS_CHOICES)
    ld_15m_volt = _gear_dec2('Load 15 นาที แรงดัน (V)')
    ld_15m_amp = _gear_dec2('Load 15 นาที กระแส (A)')
    ld_15m_m_de = _gear_dec2('Load 15 นาที มอเตอร์ DE (°C)')
    ld_15m_m_nde = _gear_dec2('Load 15 นาที มอเตอร์ NDE (°C)')
    ld_15m_gb_in = _gear_dec2('Load 15 นาที เกียร์ Input (°C)')
    ld_15m_gb_int = _gear_dec2('Load 15 นาที เกียร์ Intermediate (°C)')
    ld_15m_gb_out = _gear_dec2('Load 15 นาที เกียร์ Output (°C)')
    ld_15m_sump = _gear_dec2('Load 15 นาที Oil Sump (°C)')
    ld_15m_pct = _gear_dec2('Load 15 นาที โหลด (%)')
    ld_15m_status = _gear_choice('Load 15 นาที ผล', GEAR_RUN_STATUS_CHOICES)
    ld_30m_volt = _gear_dec2('Load 30 นาที แรงดัน (V)')
    ld_30m_amp = _gear_dec2('Load 30 นาที กระแส (A)')
    ld_30m_m_de = _gear_dec2('Load 30 นาที มอเตอร์ DE (°C)')
    ld_30m_m_nde = _gear_dec2('Load 30 นาที มอเตอร์ NDE (°C)')
    ld_30m_gb_in = _gear_dec2('Load 30 นาที เกียร์ Input (°C)')
    ld_30m_gb_int = _gear_dec2('Load 30 นาที เกียร์ Intermediate (°C)')
    ld_30m_gb_out = _gear_dec2('Load 30 นาที เกียร์ Output (°C)')
    ld_30m_sump = _gear_dec2('Load 30 นาที Oil Sump (°C)')
    ld_30m_pct = _gear_dec2('Load 30 นาที โหลด (%)')
    ld_30m_status = _gear_choice('Load 30 นาที ผล', GEAR_RUN_STATUS_CHOICES)

    # --- ส่วน 3.2: Vibration (mm/s) ---
    vib_m_nde_v = _gear_dec2('Vibration มอเตอร์ NDE V (mm/s)')
    vib_m_nde_h = _gear_dec2('Vibration มอเตอร์ NDE H (mm/s)')
    vib_m_nde_a = _gear_dec2('Vibration มอเตอร์ NDE A (mm/s)')
    vib_m_nde_ge = _gear_char('Vibration มอเตอร์ NDE gE', 50)
    vib_m_de_v = _gear_dec2('Vibration มอเตอร์ DE V (mm/s)')
    vib_m_de_h = _gear_dec2('Vibration มอเตอร์ DE H (mm/s)')
    vib_m_de_a = _gear_dec2('Vibration มอเตอร์ DE A (mm/s)')
    vib_m_de_ge = _gear_char('Vibration มอเตอร์ DE gE', 50)
    vib_gb_in_v = _gear_dec2('Vibration เกียร์ Input V (mm/s)')
    vib_gb_in_h = _gear_dec2('Vibration เกียร์ Input H (mm/s)')
    vib_gb_in_a = _gear_dec2('Vibration เกียร์ Input A (mm/s)')
    vib_gb_in_ge = _gear_char('Vibration เกียร์ Input gE', 50)
    vib_gb_int_v = _gear_dec2('Vibration เกียร์ Intermediate V (mm/s)')
    vib_gb_int_h = _gear_dec2('Vibration เกียร์ Intermediate H (mm/s)')
    vib_gb_int_a = _gear_dec2('Vibration เกียร์ Intermediate A (mm/s)')
    vib_gb_int_ge = _gear_char('Vibration เกียร์ Intermediate gE', 50)
    vib_gb_out_v = _gear_dec2('Vibration เกียร์ Output V (mm/s)')
    vib_gb_out_h = _gear_dec2('Vibration เกียร์ Output H (mm/s)')
    vib_gb_out_a = _gear_dec2('Vibration เกียร์ Output A (mm/s)')
    vib_gb_out_ge = _gear_char('Vibration เกียร์ Output gE', 50)

    # --- ส่วน 4: ตรวจหลังหยุดเครื่อง (3 ข้อ) ---
    post_4_1_value = _gear_char('หลังหยุด ข้อ 4.1 ค่า/ผลตรวจ', 255)
    post_4_1_status = _gear_choice('หลังหยุด ข้อ 4.1', GEAR_PRE_STATUS_CHOICES)
    post_4_2_value = _gear_char('หลังหยุด ข้อ 4.2 ค่า/ผลตรวจ', 255)
    post_4_2_status = _gear_choice('หลังหยุด ข้อ 4.2', GEAR_PRE_STATUS_CHOICES)
    post_4_3_value = _gear_char('หลังหยุด ข้อ 4.3 ค่า/ผลตรวจ', 255)
    post_4_3_status = _gear_choice('หลังหยุด ข้อ 4.3', GEAR_PRE_STATUS_CHOICES)

    # --- ส่วน 5: สรุปผล ---
    final_result = _gear_choice('ผลสรุป', GEAR_RESULT_CHOICES)
    next_oil_change_date = models.DateField(null=True, blank=True, verbose_name='กำหนดเปลี่ยนน้ำมันครั้งถัดไป')
    remarks = models.TextField(null=True, blank=True, verbose_name='หมายเหตุ')
    tester_name = _gear_char('ผู้ทดสอบ')
    inspector_name = _gear_char('ผู้ตรวจสอบ')
    approver_name = _gear_char('ผู้อนุมัติ')

    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='gear_trial_runs_created', verbose_name='ผู้สร้าง')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'ใบตรวจสอบ Gear Box'
        verbose_name_plural = 'ใบตรวจสอบ Gear Box'
        ordering = ['-test_date', '-id']

    def __str__(self):
        return f'GT-{self.pk} {self.equipment_id} ({self.test_date})'

    def max_vibration(self):
        """ค่า vibration สูงสุดจากทุกจุด/แกน (mm/s) หรือ None"""
        nums = [n for n in (_me_num(getattr(self, f)) for f in GEAR_VIB_FIELDS) if n is not None]
        return max(nums) if nums else None

    def max_sump_temp(self):
        """อุณหภูมิ Oil Sump สูงสุดจากทุกช่วงเวลา (°C) หรือ None"""
        nums = [n for n in (_me_num(getattr(self, f)) for f in GEAR_SUMP_FIELDS) if n is not None]
        return max(nums) if nums else None


# ==========================================
# 10. Tractor Module — แทรกเตอร์ดันเชื้อเพลิง
# ==========================================

TRACTOR_SHIFT_CHOICES = [
    ('day', 'กะเช้า (06:00-18:00 น.)'),
    ('night', 'กะดึก (18:00-06:00 น.)'),
]
TRACTOR_REFUEL_PERIOD_CHOICES = [
    ('morning', 'เช้า'),
    ('evening', 'เย็น'),
]
TRACTOR_READY_CHOICES = [
    (True, 'พร้อม'),
    (False, 'ไม่พร้อม'),
]
# บันทึกที่ผู้ใช้ภายนอกแก้ไขของตัวเองได้ภายในเวลานี้หลังบันทึก
TRACTOR_EDIT_WINDOW_HOURS = 24


class TractorUnit(models.Model):
    """ทะเบียนแทรกเตอร์ (เบอร์ 1-13) — เพิ่ม/ปิดคันได้ที่ Django Admin"""
    number = models.PositiveIntegerField(unique=True, verbose_name="หมายเลขเครื่องจักร (เบอร์)")
    contractor = models.CharField(max_length=100, null=True, blank=True, verbose_name="ผู้รับเหมา")
    is_active = models.BooleanField(default=True, verbose_name="ใช้งานอยู่")

    class Meta:
        verbose_name = "แทรกเตอร์"
        verbose_name_plural = "แทรกเตอร์"
        ordering = ['number']

    def __str__(self):
        return f"เบอร์ {self.number}"


class _TractorLogBase(models.Model):
    """ฟิลด์ร่วมของบันทึกแทรกเตอร์ทุกประเภท
       date = วันที่เริ่มกะ (กะดึกที่ข้ามเที่ยงคืนยังนับเป็นวันที่เริ่มกะ ไม่ใช่วันที่ปฏิทินของเวลา)"""
    date = models.DateField(verbose_name="วันที่")
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='%(class)s_created', verbose_name="ผู้บันทึก")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ['-date', '-id']


class TractorWorkStart(_TractorLogBase):
    """เริ่มทำงาน"""
    unit = models.ForeignKey(TractorUnit, on_delete=models.PROTECT, related_name='work_starts', verbose_name="หมายเลขเครื่องจักร")
    driver_name = models.CharField(max_length=100, verbose_name="ชื่อจริงพนักงานขับรถ")
    start_time = models.TimeField(verbose_name="เวลาเริ่มทำงาน")
    shift = models.CharField(max_length=10, choices=TRACTOR_SHIFT_CHOICES, verbose_name="กะทำงาน")
    start_meter = models.DecimalField(max_digits=10, decimal_places=1, null=True, blank=True, verbose_name="มิเตอร์ตอนเริ่มทำงาน")

    class Meta(_TractorLogBase.Meta):
        verbose_name = "เริ่มทำงาน"
        verbose_name_plural = "เริ่มทำงาน"

    def __str__(self):
        return f"เริ่มงาน {self.unit} {self.date}"


class TractorWorkEnd(_TractorLogBase):
    """เลิกทำงาน (ชั่วโมงสุทธิ = ชั่วโมงจากมิเตอร์รถ - ชั่วโมงบำรุงรักษา)"""
    unit = models.ForeignKey(TractorUnit, on_delete=models.PROTECT, related_name='work_ends', verbose_name="หมายเลขเครื่องจักร")
    driver_name = models.CharField(max_length=100, verbose_name="ชื่อจริงพนักงานขับรถ")
    end_time = models.TimeField(verbose_name="เวลาเลิกทำงาน")
    shift = models.CharField(max_length=10, choices=TRACTOR_SHIFT_CHOICES, verbose_name="กะทำงาน")
    end_meter = models.DecimalField(max_digits=10, decimal_places=1, null=True, blank=True, verbose_name="มิเตอร์ตอนเลิกทำงาน")
    engine_hours = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, verbose_name="ชั่วโมงทำงาน จากมิเตอร์รถ")
    maintenance_hours = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, verbose_name="ชั่วโมงบำรุงรักษา")
    net_hours = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, verbose_name="ชั่วโมงทำงาน (หลังหักชั่วโมงบำรุงรักษา)")

    class Meta(_TractorLogBase.Meta):
        verbose_name = "เลิกทำงาน"
        verbose_name_plural = "เลิกทำงาน"

    def __str__(self):
        return f"เลิกงาน {self.unit} {self.date}"


class TractorShiftSwap(_TractorLogBase):
    """ขึ้นสลับทำงาน (เปลี่ยนรถที่ทำงาน)"""
    unit = models.ForeignKey(TractorUnit, on_delete=models.PROTECT, related_name='swaps_in', verbose_name="หมายเลขเครื่องจักรคันใหม่")
    replaced_unit = models.ForeignKey(TractorUnit, on_delete=models.PROTECT, related_name='swaps_out', verbose_name="หมายเลขเครื่องจักรคันที่ไปแทน")
    driver_name = models.CharField(max_length=100, verbose_name="ชื่อจริงพนักงานขับรถ")
    shift = models.CharField(max_length=10, choices=TRACTOR_SHIFT_CHOICES, verbose_name="กะทำงาน")
    swap_time = models.TimeField(verbose_name="เวลาที่ขึ้นไปแทน")

    class Meta(_TractorLogBase.Meta):
        verbose_name = "ขึ้นสลับทำงาน"
        verbose_name_plural = "ขึ้นสลับทำงาน"

    def __str__(self):
        return f"สลับ {self.unit} แทน {self.replaced_unit} {self.date}"


class TractorRefuel(_TractorLogBase):
    """เติมน้ำมัน"""
    unit = models.ForeignKey(TractorUnit, on_delete=models.PROTECT, related_name='refuels', verbose_name="หมายเลขเครื่องจักร")
    time = models.TimeField(verbose_name="เวลา")
    fueler_name = models.CharField(max_length=100, verbose_name="ชื่อพนักงานเติมน้ำมัน")
    period = models.CharField(max_length=10, choices=TRACTOR_REFUEL_PERIOD_CHOICES, verbose_name="เติมน้ำมันตอน")
    liters = models.DecimalField(max_digits=8, decimal_places=2, verbose_name="จำนวนลิตร เติมน้ำมัน")

    class Meta(_TractorLogBase.Meta):
        verbose_name = "เติมน้ำมัน"
        verbose_name_plural = "เติมน้ำมัน"

    def __str__(self):
        return f"เติมน้ำมัน {self.unit} {self.liters} ลิตร {self.date}"


# เช็กลิสต์ทำความสะอาด (ข้อ 34-40 ของฟอร์มเดิม): (ชื่อฟิลด์, คำอธิบาย)
TRACTOR_CLEANING_CHECKS = [
    ('clean_under_engine', 'เป่าฝุ่นกากอ้อย ใต้ท้องห้องเครื่อง'),
    ('clean_battery_bay', 'เป่าฝุ่นกากอ้อย ห้องเครื่อง ช่องเก็บแบตเตอรี่'),
    ('clean_hydraulic', 'เป่าฝุ่นกากอ้อย ใต้หัวเก่งและซอกถังไฮดรอลิค'),
    ('clean_radiator', 'เป่าฝุ่นกากอ้อย แผงหม้อน้ำ ห้องเครื่อง'),
    ('clean_air_filter', 'เป่าฝุ่นกากอ้อย ห้องกรองอากาศ ใส้กรองอากาศชั้นนอก'),
    ('clean_turbo_exhaust', 'เป่าฝุ่นกากอ้อย ท่อไอเสีย เทอร์โบชาร์จเจอร์'),
    ('under_plate_locked', 'แผ่นปิดใต้ท้องรถ ปิดแล้ว ล็อกแล้ว'),
]


class TractorCleaning(_TractorLogBase):
    """ทำความสะอาดและเช็คความพร้อมเครื่องจักร"""
    unit = models.ForeignKey(TractorUnit, on_delete=models.PROTECT, related_name='cleanings', verbose_name="หมายเลขเครื่องจักร")
    driver_name = models.CharField(max_length=100, verbose_name="ชื่อจริงพนักงานขับรถ")
    time = models.TimeField(verbose_name="เวลาที่ขับรถลงมา")
    shift = models.CharField(max_length=10, choices=TRACTOR_SHIFT_CHOICES, verbose_name="กะทำงาน")
    clean_under_engine = models.BooleanField(default=False, verbose_name=TRACTOR_CLEANING_CHECKS[0][1])
    clean_battery_bay = models.BooleanField(default=False, verbose_name=TRACTOR_CLEANING_CHECKS[1][1])
    clean_hydraulic = models.BooleanField(default=False, verbose_name=TRACTOR_CLEANING_CHECKS[2][1])
    clean_radiator = models.BooleanField(default=False, verbose_name=TRACTOR_CLEANING_CHECKS[3][1])
    clean_air_filter = models.BooleanField(default=False, verbose_name=TRACTOR_CLEANING_CHECKS[4][1])
    clean_turbo_exhaust = models.BooleanField(default=False, verbose_name=TRACTOR_CLEANING_CHECKS[5][1])
    under_plate_locked = models.BooleanField(default=False, verbose_name=TRACTOR_CLEANING_CHECKS[6][1])
    is_ready = models.BooleanField(choices=TRACTOR_READY_CHOICES, verbose_name="เครื่องจักรพร้อมทำงาน")
    return_time = models.TimeField(null=True, blank=True, verbose_name="เวลาที่รถขึ้นกลับไปทำงานคืน")
    notes = models.TextField(max_length=500, null=True, blank=True, verbose_name="หมายเหตุ")

    class Meta(_TractorLogBase.Meta):
        verbose_name = "ทำความสะอาดและเช็คความพร้อม"
        verbose_name_plural = "ทำความสะอาดและเช็คความพร้อม"

    def __str__(self):
        return f"ทำความสะอาด {self.unit} {self.date}"

    def checks_done(self):
        return sum(1 for f, _ in TRACTOR_CLEANING_CHECKS if getattr(self, f))
