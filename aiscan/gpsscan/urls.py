from django.urls import path, include
from gpsscan import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [

    path('', views.main_view, name='main'),

    path('login/', views.login_view, name='login'),
    path('staff_login/', views.staff_login_view, name='staff_login'),
  
    path('logout/', views.logout_view, name='logout'),
       
    path('signup/', views.signup_view, name='signup'),
    #
    path("dashboard/", views.dashboard_view, name="dashboard"),
    #
    path("checkin/", views.checkin, name="checkin"),
    path("checkin_location/", views.checkin_location, name="checkin_location"),
    #
    path("checkout/", views.checkout, name="checkout"),
    path("checkout_location/", views.checkout_location, name="checkout_location"),
    #
    path(
        "user/leave-request/",
        views.user_leave_request,
        name="user_leave_request"
    ),
    #
    path(
        "user/attendance-report/",
        views.user_attendance_report,
        name="user_attendance_report"
    ),
    path(
        "api/user/attendance-report/",
        views.user_attendance_report_api,
        name="user_attendance_report_api"
    ),
    path(
        "my-work-schedule/",
        views.my_work_schedule,
        name="my_work_schedule"
    ),
     
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)