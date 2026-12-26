from django.urls import path, include
from staffapp import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [

    path("staff_dashboard/", views.staff_dashboard_view, name="staff_dashboard"),
    
    path("locations/", views.location_view, name="location_view"),
    
    path("locations/delete/<int:locationid>/", views.delete_location, name="delete_location"),
    #
    path("offices/", views.office_view, name="office_view"),
    path("offices/delete/<int:officeid>/", views.delete_office, name="delete_office"),
    #
    path('staff/departments/', views.department_management, name='department_management'),
    #
    path("staff/attendance/monitoring/", views.staff_attendance_monitoring, name="staff_attendance_monitoring"),

    path("api/staff/attendance/monitoring/", views.staff_attendance_monitoring_api, name="staff_attendance_monitoring_api"),
    
    path('staff/attendance_management/', views.staff_attendance_management, name="staff_attendance_management"),
    
    path(
        "staff/employees/",
        views.employee_management,
        name="employee_management"
    ),

    path(
        "staff/employees/toggle/<int:employee_id>/",
        views.toggle_employee_status,
        name="toggle_employee_status"
    ),

    
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)