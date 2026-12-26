from django.urls import path, include
from directorapp import views
from directorapp import holidaywork_views 
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [

    path('director/main/', views.director_main, name='director_main'),
    
    path('director/dashboard/', 
       views.director_dashboard, 
       name='director_dashboard'
    ),
   
    path('director/employee_reports/', 
       views.director_employee_reports, 
       name='director_employee_reports'
    ),
   
    path('director/office-department-analytics/',
        views.director_office_department_analytics,
        name="director_office_department_analytics"
    ),
    path("directory/director_office_work_policy/",
        views.director_office_work_policy,
        name="director_office_work_policy"
    ),
    # Holiday Work Schedule
    path("director/holiday-work-schedule/",
        holidaywork_views.director_holiday_work_schedule,
        name="director_holiday_work_schedule"
    ),
    path("director/bulk-holiday-schedule/",
        holidaywork_views.director_bulk_holiday_schedule,
        name="director_bulk_holiday_schedule"
    ),
    
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)