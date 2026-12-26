# directer/views.py

import json
from datetime import datetime, time, timedelta

from django.contrib.auth.decorators import login_required
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Count, Q
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone

from gpsscan.models import Attendance, Profile, Office, Department

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from django.shortcuts import render, redirect

from django.views.decorators.http import require_http_methods

from gpsscan.models import OfficeWorkPolicy

@login_required
def director_main(request):
   
    return render(request, 'director_main.html')
    
@login_required
def director_dashboard(request):

    # 1. Director permission
    try:
        profile = request.user.profile
    except Profile.DoesNotExist:
        return HttpResponseForbidden("ไม่มีข้อมูล Profile")

    if profile.role != "director":
        return HttpResponseForbidden(
            "คุณไม่มีสิทธิ์เข้าถึง Director Dashboard"
        )

    # 2. Date filter
    today = timezone.localdate()
    selected_date = request.GET.get("date", today.isoformat())

    try:
        report_date = datetime.strptime(
            selected_date, "%Y-%m-%d"
        ).date()
    except (ValueError, TypeError):
        report_date = today

    selected_date = report_date.isoformat()

    # 3. Office / Department filters
    office_id = request.GET.get("office", "")
    department_id = request.GET.get("department", "")

    # Validate filter IDs
    if office_id and not Office.objects.filter(id=office_id).exists():
        office_id = ""

    if department_id and not Department.objects.filter(
        id=department_id, is_active=True
    ).exists():
        department_id = ""

    # 4. Local date boundaries
    tz = timezone.get_current_timezone()

    start_time = timezone.make_aware(
        datetime.combine(report_date, time.min), tz
    )
    end_time = timezone.make_aware(
        datetime.combine(
            report_date + timedelta(days=1), time.min
        ), tz
    )

    # 5. Attendance queryset
    attendance_qs = Attendance.objects.filter(
        att_time__gte=start_time,
        att_time__lt=end_time,
        user__profile__role__in=[
            "user", "staff", "shiftworker"
        ],
    ).select_related(
        "user",
        "user__profile",
        "user__profile__department_name",
        "office",
        "office__location",
    )

    if office_id:
        attendance_qs = attendance_qs.filter(
            office_id=office_id
        )

    if department_id:
        attendance_qs = attendance_qs.filter(
            user__profile__department_name_id=department_id
        )

    # 6. Employee queryset
    employee_qs = Profile.objects.filter(
        user__is_active=True,
        role__in=["user", "staff", "shiftworker"],
    )

    if department_id:
        employee_qs = employee_qs.filter(
            department_name_id=department_id
        )

    # ไม่มี Office ประจำตัวใน Profile
    # เมื่อกรอง Office ให้นับเฉพาะพนักงานที่มี Attendance
    # ณ Office ที่เลือกในวันที่รายงาน
    if office_id:
        employee_qs = employee_qs.filter(
            user_id__in=attendance_qs.values("user_id")
        )

    total_employees = employee_qs.count()

    # 7. KPI: count unique employees per status
    summary = attendance_qs.aggregate(
        check_in=Count(
            "user_id",
            filter=Q(status="check_in"),
            distinct=True,
        ),
        check_out=Count(
            "user_id",
            filter=Q(status="check_out"),
            distinct=True,
        ),
        leave=Count(
            "user_id",
            filter=Q(status="leave"),
            distinct=True,
        ),
        absent=Count(
            "user_id",
            filter=Q(status="absent"),
            distinct=True,
        ),
    )
      
    # ----------------------------------
    # CSS Donut Chart Data
    # ----------------------------------

    check_in_count = summary['check_in']
    check_out_count = summary['check_out']
    leave_count = summary['leave']
    absent_count = summary['absent']

    total_attendance = (
        check_in_count
        + check_out_count
        + leave_count
        + absent_count
    )

    if total_attendance > 0:

        check_in_percent = check_in_count / total_attendance * 100
        check_out_percent = check_out_count / total_attendance * 100
        leave_percent = leave_count / total_attendance * 100
        absent_percent = absent_count / total_attendance * 100

        check_in_end = check_in_percent
        check_out_end = check_in_end + check_out_percent
        leave_end = check_out_end + leave_percent
        absent_end = 100

        donut_style = (
            f"conic-gradient("
            f"#198754 0% {check_in_end}%, "
            f"#0d6efd {check_in_end}% {check_out_end}%, "
            f"#ffc107 {check_out_end}% {leave_end}%, "
            f"#dc3545 {leave_end}% {absent_end}%"
            f")"
        )

    else:
        donut_style = "#e9ecef"

   
    # 8. Office analytics
    office_analytics = list(
        attendance_qs.values(
            "office_id",
            "office__name",
        ).annotate(
            check_in=Count(
                "user_id",
                filter=Q(status="check_in"),
                distinct=True,
            ),
            check_out=Count(
                "user_id",
                filter=Q(status="check_out"),
                distinct=True,
            ),
            leave=Count(
                "user_id",
                filter=Q(status="leave"),
                distinct=True,
            ),
            absent=Count(
                "user_id",
                filter=Q(status="absent"),
                distinct=True,
            ),
        ).order_by("office__name")
    )

    for row in office_analytics:
        row["office_name"] = (
            row.pop("office__name") or "ไม่ระบุ Office"
        )

    # 9. Department analytics
    department_analytics = list(
        attendance_qs.values(
            "user__profile__department_name_id",
            "user__profile__department_name__name",
        ).annotate(
            check_in=Count(
                "user_id",
                filter=Q(status="check_in"),
                distinct=True,
            ),
            check_out=Count(
                "user_id",
                filter=Q(status="check_out"),
                distinct=True,
            ),
            leave=Count(
                "user_id",
                filter=Q(status="leave"),
                distinct=True,
            ),
            absent=Count(
                "user_id",
                filter=Q(status="absent"),
                distinct=True,
            ),
        ).order_by(
            "user__profile__department_name__name"
        )
    )

    for row in department_analytics:
        row["department_name"] = (
            row.pop(
                "user__profile__department_name__name"
            ) or "ไม่ระบุ Department"
        )

    # 10. Recent attendance records
    recent_attendances = attendance_qs.order_by(
        "-att_time"
    )[:30]

    # 11. Filter dropdowns
    offices = Office.objects.select_related(
        "location"
    ).order_by("name")

    departments = Department.objects.filter(
        is_active=True
    ).order_by("name")

    # 12. Chart data
    chart_labels = [
        "Check In",
        "Check Out",
        "Leave",
        "Absent",
    ]

    chart_values = [
        summary["check_in"],
        summary["check_out"],
        summary["leave"],
        summary["absent"],
    ]

    context = {
        "report_date": report_date,
        "selected_date": selected_date,
        "selected_office": office_id,
        "selected_department": department_id,

        "offices": offices,
        "departments": departments,

        "total_employees": total_employees,
        "summary": summary,

        "office_analytics": office_analytics,
        "department_analytics": department_analytics,
        "recent_attendances": recent_attendances,

        'total_attendance': total_attendance,
        'donut_style': donut_style,
    }

    return render(request, 'director_dashboard.html', context)
    
