import base64
import os
import json
import telegram
from io import BytesIO
import calendar
from datetime import datetime, time, timedelta, date
import bcrypt
from PIL import Image
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.core.files.storage import FileSystemStorage
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.utils import timezone
now = timezone.now()
from django.views.decorators.http import require_POST, require_GET

from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils.timezone import localtime, now

from django.contrib.auth.models import User
from gpsscan.models import Attendance, Profile, Location, Office, Department

from gpsscan.forms import  SignUpForm
from gpsscan.utils import haversine  # import ที่เราเขียน
from django.db.models import Count, Q

from django.db import transaction

from datetime import date, datetime, time, timedelta

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.views.decorators.http import require_http_methods

from gpsscan.models import EmployeeWorkSchedule
from gpsscan.utils import get_punctuality_status

from django.db import transaction
from gpsscan.telegram_notify import notify_checkin_attendance

    
@csrf_protect
def main_view(request):
     
    return render(request, 'main.html')

@csrf_protect
def signup_view(request):

    departments = Department.objects.filter(
        is_active=True
    ).order_by('name')

    if request.method == 'POST':

        username = request.POST.get('username', '').strip()
        password = request.POST.get('password')
        email = request.POST.get('email', '').strip()
        your_name = request.POST.get('your_name', '').strip()
        user_code = request.POST.get('user_code', '').strip()
        department_id = request.POST.get('department_name')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already exists.')
            return redirect('signup')

        department = Department.objects.filter(
            pk=department_id,
            is_active=True
        ).first()

        if not department:
            messages.error(request, 'Please select a valid department.')
            return redirect('signup')

        try:
            with transaction.atomic():

                user = User.objects.create_user(
                    username=username,
                    password=password,
                    email=email
                )

                Profile.objects.create(
                    user=user,
                    your_name=your_name,
                    user_code=user_code,
                    department_name=department,
                    role='user'
                )

            messages.success(request, 'Registration successful.')
            return redirect('login')

        except Exception as e:
            messages.error(request, str(e))

    return render(request, 'signup.html', {
        'departments': departments
    })
  
@csrf_protect
def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            login(request, user)
            messages.success(request, f'🎉 ยินดีต้อนรับ {user.username}')
            return redirect('dashboard')
        
        else:
            messages.error(request, "Invalid login credentials")
            return redirect('login')

    return render(request, 'login.html')
    
@csrf_protect
def staff_login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)

        if user is not None:
            if user.profile.role in ['staff', 'admin', 'director']:  # ✅ login ได้เฉพาะ staff หรือ admin
                login(request, user)
                messages.success(request, 'Staff login successful 🎉')
                return redirect('staff_dashboard')
            else:
                messages.error(request, 'You are not authorized to access staff area ❌')
                return redirect('main')  # ไปหน้า main.html
        else:
            messages.error(request, 'Invalid username or password ❌')
            return redirect('staff_login')  # ไปหน้า staff_lgoin.html

    return render(request, 'staff_login.html')
    
@csrf_protect
def staff_dashboard_view(request):
     
    return render(request, 'staff_dashboard.html')
    
    
@csrf_protect
def dashboard_view(request):
     
    return render(request, 'dashboard.html')
    
@login_required
@require_http_methods(["GET", "POST"])
def user_leave_request(request):

    if request.method == "POST":
        leave_type = request.POST.get("leave_type", "").strip()
        start_date = request.POST.get("start_date")
        end_date = request.POST.get("end_date")
        reason = request.POST.get("reason", "").strip()
        extra_note = request.POST.get("extra_note", "").strip()

        if not all([leave_type, start_date, end_date, reason]):
            messages.error(request, "กรุณากรอกข้อมูลให้ครบถ้วน")
            return redirect("user_leave_request")

        try:
            start = date.fromisoformat(start_date)
            end = date.fromisoformat(end_date)
        except ValueError:
            messages.error(request, "รูปแบบวันที่ไม่ถูกต้อง")
            return redirect("user_leave_request")

        if end < start:
            messages.error(request, "วันที่สิ้นสุดต้องไม่ก่อนวันที่เริ่มลา")
            return redirect("user_leave_request")

        note = (
            f"ประเภทการลา: {leave_type}\n"
            f"วันที่เริ่มลา: {start_date}\n"
            f"วันที่สิ้นสุด: {end_date}\n"
            f"เหตุผล: {reason}\n"
            f"รายละเอียดเพิ่มเติม: {extra_note}"
        )

        Attendance.objects.create(
            user=request.user,
            status="leave",
            method="manual",
            note=note,
            att_time=timezone.now()
        )

        messages.success(request, "ส่งคำขอลาเรียบร้อยแล้ว")
        return redirect("user_leave_request")

    leave_history = Attendance.objects.filter(
        user=request.user,
        status="leave"
    ).order_by("-att_time")

    return render(request, "user_leave_request.html", {
        "leave_history": leave_history,
        "today": timezone.localdate().isoformat()
    })

  
