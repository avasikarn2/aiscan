
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import render, get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from gpsscan.telegram_notify import notify_patrol_checkin
from gpsscan.models import Profile

from qrscan.utils import haversine

from .models import (
    PatrolPoint,
    PatrolAssignment,
    PatrolAssignmentPoint,
    PatrolRecord,
)


MAX_GPS_ACCURACY_METERS = 100


@require_http_methods(["GET", "POST"])
def patrol_scan_qr(request, token):

    point = get_object_or_404(
        PatrolPoint,
        qr_token=token
    )

    # ตรวจสอบสถานะจุดตรวจ
    if not point.is_active:
        return render(
            request,
            'patrol_error.html',
            {
                'error': 'This Patrol Point is inactive.'
            }
        )

    # ตรวจสอบสถานะ QR Code
    if not point.qr_is_active:
        return render(
            request,
            'patrol_error.html',
            {
                'error': 'This QR Code is inactive.'
            }
        )

    # ตรวจสอบ GPS
    if point.latitude is None or point.longitude is None:
        return render(
            request,
            'patrol_error.html',
            {
                'error': 'Patrol Point GPS coordinates are not configured.'
            }
        )


    # =====================================
    # LOGIN USING EMPLOYEE CODE
    # =====================================

    if not request.user.is_authenticated:

        if request.method == 'POST':

            user_code = request.POST.get('user_code', '').strip()
            password = request.POST.get('password', '')

            profile = (
                Profile.objects
                .select_related('user')
                .filter(user_code=user_code)
                .first()
            )

            if profile:
                user = authenticate(
                    request,
                    username=profile.user.get_username(),
                    password=password
                )

                if user is not None:
                    login(request, user)
                    return redirect(
                        'patrol_scan_qr',
                        token=token
                    )

            return render(
                request,
                'patrol_login.html',
                {
                    'point': point,
                    'error': 'Invalid Employee Code or Password.'
                }
            )

        return render(
            request,
            'patrol_login.html',
            {'point': point}
        )

    # =====================================
    # FIND ASSIGNMENT FOR THIS OFFICER
    # =====================================

    eligible_points = (
        PatrolAssignmentPoint.objects
        .filter(
            point=point,
            assignment__assigned_users=request.user,
            assignment__assigned_date=timezone.localdate(),
            assignment__status__in=['pending', 'in_progress']
        )
        .select_related('assignment', 'point')
        .order_by('assignment__created_at')
    )

    if not eligible_points.exists():

        return render(
            request,
            'patrol_error.html',
            {
                'error': (
                    'This Patrol Point is not assigned to you '
                    'for today, or the assignment is no longer active.'
                )
            }
        )

    # =====================================
    # SUBMIT PATROL RECORD
    # =====================================

    if request.method == 'POST':

        assignment_point_id = request.POST.get(
            'assignment_point_id'
        )

        assignment_point = get_object_or_404(
            eligible_points,
            pk=assignment_point_id
        )

        try:
            latitude = float(request.POST.get('latitude'))
            longitude = float(request.POST.get('longitude'))
            accuracy = float(request.POST.get('accuracy'))

        except (TypeError, ValueError):
            return render(
                request,
                'patrol_error.html',
                {'error': 'Invalid GPS information.'}
            )

        if not (
            -90 <= latitude <= 90
            and -180 <= longitude <= 180
            and 0 <= accuracy <= 100000
        ):
            return render(
                request,
                'patrol_error.html',
                {'error': 'GPS coordinates are invalid.'}
            )

        if accuracy > MAX_GPS_ACCURACY_METERS:
            return render(
                request,
                'patrol_error.html',
                {
                    'error': (
                        'GPS accuracy is too low. '
                        'Please try again in an open area.'
                    )
                }
            )

        distance_km = haversine(
            latitude,
            longitude,
            point.latitude,
            point.longitude
        )

        distance_meters = distance_km * 1000

        if distance_meters > point.radius_meters:
            return render(
                request,
                'patrol_error.html',
                {
                    'error': (
                        f'You are outside the permitted area. '
                        f'Distance: {distance_meters:.1f} meters.'
                    )
                }
            )

        # =================================
        # SAVE RECORD
        # =================================

        with transaction.atomic():

            locked_item = (
                PatrolAssignmentPoint.objects
                .select_for_update()
                .select_related('assignment')
                .get(pk=assignment_point.pk)
            )

            record, created = PatrolRecord.objects.get_or_create(
                assignment_point=locked_item,
                officer=request.user,
                defaults={
                    'latitude': latitude,
                    'longitude': longitude,
                    'distance_meters': distance_meters,
                    'gps_accuracy': accuracy,
                    'scanned_at': timezone.now(),
                }
            )

            if not created:
                return render(
                    request,
                    'patrol_error.html',
                    {
                        'error': (
                            'You have already completed this '
                            'Patrol Point for this assignment.'
                        )
                    }
                )

            assignment = locked_item.assignment

            if assignment.status == 'pending':
                assignment.status = 'in_progress'

            assigned_user_ids = list(
                assignment.assigned_users.values_list(
                    'id',
                    flat=True
                )
            )

            total_points = assignment.assignment_points.count()

            total_required = (
                total_points * len(assigned_user_ids)
            )

            completed_records = PatrolRecord.objects.filter(
                assignment_point__assignment=assignment,
                officer_id__in=assigned_user_ids
            ).count()

            if (
                total_required > 0
                and completed_records >= total_required
            ):
                assignment.status = 'completed'

            assignment.save(
                update_fields=['status', 'updated_at']
            )
        # ==================================
        # Telegram Notification
        # หลัง Transaction สำเร็จ
        # ==================================

        notify_patrol_checkin(record)


        return render(
            request,
            'patrol_success.html',
            {
                'point': point,
                'assignment': assignment,
                'record': record,
            }
        )

      
    # =====================================
    # DISPLAY ASSIGNMENT CHOICES
    # =====================================

    choices = []

    for item in eligible_points:

        existing_record = PatrolRecord.objects.filter(
            assignment_point=item,
            officer=request.user
        ).first()

        choices.append({
            'item': item,
            'record': existing_record,
        })

    return render(request, 'patrol_scan.html', {
            'point': point,
            'choices': choices,
        }
    )