def get_employee_report_data(request):

    today = timezone.localdate()

    # Default: ตั้งแต่วันแรกของเดือนจนถึงวันนี้
    default_start = today.replace(day=1)

    try:
        start_date = datetime.strptime(
            request.GET.get("start_date", ""),
            "%Y-%m-%d"
        ).date()
    except (ValueError, TypeError):
        start_date = default_start

    try:
        end_date = datetime.strptime(
            request.GET.get("end_date", ""),
            "%Y-%m-%d"
        ).date()
    except (ValueError, TypeError):
        end_date = today

    if start_date > end_date:
        start_date, end_date = end_date, start_date

    # Local timezone boundaries
    tz = timezone.get_current_timezone()

    start_dt = timezone.make_aware(
        datetime.combine(start_date, time.min), tz
    )

    end_dt = timezone.make_aware(
        datetime.combine(end_date + timedelta(days=1), time.min), tz
    )

    # Filters
    search = request.GET.get("q", "").strip()
    office_id = request.GET.get("office", "")
    department_id = request.GET.get("department", "")

    # Attendance records
    attendance_qs = Attendance.objects.filter(
        att_time__gte=start_dt,
        att_time__lt=end_dt,
        user__profile__role__in=[
            "user", "staff", "shiftworker"
        ]
    ).select_related(
        "user",
        "office",
        "office__location",
        "user__profile",
        "user__profile__department_name"
    )

    if office_id:
        attendance_qs = attendance_qs.filter(
            office_id=office_id
        )

    if department_id:
        attendance_qs = attendance_qs.filter(
            user__profile__department_name_id=department_id
        )

    # Employee profiles
    employees = Profile.objects.filter(
        role__in=["user", "staff", "shiftworker"]
    ).select_related("user", "department_name")

    if department_id:
        employees = employees.filter(
            department_name_id=department_id
        )

    if search:
        employees = employees.filter(
            Q(your_name__icontains=search)
            | Q(user_code__icontains=search)
            | Q(user__username__icontains=search)
            | Q(user__first_name__icontains=search)
            | Q(user__last_name__icontains=search)
        )

    # When Office is selected, show employees
    # who have attendance at that Office in this period.
    if office_id:
        employee_ids = attendance_qs.values_list(
            "user_id", flat=True
        ).distinct()

        employees = employees.filter(
            user_id__in=employee_ids
        )

    # Aggregate attendance by employee
    employee_stats = attendance_qs.values(
        "user_id"
    ).annotate(
        check_in=Count(
            "id",
            filter=Q(status="check_in")
        ),
        check_out=Count(
            "id",
            filter=Q(status="check_out")
        ),
        leave=Count(
            "id",
            filter=Q(status="leave")
        ),
        absent=Count(
            "id",
            filter=Q(status="absent")
        ),
        total_records=Count("id")
    )

    stats_map = {
        item["user_id"]: item
        for item in employee_stats
    }

    # Prepare employee rows
    report_rows = []

    for profile in employees.order_by("your_name", "user__username"):

        stats = stats_map.get(profile.user_id, {})

        report_rows.append({
            "profile": profile,
            "check_in": stats.get("check_in", 0),
            "check_out": stats.get("check_out", 0),
            "leave": stats.get("leave", 0),
            "absent": stats.get("absent", 0),
            "total_records": stats.get("total_records", 0),
        })

    # Overall summary: attendance record counts
    summary = attendance_qs.aggregate(
        check_in=Count("id", filter=Q(status="check_in")),
        check_out=Count("id", filter=Q(status="check_out")),
        leave=Count("id", filter=Q(status="leave")),
        absent=Count("id", filter=Q(status="absent")),
    )

    # Attendance history
    attendance_records = attendance_qs.order_by(
        "-att_time"
    )[:500]

    return {
        "start_date": start_date,
        "end_date": end_date,
        "search": search,
        "selected_office": office_id,
        "selected_department": department_id,
        "offices": Office.objects.select_related("location").order_by("name"),
        "departments": Department.objects.filter(
            is_active=True
        ).order_by("name"),
        "report_rows": report_rows,
        "attendance_records": attendance_records,
        "summary": summary,
        "total_employees": len(report_rows),
    }


