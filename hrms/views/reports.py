import csv
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from hrms.models import User, LeaveRequest, Notification, AuditLog, LeaveBalance
from hrms.forms import ProfileSettingsForm
from hrms.views.dashboards import role_required

@login_required
def profile_settings(request):
    user = request.user
    if request.method == 'POST':
        form = ProfileSettingsForm(request.POST, request.FILES, instance=user)
        if form.is_valid():
            form.save()
            
            # Audit log
            AuditLog.objects.create(
                actor=user,
                action="PROFILE_UPDATED",
                target_model="User",
                target_id=user.id,
                details=f"User {user.username} updated their own profile settings.",
                ip_address=request.META.get('REMOTE_ADDR')
            )
            
            messages.success(request, "Profile updated successfully.")
            return redirect('profile_settings')
    else:
        form = ProfileSettingsForm(instance=user)
    return render(request, 'common/profile.html', {'form': form})

@login_required
def notification_center(request):
    notifications = Notification.objects.filter(user=request.user).order_by('-created_at')
    
    # Mark specific as read
    mark_read_id = request.GET.get('read')
    if mark_read_id:
        notif = Notification.objects.filter(id=mark_read_id, user=request.user).first()
        if notif:
            notif.is_read = True
            notif.save()
            return redirect('notification_center')
            
    # Mark all as read
    mark_all = request.GET.get('mark_all_read')
    if mark_all:
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        messages.success(request, "All notifications marked as read.")
        return redirect('notification_center')
        
    return render(request, 'common/notifications.html', {'notifications': notifications})

@login_required
@role_required(['HR', 'MANAGER'])
def reports_and_analytics(request):
    user = request.user
    
    if user.role == 'HR':
        logs = AuditLog.objects.all().order_by('-timestamp')[:100]
        leaves = LeaveRequest.objects.all().order_by('-created_at')
    else:
        # Managers can view their team's requests
        logs = AuditLog.objects.filter(actor__manager=user).order_by('-timestamp')[:50]
        leaves = LeaveRequest.objects.filter(employee__manager=user).order_by('-created_at')
        
    # Search and Filter
    employee_search = request.GET.get('employee_search')
    status_filter = request.GET.get('status')
    
    if employee_search:
        leaves = leaves.filter(
            employee__first_name__icontains=employee_search
        ) | leaves.filter(
            employee__last_name__icontains=employee_search
        )
    if status_filter:
        leaves = leaves.filter(status=status_filter)
        
    # Check CSV download trigger
    download_csv = request.GET.get('download_csv')
    if download_csv:
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="elms_leave_report.csv"'
        
        writer = csv.writer(response)
        writer.writerow(['Employee ID', 'Employee Name', 'Leave Type', 'Start Date', 'End Date', 'Duration (Days)', 'Status', 'Reason', 'Manager Remarks', 'HR Remarks'])
        
        for leave in leaves:
            writer.writerow([
                leave.employee.employee_id or '',
                leave.employee.full_name,
                leave.leave_type,
                leave.start_date,
                leave.end_date,
                leave.duration_days,
                leave.status,
                leave.reason,
                leave.manager_remarks or '',
                leave.hr_remarks or ''
            ])
        return response
        
    return render(request, 'common/reports.html', {
        'leaves': leaves,
        'logs': logs
    })
