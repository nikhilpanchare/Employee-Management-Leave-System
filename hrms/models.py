from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone

class Department(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=20, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.code})"

class User(AbstractUser):
    # Override AbstractUser.email to enforce uniqueness at the database level.
    # AbstractUser declares email without unique=True, which is why duplicate
    # email rows could previously be inserted, triggering MultipleObjectsReturned
    # in the Forgot Password flow.
    email = models.EmailField(unique=True)
    ROLE_CHOICES = [
        ('EMPLOYEE', 'Employee'),
        ('MANAGER', 'Manager'),
        ('HR', 'HR/Admin'),
    ]
    employee_id = models.CharField(max_length=50, unique=True, null=True, blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='EMPLOYEE')
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='employees')
    designation = models.CharField(max_length=100, null=True, blank=True)
    manager = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='subordinates')
    profile_photo = models.ImageField(upload_to='profile_photos/', null=True, blank=True)
    phone_number = models.CharField(max_length=15, null=True, blank=True)
    joining_date = models.DateField(null=True, blank=True)
    must_change_password = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        role_disp = dict(self.ROLE_CHOICES).get(self.role, self.role)
        return f"{self.first_name} {self.last_name} ({self.username}) - {role_disp}"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

class LeavePolicy(models.Model):
    year = models.IntegerField(unique=True)
    casual_leave = models.IntegerField(default=12)
    sick_leave = models.IntegerField(default=10)
    earned_leave = models.IntegerField(default=15)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Leave Policy {self.year}"

class LeaveBalance(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='balances')
    year = models.IntegerField()
    casual_leave_remaining = models.IntegerField(default=0)
    sick_leave_remaining = models.IntegerField(default=0)
    earned_leave_remaining = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'year')

    def __str__(self):
        return f"{self.user.username}'s Balances ({self.year})"

class LeaveRequest(models.Model):
    LEAVE_TYPE_CHOICES = [
        ('Casual', 'Casual Leave'),
        ('Sick', 'Sick Leave'),
        ('Earned', 'Earned Leave'),
    ]
    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Pending HR Approval', 'Pending HR Approval'),
        ('Manager Rejected', 'Manager Rejected'),
        ('HR Approved', 'HR Approved'),
        ('HR Rejected', 'HR Rejected'),
        ('Cancelled', 'Cancelled'),
    ]

    employee = models.ForeignKey(User, on_delete=models.CASCADE, related_name='leave_requests')
    leave_type = models.CharField(max_length=20, choices=LEAVE_TYPE_CHOICES)
    start_date = models.DateField()
    end_date = models.DateField()
    duration_days = models.IntegerField()
    reason = models.TextField()
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='Pending')
    manager_remarks = models.TextField(null=True, blank=True)
    hr_remarks = models.TextField(null=True, blank=True)
    approved_by_manager = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='manager_approved_requests')
    approved_by_hr = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='hr_approved_requests')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._initial_status = self.status
        self._initial_start_date = getattr(self, 'start_date', None)
        self._initial_end_date = getattr(self, 'end_date', None)
        self._initial_reason = getattr(self, 'reason', '')

    def __str__(self):
        return f"{self.employee.username} - {self.leave_type} ({self.start_date} to {self.end_date})"

    def save(self, *args, **kwargs):
        if self.start_date and self.end_date:
            delta = self.end_date - self.start_date
            self.duration_days = delta.days + 1
        super().save(*args, **kwargs)

class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=150)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Notification for {self.user.username} - {self.title}"

class AuditLog(models.Model):
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs')
    action = models.CharField(max_length=255)
    target_model = models.CharField(max_length=100, null=True, blank=True)
    target_id = models.IntegerField(null=True, blank=True)
    details = models.TextField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        actor_name = self.actor.username if self.actor else "System"
        return f"{actor_name} performed {self.action} at {self.timestamp}"

class EmailLog(models.Model):
    recipient = models.EmailField()
    subject = models.CharField(max_length=255)
    email_type = models.CharField(max_length=50) # e.g. 'welcome', 'leave_applied', etc.
    status = models.CharField(max_length=20, choices=[('Success', 'Success'), ('Failed', 'Failed')])
    error_message = models.TextField(null=True, blank=True)
    sent_time = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.email_type} to {self.recipient} - {self.status}"

class OTP(models.Model):
    PURPOSE_CHOICES = [
        ('login', 'Login'),
        ('reset_password', 'Reset Password'),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='otps')
    otp_hash = models.CharField(max_length=64)  # SHA-256 hash of the 6-digit code
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    failed_attempts = models.IntegerField(default=0)

    def __str__(self):
        return f"OTP for {self.user.username} ({self.purpose}) - Used: {self.is_used}"


