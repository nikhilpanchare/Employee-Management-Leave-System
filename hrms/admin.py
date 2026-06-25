from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, Department, LeavePolicy, LeaveBalance, LeaveRequest, Notification, AuditLog, EmailLog

class CustomUserAdmin(UserAdmin):
    model = User
    list_display = ['username', 'email', 'first_name', 'last_name', 'role', 'department', 'designation', 'is_staff']
    fieldsets = UserAdmin.fieldsets + (
        ('HRMS Fields', {'fields': ('employee_id', 'role', 'department', 'designation', 'manager', 'profile_photo', 'phone_number', 'joining_date')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('HRMS Fields', {'fields': ('first_name', 'last_name', 'email', 'role', 'department', 'designation', 'manager', 'phone_number', 'joining_date', 'profile_photo')}),
    )

admin.site.register(User, CustomUserAdmin)
admin.site.register(Department)
admin.site.register(LeavePolicy)
admin.site.register(LeaveBalance)
admin.site.register(LeaveRequest)
admin.site.register(Notification)
admin.site.register(AuditLog)

@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    list_display = ['recipient', 'subject', 'email_type', 'status', 'sent_time']
    list_filter = ['status', 'email_type', 'sent_time']
    search_fields = ['recipient', 'subject', 'error_message']
    readonly_fields = ['recipient', 'subject', 'email_type', 'status', 'error_message', 'sent_time']

