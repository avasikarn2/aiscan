from django.db import models
from django.contrib.auth.models import User
from django.conf import settings
import qrcode
import uuid
from io import BytesIO
from django.core.files import File
from django.core.exceptions import ValidationError
from django.utils import timezone


# -----------------------
# ชื่อหน่วยงาน บริษัท
class Company(models.Model):
    name = models.CharField(max_length=100, unique=True)
    address = models.CharField(max_length=100)
    company_code = models.CharField(max_length=20, unique=True, null=True, blank=True)
    
    def __str__(self):
        return self.name

# -----------------------
# ชื่อ แผนก ส่วน ฝ่าย
class Department(models.Model):
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name
        
    class Meta:
        ordering = ['name']

class Profile(models.Model):
    ROLE_CHOICES = [
        ('user', 'User'),
        ('staff', 'Staff'),
        ('director', 'Director'),
        ('patrol', 'Patrol'),
        ('shiftworker', 'Shift Worker'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    your_name = models.CharField(max_length=50, unique=True, null=True, blank=True )
    user_code = models.CharField(max_length=20, unique=True, null=True, blank=True)
    telegram_chat_id = models.CharField(max_length=20, unique=True, null=True, blank=True)
    department_name = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="profiles")
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default='user')
   
    def __str__(self):
        return f"{self.user.username} Profile -{self.user_code}"

class Location(models.Model):
    name = models.CharField(max_length=100)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    
    def __str__(self):
        return self.name

class Office(models.Model):
    location = models.ForeignKey(Location, on_delete=models.CASCADE, null=True, blank=True, related_name="offices")
    name = models.CharField(max_length=100)
    radius_km = models.FloatField(default=3)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
   
    def __str__(self):
        return f"{self.location.name} (radius {self.radius_km} km)"
   
class Attendance(models.Model):
        STATUS_CHOICES = [
            ('check_in', 'Check In'),
            ('check_out', 'Check Out'),
            ('leave', 'Leave'),
            ('absent', 'Absent'),
        ]

        METHOD_CHOICES = [
            ('manual', 'GPS Manual'),
            ('qrcode', 'QR Code'),
            ('face', 'Face Recognition'),
            ('staff_manual', 'Staff Manual Correction'),
            ('automatic', 'Automatic System'),
        ]
        
        method = models.CharField(
            max_length=20,
            choices=METHOD_CHOICES,
            null=True,
            blank=True
        )
        status = models.CharField(
            max_length=20,
            choices=STATUS_CHOICES,
            null=True,
            blank=True
        )
     
        user = models.ForeignKey(User, on_delete=models.CASCADE)
        office = models.ForeignKey(Office, on_delete=models.SET_NULL, null=True, blank=True, related_name="attendances")
        att_time = models.DateTimeField(default=timezone.now)
        att_latitude = models.FloatField(null=True, blank=True)
        att_longitude = models.FloatField(null=True, blank=True)
        punctuality_status = models.CharField(
            max_length=10,
            choices=[
                ("on_time", "On Time"),
                ("late", "Late"),
            ],
            null=True,
            blank=True,
        )
        note = models.TextField(blank=True, null=True)
        match_confidence = models.FloatField(null=True, blank=True)  # <-- NEW
        # Staff ผู้แก้ไขหรือเพิ่มรายการ
        created_by = models.ForeignKey(
            User,
            on_delete=models.SET_NULL,
            null=True,
            blank=True,
            related_name="attendance_created"
        )

        # เวลาที่บันทึกข้อมูลลงระบบ
        created_at = models.DateTimeField(auto_now_add=True)

        
        def get_local_att_time(self):
            return timezone.localtime(self.att_time)

        def __str__(self):
            return f"{self.user.username} - {self.status} at {self.att_time}"
            
