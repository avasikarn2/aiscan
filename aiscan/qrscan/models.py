import uuid
from django.db import models
from django.conf import settings
from django.contrib.auth.models import User
from django.utils import timezone
 
class OfficeQRCode(models.Model):

    ACTION_CHOICES = [
        ('check_in', 'Check In'),
        ('check_out', 'Check Out'),
    ]

    office = models.ForeignKey(
        'gpsscan.Office',
        on_delete=models.CASCADE,
        related_name='qr_codes'
    )

    action = models.CharField(
        max_length=20,
        choices=ACTION_CHOICES
    )

    token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False
    )

    is_active = models.BooleanField(default=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['office__name', 'action']
        constraints = [
            models.UniqueConstraint(
                fields=['office', 'action'],
                name='unique_office_qr_action'
            )
        ]

    def __str__(self):
        
        return f'{self.office.name} - {self.get_action_display()}'
        
class PatrolPoint(models.Model):

    POINT_TYPES = [
        ('red_box', 'Red Box'),
        ('government', 'Government Office'),
        ('gold_shop', 'Gold Shop'),
        ('buisness', 'Business'),
        ('residence', 'Residence'),
        ('important', 'Important Location'),
        ('other', 'Other'),
    ]

    code = models.CharField(
        max_length=30,
        unique=True,
        verbose_name='Point Code'
    )

    name = models.CharField(
        max_length=200,
        verbose_name='Point Name'
    )

    point_type = models.CharField(
        max_length=20,
        choices=POINT_TYPES,
        default='red_box',
        verbose_name='Point Type'
    )

    address = models.TextField(
        blank=True,
        null=True,
        verbose_name='Address'
    )

    province = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    district = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    latitude = models.FloatField(
        null=True,
        blank=True
    )

    longitude = models.FloatField(
        null=True,
        blank=True
    )

    radius_meters = models.PositiveIntegerField(
        default=500,
        verbose_name='GPS Radius (meters)'
    )

    contact_name = models.CharField(
        max_length=150,
        blank=True,
        null=True
    )

    contact_phone = models.CharField(
        max_length=30,
        blank=True,
        null=True
    )
    telegram_chat_id = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True
    )

    is_active = models.BooleanField(default=True)

    note = models.TextField(blank=True, null=True)
    
    qr_token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        blank=True,
        null=True,
        editable=False)

    qr_is_active = models.BooleanField(default=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_patrol_points'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['province', 'name']
        verbose_name = 'Patrol Point'
        verbose_name_plural = 'Patrol Points'

    def __str__(self):
        return f'{self.code} - {self.name}'


class PatrolAssignment(models.Model):

    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]

    assignment_code = models.CharField(
        max_length=30,
        unique=True,
        verbose_name='Assignment Code'
    )

    title = models.CharField(
        max_length=200,
        verbose_name='Assignment Title'
    )

    assigned_date = models.DateField(
        default=timezone.localdate,
        verbose_name='Assignment Date'
    )

    assigned_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='patrol_assignments',
        blank=True,
        verbose_name='Assigned Officers'
    )

    team_name = models.CharField(
        max_length=150,
        blank=True,
        null=True,
        verbose_name='Team / Unit'
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending'
    )

    description = models.TextField(blank=True, null=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_patrol_assignments'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-assigned_date', '-created_at']
        verbose_name = 'Patrol Assignment'
        verbose_name_plural = 'Patrol Assignments'

    def __str__(self):
        return f'{self.assignment_code} - {self.title}'

    @property
    def total_points(self):
        return self.assignment_points.count()


class PatrolAssignmentPoint(models.Model):

    assignment = models.ForeignKey(
        PatrolAssignment,
        on_delete=models.CASCADE,
        related_name='assignment_points'
    )

    point = models.ForeignKey(
        PatrolPoint,
        on_delete=models.PROTECT,
        related_name='assigned_tasks'
    )

    sequence = models.PositiveIntegerField(
        default=1,
        verbose_name='Display Order'
    )

    note = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    class Meta:
        ordering = ['sequence', 'id']
        verbose_name = 'Assigned Patrol Point'
        verbose_name_plural = 'Assigned Patrol Points'

        constraints = [
            models.UniqueConstraint(
                fields=['assignment', 'point'],
                name='unique_patrol_point_per_assignment'
            )
        ]

    def __str__(self):
        return f'{self.assignment.assignment_code} - {self.point.name}'

    
class PatrolRecord(models.Model):

    assignment_point = models.ForeignKey(
        'qrscan.PatrolAssignmentPoint',
        on_delete=models.PROTECT,
        related_name='patrol_records'
    )

    officer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='patrol_records'
    )

    scanned_at = models.DateTimeField(
        default=timezone.now
    )

    latitude = models.FloatField()
    longitude = models.FloatField()

    distance_meters = models.FloatField()

    gps_accuracy = models.FloatField(
        null=True,
        blank=True
    )

    note = models.TextField(
        blank=True,
        null=True
    )

    class Meta:
        ordering = ['-scanned_at']

        constraints = [
            models.UniqueConstraint(
                fields=['assignment_point', 'officer'],
                name='unique_officer_patrol_point_record'
            )
        ]

        verbose_name = 'Patrol Record'
        verbose_name_plural = 'Patrol Records'

    def __str__(self):
        return (
            f'{self.officer.username} - '
            f'{self.assignment_point.point.name}'
        )