@csrf_protect
def checkin(request):
     
    return render(request, 'checkin.html') 

@csrf_exempt
def checkin_location(request):

    if not request.user.is_authenticated:
        return JsonResponse({
            'status': 'error',
            'error': 'User not authenticated'
        }, status=401)

    if request.method != 'POST':
        return JsonResponse({
            'status': 'error',
            'error': 'Invalid method'
        }, status=405)

    # ==================================
    # 1. รับข้อมูล GPS
    # ==================================

    try:
        data = json.loads(request.body)

        user_lat = float(data.get('latitude'))
        user_lon = float(data.get('longitude'))

        if not (
            -90 <= user_lat <= 90
            and -180 <= user_lon <= 180
        ):
            raise ValueError("Invalid GPS coordinates")

    except (ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({
            'status': 'error',
            'error': 'Invalid GPS data'
        }, status=400)

    # ==================================
    # 2. กำหนดช่วงเวลาวันนี้
    # ==================================

    today = timezone.localdate()
    tz = timezone.get_current_timezone()

    start_time = timezone.make_aware(
        datetime.combine(today, time.min),
        tz
    )

    end_time = timezone.make_aware(
        datetime.combine(today + timedelta(days=1), time.min),
        tz
    )

    # ==================================
    # 3. ตรวจสอบ Check In
    # ==================================

    try:

        with transaction.atomic():

            # Lock User ป้องกัน Request พร้อมกัน
            User.objects.select_for_update().get(
                pk=request.user.pk
            )

            today_checkin = Attendance.objects.filter(
                user=request.user,
                status="check_in",
                att_time__gte=start_time,
                att_time__lt=end_time
            ).exists()

            if today_checkin:
                return JsonResponse({
                    "success": False,
                    "message": "คุณได้ Check In วันนี้แล้ว ไม่สามารถ Check In ซ้ำได้"
                }, status=400)

            # ==================================
            # 4. ตรวจสอบสำนักงาน
            # ==================================

            offices = Office.objects.select_related(
                'location'
            ).all()

            if not offices.exists():
                return JsonResponse({
                    'status': 'error',
                    'error': 'No office locations configured'
                }, status=500)

            nearest_office = None
            nearest_distance = None

            for office in offices:

                loc = office.location

                if (
                    loc.latitude is None
                    or loc.longitude is None
                ):
                    continue

                distance = haversine(
                    user_lat,
                    user_lon,
                    float(loc.latitude),
                    float(loc.longitude)
                )

                if (
                    nearest_distance is None
                    or distance < nearest_distance
                ):
                    nearest_office = office
                    nearest_distance = distance

            if nearest_office is None:
                return JsonResponse({
                    'status': 'error',
                    'error': 'No valid office coordinates configured'
                }, status=500)

            # ==================================
            # 5. ตรวจสอบรัศมีสำนักงาน
            # ==================================

            if nearest_distance > nearest_office.radius_km:

                return JsonResponse({
                    'status': 'fail',
                    'reason': 'Out of range',
                    'nearest_distance_km': round(
                        nearest_distance, 2
                    ),
                    'nearest_office': nearest_office.location.name
                })

            # ==================================
            # 6. บันทึก Check In
            # ==================================

            att_time = timezone.now()
            # ฟังชันนี้ ตรวจสอบ ontime or late 
            punctuality_status = get_punctuality_status(
                request.user,
                att_time
            )

            attendance = Attendance.objects.create(
                user=request.user,
                office=nearest_office,
                att_latitude=user_lat,
                att_longitude=user_lon,
                method='manual',
                att_time=att_time,
                status='check_in',
                punctuality_status=punctuality_status
            )
            # แจ้ง Telegram หลังจาก Database Commit สำเร็จ
            transaction.on_commit(
                lambda: notify_checkin_attendance(attendance)
            )

            return JsonResponse({
                'status': 'success',
                'message': 'Check In successful',
                'office': nearest_office.location.name,
                'distance_km': round(nearest_distance, 2),
                'att_time': timezone.localtime(
                    att_time
                ).strftime('%H:%M:%S')
            })

    except Exception as e:

        import logging
        logging.exception("Check-in error")

        return JsonResponse({
            'status': 'error',
            'error': str(e)
        }, status=500)

 
@csrf_protect
def checkout(request):
     
    return render(request, 'checkout.html') 
    

@csrf_exempt
def checkout_location(request):

    # ตรวจสอบ Login
    if not request.user.is_authenticated:
        return JsonResponse({
            'status': 'error',
            'error': 'User not authenticated'
        }, status=401)

    # รับเฉพาะ POST
    if request.method != 'POST':
        return JsonResponse({
            'status': 'error',
            'error': 'Invalid method'
        }, status=400)

    # อ่าน GPS
    try:
        data = json.loads(request.body)

        user_lat = float(data.get('latitude'))
        user_lon = float(data.get('longitude'))

        if not (-90 <= user_lat <= 90 and -180 <= user_lon <= 180):
            raise ValueError("Invalid GPS coordinates")

    except (ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({
            'status': 'error',
            'error': 'Invalid GPS data'
        }, status=400)

    # ==================================
    # 2. กำหนดช่วงเวลาวันนี้
    # ==================================
    today = timezone.localdate()
 
    tz = timezone.get_current_timezone()

    start_time = timezone.make_aware(
        datetime.combine(today, time.min),
        tz
    )

    end_time = timezone.make_aware(
        datetime.combine(today + timedelta(days=1), time.min),
        tz
    )
    # ==================================
    # 3. ตรวจสอบ Check In
    # ==================================

    try:
        with transaction.atomic():

            # Lock User ป้องกัน Request Check Out พร้อมกัน
            from django.contrib.auth.models import User

            User.objects.select_for_update().get(
                pk=request.user.pk
            )

            # ตรวจสอบ Check In วันนี้
            today_checkin = Attendance.objects.filter(
                user=request.user,
                status="check_in",
                att_time__gte=start_time,
                att_time__lt=end_time
            ).exists()

            # ตรวจสอบ Check Out วันนี้
            today_checkout = Attendance.objects.filter(
                user=request.user,
                status="check_out",
                att_time__gte=start_time,
                att_time__lt=end_time
            ).exists()

            # ต้อง Check In ก่อน
            if not today_checkin:
                return JsonResponse({
                    "success": False,
                    "message": "คุณยังไม่ได้ Check In วันนี้ ไม่สามารถ Check Out ได้"
                }, status=400)

            # ไม่อนุญาต Check Out ซ้ำ
            if today_checkout:
                return JsonResponse({
                    "success": False,
                    "message": "คุณได้ Check Out วันนี้แล้ว ไม่สามารถ Check Out ซ้ำได้"
                }, status=400)
            # ==================================
            # 4. ตรวจสอบสำนักงาน
            # ==================================

            offices = Office.objects.select_related(
                'location'
            ).all()

            if not offices.exists():
                return JsonResponse({
                    'status': 'error',
                    'error': 'No office locations configured'
                }, status=500)

            nearest_office = None
            nearest_distance = None

            for office in offices:

                loc = office.location

                if loc.latitude is None or loc.longitude is None:
                    continue

                distance = haversine(
                    user_lat,
                    user_lon,
                    float(loc.latitude),
                    float(loc.longitude)
                )

                if (
                    nearest_distance is None
                    or distance < nearest_distance
                ):
                    nearest_office = office
                    nearest_distance = distance

            if nearest_office is None:
                return JsonResponse({
                    'status': 'error',
                    'error': 'No valid office coordinates configured'
                }, status=500)

            # ==================================
            # 5. ตรวจสอบระยะทาง GPS
            # ==================================

            if nearest_distance > nearest_office.radius_km:

                return JsonResponse({
                    'status': 'fail',
                    'reason': 'Out of range',
                    'nearest_distance_km': round(
                        nearest_distance, 2
                    ),
                    'nearest_office': nearest_office.location.name
                })

            # ==================================
            # 6. บันทึก Check Out
            # ==================================

            att_time = timezone.now()

            Attendance.objects.create(
                user=request.user,
                office=nearest_office,
                att_latitude=user_lat,
                att_longitude=user_lon,
                method='manual',
                att_time=att_time,
                status='check_out'
            )

            return JsonResponse({
                'status': 'success',
                'message': 'Check Out successful',
                'office': nearest_office.location.name,
                'distance_km': round(nearest_distance, 2),
                'att_time': timezone.localtime(
                    att_time
                ).strftime('%H:%M:%S')
            })

    except Exception as e:

        return JsonResponse({
            'status': 'error',
            'error': str(e)
        }, status=500)

 
@login_required
def user_attendance_report(request):
    today = timezone.localdate()

    today_records = Attendance.objects.filter(
        user=request.user,
        att_time__date=today
    )

    summary = today_records.aggregate(
        total_checkin=Count("id", filter=Q(status="check_in")),
        total_checkout=Count("id", filter=Q(status="check_out")),
        total_leave=Count("id", filter=Q(status="leave")),
    )

    context = {
        "summary": summary,
    }

    return render(request, "user_attendance_report.html",
        context
    )

@login_required
@require_GET
def user_attendance_report_api(request):

    today = timezone.localdate()
    tz = timezone.get_current_timezone()

    # =====================================
    # 1. Today Date Range (Thailand Timezone)
    # =====================================

    start_time = timezone.make_aware(
        datetime.combine(today, time.min),
        tz
    )

    end_time = timezone.make_aware(
        datetime.combine(today + timedelta(days=1), time.min),
        tz
    )

    # =====================================
    # 2. Query Attendance
    # =====================================

    today_records = Attendance.objects.filter(
        user_id=request.user.id,
        att_time__gte=start_time,
        att_time__lt=end_time
    )

    # =====================================
    # 3. Summary
    # =====================================

    summary = today_records.aggregate(

        total_checkin=Count(
            "id",
            filter=Q(status="check_in")
        ),

        total_checkout=Count(
            "id",
            filter=Q(status="check_out")
        ),

        total_leave=Count(
            "id",
            filter=Q(status="leave")
        ),

    )

    # =====================================
    # 4. Attendance Records
    # =====================================

    records = (
        today_records
        .select_related(
            "user",
            "user__profile",
            "user__profile__department_name",
            "office"
        )
        .order_by("-att_time", "-id")[:50]
    )

    data = []

    for item in records:

        # Profile
        profile = getattr(item.user, "profile", None)

        user_code = (
            profile.user_code
            if profile and profile.user_code
            else "-"
        )

        # ForeignKey Department
        department = "-"

        if profile and profile.department_name:
            department = profile.department_name.name

        # Local Time
        local_time = timezone.localtime(item.att_time)

        data.append({

            "id": item.id,

            "user": (
                item.user.get_full_name()
                or item.user.username
            ),

            "user_code": user_code,

            "department": department,

            "date": local_time.strftime("%d/%m/%Y"),

            "time": local_time.strftime("%H:%M:%S"),

            "status": item.status or "-",
            
            "punctuality_status": item.punctuality_status or "-",
            
            "method": item.method or "-",

            "office": (
                item.office.name
                if item.office
                else "-"
            ),

            "latitude": item.att_latitude,

            "longitude": item.att_longitude,

            "note": item.note or "",

        })

    # =====================================
    # 5. JSON Response
    # =====================================

    return JsonResponse({

        "records": data,

        "count": len(data),

        "summary": summary,

        "server_time": timezone.localtime().strftime("%H:%M:%S"),

    })

@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, 'You have been logged out.')
    return redirect('login')
   

def add_one_month(day):
    """คำนวณวันที่เพิ่มไปอีก 1 เดือน โดยรองรับเดือนที่มีจำนวนวันต่างกัน"""
    year = day.year
    month = day.month + 1

    if month > 12:
        month = 1
        year += 1

    last_day = calendar.monthrange(year, month)[1]

    return date(year, month, min(day.day, last_day))


@login_required
@require_http_methods(["GET", "POST"])
def my_work_schedule(request):

    # ตรวจสอบ Profile และสิทธิ์ Shift Worker
    try:
        profile = Profile.objects.get(user=request.user)
    except Profile.DoesNotExist:
        messages.error(request, "ไม่พบข้อมูล Profile")
        return redirect("main")

    if profile.role != "shiftworker":
        messages.error(
            request,
            "หน้านี้สำหรับ Shift Worker เท่านั้น"
        )
        return redirect("main")

    today = timezone.localdate()
    max_date = add_one_month(today)

    # -----------------------------
    # POST: Save Work Schedule
    # -----------------------------
    if request.method == "POST":

        date_value = request.POST.get("work_date")
        day_type = request.POST.get("day_type")
        start_value = request.POST.get("start_time")
        end_value = request.POST.get("end_time")
        note = request.POST.get("note", "").strip()
        
        work_date = today
        try:
            work_date = date.fromisoformat(date_value)

            if not today <= work_date <= max_date:
                raise ValueError(
                    "สามารถกำหนดตารางได้ตั้งแต่วันนี้ถึง 1 เดือนข้างหน้า"
                )

            # เลือกยังไม่กำหนด = ลบตารางของวันนี้
            if day_type == "":
                EmployeeWorkSchedule.objects.filter(
                    profile=profile,
                    work_date=work_date
                ).delete()

                messages.success(
                    request,
                    "ลบตารางการทำงานเรียบร้อยแล้ว"
                )

            elif day_type in ["working", "day_off"]:

                if day_type == "working":
                    if not start_value or not end_value:
                        raise ValueError(
                            "กรุณาระบุเวลาเริ่มงานและเลิกงาน"
                        )

                    start_time = time.fromisoformat(start_value)
                    end_time = time.fromisoformat(end_value)

                else:
                    start_time = None
                    end_time = None

                schedule = EmployeeWorkSchedule(
                    profile=profile,
                    work_date=work_date,
                    day_type=day_type,
                    start_time=start_time,
                    end_time=end_time,
                    note=note
                )

                # ตรวจสอบข้อมูลก่อนบันทึก
                schedule.full_clean()

                with transaction.atomic():
                    EmployeeWorkSchedule.objects.update_or_create(
                        profile=profile,
                        work_date=work_date,
                        defaults={
                            "day_type": day_type,
                            "start_time": start_time,
                            "end_time": end_time,
                            "note": note
                        }
                    )

                messages.success(
                    request,
                    "บันทึกตารางการทำงานเรียบร้อยแล้ว"
                )

            else:
                raise ValueError("ประเภทวันทำงานไม่ถูกต้อง")

        except (ValueError, ValidationError) as e:
            messages.error(request, str(e))

        return redirect(
            f"{request.path}?month={work_date.strftime('%Y-%m')}&date={work_date.isoformat()}"
        )

    # -----------------------------
    # GET: Calendar
    # -----------------------------
    month_value = request.GET.get("month")
    selected_value = request.GET.get("date")

    try:
        if month_value:
            current_month = datetime.strptime(
                month_value, "%Y-%m"
            ).date().replace(day=1)
        else:
            current_month = today.replace(day=1)
    except ValueError:
        current_month = today.replace(day=1)

    # วันที่เลือก
    try:
        selected_date = date.fromisoformat(selected_value)
    except (ValueError, TypeError):
        selected_date = today

    # ดึงตารางของเดือนที่แสดง
    month_start = current_month.replace(day=1)

    month_end_day = calendar.monthrange(
        current_month.year,
        current_month.month
    )[1]

    month_end = current_month.replace(day=month_end_day)

    schedules = EmployeeWorkSchedule.objects.filter(
        profile=profile,
        work_date__range=(month_start, month_end)
    )

    schedule_map = {
        item.work_date: item
        for item in schedules
    }

    # สร้างปฏิทิน เริ่มวันจันทร์
    cal = calendar.Calendar(firstweekday=0)
    weeks = []

    for week in cal.monthdayscalendar(
        current_month.year,
        current_month.month
    ):
        week_data = []

        for day_number in week:

            if day_number == 0:
                week_data.append(None)
                continue

            current_date = date(
                current_month.year,
                current_month.month,
                day_number
            )

            schedule = schedule_map.get(current_date)

            week_data.append({
                "date": current_date,
                "day": day_number,
                "schedule": schedule,
                "is_today": current_date == today,
                "is_selected": current_date == selected_date,
                "editable": today <= current_date <= max_date,
            })

        weeks.append(week_data)

    selected_schedule = schedule_map.get(selected_date)

    # ปฏิทินเดือนก่อนและเดือนถัดไป
    previous_month = (
        current_month - timedelta(days=1)
    ).replace(day=1)

    next_month = (
        current_month.replace(day=28) + timedelta(days=4)
    ).replace(day=1)

    context = {
        "profile": profile,
        "today": today,
        "max_date": max_date,
        "current_month": current_month,
        "selected_date": selected_date,
        "selected_schedule": selected_schedule,
        "weeks": weeks,
        "previous_month": previous_month,
        "next_month": next_month,
        "month_name": current_month.strftime("%B %Y"),
    }

    return render(
        request,
        "my_work_schedule.html",
        context
    )


