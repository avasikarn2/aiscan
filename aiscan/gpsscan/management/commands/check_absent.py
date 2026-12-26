
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from gpsscan.models import (
    Profile,
    Attendance,
    OfficeWorkPolicy,
    EmployeeWorkSchedule,
    HolidayWorkSchedule,
)


class Command(BaseCommand):
    help = "Automatically create absent attendance records"

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            type=str,
            help="Target date in YYYY-MM-DD format. Default: today",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview without creating Attendance records",
        )

    def handle(self, *args, **options):
        tz = timezone.get_current_timezone()
        now = timezone.localtime(timezone.now(), tz)

        # Target date
        if options["date"]:
            try:
                target_date = datetime.strptime(
                    options["date"], "%Y-%m-%d"
                ).date()
            except ValueError:
                raise CommandError("Date must use YYYY-MM-DD format")
        else:
            target_date = now.date()

        dry_run = options["dry_run"]

        self.stdout.write(
            self.style.NOTICE(
                f"Automatic Absent Checker: {target_date}"
            )
        )

        # Load active Department Policies
        policies = OfficeWorkPolicy.objects.filter(
            is_active=True
        ).select_related("department")

        policy_map = {
            policy.department_id: policy
            for policy in policies
        }

        # Load employees
        profiles = Profile.objects.filter(
            role__in=["user", "staff", "shiftworker"]
        ).select_related(
            "user",
            "department_name",
        )

        # Load Shift Worker schedules for target date
        shift_schedules = {
            schedule.profile_id: schedule
            for schedule in EmployeeWorkSchedule.objects.filter(
                work_date=target_date,
                profile__role="shiftworker",
            )
        }
        # Load Holiday Work Schedules for User / Staff
        holiday_schedules = {
            schedule.profile_id: schedule
            for schedule in HolidayWorkSchedule.objects.filter(
                work_date=target_date,
                profile__role__in=["user", "staff"],
            )
        }

        # Local day boundaries
        day_start = timezone.make_aware(
            datetime.combine(target_date, time.min),
            tz,
        )
        day_end = timezone.make_aware(
            datetime.combine(
                target_date + timedelta(days=1),
                time.min,
            ),
            tz,
        )

        created_count = 0
        skipped_count = 0

        for profile in profiles:

            # Must have a Department
            if not profile.department_name_id:
                skipped_count += 1
                continue

            # Must have an active Department Policy
            policy = policy_map.get(profile.department_name_id)

            if not policy:
                skipped_count += 1
                continue
                
            # Determine employee's work end time
            # Initialize end_time
            end_time = None
            if profile.role in ["user", "staff"]:

                # ----------------------------------
                # Office Staff: Check Holiday Override
                # ----------------------------------

                holiday_schedule = holiday_schedules.get(profile.id)

                if holiday_schedule:

                    # Explicit Day Off
                    if holiday_schedule.day_type == "day_off":
                        skipped_count += 1
                        continue

                     # Explicit Working Day
                    elif holiday_schedule.day_type == "working":

                        if not holiday_schedule.end_time:
                            skipped_count += 1
                            continue

                        end_time = holiday_schedule.end_time

                    else:
                        skipped_count += 1
                        continue
                else:

                    # Default Monday-Friday only
                    if target_date.weekday() >= 5:
                        skipped_count += 1
                        continue

                end_time = policy.end_time

            elif profile.role == "shiftworker":

                # ----------------------------------
                # Shift Worker: Existing Logic
                # ----------------------------------

                schedule = shift_schedules.get(profile.id)

                if not schedule:
                    skipped_count += 1
                    continue

                # Day Off or Not Set: no absent
                if schedule.day_type != "working":
                    skipped_count += 1
                    continue

                if not schedule.end_time:
                    skipped_count += 1
                    continue

                end_time = schedule.end_time

            else:
                skipped_count += 1
                continue
            # Ensure end_time is available
            if end_time is None:
                skipped_count += 1
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipped {profile.user.username}: "
                        "No valid work end time"
                    )
                )
                continue
            # Calculate end time + grace period
            work_end = timezone.make_aware(
                datetime.combine(target_date, end_time),
                tz,
            )

            absent_deadline = work_end + timedelta(
                minutes=policy.grace_period_minutes
            )

            # Do not create absent before the deadline
            if now < absent_deadline:
                skipped_count += 1
                continue

            # Check existing Attendance records for this day
            existing_records = Attendance.objects.filter(
                user_id=profile.user_id,
                att_time__gte=day_start,
                att_time__lt=day_end,
            )

            # Existing check-in, leave or absent
            if existing_records.filter(
                status__in=["check_in", "leave", "absent"]
            ).exists():
                skipped_count += 1
                continue

            # Create absent record
            if dry_run:
                self.stdout.write(
                    f"[DRY RUN] Absent: {profile.user.username}"
                )
                created_count += 1
                continue

            try:
                with transaction.atomic():
                    # Check again inside transaction
                    already_exists = Attendance.objects.filter(
                        user_id=profile.user_id,
                        att_time__gte=day_start,
                        att_time__lt=day_end,
                        status__in=["check_in", "leave", "absent"],
                    ).exists()

                    if already_exists:
                        skipped_count += 1
                        continue

                    attendance = Attendance(
                        user_id=profile.user_id,
                        status="absent",
                        method="automatic",
                        att_time=absent_deadline,
                        office=None,
                        created_by=None,
                        note="Automatically created by Absent Checker",
                    )

                    attendance.full_clean()
                    attendance.save()

                    created_count += 1

                    self.stdout.write(
                        self.style.SUCCESS(
                            f"Absent created: {profile.user.username}"
                        )
                    )

            except ValidationError as error:
                skipped_count += 1
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipped {profile.user.username}: {error}"
                    )
                )

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                f"Completed. Created/Preview: {created_count}, "
                f"Skipped: {skipped_count}"
            )
        )
