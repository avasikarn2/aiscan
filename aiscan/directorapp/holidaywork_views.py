import calendar

from datetime import date, datetime
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.contrib import messages
from django.utils import timezone
from datetime import datetime, timedelta

from django.db import transaction
from django.core.exceptions import ValidationError

from gpsscan.models import Profile, Department, HolidayWorkSchedule

@login_required
def director_holiday_work_schedule(request):

    # =====================================
    # 1. Director Permission
    # =====================================
    try:
        profile = request.user.profile
    except Profile.DoesNotExist:
        return HttpResponseForbidden("ไม่มีข้อมูล Profile")

    if profile.role != "director":
        return HttpResponseForbidden(
            "คุณไม่มีสิทธิ์เข้าถึง Holiday Work Schedule"
        )

    # =====================================
    # 2. Month / Year Filter
    # =====================================
    today = timezone.localdate()

    try:
        year = int(request.GET.get("year", today.year))
        month = int(request.GET.get("month", today.month))

        if month < 1 or month > 12:
            raise ValueError

        if year < 2000 or year > 2100:
            raise ValueError

    except (ValueError, TypeError):
        year = today.year
        month = today.month

    first_day = date(year, month, 1)
    last_day = date(year, month, calendar.monthrange(year, month)[1])

    # =====================================
    # 3. Employee List
    # =====================================
    employees = Profile.objects.filter(
        role__in=["user", "staff"]
    ).select_related(
        "user",
        "department_name"
    ).order_by(
        "your_name"
    )

    # =====================================
    # 4. Schedule Data
    # =====================================
    schedules = HolidayWorkSchedule.objects.filter(
        work_date__range=(first_day, last_day),
        profile__role__in=["user", "staff"]
    ).select_related(
        "profile",
        "profile__user",
        "profile__department_name"
    ).order_by(
        "work_date",
        "profile__your_name"
    )

    # =====================================
    # 5. POST Actions
    # =====================================
    if request.method == "POST":

        action = request.POST.get("action", "")

        # ---------------------------------
        # Delete Schedule
        # ---------------------------------
        if action == "delete":

            schedule_id = request.POST.get("schedule_id")

            schedule = HolidayWorkSchedule.objects.filter(
                id=schedule_id,
                profile__role__in=["user", "staff"]
            ).first()

            if schedule:
                schedule.delete()
                messages.success(request, "ลบตารางวันทำงานเรียบร้อยแล้ว")
            else:
                messages.error(request, "ไม่พบข้อมูลตาราง")

            return redirect(
                f"{request.path}?year={year}&month={month}"
            )

        # ---------------------------------
        # Create / Update Schedule
        # ---------------------------------
        schedule_id = request.POST.get("schedule_id", "").strip()
        employee_id = request.POST.get("profile_id", "").strip()
        work_date_str = request.POST.get("work_date", "").strip()
        day_type = request.POST.get("day_type", "").strip()
        start_time = request.POST.get("start_time", "").strip()
        end_time = request.POST.get("end_time", "").strip()
        note = request.POST.get("note", "").strip()

        employee = Profile.objects.filter(
            id=employee_id,
            role__in=["user", "staff"]
        ).first()

        if not employee:
            messages.error(request, "กรุณาเลือกพนักงาน User / Staff")
            return redirect(
                f"{request.path}?year={year}&month={month}"
            )

        try:
            work_date = datetime.strptime(
                work_date_str, "%Y-%m-%d"
            ).date()
        except (ValueError, TypeError):
            messages.error(request, "รูปแบบวันที่ไม่ถูกต้อง")
            return redirect(
                f"{request.path}?year={year}&month={month}"
            )

        if day_type not in ["working", "day_off"]:
            messages.error(request, "ประเภทวันไม่ถูกต้อง")
            return redirect(
                f"{request.path}?year={year}&month={month}"
            )

        if schedule_id:
            schedule = HolidayWorkSchedule.objects.filter(
                id=schedule_id,
                profile__role__in=["user", "staff"]
            ).first()

            if not schedule:
                messages.error(request, "ไม่พบข้อมูลที่ต้องการแก้ไข")
                return redirect(
                    f"{request.path}?year={year}&month={month}"
                )
        else:
            schedule = HolidayWorkSchedule()

        schedule.profile = employee
        schedule.work_date = work_date
        schedule.day_type = day_type
        schedule.note = note or None

        if day_type == "working":
            if not start_time or not end_time:
                messages.error(
                    request,
                    "กรุณากำหนดเวลาเริ่มงานและเวลาเลิกงาน"
                )
                return redirect(
                    f"{request.path}?year={year}&month={month}"
                )

            try:
                schedule.start_time = datetime.strptime(
                    start_time, "%H:%M"
                ).time()

                schedule.end_time = datetime.strptime(
                    end_time, "%H:%M"
                ).time()

            except ValueError:
                messages.error(request, "รูปแบบเวลาไม่ถูกต้อง")
                return redirect(
                    f"{request.path}?year={year}&month={month}"
                )

        else:
            schedule.start_time = None
            schedule.end_time = None

        try:
            schedule.full_clean()
            schedule.save()

            messages.success(
                request,
                "บันทึก Holiday Work Schedule เรียบร้อยแล้ว"
            )

        except Exception as e:
            messages.error(request, str(e))

        return redirect(
            f"{request.path}?year={year}&month={month}"
        )

    # =====================================
    # 6. Calendar Grid
    # =====================================
    month_calendar = calendar.Calendar(
        firstweekday=6  # Sunday
    )

    calendar_days = month_calendar.monthdatescalendar(
        year, month
    )

    # =====================================
    # 7. Schedule Dictionary
    # =====================================
    schedule_by_date = {}

    for schedule in schedules:
        schedule_by_date.setdefault(
            schedule.work_date, []
        ).append(schedule)

    # =====================================
    # 8. Previous / Next Month
    # =====================================
    if month == 1:
        prev_year = year - 1
        prev_month = 12
    else:
        prev_year = year
        prev_month = month - 1

    if month == 12:
        next_year = year + 1
        next_month = 1
    else:
        next_year = year
        next_month = month + 1

    # =====================================
    # 9. Render
    # =====================================
    context = {
        "year": year,
        "month": month,
        "month_name": calendar.month_name[month],

        "calendar_days": calendar_days,
        "schedule_by_date": schedule_by_date,

        "employees": employees,
        "schedules": schedules,

        "prev_year": prev_year,
        "prev_month": prev_month,
        "next_year": next_year,
        "next_month": next_month,

        "today": today,
    }

    return render(request, "holiday_work_schedule.html",
        context
    )

