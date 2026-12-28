import base64
from io import BytesIO
import calendar
import qrcode

from django.shortcuts import get_object_or_404
from django.urls import reverse


from django.db import transaction
from django.utils import timezone
from django.contrib import messages
from django.shortcuts import render, redirect
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST

from qrscan.models import PatrolPoint, PatrolAssignment
from qrscan.forms import (
    PatrolPointForm,
    PatrolAssignmentForm,
    PatrolAssignmentPointFormSet,
)
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.utils import timezone

from gpsscan.telegram_notify import notify_patrol_assignment

def staff_required(view_func):

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):

        profile = getattr(request.user, 'profile', None)

        # Superuser หรือ Staff เข้าใช้งานได้
        if not (
            request.user.is_superuser
            or (profile and profile.role == 'staff')
        ):
            messages.error(request, 'Permission denied.')
            return redirect('/')

        return view_func(request, *args, **kwargs)

    return wrapper

@staff_required
def staff_patrol_qr_print(request, pk):

    point = get_object_or_404(
        PatrolPoint,
        pk=pk
    )

    # =====================================
    # Activate QR Code
    # =====================================
    if not point.qr_is_active:

        point.qr_is_active = True

        point.save(
            update_fields=[
                'qr_is_active',
                'updated_at'
            ]
        )

    # =====================================
    # Generate QR URL
    # =====================================
    scan_url = request.build_absolute_uri(
        reverse(
            'patrol_scan_qr',
            kwargs={'token': point.qr_token}
        )
    )

    # =====================================
    # Generate QR Code Image
    # =====================================
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4
    )

    qr.add_data(scan_url)
    qr.make(fit=True)

    image = qr.make_image(
        fill_color='black',
        back_color='white'
    )

    buffer = BytesIO()

    image.save(
        buffer,
        format='PNG'
    )

    qr_base64 = base64.b64encode(
        buffer.getvalue()
    ).decode('utf-8')

    return render(
        request,
        'patrol_qr_print.html',
        {
            'point': point,
            'scan_url': scan_url,
            'qr_base64': qr_base64,
        }
    )

@staff_required
def staff_patrol_dashboard(request):

    context = {
        'total_points': PatrolPoint.objects.count(),
        'active_points': PatrolPoint.objects.filter(
            is_active=True
        ).count(),
        'total_assignments': PatrolAssignment.objects.count(),
        'pending_assignments': PatrolAssignment.objects.filter(
            status='pending'
        ).count(),
        'recent_assignments': PatrolAssignment.objects.prefetch_related(
            'assigned_users'
        )[:10],
    }

    return render(request, 'staff_patrol_dashboard.html', context)


# =====================================
# PATROL POINT MANAGEMENT
# =====================================

@staff_required
def staff_patrol_points(request):

    points = PatrolPoint.objects.all().order_by(
        '-created_at'
    )

    return render(request, 'staff_patrol_points.html', {'points': points})



@staff_required
def staff_patrol_point_create(request):

    if request.method == 'POST':

        form = PatrolPointForm(request.POST)

        if form.is_valid():

            with transaction.atomic():

                today = timezone.localdate()

                prefix = f"PC-{today.strftime('%Y%m%d')}"

                last_point = (
                    PatrolPoint.objects
                    .filter(code__startswith=f"{prefix}-")
                    .order_by('-code')
                    .first()
                )

                if last_point:
                    last_number = int(
                        last_point.code.split('-')[-1]
                    )
                    next_number = last_number + 1
                else:
                    next_number = 1

                point = form.save(commit=False)

                point.code = f"{prefix}-{next_number:04d}"
                point.created_by = request.user

                # เปิดใช้งาน QR Code อัตโนมัติ
                point.qr_is_active = True
                
                point.save()

            messages.success(
                request,
                'เพิ่มจุดตรวจเรียบร้อยแล้ว'
            )

            return redirect('staff_patrol_points')

    else:
        form = PatrolPointForm()

    return render(
        request,
        'patrol_point_form.html',
        {
            'form': form,
            'title': 'เพิ่มจุดตรวจ',
        }
    )
