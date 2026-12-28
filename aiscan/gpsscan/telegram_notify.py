 
import requests
from django.conf import settings
from django.utils import timezone

from gpsscan.models import Profile


def telegram_notify(message):
    token = settings.TELEGRAM_BOT_TOKEN.strip()
    chat_id = settings.TELEGRAM_MAIN_STAFF_CHAT_ID

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    payload = {
        'chat_id': chat_id,
        'text': message,
    }

    try:
        response = requests.post(
            url,
            json=payload,
            timeout=10
        )
        response.raise_for_status()
        return response.json()

    except requests.RequestException as e:
        print(f"Telegram notification error: {e}")
        return None


def notify_checkin_attendance(attendance):
    """
    แจ้งเตือน Main Staff เมื่อมีการ Check In สำเร็จ
    """

    try:
        profile = Profile.objects.filter(
            user=attendance.user
        ).first()

        employee_name = (
            profile.your_name
            if profile and profile.your_name
            else attendance.user.get_full_name()
            or attendance.user.username
        )

        user_code = (
            profile.user_code
            if profile and profile.user_code
            else "-"
        )

        office_name = "-"

        if attendance.office_id:
            office = attendance.office

            if office.location_id:
                office_name = office.location.name
            else:
                office_name = office.name

        local_time = timezone.localtime(attendance.att_time)

        if attendance.method == 'manual':
            method_name = "Web GPS Manual"
        elif attendance.method == 'qrcode':
            method_name = "Office QR Code"
        else:
            method_name = attendance.method

        if attendance.punctuality_status == 'late':
            punctuality = "Late"
        elif attendance.punctuality_status == 'on_time':
            punctuality = "On Time"
        else:
            punctuality = "-"

        latitude = (
            attendance.att_latitude
            if attendance.att_latitude is not None
            else "-"
        )

        longitude = (
            attendance.att_longitude
            if attendance.att_longitude is not None
            else "-"
        )

        message = (
            "🔔 EMPLOYEE CHECK IN\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"👤 Name: {employee_name}\n"
            f"🆔 Employee Code: {user_code}\n"
            f"🏢 Office: {office_name}\n"
            f"📅 Date: {local_time.strftime('%d/%m/%Y')}\n"
            f"🕒 Time: {local_time.strftime('%H:%M:%S')}\n"
            f"📌 Status: {punctuality}\n"
            f"📱 Method: {method_name}\n"
            f"🌐 Latitude: {latitude}\n"
            f"🌐 Longitude: {longitude}\n"
            "━━━━━━━━━━━━━━━━━━"
        )

        return telegram_notify(message)

    except Exception as e:
        # ป้องกันปัญหาการแจ้งเตือนกระทบการ Check In
        print(f"Check-in Telegram notification error: {e}")
        return None

def notify_patrol_checkin(record):
    """
    แจ้ง Main Staff และเจ้าของ Patrol Point
    เมื่อ Officer Check In Patrol Point สำเร็จ
    """

    try:
        profile = Profile.objects.filter(
            user=record.officer
        ).first()

        officer_name = (
            profile.your_name
            if profile and profile.your_name
            else record.officer.get_full_name()
            or record.officer.username
        )

        user_code = (
            profile.user_code
            if profile and profile.user_code
            else "-"
        )

        assignment_point = record.assignment_point
        assignment = assignment_point.assignment
        point = assignment_point.point

        scanned_at = timezone.localtime(record.scanned_at)

        message = (
            "🚨 PATROL CHECK IN\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"👮 Officer: {officer_name}\n"
            f"🆔 Officer Code: {user_code}\n"
            f"📋 Assignment: {assignment.title}\n"
            f"🔖 Assignment Code: {assignment.assignment_code}\n"
            f"📍 Patrol Point: {point.name}\n"
            f"🔢 Point Code: {point.code}\n"
            f"📅 Date: {scanned_at.strftime('%d/%m/%Y')}\n"
            f"🕒 Time: {scanned_at.strftime('%H:%M:%S')}\n"
            f"📏 Distance: {record.distance_meters} meters\n"
            f"🎯 GPS Accuracy: {record.gps_accuracy} meters\n"
            f"🌐 Latitude: {record.latitude}\n"
            f"🌐 Longitude: {record.longitude}\n"
            "━━━━━━━━━━━━━━━━━━"
        )

        # ==========================================
        # 1. แจ้ง Main Staff (ระบบเดิม)
        # ==========================================
        main_staff_result = None

        try:
            main_staff_result = telegram_notify(message)

        except Exception as e:
            print(
                f"Main Staff Patrol Telegram error: {e}"
            )

        # ==========================================
        # 2. แจ้งเจ้าของ Patrol Point
        # ==========================================
        point_owner_result = None

        point_chat_id = (
            point.telegram_chat_id.strip()
            if point.telegram_chat_id
            else ""
        )

        if point_chat_id:

            try:
                owner_message = (
                    "🔔 PATROL เจ้าหน้าที่มาตรวจตู้แดงแล้ว\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    f"📍 Your Patrol Point: {point.name}\n"
                    f"🔢 Point Code: {point.code}\n\n"
                    f"{message}"
                )

                point_owner_result = telegram_notify_to_chat(
                    owner_message,
                    point_chat_id
                )

            except Exception as e:
                print(
                    f"Patrol Point Owner Telegram error "
                    f"({point.code}): {e}"
                )

        else:
            print(
                f"Telegram skipped: Patrol Point "
                f"{point.code} has no Chat ID."
            )

        # ==========================================
        # 3. Return Results
        # ==========================================
        return {
            'main_staff': main_staff_result,
            'point_owner': point_owner_result,
        }

    except Exception as e:
        print(
            f"Patrol Telegram notification error: {e}"
        )
        return None
        