@login_required
def director_employee_reports(request):

    # Director permission
    try:
        if request.user.profile.role != "director":
            return HttpResponseForbidden(
                "You do not have permission to access this page."
            )
    except Profile.DoesNotExist:
        return HttpResponseForbidden(
            "Director profile not found."
        )

    context = get_employee_report_data(request)

    return render(request, 'director_employee_reports.html', context)
    
@login_required
def director_office_department_analytics(request):

    # ----------------------------------
    # Director Permission
    # ----------------------------------
    try:
        if request.user.profile.role != "director":
            return HttpResponseForbidden(
                "You do not have permission to access this page."
            )
    except Profile.DoesNotExist:
        return HttpResponseForbidden(
            "Director profile not found."
        )

    # ----------------------------------
    # Date Filters
    # ----------------------------------
    today = timezone.localdate()
    default_start = today.replace(day=1)

    try:
        start_date = datetime.strptime(
            request.GET.get("start_date", ""),
            "%Y-%m-%d"
        ).date()
    except (ValueError, TypeError):
        start_date = default_start

    try:
        end_date = datetime.strptime(
            request.GET.get("end_date", ""),
            "%Y-%m-%d"
        ).date()
    except (ValueError, TypeError):
        end_date = today

    if start_date > end_date:
        start_date, end_date = end_date, start_date

    tz = timezone.get_current_timezone()

    start_dt = timezone.make_aware(
        datetime.combine(start_date, time.min), tz
    )

    end_dt = timezone.make_aware(
        datetime.combine(
            end_date + timedelta(days=1),
            time.min
        ),
        tz
    )

    # ----------------------------------
    # Base Attendance Query
    # ----------------------------------
    attendance_qs = Attendance.objects.filter(
        att_time__gte=start_dt,
        att_time__lt=end_dt,
        user__profile__role__in=[
            "user", "staff", "shiftworker"
        ]
    )

    # ----------------------------------
    # Overall Summary
    # ----------------------------------
    summary = attendance_qs.aggregate(
        total_records=Count("id"),

        total_employees=Count(
            "user_id",
            distinct=True
        ),

        check_in=Count(
            "id",
            filter=Q(status="check_in")
        ),

        check_out=Count(
            "id",
            filter=Q(status="check_out")
        ),

        leave=Count(
            "id",
            filter=Q(status="leave")
        ),

        absent=Count(
            "id",
            filter=Q(status="absent")
        ),
    )

    # ----------------------------------
    # Office Analytics
    # ----------------------------------
    office_data = list(
        attendance_qs.values(
            "office_id",
            "office__name",
            "office__location__name"
        ).annotate(
            employees=Count(
                "user_id",
                distinct=True
            ),

            total_records=Count("id"),

            check_in=Count(
                "id",
                filter=Q(status="check_in")
            ),

            check_out=Count(
                "id",
                filter=Q(status="check_out")
            ),

            leave=Count(
                "id",
                filter=Q(status="leave")
            ),

            absent=Count(
                "id",
                filter=Q(status="absent")
            ),
        ).order_by("-total_records")
    )

    # ----------------------------------
    # Department Analytics
    # ----------------------------------
    department_data = list(
        attendance_qs.values(
            "user__profile__department_name_id",
            "user__profile__department_name__name"
        ).annotate(
            employees=Count(
                "user_id",
                distinct=True
            ),

            total_records=Count("id"),

            check_in=Count(
                "id",
                filter=Q(status="check_in")
            ),

            check_out=Count(
                "id",
                filter=Q(status="check_out")
            ),

            leave=Count(
                "id",
                filter=Q(status="leave")
            ),

            absent=Count(
                "id",
                filter=Q(status="absent")
            ),
        ).order_by("-total_records")
    )

    # ----------------------------------
    # Calculate percentages for bars
    # ----------------------------------
    def add_percentages(rows):

        for row in rows:

            total = row["total_records"]

            if total > 0:
                row["check_in_pct"] = round(
                    row["check_in"] / total * 100, 2
                )

                row["check_out_pct"] = round(
                    row["check_out"] / total * 100, 2
                )

                row["leave_pct"] = round(
                    row["leave"] / total * 100, 2
                )

                row["absent_pct"] = round(
                    row["absent"] / total * 100, 2
                )
            else:
                row["check_in_pct"] = 0
                row["check_out_pct"] = 0
                row["leave_pct"] = 0
                row["absent_pct"] = 0

        return rows

    office_data = add_percentages(office_data)
    department_data = add_percentages(department_data)

    context = {
        "start_date": start_date,
        "end_date": end_date,
        "summary": summary,
        "office_analytics": office_data,
        "department_analytics": department_data,
    }

    return render(
        request,
        "director_office_department_analytics.html",
        context
    )

