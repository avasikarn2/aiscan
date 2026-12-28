from django.urls import path, include
from . import views
from . import staff_views
from . import patrol_views
from . import patrol_officer_views
from . import monitoring_views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path(
        'staff/',
        views.staff_qr_dashboard,
        name='staff_qr_dashboard'
    ),

    path(
        'staff/create/',
        views.create_office_qr,
        name='create_office_qr'
    ),

    path(
        'scan_qr/<uuid:token>/',
        views.scan_qr,
        name='scan_qr'
    ),
    path(
        'submit/<uuid:token>/',
        views.submit_qr_attendance,
        name='submit_qr_attendance'
    ),
    path(
        'submit_qr_attendance/<uuid:token>/',
        views.submit_qr_attendance,
        name='submit_qr_attendance'
    ),
    path(
        'staff_qr_dashboard/',
        views.staff_qr_dashboard,
        name='staff_qr_dashboard'
    ),

    path(
        'create_office_qr/',
        views.create_office_qr,
        name='create_office_qr'
    ),

    path(
        'submit_qr_attendance/<uuid:token>/',
        views.submit_qr_attendance,
        name='submit_qr_attendance'
    ),

    # Staff Patrol Management # REmark ใช้ Staff_Views สร้าง view ใหม่
    path(
        'staff/patrol/',
        staff_views.staff_patrol_dashboard,
        name='staff_patrol_dashboard'
    ),

    path(
        'staff/patrol/points/',
        staff_views.staff_patrol_points,
        name='staff_patrol_points'
    ),

    path(
        'staff/patrol/points/add/',
        staff_views.staff_patrol_point_create,
        name='staff_patrol_point_create'
    ),

    path(
        'staff/patrol/points/<int:pk>/edit/',
        staff_views.staff_patrol_point_edit,
        name='staff_patrol_point_edit'
    ),

    path(
        'staff/patrol/points/<int:pk>/toggle/',
        staff_views.staff_patrol_point_toggle,
        name='staff_patrol_point_toggle'
    ),

    path(
        'staff/patrol/assignments/',
        staff_views.staff_patrol_assignments,
        name='staff_patrol_assignments'
    ),

    path(
        'staff/patrol/assignments/add/',
        staff_views.staff_patrol_assignment_create,
        name='staff_patrol_assignment_create'
    ),

    path(
        'staff/patrol/assignments/<int:pk>/edit/',
        staff_views.staff_patrol_assignment_edit,
        name='staff_patrol_assignment_edit'
    ),

    path(
        'staff/patrol/assignments/<int:pk>/cancel/',
        staff_views.staff_patrol_assignment_cancel,
        name='staff_patrol_assignment_cancel'
    ),
    # ใช้ patrol office view / patrol view สร้าง view ใหม่
    path(
        'my-patrol/',
        patrol_officer_views.my_patrol_assignments,
            name='my_patrol_assignments'
        ),

    path(
        'my-patrol/<int:pk>/',
        patrol_officer_views.my_patrol_assignment_detail,
        name='my_patrol_assignment_detail'
        ),

    # Patrol QR Scanner
    path(
        'patrol/scan/<uuid:token>/',
        patrol_views.patrol_scan_qr,
        name='patrol_scan_qr'
    ),
    path(
        'staff/patrol/points/<int:pk>/qr/',
        staff_views.staff_patrol_qr_print,
        name='staff_patrol_qr_print'
    ),
    path(
        'staff/patrol/monitoring/',
        monitoring_views.patrol_monitoring_dashboard,
        name='patrol_monitoring_dashboard'
    ),
]