# use only shift worker 
class EmployeeWorkSchedule(models.Model):

    DAY_TYPE_CHOICES = [
        ('working', 'Working Day'),
        ('day_off', 'Day Off'),
    ]

    profile = models.ForeignKey(
        'gpsscan.Profile',
        on_delete=models.CASCADE,
        related_name='work_schedules'
    )

    work_date = models.DateField()

    day_type = models.CharField(
        max_length=20,
        choices=DAY_TYPE_CHOICES,
        default='working'
    )

    start_time = models.TimeField(
        null=True,
        blank=True
    )

    end_time = models.TimeField(
        null=True,
        blank=True
    )

    note = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ['work_date']
        constraints = [
            models.UniqueConstraint(
                fields=['profile', 'work_date'],
                name='unique_employee_work_date'
            )
        ]

    def clean(self):
        super().clean()

        if self.profile_id and self.profile.role != 'shiftworker':
            raise ValidationError(
                'Work Schedule นี้สำหรับ Shift Worker เท่านั้น'
            )

        if self.day_type == 'working':
            if not self.start_time or not self.end_time:
                raise ValidationError(
                    'กรุณากำหนดเวลาเริ่มงานและเวลาสิ้นสุดงาน'
                )

        if self.day_type == 'day_off':
            self.start_time = None
            self.end_time = None

    def __str__(self):
        return (
            f'{self.profile.user.username} - '
            f'{self.work_date} - {self.get_day_type_display()}'
        )

class OfficeWorkPolicy(models.Model):

    department = models.OneToOneField(
        'gpsscan.Department',
        on_delete=models.CASCADE,
        related_name='work_policy'
    )

    start_time = models.TimeField(
        default='08:00'
    )

    end_time = models.TimeField(
        default='17:00'
    )

    grace_period_minutes = models.PositiveIntegerField(
        default=15,
        help_text="Minutes after work end before checking absent"
    )

    is_active = models.BooleanField(default=True)

    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        super().clean()

        if self.start_time and self.end_time:
            if self.end_time <= self.start_time:
                raise ValidationError({
                    'end_time': 'End time must be later than start time.'
                })

    def __str__(self):
        return (
            f'{self.department.name} '
            f'({self.start_time} - {self.end_time})'
        )

    class Meta:
        ordering = ['department__name']
        verbose_name = 'Office Work Policy'
        verbose_name_plural = 'Office Work Policies'

class HolidayWorkSchedule(models.Model):

    DAY_TYPE_CHOICES = [
        ('working', 'Working Day'),
        ('day_off', 'Day Off'),
    ]

    profile = models.ForeignKey(
        'gpsscan.Profile',
        on_delete=models.CASCADE,
        related_name='holidaywork_schedules'
    )

    work_date = models.DateField()

    day_type = models.CharField(
        max_length=20,
        choices=DAY_TYPE_CHOICES,
        default='working'
    )

    start_time = models.TimeField(
        null=True,
        blank=True
    )

    end_time = models.TimeField(
        null=True,
        blank=True
    )

    note = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ['work_date']
        constraints = [
            models.UniqueConstraint(
                fields=['profile', 'work_date'],
                name='unique_holiday_employee_work_date'
            )
        ]

    def clean(self):
        super().clean()

        if self.profile_id and self.profile.role not in ('user', 'staff'):
            raise ValidationError({
                'profile': (
                    'HolidayWorkSchedule นี้สำหรับ User / Staff เท่านั้น'
                )
            })

        if self.day_type == 'working':
            if not self.start_time or not self.end_time:
                raise ValidationError({
                    'start_time': 'กรุณากำหนดเวลาเริ่มงาน',
                    'end_time': 'กรุณากำหนดเวลาสิ้นสุดงาน',
                })

            if self.end_time <= self.start_time:
                raise ValidationError({
                    'end_time': 'เวลาสิ้นสุดงานต้องมากกว่าเวลาเริ่มงาน'
                })

        elif self.day_type == 'day_off':
            self.start_time = None
            self.end_time = None

    def __str__(self):
        return (
            f'{self.profile.user.username} - '
            f'{self.work_date} - {self.get_day_type_display()}'
        )
