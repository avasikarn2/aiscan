import base64
import os
import json
from io import BytesIO

from datetime import datetime, time, timedelta, date
import bcrypt
from PIL import Image
from django.conf import settings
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
from django.contrib import messages
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils.timezone import localtime, now

from django.contrib.auth.models import User
from gpsscan.models import Attendance, Profile, Location, Office, Department

from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Count, Q

from django.contrib import messages
from django.db import transaction

from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST

from django.http import HttpResponseForbidden

from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_http_methods

@csrf_protect
def staff_dashboard_view(request):
     
    return render(request, 'staff_dashboard.html')
    
@login_required
def director_main(request):
   
    return render(request, 'director_main.html')

def is_attendance_staff(user):
    if not user.is_authenticated:
        return False

    if user.is_superuser or user.is_staff:
        return True

    try:
        return user.profile.role == "staff"
    except Exception:
        return False

@login_required
def staff_attendance_monitoring(request):

    profile = getattr(request.user, "profile", None)

    if not profile or profile.role != "staff":
        return HttpResponseForbidden("You do not have permission.")

    offices = Office.objects.select_related(
        "location"
    ).order_by("name")

    departments = Department.objects.filter(
        is_active=True
    ).order_by("name")

    return render(
        request,
        "staff_attendance_monitoring.html",
        {
            "today": timezone.localdate().isoformat(),
            "offices": offices,
            "departments": departments,
        }
    )