# สำหรับ ฟังก์ชันส่ง Telegram ไปยัง Officer รายบุคคล     
def telegram_notify_to_chat(message, chat_id):
    """
    ส่ง Telegram ไปยัง Chat ID รายบุคคล
    """

    token = settings.TELEGRAM_BOT_TOKEN.strip()

    if not chat_id:
        return None

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    payload = {
        'chat_id': chat_id,
        'text': message,
    }

    try:
        response = requests.post(
            url,
            json=payload,
            timeout=10
        )
        response.raise_for_status()
        return response.json()

    except requests.RequestException as e:
        print(f"Telegram individual notification error: {e}")
        return None
        
#ฟังก์ชันแจ้งเตือนเมื่อ Staff สร้าง Patrol Assignment ข้อสำคัญ: Officer แต่ละคนต้องเปิดแชทกับ Telegram Bot และกด Start ก่อน เพื่อให้ Bot สามารถส่งข้อความถึง Chat ID ของแต่ละคนได้
def notify_patrol_assignment(assignment):
    """
    แจ้ง Telegram ไปยัง Officer แต่ละคน
    พร้อม Google Maps Link ของ Patrol Points
    """

    officers = assignment.assigned_users.all().select_related(
        'profile'
    )

    # ดึง Patrol Points ตามลำดับ
    assignment_points = (
        assignment.assignment_points
        .select_related('point')
        .order_by('sequence')
    )

    # สร้างรายการ Patrol Point
    point_messages = []

    for index, item in enumerate(assignment_points, start=1):

        point = item.point

        if point.latitude is not None and point.longitude is not None:

            map_url = (
                f"https://www.google.com/maps"
                f"?q={point.latitude},{point.longitude}"
            )

            point_messages.append(
                f"{index}. {point.name}\n"
                f"📍 {map_url}"
            )

        else:
            point_messages.append(
                f"{index}. {point.name}\n"
                f"⚠️ GPS location unavailable"
            )

    points_text = (
        "\n\n".join(point_messages)
        if point_messages
        else "No Patrol Points assigned."
    )

    results = []

    for officer in officers:

        try:

            profile = Profile.objects.filter(
                user=officer
            ).first()

            if not profile or not profile.telegram_chat_id:
                print(
                    f"Telegram skipped: "
                    f"{officer.username} has no Telegram Chat ID"
                )
                continue

            officer_name = (
                profile.your_name
                or officer.get_full_name()
                or officer.username
            )

            message = (
                "🚨 NEW PATROL ASSIGNMENT\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"👮 Officer: {officer_name}\n"
                f"🆔 Officer Code: {profile.user_code or '-'}\n"
                f"📋 Assignment: {assignment.title}\n"
                f"🔖 Assignment Code: {assignment.assignment_code}\n"
                f"📅 Date: {assignment.assigned_date.strftime('%d/%m/%Y')}\n"
                f"👥 Team: {assignment.team_name or '-'}\n"
                f"📌 Status: {assignment.get_status_display()}\n"
                f"📝 Description: {assignment.description or '-'}\n"
                "\n"
                "📍 PATROL POINTS\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"{points_text}\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "📲 Please check My Patrol Assignments."
            )

            result = telegram_notify_to_chat(
                message,
                profile.telegram_chat_id
            )

            results.append({
                'officer': officer.username,
                'success': bool(result and result.get('ok')),
            })

        except Exception as e:

            print(
                f"Telegram error for {officer.username}: {e}"
            )

    return results