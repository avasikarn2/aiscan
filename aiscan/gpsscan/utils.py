# gpsscan/utils.py
from datetime import datetime, timedelta
from django.utils import timezone

from gpsscan.models import Profile, OfficeWorkPolicy, EmployeeWorkSchedule, HolidayWorkSchedule

from math import radians, cos, sin, sqrt, atan2

def haversine(lat1, lon1, lat2, lon2):
    R = 6371  # รัศมีโลก (km)
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c
 
LATE_GRACE_MINUTES = 15

# ฟังชันนี้ ตรวจสอบ ontime or late ใน view scn_qr and web check in
def get_punctuality_status(user, att_time):
    """
    คำนวณ On Time / Late สำหรับ Check In
    ใช้กฎ 15 นาทีเหมือนกันทุก Role
    """

    profile = Profile.objects.select_related(
        'department_name'
    ).filter(user=user).first()

    if not profile:
        return None

    local_att_time = timezone.localtime(att_time)
    work_date = local_att_time.date()

    work_start = None

    # ==================================
    # 1. Shift Worker
    # ==================================
    if profile.role == 'shiftworker':

        schedule = EmployeeWorkSchedule.objects.filter(
            profile=profile,
            work_date=work_date
        ).first()

        if not schedule or schedule.day_type != 'working':
            return None

        work_start = schedule.start_time

    # ==================================
    # 2. User / Staff
    # ==================================
    elif profile.role in ('user', 'staff', 'patrol', 'director'):

        holiday_schedule = HolidayWorkSchedule.objects.filter(
            profile=profile,
            work_date=work_date
        ).first()

        if holiday_schedule:

            if holiday_schedule.day_type != 'working':
                return None

            work_start = holiday_schedule.start_time

        else:

            if not profile.department_name_id:
                return None

            policy = OfficeWorkPolicy.objects.filter(
                department_id=profile.department_name_id,
                is_active=True
            ).first()

            if not policy:
                return None

            work_start = policy.start_time

    else:
        return None

    if not work_start:
        return None

    # ==================================
    # 3. คำนวณเวลาสิ้นสุดช่วงผ่อนผัน
    # ==================================

    tz = timezone.get_current_timezone()

    work_start_datetime = timezone.make_aware(
        datetime.combine(work_date, work_start),
        tz
    )

    late_deadline = work_start_datetime + timedelta(
        minutes=LATE_GRACE_MINUTES
    )

    if local_att_time > late_deadline:
        return 'late'

    return 'on_time'