@login_required
@require_http_methods(["GET", "POST"])
def director_office_work_policy(request):

    # Director permission
    profile = Profile.objects.filter(user=request.user).first()

    if not profile or profile.role != "director":
        return HttpResponseForbidden(
            "คุณไม่มีสิทธิ์เข้าถึงหน้านี้"
        )

    if request.method == "POST":

        department_id = request.POST.get("department_id")
        start_value = request.POST.get("start_time")
        end_value = request.POST.get("end_time")
        grace_value = request.POST.get("grace_period_minutes")
        is_active = request.POST.get("is_active") == "on"

        try:
            department = Department.objects.get(
                pk=department_id,
                is_active=True
            )

            if not start_value or not end_value:
                raise ValueError("กรุณากำหนดเวลาเริ่มงานและเลิกงาน")

            try:
                grace_minutes = int(grace_value)
            except (TypeError, ValueError):
                raise ValueError("Grace Period ต้องเป็นตัวเลข")

            if grace_minutes < 0 or grace_minutes > 1440:
                raise ValueError(
                    "Grace Period ต้องอยู่ระหว่าง 0 ถึง 1440 นาที"
                )

            # Parse time values
            from datetime import time

            start_time = time.fromisoformat(start_value)
            end_time = time.fromisoformat(end_value)

            if end_time <= start_time:
                raise ValueError(
                    "เวลาเลิกงานต้องมากกว่าเวลาเริ่มงาน"
                )

            with transaction.atomic():

                policy, created = OfficeWorkPolicy.objects.get_or_create(
                    department=department,
                    defaults={
                        "start_time": start_time,
                        "end_time": end_time,
                        "grace_period_minutes": grace_minutes,
                        "is_active": is_active,
                    }
                )

                if not created:
                    policy.start_time = start_time
                    policy.end_time = end_time
                    policy.grace_period_minutes = grace_minutes
                    policy.is_active = is_active

                    policy.full_clean()

                    policy.save(update_fields=[
                        "start_time",
                        "end_time",
                        "grace_period_minutes",
                        "is_active",
                        "updated_at",
                    ])

            messages.success(
                request,
                f"บันทึก Policy ของ {department.name} สำเร็จ "
                f"(End Time: {end_time.strftime('%H:%M')})"
            )

        except Department.DoesNotExist:
            messages.error(request, "ไม่พบ Department ที่เลือก")

        except (ValueError, TypeError) as e:
            messages.error(request, str(e))

        except ValidationError as e:
            messages.error(request, "; ".join(e.messages))

        return redirect("director_office_work_policy")

    # GET: Load departments and policies
    departments = Department.objects.filter(
        is_active=True
    ).order_by("name")

    policies = OfficeWorkPolicy.objects.filter(
        department__in=departments
    ).select_related("department")

    policy_map = {
        policy.department_id: policy
        for policy in policies
    }

    department_rows = []

    for department in departments:
        policy = policy_map.get(department.id)

        department_rows.append({
            "department": department,
            "policy": policy,
            "start_time": (
                policy.start_time.strftime("%H:%M")
                if policy else "08:00"
            ),
            "end_time": (
                policy.end_time.strftime("%H:%M")
                if policy else "17:00"
            ),
            "grace_period": (
                policy.grace_period_minutes
                if policy else 15
            ),
            "is_active": (
                policy.is_active
                if policy else True
            ),
            "is_configured": policy is not None,
        })

    context = {
        "department_rows": department_rows,
        "today": timezone.localdate(),
    }

    return render(
        request,
        "director_office_work_policy.html",
        context
    )