@staff_required
def staff_patrol_point_edit(request, pk):

    point = get_object_or_404(PatrolPoint, pk=pk)

    if request.method == 'POST':
        form = PatrolPointForm(request.POST, instance=point)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Patrol Point updated successfully.'
            )

            return redirect('staff_patrol_points')

    else:
        form = PatrolPointForm(instance=point)

    return render(request, 'patrol_point_form.html',
        {
            'form': form,
            'title': 'Edit Patrol Point',
            'point': point,
        }
    )
@staff_required
@require_POST
def staff_patrol_point_toggle(request, pk):

    point = get_object_or_404(
        PatrolPoint,
        pk=pk
    )

    point.is_active = not point.is_active

    point.qr_is_active = point.is_active

    point.save(update_fields=[
        'is_active',
        'qr_is_active',
        'updated_at'
    ])

    messages.success(
        request,
        'Patrol Point status updated.'
    )

    return redirect('staff_patrol_points')
    
@staff_required
# =====================================
# PATROL ASSIGNMENT CALENDAR
# =====================================

@staff_required
def staff_patrol_assignments(request):

    assignments = (
        PatrolAssignment.objects
        .prefetch_related(
            'assigned_users',
            'assignment_points__point'
        )
        .order_by('assigned_date', 'created_at')
    )

    events = []

    for item in assignments:

        events.append({
            'id': item.pk,
            'title': item.title,
            'date': item.assigned_date.isoformat(),
            'code': item.assignment_code,
            'status': item.status,
            'status_display': item.get_status_display(),
            'team': item.team_name or '',
            'total_points': item.total_points,
        })

    return render(request, 'staff_patrol_assignments.html',{
            'events': events,
            'today': timezone.localdate(),
        }
    )

# =====================================
# CREATE PATROL ASSIGNMENT
# =====================================

@staff_required
def staff_patrol_assignment_create(request):

    assignment = PatrolAssignment()

    if request.method == 'POST':

        form = PatrolAssignmentForm(request.POST)

        formset = PatrolAssignmentPointFormSet(
            request.POST,
            instance=assignment
        )

        if form.is_valid() and formset.is_valid():

            with transaction.atomic():

                # =====================================
                # สร้างเลขที่ใบงานอัตโนมัติ
                # PAT-YYYYMMDD-0001
                # =====================================

                today = timezone.localdate()

                prefix = f"PAT-{today.strftime('%Y%m%d')}"

                last_assignment = (
                    PatrolAssignment.objects
                    .filter(
                        assignment_code__startswith=f"{prefix}-"
                    )
                    .order_by('-assignment_code')
                    .first()
                )

                if last_assignment:

                    last_number = int(
                        last_assignment.assignment_code.split('-')[-1]
                    )

                    next_code = last_number + 1

                else:
                    next_code = 1

                # =====================================
                # SAVE ASSIGNMENT
                # =====================================

                assignment = form.save(commit=False)

                assignment.assignment_code = (
                    f"{prefix}-{next_code:04d}"
                )

                assignment.created_by = request.user

                assignment.save()

                form.save_m2m()

                # =====================================
                # SAVE PATROL POINTS
                # =====================================

                formset.instance = assignment

                formset.save()

                # =====================================
                # TELEGRAM NOTIFICATION
                # =====================================

                transaction.on_commit(
                    lambda: notify_patrol_assignment(assignment)
                )

            # =====================================
            # AJAX RESPONSE
            # =====================================

            if request.headers.get(
                'x-requested-with'
            ) == 'XMLHttpRequest':

                return JsonResponse({
                    'success': True,
                    'message': (
                        'Patrol Assignment created successfully.'
                    ),
                    'assignment_code': assignment.assignment_code,
                })

            # =====================================
            # NORMAL RESPONSE
            # =====================================

            messages.success(
                request,
                (
                    f'Patrol Assignment '
                    f'{assignment.assignment_code} '
                    f'created successfully.'
                )
            )

            return redirect('staff_patrol_assignments')

        # =====================================
        # AJAX FORM VALIDATION ERROR
        # =====================================

        if request.headers.get(
            'x-requested-with'
        ) == 'XMLHttpRequest':

            html = render_to_string(
                'staff_assignment_form.html',
                {
                    'form': form,
                    'formset': formset,
                    'title': 'Create Patrol Assignment',
                },
                request=request
            )

            return JsonResponse({
                'success': False,
                'html': html,
            }, status=400)

    else:

        selected_date = request.GET.get(
            'date',
            timezone.localdate().isoformat()
        )

        form = PatrolAssignmentForm(
            initial={
                'assigned_date': selected_date,
            }
        )

        formset = PatrolAssignmentPointFormSet(
            instance=assignment
        )

    # =====================================
    # AJAX GET FORM
    # =====================================

    if request.headers.get(
        'x-requested-with'
    ) == 'XMLHttpRequest':

        html = render_to_string(
            'staff_assignment_form.html',
            {
                'form': form,
                'formset': formset,
                'title': 'Create Patrol Assignment',
            },
            request=request
        )

        return JsonResponse({
            'success': True,
            'html': html,
        })

    # =====================================
    # NORMAL GET FORM
    # =====================================

    return render(
        request,
        'staff_assignment_form.html',
        {
            'form': form,
            'formset': formset,
            'title': 'Create Patrol Assignment',
        }
    )

