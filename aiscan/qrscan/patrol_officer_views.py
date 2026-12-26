
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404
from django.utils import timezone

import math

from .models import (
    PatrolAssignment,
    PatrolAssignmentPoint,
    PatrolRecord,
)


@login_required
def my_patrol_assignments(request):

    assignments = (
        PatrolAssignment.objects
        .filter(assigned_users=request.user)
        .prefetch_related(
            'assignment_points__point'
        )
        .order_by('-assigned_date')
    )

    return render(
        request,
        'my_patrol_assignments.html',
        {
            'assignments': assignments,
            'today': timezone.localdate(),
        }
    )

@login_required
def my_patrol_assignment_detail(request, pk):

    # ==================================
    # 1. ตรวจสอบสิทธิ์ Assignment
    # ==================================
    assignment = get_object_or_404(
        PatrolAssignment.objects.filter(
            assigned_users=request.user
        ).prefetch_related(
            'assignment_points__point'
        ),
        pk=pk
    )

    # ==================================
    # 2. ดึง Patrol Points ตามลำดับ
    # ==================================
    points = assignment.assignment_points.all().order_by(
        'sequence'
    )

    # ==================================
    # 3. ดึงประวัติการตรวจของ Officer
    # ==================================
    records = PatrolRecord.objects.filter(
        assignment_point__assignment=assignment,
        officer=request.user
    )

    record_map = {
        record.assignment_point_id: record
        for record in records
    }

    # ==================================
    # 4. เตรียมข้อมูลแต่ละ Patrol Point
    # ==================================
    point_rows = []

    for item in points:

        record = record_map.get(item.pk)
        point = item.point

        map_url = None
        latitude = point.latitude
        longitude = point.longitude

        # ตรวจสอบพิกัด GPS
        if latitude is not None and longitude is not None:

            try:
                lat = float(latitude)
                lon = float(longitude)

                if (
                    math.isfinite(lat)
                    and math.isfinite(lon)
                    and -90 <= lat <= 90
                    and -180 <= lon <= 180
                ):
                    map_url = (
                        f"https://www.google.com/maps?q={lat},{lon}"
                    )

            except (TypeError, ValueError):
                map_url = None

        point_rows.append({
            'item': item,
            'record': record,
            'map_url': map_url,
        })

    # ==================================
    # 5. คำนวณ Inspection Progress
    # ==================================
    completed_count = sum(
        1 for row in point_rows
        if row['record']
    )

    total_points = len(point_rows)
    
    pending_count = total_points - completed_count
    # ==================================
    # 6. Render Template
    # ==================================
    return render(
        request,
        'my_patrol_assignment_detail.html',
        {
            'assignment': assignment,
            'point_rows': point_rows,
            'total_points': total_points,
            'pending_count': pending_count,
            'completed_count': completed_count,
        }
    )
