import json
import logging
import qrcode
import base64
from functools import wraps
from io import BytesIO

from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.urls import reverse
from django.http import HttpResponse, JsonResponse


from datetime import datetime, time, timedelta

from django.contrib.auth import authenticate, login
from django.db import transaction

from django.shortcuts import get_object_or_404, render, redirect

from django.utils import timezone
from django.views.decorators.http import require_POST

from gpsscan.models import Profile, Attendance, Office
from qrscan.utils import haversine
from qrscan.models import OfficeQRCode

from gpsscan.utils import get_punctuality_status
from django.db import transaction
from gpsscan.telegram_notify import notify_checkin_attendance

@require_POST
def logout_view(request):
        logout(request)
        messages.success(request, 'You have been logged out.')
    return redirect('login')
   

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


def generate_qr_image(url):

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)

    img = qr.make_image(
        fill_color="black",
        back_color="white"
    )

    buffer = BytesIO()
    img.save(buffer, format='PNG')

    return base64.b64encode(
        buffer.getvalue()
    ).decode('utf-8')


@login_required
@staff_required
def staff_qr_dashboard(request):

    offices = Office.objects.select_related(
        'location'
    ).all().order_by('name')

    office_data = []

    for office in offices:

        location = office.location

        valid_location = (
            location is not None
            and location.latitude is not None
            and location.longitude is not None
        )

        qr_codes = OfficeQRCode.objects.filter(
            office=office
        )

        qr_items = []

        for qr_code in qr_codes:

            scan_url = request.build_absolute_uri(
                reverse('scan_qr', kwargs={'token': qr_code.token})
            )

            qr_items.append({
                'object': qr_code,
                'image': generate_qr_image(scan_url),
                'url': scan_url,
            })

        office_data.append({
            'office': office,
            'valid_location': valid_location,
            'qr_items': qr_items,
        })

    return render(request, 'staff_qr_dashboard.html', {'office_data': office_data,})


@login_required
@require_POST
@staff_required
def create_office_qr(request):

    office_id = request.POST.get('office_id')
    action = request.POST.get('action')

    if action not in ['check_in', 'check_out']:
        messages.error(request, 'ประเภท QR ไม่ถูกต้อง')
        return redirect('staff_qr_dashboard')

    try:
        office = Office.objects.select_related(
            'location'
        ).get(pk=office_id)

    except Office.DoesNotExist:
        messages.error(request, 'ไม่พบสำนักงาน')
        return redirect('staff_qr_dashboard')

    location = office.location

    if (
        location is None
        or location.latitude is None
        or location.longitude is None
    ):
        messages.error(
            request,
            'สำนักงานนี้ยังไม่มีพิกัด GPS กรุณาตั้งค่าพิกัดก่อน'
        )
        return redirect('staff_qr_dashboard')

    qr_code, created = OfficeQRCode.objects.get_or_create(
        office=office,
        action=action,
        defaults={
            'created_by': request.user,
        }
    )

    if created:
        messages.success(request, 'สร้าง QR Code สำเร็จ')
    else:
        messages.info(
            request,
            'QR Code นี้มีอยู่แล้ว ระบบจะแสดง QR เดิม'
        )

    return redirect('staff_qr_dashboard')

def scan_qr(request, token):
    """
    เปิดหน้านี้เมื่อผู้ใช้สแกน QR จากกล้องมือถือ
    ถ้ายังไม่ Login จะแสดงหน้า Login
    """

    qr_code = get_object_or_404(
        OfficeQRCode.objects.select_related(
            'office',
            'office__location'
        ),
        token=token,
        is_active=True
    )

    location = qr_code.office.location

    if (
        location is None
        or location.latitude is None
        or location.longitude is None
    ):
        return render(
            request,
            'qr_error.html',
            {'message': 'สำนักงานนี้ยังไม่ได้กำหนดพิกัด GPS'}
        )

    # Login ด้วย Profile.user_code
    if request.method == 'POST':

        if request.user.is_authenticated:
            return redirect(
                'scan_qr',
                token=qr_code.token
            )

        user_code = request.POST.get('user_code', '').strip()
        password = request.POST.get('password', '')

        try:
            profile = Profile.objects.select_related(
                'user'
            ).get(user_code=user_code)

        except Profile.DoesNotExist:
            return render(
                request,
                'scan_login.html',
                {
                    'qr_code': qr_code,
                    'error': 'รหัสพนักงานหรือรหัสผ่านไม่ถูกต้อง'
                }
            )

        user = authenticate(
            request,
            username=profile.user.get_username(),
            password=password
        )

        if user is None:
            return render(
                request,
                'scan_login.html',
                {
                    'qr_code': qr_code,
                    'error': 'รหัสพนักงานหรือรหัสผ่านไม่ถูกต้อง'
                }
            )

        login(request, user)

        return redirect(
            'scan_qr',
            token=qr_code.token
        )

    # ถ้ายังไม่ Login ให้แสดงหน้า Login
    if not request.user.is_authenticated:
        return render(
            request,
            'scan_login.html',
            {'qr_code': qr_code}
        )

    # Login แล้ว แสดงหน้าขอ GPS
    return render(
        request,
        'scan_confirm.html',
        {
            'qr_code': qr_code,
            'office': qr_code.office,
            'action': qr_code.get_action_display(),
            'token': qr_code.token,
        }
    )