@login_required
def director_bulk_holiday_schedule(request):

    # =========================================
    # 1. Permission
    # =========================================
    try:
        profile = request.user.profile
    except Profile.DoesNotExist:
        return HttpResponseForbidden("ไม่มีข้อมูล Profile")

    if profile.role != "director":
        return HttpResponseForbidden(
            "คุณไม่มีสิทธิ์จัดการ Bulk Holiday Schedule"
        )

    employees = Profile.objects.filter(
        role__in=["user", "staff"]
    ).select_related(
        "user",
        "department_name"
    ).order_by("your_name")

    departments = Department.objects.filter(
        is_active=True
    ).order_by("name")

    context = {
        "employees": employees,
        "departments": departments,
        "preview": None,
    }

    if request.method != "POST":
        return render(
            request,
            "bulk_holiday_schedule.html",
            context
        )

    # =========================================
    # 2. Read Form
    # =========================================
    action = request.POST.get("action", "preview")

    holiday_name = request.POST.get(
        "holiday_name", ""
    ).strip()

    start_date_str = request.POST.get(
        "start_date", ""
    ).strip()

    end_date_str = request.POST.get(
        "end_date", ""
    ).strip()

    day_type = request.POST.get(
        "day_type", ""
    ).strip()

    target_type = request.POST.get(
        "target_type", ""
    ).strip()

    department_id = request.POST.get(
        "department_id", ""
    ).strip()

    profile_ids = request.POST.getlist("profile_ids")

    start_time_str = request.POST.get(
        "start_time", ""
    ).strip()

    end_time_str = request.POST.get(
        "end_time", ""
    ).strip()

    conflict_policy = request.POST.get(
        "conflict_policy", "skip"
    ).strip()

    note = request.POST.get("note", "").strip()

    # =========================================
    # 3. Validate Basic Data
    # =========================================
    errors = []

    if not holiday_name:
        errors.append("กรุณาระบุชื่อวันหยุดหรือกิจกรรม")

    if len(holiday_name) > 255:
        errors.append("ชื่อรายการต้องไม่เกิน 255 ตัวอักษร")

    try:
        start_date = datetime.strptime(
            start_date_str, "%Y-%m-%d"
        ).date()

        end_date = datetime.strptime(
            end_date_str, "%Y-%m-%d"
        ).date()

        if end_date < start_date:
            errors.append("วันที่สิ้นสุดต้องไม่ก่อนวันที่เริ่มต้น")

        elif (end_date - start_date).days > 365:
            errors.append("เลือกช่วงเวลาได้ไม่เกิน 366 วัน")

    except ValueError:
        start_date = None
        end_date = None
        errors.append("กรุณาระบุวันที่ให้ถูกต้อง")

    if day_type not in ["working", "day_off"]:
        errors.append("ประเภทวันไม่ถูกต้อง")

    if target_type not in [
        "all",
        "department",
        "selected",
    ]:
        errors.append("กลุ่มพนักงานไม่ถูกต้อง")

    if conflict_policy not in ["skip", "replace"]:
        errors.append("นโยบายจัดการข้อมูลเดิมไม่ถูกต้อง")

    start_time = None
    end_time = None

    if day_type == "working":

        try:
            start_time = datetime.strptime(
                start_time_str, "%H:%M"
            ).time()

            end_time = datetime.strptime(
                end_time_str, "%H:%M"
            ).time()

            if end_time <= start_time:
                errors.append(
                    "เวลาเลิกงานต้องอยู่หลังเวลาเริ่มงาน"
                )

        except ValueError:
            errors.append(
                "กรุณากำหนดเวลาเริ่มงานและเลิกงาน"
            )

    if errors:
        context["errors"] = errors
        context["form_data"] = request.POST

        return render(
            request,
            "bulk_holiday_schedule.html",
            context
        )

    # =========================================
    # 4. Select Employees
    # =========================================
    if target_type == "all":

        target_employees = employees

    elif target_type == "department":

        if not department_id:
            context["errors"] = [
                "กรุณาเลือก Department"
            ]
            context["form_data"] = request.POST

            return render(
                request,
                "directorapp/bulk_holiday_schedule.html",
                context
            )

        target_employees = employees.filter(
            department_name_id=department_id
        )

    else:

        if not profile_ids:
            context["errors"] = [
                "กรุณาเลือกพนักงานอย่างน้อย 1 คน"
            ]
            context["form_data"] = request.POST

            return render(
                request,
                "bulk_holiday_schedule.html",
                context
            )

        target_employees = employees.filter(
            id__in=profile_ids
        )

    target_employees = list(target_employees)

    if not target_employees:
        context["errors"] = [
            "ไม่พบพนักงานในกลุ่มที่เลือก"
        ]
        context["form_data"] = request.POST

        return render(
            request,
            "bulk_holiday_schedule.html",
            context
        )

    # =========================================
    # 5. Generate Date Range
    # =========================================
    total_days = (end_date - start_date).days + 1

    work_dates = [
        start_date + timedelta(days=i)
        for i in range(total_days)
    ]

    employee_ids = [
        employee.id for employee in target_employees
    ]

    existing_schedules = HolidayWorkSchedule.objects.filter(
        profile_id__in=employee_ids,
        work_date__range=(start_date, end_date),
    )

    existing_map = {
        (item.profile_id, item.work_date): item
        for item in existing_schedules
    }

    total_slots = len(target_employees) * len(work_dates)

    existing_count = len(existing_map)
    new_count = total_slots - existing_count

    if conflict_policy == "replace":
        update_count = existing_count
        skip_count = 0
    else:
        update_count = 0
        skip_count = existing_count

    # =========================================
    # 6. Preview Data
    # =========================================
    preview = {
        "holiday_name": holiday_name,
        "start_date": start_date,
        "end_date": end_date,
        "day_type": day_type,
        "target_type": target_type,
        "employee_count": len(target_employees),
        "date_count": len(work_dates),
        "total_slots": total_slots,
        "new_count": new_count,
        "existing_count": existing_count,
        "update_count": update_count,
        "skip_count": skip_count,
        "save_count": new_count + update_count,
        "conflict_policy": conflict_policy,
        "employees": target_employees,
        "work_dates": work_dates,
    }

    context["preview"] = preview
    context["form_data"] = request.POST

    # =========================================
    # 7. Preview Only
    # =========================================
    if action == "preview":

        return render(
            request,
            "bulk_holiday_schedule.html",
            context
        )

    # =========================================
    # 8. Confirm and Save
    # =========================================
    if action == "save":

        saved_count = 0
        skipped_count = 0

        try:
            with transaction.atomic():

                for employee in target_employees:

                    for work_date in work_dates:

                        existing = existing_map.get(
                            (employee.id, work_date)
                        )

                        if existing and conflict_policy == "skip":
                            skipped_count += 1
                            continue

                        schedule = existing or HolidayWorkSchedule()

                        schedule.profile = employee
                        schedule.work_date = work_date
                        schedule.day_type = day_type

                        # เก็บชื่อวันหยุดไว้ใน note
                        schedule.note = (
                            f"{holiday_name} - {note}"
                            if note else holiday_name
                        )

                        if day_type == "working":
                            schedule.start_time = start_time
                            schedule.end_time = end_time
                        else:
                            schedule.start_time = None
                            schedule.end_time = None

                        schedule.full_clean()
                        schedule.save()

                        saved_count += 1

            messages.success(
                request,
                f"บันทึกสำเร็จ {saved_count} รายการ "
                f"และข้ามรายการเดิม {skipped_count} รายการ"
            )

            return redirect(
                "director_bulk_holiday_schedule"
            )

        except ValidationError as e:

            messages.error(
                request,
                f"ไม่สามารถบันทึกข้อมูลได้: {e}"
            )

        except Exception as e:

            messages.error(
                request,
                f"เกิดข้อผิดพลาด: {e}"
            )

    return render(
        request,
        "bulk_holiday_schedule.html",
        context
    )
