
from datetime import date

from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.shortcuts import render
from django.utils import timezone
from django.db.models import Prefetch

from gpsscan.models import Profile
from .models import (
    PatrolAssignment,
    PatrolAssignmentPoint,
    PatrolRecord,
)


User = get_user_model()


def monitoring_access(user):
    if not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    profile = Profile.objects.filter(user=user).first()

    return bool(
        profile and profile.role in ['staff', 'director']
    )


@login_required
def patrol_monitoring_dashboard(request):

    if not monitoring_access(request.user):
        from django.http import HttpResponseForbidden
        return HttpResponseForbidden(
            "You do not have permission to access Patrol Monitoring."
        )

    # -----------------------------
    # Date filter
    # -----------------------------
    selected_date = timezone.localdate()

    date_value = request.GET.get('date')

    if date_value:
        try:
            selected_date = date.fromisoformat(date_value)
        except ValueError:
            pass

    # -----------------------------
    # Assignment filter
    # -----------------------------
    assignments = (
        PatrolAssignment.objects
        .filter(assigned_date=selected_date)
        .prefetch_related(
            'assigned_users',
            'assignment_points__point'
        )
        .order_by('assignment_code')
    )

    assignment_id = request.GET.get('assignment')

    if assignment_id and assignment_id.isdigit():
        assignments = assignments.filter(pk=assignment_id)

    # -----------------------------
    # Officer filter
    # -----------------------------
    officer_id = request.GET.get('officer')

    if officer_id and officer_id.isdigit():
        assignments = assignments.filter(
            assigned_users__id=officer_id
        ).distinct()
    else:
        officer_id = ''

    assignment_list = list(assignments)

    # -----------------------------
    # Retrieve patrol records
    # -----------------------------
    assignment_ids = [
        assignment.id for assignment in assignment_list
    ]

    records = list(
        PatrolRecord.objects.filter(
            assignment_point__assignment_id__in=assignment_ids
        )
        .select_related(
            'officer',
            'assignment_point__point',
            'assignment_point__assignment'
        )
        .order_by('-scanned_at')
    )

    record_map = {
        (record.assignment_point_id, record.officer_id): record
        for record in records
    }

    # -----------------------------
    # Build monitoring tasks
    # -----------------------------
    task_rows = []
    officer_summary = {}

    for assignment in assignment_list:

        points = list(assignment.assignment_points.all())
        officers = list(assignment.assigned_users.all())

        for officer in officers:

            if officer_id and str(officer.id) != officer_id:
                continue

            summary = officer_summary.setdefault(
                officer.id,
                {
                    'officer': officer,
                    'assigned': 0,
                    'completed': 0,
                    'pending': 0,
                }
            )

            for item in points:

                record = record_map.get(
                    (item.id, officer.id)
                )

                summary['assigned'] += 1

                if record:
                    summary['completed'] += 1
                    status = 'completed'
                else:
                    summary['pending'] += 1
                    status = 'pending'

                task_rows.append({
                    'assignment': assignment,
                    'officer': officer,
                    'item': item,
                    'record': record,
                    'status': status,
                })

    # -----------------------------
    # Dashboard totals
    # -----------------------------
    total_tasks = len(task_rows)

    completed_tasks = sum(
        1 for row in task_rows
        if row['status'] == 'completed'
    )

    pending_tasks = total_tasks - completed_tasks

    completion_rate = (
        round(completed_tasks / total_tasks * 100, 1)
        if total_tasks else 0
    )

    # -----------------------------
    # Officer dropdown
    # -----------------------------
    officer_choices = (
        User.objects.filter(
            patrol_assignments__assigned_date=selected_date
        )
        .distinct()
        .order_by('username')
    )

    # -----------------------------
    # Context
    # -----------------------------
    context = {
        'selected_date': selected_date,
        'assignment_list': assignment_list,
        'officer_choices': officer_choices,
        'selected_officer': officer_id,

        'task_rows': task_rows,
        'officer_summary': officer_summary.values(),

        'records': records,

        'total_tasks': total_tasks,
        'completed_tasks': completed_tasks,
        'pending_tasks': pending_tasks,
        'completion_rate': completion_rate,
    }

    return render(
        request,
        'patrol_monitoring_dashboard.html',
        context
    )