logger = logging.getLogger(__name__)
@login_required
@require_POST
def submit_qr_attendance(request, token):
    """
    รับพิกัด GPS และบันทึก Attendance
    โดยใช้ Office และ Action จาก QR Token เท่านั้น
    """
    #ตรวจพิกัดของสำนักงาน
    qr_code = get_object_or_404(
        OfficeQRCode.objects.select_related(
            'office',
            'office__location'
        ),
        token=token,
        is_active=True
    )

    location = qr_code.office.location

    if (
        location is None
        or location.latitude is None
        or location.longitude is None
    ):
        return JsonResponse({
            'success': False,
            'message': 'ไม่พบพิกัด GPS ของสำนักงาน'
        }, status=400)

    # 1. รับ GPS บนมือถือ
    try:
        data = json.loads(request.body)

        user_lat = float(data.get('latitude'))
        user_lon = float(data.get('longitude'))

        if not (
            -90 <= user_lat <= 90
            and -180 <= user_lon <= 180
        ):
            raise ValueError('Invalid GPS coordinates')

    except (ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({
            'success': False,
            'message': 'ข้อมูล GPS ไม่ถูกต้อง'
        }, status=400)

    # 2. คำนวณระยะจาก OfficeCheckIN ที่อยู่ใน QR
    distance_km = haversine(
        user_lat,
        user_lon,
        float(location.latitude),
        float(location.longitude)
    )

    distance_m = distance_km * 1000
    
    #3. กำหนดระยะที่อนุญาต
    allowed_distance_m = 500
    
    #คำนวณระยะจาก Office
    
    if distance_m > allowed_distance_m:
        return JsonResponse({
            'success': False,
            'message': 'คุณอยู่นอกพื้นที่สำนักงาน ไม่สามารถทำรายการได้',
            'distance_m': round(distance_m, 3),
            'allowed_distance_m': 500,
            'office': location.name
        }, status=400)

    # 4. กำหนดช่วงเวลาวันนี้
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

    # 5. ตรวจสอบและบันทึก
    try:
        with transaction.atomic():

            # Lock User ป้องกันการส่ง Request พร้อมกัน
            from django.contrib.auth import get_user_model
            User = get_user_model()

            User.objects.select_for_update().get(
                pk=request.user.pk
            )

            today_records = Attendance.objects.filter(
                user=request.user,
                att_time__gte=start_time,
                att_time__lt=end_time
            )

            if qr_code.action == 'check_in':

                already_checked_in = today_records.filter(
                    status='check_in'
                ).exists()

                if already_checked_in:
                    return JsonResponse({
                        'success': False,
                        'message': 'คุณได้ Check In วันนี้แล้ว ไม่สามารถ Check In ซ้ำได้'
                    }, status=400)

                attendance_status = 'check_in'

            elif qr_code.action == 'check_out':

                latest_checkin = today_records.filter(
                    status='check_in'
                ).order_by('-att_time').first()

                if latest_checkin is None:
                    return JsonResponse({
                        'success': False,
                        'message': 'ไม่พบ Check In วันนี้ กรุณา Check In ก่อน'
                    }, status=400)

                already_checked_out = today_records.filter(
                    status='check_out',
                    att_time__gt=latest_checkin.att_time
                ).exists()

                if already_checked_out:
                    return JsonResponse({
                        'success': False,
                        'message': 'คุณได้ Check Out แล้ว ไม่สามารถ Check Out ซ้ำได้'
                    }, status=400)

                attendance_status = 'check_out'

            else:
                return JsonResponse({
                    'success': False,
                    'message': 'ประเภท QR ไม่ถูกต้อง'
                }, status=400)

            # ==================================
            # 6. บันทึก Attendance ตารางเดิม
            # ==================================

            att_time = timezone.now()

            punctuality_status = None

            if attendance_status == 'check_in':
                punctuality_status = get_punctuality_status(
                    request.user,
                    att_time
                )

            attendance = Attendance.objects.create(
                user=request.user,
                office=qr_code.office,
                att_latitude=user_lat,
                att_longitude=user_lon,
                method='qrcode',
                att_time=att_time,
                status=attendance_status,
                punctuality_status=punctuality_status
            )
            # แจ้งเฉพาะ Check In ไม่แจ้ง Check Out
            if attendance_status == 'check_in':
                transaction.on_commit(
                    lambda: notify_checkin_attendance(attendance)
                )

            return JsonResponse({
                'success': True,
                'message': (
                    'Check In สำเร็จ'
                    if attendance_status == 'check_in'
                    else 'Check Out สำเร็จ'
                ),
                'office': location.name,
                'action': attendance_status,
                'distance_m': round(distance_m, 3),
                'att_time': timezone.localtime(
                    att_time
                ).strftime('%H:%M:%S')
            })

    except Exception:
        logger.exception('QR Attendance error')

        return JsonResponse({
            'success': False,
            'message': 'เกิดข้อผิดพลาดในการบันทึก Attendance'
        }, status=500)