@login_required
@require_GET
def staff_attendance_monitoring_api(request):

    # ==========================================
    # 0. PERMISSION CHECK
    # ==========================================
    profile = getattr(request.user, "profile", None)

    if not profile or profile.role != "staff":
        return JsonResponse(
            {"error": "Permission denied"},
            status=403
        )

    # ==========================================
    # 1. DATE FILTER
    # ==========================================
    date_value = request.GET.get("date")

    if date_value:
        try:
            selected_date = date.fromisoformat(date_value)
        except ValueError:
            return JsonResponse(
                {"error": "Invalid date format"},
                status=400
            )
    else:
        selected_date = timezone.localdate()

    tz = timezone.get_current_timezone()

    start_time = timezone.make_aware(
        datetime.combine(selected_date, time.min),
        tz
    )

    end_time = timezone.make_aware(
        datetime.combine(
            selected_date + timedelta(days=1),
            time.min
        ),
        tz
    )

    # ==========================================
    # 2. BASE QUERY
    # ==========================================
    queryset = Attendance.objects.filter(
        att_time__gte=start_time,
        att_time__lt=end_time
    )

    # ==========================================
    # 3. OFFICE FILTER
    # ==========================================
    office_id = request.GET.get("office", "").strip()

    if office_id:

        try:
            office_id = int(office_id)

            if office_id <= 0:
                raise ValueError

        except (ValueError, TypeError):
            return JsonResponse(
                {"error": "Invalid office"},
                status=400
            )

        queryset = queryset.filter(
            office_id=office_id
        )

    # ==========================================
    # 4. DEPARTMENT FILTER
    # ==========================================
    department_id = request.GET.get(
        "department", ""
    ).strip()

    if department_id:

        try:
            department_id = int(department_id)

            if department_id <= 0:
                raise ValueError

        except (ValueError, TypeError):
            return JsonResponse(
                {"error": "Invalid department"},
                status=400
            )

        queryset = queryset.filter(
            user__profile__department_name_id=department_id
        )

    # ==========================================
    # 5. EMPLOYEE SEARCH
    # ==========================================
    search = request.GET.get("search", "").strip()

    if search:
        queryset = queryset.filter(
            Q(user__username__icontains=search) |
            Q(user__first_name__icontains=search) |
            Q(user__last_name__icontains=search) |
            Q(user__profile__user_code__icontains=search)
        )

    # ==========================================
    # 6. SUMMARY COUNTS
    # ==========================================
    summary = queryset.aggregate(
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

    # ==========================================
    # 7. ATTENDANCE HISTORY
    # ==========================================
    attendance_records = (
        queryset
        .select_related(
            "user",
            "user__profile",
            "user__profile__department_name",
            "office"
        )
        .order_by("-att_time", "-id")[:500]
    )

    records_data = []
    employee_latest = {}

    for item in attendance_records:

        employee_profile = getattr(
            item.user,
            "profile",
            None
        )

        full_name = (
            item.user.get_full_name()
            or item.user.username
        )

        user_code = (
            employee_profile.user_code
            if employee_profile and employee_profile.user_code
            else "-"
        )

        # ForeignKey Department
        department_name = "-"

        if (
            employee_profile
            and employee_profile.department_name
        ):
            department_name = (
                employee_profile.department_name.name
            )

        local_time = timezone.localtime(item.att_time)

        # Attendance record
        record = {
            "id": item.id,
            "user_id": item.user_id,
            "employee": full_name,
            "username": item.user.username,
            "user_code": user_code,
            "department": department_name,
            "date": local_time.strftime("%d/%m/%Y"),
            "time": local_time.strftime("%H:%M:%S"),
            "status": item.status or "-",
            "punctuality_status": item.punctuality_status or "-",
            "method": item.method or "-",
            "office": (
                item.office.name
                if item.office else "-"
            ),
            "latitude": item.att_latitude,
            "longitude": item.att_longitude,
            "note": item.note or "",
        }

        records_data.append(record)

        # ======================================
        # LATEST EVENT PER EMPLOYEE
        # ======================================
        # Records are ordered newest first.
        # First record for each employee = latest.
        if item.user_id not in employee_latest:

            employee_latest[item.user_id] = {
                "user_id": item.user_id,
                "employee": full_name,
                "username": item.user.username,
                "user_code": user_code,
                "department": department_name,
                "status": item.status or "-",
                "punctuality_status": item.punctuality_status or "-",
                "time": local_time.strftime("%H:%M:%S"),
                "office": (
                    item.office.name
                    if item.office else "-"
                ),
            }

    # ==========================================
    # 8. EMPLOYEE DAILY STATUS
    # ==========================================
    employees = list(employee_latest.values())

    status_labels = {
        "check_in": "Checked In",
        "check_out": "Checked Out",
        "leave": "On Leave",
    }

    for employee in employees:

        employee["daily_status"] = status_labels.get(
            employee["status"],
            employee["status"]
        )

    # ==========================================
    # 9. JSON RESPONSE
    # ==========================================
    return JsonResponse({

        "selected_date": selected_date.isoformat(),

        "summary": summary,

        "records": records_data,

        "employees": employees,

        "employee_count": len(employees),

        "count": len(records_data),

        "server_time": timezone.localtime().strftime(
            "%H:%M:%S"
        ),

    })

 
@login_required
def department_management(request):

    # ตรวจสอบสิทธิ์ Staff
    try:
        if request.user.profile.role != 'staff':
            messages.error(request, "คุณไม่มีสิทธิ์เข้าถึงหน้านี้")
            return redirect('login')
    except Profile.DoesNotExist:
        messages.error(request, "ไม่พบข้อมูล Profile")
        return redirect('login')

    # =====================================
    # 1. Department List
    # =====================================

    departments = Department.objects.annotate(
        employee_count=Count('profiles')
    ).order_by('name')

    # Search
    keyword = request.GET.get('q', '').strip()

    if keyword:
        departments = departments.filter(
            name__icontains=keyword
        )

    # Status Filter
    status = request.GET.get('status', '').strip()

    if status == 'active':
        departments = departments.filter(is_active=True)

    elif status == 'inactive':
        departments = departments.filter(is_active=False)

    # =====================================
    # 2. POST Actions
    # =====================================

    if request.method == 'POST':

        action = request.POST.get('action', '').strip()
        department_id = request.POST.get('department_id', '').strip()
        name = request.POST.get('name', '').strip()

        # ---------------------------------
        # Add Department
        # ---------------------------------

        if action == 'add':

            if not name:
                messages.error(request, "กรุณากรอกชื่อ Department")

            elif Department.objects.filter(name__iexact=name).exists():
                messages.error(request, "ชื่อ Department นี้มีอยู่แล้ว")

            else:
                Department.objects.create(
                    name=name,
                    is_active=True
                )

                messages.success(
                    request,
                    f"เพิ่ม Department '{name}' เรียบร้อยแล้ว"
                )

        # ---------------------------------
        # Edit Department
        # ---------------------------------

        elif action == 'edit':

            department = get_object_or_404(
                Department,
                pk=department_id
            )

            if not name:
                messages.error(request, "กรุณากรอกชื่อ Department")

            elif Department.objects.filter(
                name__iexact=name
            ).exclude(pk=department.pk).exists():

                messages.error(request, "ชื่อ Department นี้มีอยู่แล้ว")

            else:
                department.name = name
                department.save(update_fields=['name'])

                messages.success(
                    request,
                    "แก้ไข Department เรียบร้อยแล้ว"
                )

        # ---------------------------------
        # Toggle Active / Inactive
        # ---------------------------------

        elif action == 'toggle':

            department = get_object_or_404(
                Department,
                pk=department_id
            )

            department.is_active = not department.is_active

            department.save(update_fields=['is_active'])

            if department.is_active:
                messages.success(
                    request,
                    f"เปิดใช้งาน {department.name} เรียบร้อยแล้ว"
                )
            else:
                messages.success(
                    request,
                    f"ปิดใช้งาน {department.name} เรียบร้อยแล้ว"
                )

        else:
            messages.error(request, "ไม่พบคำสั่งที่ต้องการ")

        return redirect('department_management')

    # =====================================
    # 3. Statistics
    # =====================================

    context = {
        'departments': departments,
        'keyword': keyword,
        'selected_status': status,

        'total_departments': Department.objects.count(),

        'active_departments': Department.objects.filter(
            is_active=True
        ).count(),

        'inactive_departments': Department.objects.filter(
            is_active=False
        ).count(),
    }

    return render(
        request,
        'department_management.html',
        context
    )

@login_required
def location_view(request):
    locations = Location.objects.all().order_by("name")

    locationid = request.GET.get("locationid")
    location = None

    if locationid:
        location = get_object_or_404(Location, pk=locationid)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        latitude = request.POST.get("latitude") or None
        longitude = request.POST.get("longitude") or None

        if not name:
            messages.error(request, "กรุณากรอกชื่อสถานที่")
        else:
            if location:
                # Update existing location
                location.name = name
                location.latitude = latitude
                location.longitude = longitude
                location.save()

                messages.success(request, "แก้ไขข้อมูลสถานที่เรียบร้อยแล้ว")
            else:
                # Create new location
                Location.objects.create(
                    name=name,
                    latitude=latitude,
                    longitude=longitude
                )

                messages.success(request, "เพิ่มสถานที่เรียบร้อยแล้ว")

            return redirect("location_view")

    return render(request, "location_management.html", {
        "locations": locations,
        "location": location,
    })

@require_POST
def delete_location(request, locationid):
    location = get_object_or_404(Location, pk=locationid)
    location.delete()

    messages.success(request, "ลบสถานที่เรียบร้อยแล้ว")
    return redirect("location_view")

@login_required
def office_view(request):
    offices = Office.objects.select_related("location").order_by("name")
    locations = Location.objects.all().order_by("name")

    officeid = request.GET.get("officeid")
    office = get_object_or_404(Office, pk=officeid) if officeid else None

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        location_id = request.POST.get("location")
        radius_km = request.POST.get("radius_km", "3")

        if not name or not location_id:
            messages.error(request, "กรุณากรอกชื่อสำนักงานและเลือก Location")
        else:
            selected_location = get_object_or_404(
                Location, pk=location_id
            )

            try:
                radius_km = float(radius_km)
                if radius_km <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                messages.error(request, "กรุณาระบุรัศมีเป็นตัวเลขที่มากกว่า 0")
                return render(request, "office_management.html", {
                    "offices": offices,
                    "locations": locations,
                    "office": office,
                })

            if office:
                office.name = name
                office.location = selected_location
                office.radius_km = radius_km
                office.save()
                messages.success(request, "แก้ไขสำนักงานเรียบร้อยแล้ว")
            else:
                Office.objects.create(
                    name=name,
                    location=selected_location,
                    radius_km=radius_km
                )
                messages.success(request, "เพิ่มสำนักงานเรียบร้อยแล้ว")

            return redirect("office_view")

    return render(request, "office_management.html", {
        "offices": offices,
        "locations": locations,
        "office": office,
    })

@require_POST
def delete_office(request, officeid):
    office = get_object_or_404(Office, pk=officeid)
    office.delete()
    messages.success(request, "ลบสำนักงานเรียบร้อยแล้ว")
    return redirect("office_view")

def is_staff_member(user):
    if not user.is_authenticated:
        return False

    if user.is_superuser or user.is_staff:
        return True

    try:
        return user.profile.role == "staff"
    except Profile.DoesNotExist:
        return False

@login_required
def employee_management(request):

    # =====================================
    # 1. Employee List
    # =====================================

    employees = Profile.objects.select_related(
        "user",
        "department_name"
    ).order_by(
        "department_name__name",
        "user__username"
    )

    # =====================================
    # 2. Search
    # =====================================

    keyword = request.GET.get("q", "").strip()

    if keyword:
        employees = employees.filter(
            Q(your_name__icontains=keyword) |
            Q(user_code__icontains=keyword) |
            Q(telegram_chat_id__icontains=keyword) |
            Q(department_name__name__icontains=keyword) |
            Q(user__username__icontains=keyword) |
            Q(user__first_name__icontains=keyword) |
            Q(user__last_name__icontains=keyword) |
            Q(user__email__icontains=keyword)
        )

    # =====================================
    # 3. Department Filter
    # =====================================

    department_id = request.GET.get("department", "").strip()

    if department_id:
        employees = employees.filter(
            department_name_id=department_id
        )

    # Master Department List
    departments = Department.objects.all().order_by("name")

    # =====================================
    # 4. POST - Create / Update Employee
    # =====================================

    if request.method == "POST":

        employee_id = request.POST.get("employee_id")

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        your_name = request.POST.get("your_name", "").strip() or None
        user_code = request.POST.get("user_code", "").strip() or None

        department_id = request.POST.get("department_name", "").strip()
        
        telegram_chat_id = request.POST.get("telegram_chat_id", "").strip() or None

        role = request.POST.get("role", "user")

        profile = None

        if employee_id:
            profile = get_object_or_404(
                Profile.objects.select_related("user"),
                pk=employee_id
            )

        # =====================================
        # 5. Validate Department
        # =====================================

        department = Department.objects.filter(
            pk=department_id
        ).first() if department_id else None

        # =====================================
        # 6. Validation
        # =====================================

        if not username:
            messages.error(request, "กรุณากรอก Username")

        elif not department:
            messages.error(request, "กรุณาเลือก Department ที่ถูกต้อง")

        elif not profile and not password:
            messages.error(
                request,
                "กรุณากำหนด Password สำหรับพนักงานใหม่"
            )

        elif role not in ["user", "staff", "shiftworker", "patrol", "director"]:
            messages.error(request, "Role ไม่ถูกต้อง")

        else:

            # Check unique Username
            username_exists = User.objects.filter(
                username=username
            ).exclude(
                pk=profile.user_id if profile else None
            ).exists()

            # Check unique your_name
            name_exists = Profile.objects.filter(
                your_name=your_name
            ).exclude(
                pk=profile.pk if profile else None
            ).exists() if your_name else False

            # Check unique user_code
            code_exists = Profile.objects.filter(
                user_code=user_code
            ).exclude(
                pk=profile.pk if profile else None
            ).exists() if user_code else False
            
            # Check unique telegram_chat_id
            telegram_exists = Profile.objects.filter(
                telegram_chat_id=telegram_chat_id
            ).exclude(
                pk=profile.pk if profile else None
            ).exists() if telegram_chat_id else False

           


            if username_exists:

                messages.error(
                    request,
                    "Username นี้มีผู้ใช้งานแล้ว"
                )

            elif name_exists:

                messages.error(
                    request,
                    "ชื่อพนักงานนี้ถูกใช้งานแล้ว"
                )

            elif code_exists:

                messages.error(
                    request,
                    "รหัสพนักงานนี้ถูกใช้งานแล้ว"
                )

            else:

                try:

                    with transaction.atomic():

                        if profile:

                            # =================================
                            # UPDATE USER
                            # =================================

                            user = profile.user

                            user.username = username

                            user.first_name = request.POST.get(
                                "first_name", ""
                            ).strip()

                            user.last_name = request.POST.get(
                                "last_name", ""
                            ).strip()

                            user.email = request.POST.get(
                                "email", ""
                            ).strip()

                            if password:
                                user.set_password(password)

                            user.save()

                            # =================================
                            # UPDATE PROFILE
                            # =================================

                            profile.your_name = your_name
                            profile.user_code = user_code
                            profile.telegram_chat_id = telegram_chat_id
                            
                            # ForeignKey Department Object
                            profile.department_name = department

                            profile.role = role

                            profile.save()

                            messages.success(
                                request,
                                "แก้ไขข้อมูลพนักงานเรียบร้อยแล้ว"
                            )

                        else:

                            # =================================
                            # CREATE USER
                            # =================================

                            user = User(
                                username=username,

                                first_name=request.POST.get(
                                    "first_name", ""
                                ).strip(),

                                last_name=request.POST.get(
                                    "last_name", ""
                                ).strip(),

                                email=request.POST.get(
                                    "email", ""
                                ).strip(),

                                is_active=True
                            )

                            user.set_password(password)
                            user.save()

                            # =================================
                            # CREATE PROFILE
                            # =================================

                            Profile.objects.create(
                                user=user,
                                your_name=your_name,
                                user_code=user_code,
                                telegram_chat_id=telegram_chat_id,

                                # ForeignKey Department Object
                                department_name=department,

                                role=role
                            )

                            messages.success(
                                request,
                                "เพิ่มพนักงานเรียบร้อยแล้ว"
                            )

                    return redirect("employee_management")

                except Exception as e:

                    messages.error(
                        request,
                        f"ไม่สามารถบันทึกข้อมูลได้: {str(e)}"
                    )

    # =====================================
    # 7. Edit Employee
    # =====================================

    edit_id = request.GET.get("edit")

    edit_employee = None

    if edit_id:

        edit_employee = get_object_or_404(
            Profile.objects.select_related(
                "user",
                "department_name"
            ),
            pk=edit_id
        )

    # =====================================
    # 8. Dashboard Statistics
    # =====================================

    context = {

        "employees": employees,

        "departments": departments,

        "keyword": keyword,

        "selected_department": department_id,

        "edit_employee": edit_employee,

        "total_employees": Profile.objects.count(),

        "active_employees": Profile.objects.filter(
            user__is_active=True
        ).count(),

        "inactive_employees": Profile.objects.filter(
            user__is_active=False
        ).count(),

    }

    return render(
        request,
        "employee_management.html",
        context
    )


@login_required
@require_POST
def toggle_employee_status(request, employee_id):

    profile = get_object_or_404(
        Profile.objects.select_related("user"),
        pk=employee_id
    )

    # Prevent disabling own account
    if profile.user_id == request.user.id:
        messages.error(request, "ไม่สามารถปิดใช้งานบัญชีของตัวเองได้")
        return redirect("employee_management")

    profile.user.is_active = not profile.user.is_active
    profile.user.save(update_fields=["is_active"])

    if profile.user.is_active:
        messages.success(request, "เปิดใช้งานบัญชีพนักงานแล้ว")
    else:
        messages.success(request, "ปิดใช้งานบัญชีพนักงานแล้ว")

    return redirect("employee_management")

def staff_has_permission(user):
    profile = getattr(user, "profile", None)
    return bool(profile and profile.role == "staff")


@login_required
@require_http_methods(["GET", "POST"])
def staff_attendance_management(request):

    # 1. Permission
    if not staff_has_permission(request.user):
        return HttpResponseForbidden("You do not have permission.")

    # 2. Selected date
    date_value = request.GET.get("date") or request.POST.get("selected_date")

    if date_value:
        try:
            selected_date = date.fromisoformat(date_value)
        except ValueError:
            messages.error(request, "Invalid date.")
            selected_date = timezone.localdate()
    else:
        selected_date = timezone.localdate()

    tz = timezone.get_current_timezone()

    start_time = timezone.make_aware(
        datetime.combine(selected_date, time.min),
        tz
    )

    end_time = timezone.make_aware(
        datetime.combine(
            selected_date + timedelta(days=1),
            time.min
        ),
        tz
    )

    # 3. Handle Staff Manual Check Out
    if request.method == "POST":

        attendance_id = request.POST.get("attendance_id")
        checkout_value = request.POST.get("checkout_time")
        note = request.POST.get("note", "").strip()

        if not attendance_id or not checkout_value or not note:
            messages.error(
                request,
                "กรุณากรอกข้อมูลให้ครบถ้วน"
            )
            return redirect(request.path + f"?date={selected_date.isoformat()}")

        checkout_naive = parse_datetime(checkout_value)

        if checkout_naive is None:
            messages.error(request, "รูปแบบเวลา Check Out ไม่ถูกต้อง")
            return redirect(request.path + f"?date={selected_date.isoformat()}")

        if timezone.is_aware(checkout_naive):
            checkout_time = checkout_naive
        else:
            checkout_time = timezone.make_aware(
                checkout_naive,
                tz
            )

        try:
            with transaction.atomic():

                # Lock Attendance owner
                checkin = get_object_or_404(
                    Attendance.objects.select_related("user", "office"),
                    pk=attendance_id,
                    status="check_in"
                )

                # Lock User row to prevent simultaneous duplicate checkout
                locked_user = User.objects.select_for_update().get(
                    pk=checkin.user_id
                )

                # Reload Check In after acquiring lock
                checkin = Attendance.objects.get(
                    pk=checkin.pk,
                    user=locked_user,
                    status="check_in"
                )

                checkin_local_date = timezone.localtime(
                    checkin.att_time,
                    tz
                ).date()

                # Check In must belong to selected date
                if checkin_local_date != selected_date:
                    raise ValueError(
                        "รายการ Check In ไม่ตรงกับวันที่เลือก"
                    )

                # Check Out must be later than Check In
                if checkout_time <= checkin.att_time:
                    raise ValueError(
                        "เวลา Check Out ต้องอยู่หลังเวลา Check In"
                    )

                # Check Out must belong to the same work date
                checkout_local_date = timezone.localtime(
                    checkout_time,
                    tz
                ).date()

                if checkout_local_date != checkin_local_date:
                    raise ValueError(
                        "วันที่ Check Out ต้องตรงกับวันที่ Check In"
                    )

                # Check whether Check Out already exists
                today_checkout = Attendance.objects.filter(
                    user=locked_user,
                    status="check_out",
                    att_time__gte=start_time,
                    att_time__lt=end_time
                ).exists()

                if today_checkout:
                    raise ValueError(
                        "พนักงานคนนี้มี Check Out ในวันนี้แล้ว"
                    )

                # Create Staff Manual Check Out
                Attendance.objects.create(
                    user=locked_user,
                    office=checkin.office,
                    att_time=checkout_time,
                    status="check_out",
                    method="staff_manual",
                    note=note,
                    created_by=request.user
                )

            messages.success(
                request,
                "เพิ่ม Staff Manual Check Out สำเร็จ"
            )

        except Attendance.DoesNotExist:
            messages.error(
                request,
                "ไม่พบรายการ Check In"
            )

        except ValueError as e:
            messages.error(request, str(e))

        except Exception:
            messages.error(
                request,
                "เกิดข้อผิดพลาดในการบันทึกข้อมูล"
            )

        return redirect(request.path + f"?date={selected_date.isoformat()}")

    # 4. Filters
    office_id = request.GET.get("office", "").strip()
    search = request.GET.get("search", "").strip()

    # 5. Base attendance queryset
    queryset = Attendance.objects.filter(
        att_time__gte=start_time,
        att_time__lt=end_time
    ).select_related(
        "user",
        "office",
        "created_by"
    ).order_by("-att_time", "-id")

    # 6. Office filter
    if office_id:
        queryset = queryset.filter(
            office_id=office_id
        )

    # 7. Employee search
    if search:
        queryset = queryset.filter(
            Q(user__username__icontains=search) |
            Q(user__first_name__icontains=search) |
            Q(user__last_name__icontains=search) |
            Q(user__profile__user_code__icontains=search)
        )

    # 8. Summary
    summary = queryset.aggregate(
        checkin_count=Count(
            "id",
            filter=Q(status="check_in")
        ),
        checkout_count=Count(
            "id",
            filter=Q(status="check_out")
        ),
        leave_count=Count(
            "id",
            filter=Q(status="leave")
        ),
        absent_count=Count(
            "id",
            filter=Q(status="absent")
        )
    )

    # 9. Find Check In without Check Out
    checkin_queryset = queryset.filter(
        status="check_in"
    ).order_by("-att_time")

    checkout_user_ids = Attendance.objects.filter(
        att_time__gte=start_time,
        att_time__lt=end_time,
        status="check_out"
    ).values_list(
        "user_id",
        flat=True
    )

    incomplete_records = list(
        checkin_queryset.exclude(
            user_id__in=checkout_user_ids
        ).select_related(
            "user",
            "office"
        )
    )

    # 10. Attendance history
    attendance_records = queryset[:500]

    # 11. Offices
    offices = Office.objects.select_related(
        "location"
    ).order_by("name")

    # 12. Render
    return render(
        request,
        "staff_attendance_management.html",
        {
            "today": timezone.localdate(),
            "selected_date": selected_date,
            "offices": offices,
            "selected_office": office_id,
            "search": search,

            "incomplete_records": incomplete_records,
            "incomplete_count": len(incomplete_records),

            "attendance_records": attendance_records,

            "checkin_count": summary["checkin_count"],
            "checkout_count": summary["checkout_count"],

            "absent_leave_count": (
                summary["absent_count"] +
                summary["leave_count"]
            ),
        }
    )