# =====================================
# EDIT PATROL ASSIGNMENT
# =====================================

@staff_required
def staff_patrol_assignment_edit(request, pk):

    assignment = get_object_or_404(
        PatrolAssignment,
        pk=pk
    )

    if request.method == 'POST':

        form = PatrolAssignmentForm(
            request.POST,
            instance=assignment
        )

        formset = PatrolAssignmentPointFormSet(
            request.POST,
            instance=assignment
        )

        if form.is_valid() and formset.is_valid():

            with transaction.atomic():

                # =====================================
                # UPDATE ASSIGNMENT
                # =====================================

                updated_assignment = form.save(
                    commit=False
                )

                # คงเลขที่ใบงานเดิม
                updated_assignment.assignment_code = (
                    assignment.assignment_code
                )

                updated_assignment.save()

                form.save_m2m()

                # =====================================
                # UPDATE PATROL POINTS
                # =====================================

                formset.instance = updated_assignment

                formset.save()

            # =====================================
            # AJAX RESPONSE
            # =====================================

            if request.headers.get(
                'x-requested-with'
            ) == 'XMLHttpRequest':

                return JsonResponse({
                    'success': True,
                    'message': (
                        'Patrol Assignment updated successfully.'
                    ),
                    'assignment_code': assignment.assignment_code,
                })

            # =====================================
            # NORMAL RESPONSE
            # =====================================

            messages.success(
                request,
                (
                    f'Patrol Assignment '
                    f'{assignment.assignment_code} '
                    f'updated successfully.'
                )
            )

            return redirect(
                'staff_patrol_assignments'
            )

        # =====================================
        # AJAX VALIDATION ERROR
        # =====================================

        if request.headers.get(
            'x-requested-with'
        ) == 'XMLHttpRequest':

            html = render_to_string(
                'staff_assignment_form.html',
                {
                    'form': form,
                    'formset': formset,
                    'title': 'Edit Patrol Assignment',
                    'assignment': assignment,
                },
                request=request
            )

            return JsonResponse({
                'success': False,
                'html': html,
            }, status=400)

    else:

        form = PatrolAssignmentForm(
            instance=assignment
        )

        formset = PatrolAssignmentPointFormSet(
            instance=assignment
        )

    # =====================================
    # AJAX GET FORM
    # =====================================

    if request.headers.get(
        'x-requested-with'
    ) == 'XMLHttpRequest':

        html = render_to_string(
            'staff_assignment_form.html',
            {
                'form': form,
                'formset': formset,
                'title': 'Edit Patrol Assignment',
                'assignment': assignment,
            },
            request=request
        )

        return JsonResponse({
            'success': True,
            'html': html,
        })

    # =====================================
    # NORMAL GET FORM
    # =====================================

    return render(
        request,
        'staff_assignment_form.html',
        {
            'form': form,
            'formset': formset,
            'title': 'Edit Patrol Assignment',
            'assignment': assignment,
        }
    )


@staff_required
@require_POST
def staff_patrol_assignment_cancel(request, pk):

    assignment = get_object_or_404(
        PatrolAssignment,
        pk=pk
    )

    assignment.status = 'cancelled'
    assignment.save(update_fields=['status', 'updated_at'])

    messages.success(
        request,
        'Patrol Assignment cancelled.'
    )

    return redirect(
        'staff_patrol_assignments'
    )
