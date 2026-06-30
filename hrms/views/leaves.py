from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.utils import timezone
from django.core.paginator import Paginator
from django.db import models
from hrms.models import LeaveRequest, LeaveBalance, LeavePolicy, User, AuditLog
from hrms.forms import LeaveRequestForm
from hrms.views.dashboards import role_required

@login_required
@role_required(['EMPLOYEE', 'MANAGER', 'HR'])
def apply_leave(request):
    user = request.user
    current_year = timezone.now().year
    
    # Get balance
    balance, _ = LeaveBalance.objects.get_or_create(
        user=user,
        year=current_year,
        defaults={'casual_leave_remaining': 12, 'sick_leave_remaining': 10, 'earned_leave_remaining': 15}
    )

    if request.method == 'POST':
        form = LeaveRequestForm(request.POST)
        if form.is_valid():
            leave = form.save(commit=False)
            leave.employee = user
            
            # Save temporary to compute duration
            start_date = form.cleaned_data['start_date']
            end_date = form.cleaned_data['end_date']
            duration = (end_date - start_date).days + 1
            leave.duration_days = duration
            
            # Check balance limits
            l_type = form.cleaned_data['leave_type']
            remaining = 0
            if l_type == 'Casual':
                remaining = balance.casual_leave_remaining
            elif l_type == 'Sick':
                remaining = balance.sick_leave_remaining
            elif l_type == 'Earned':
                remaining = balance.earned_leave_remaining
                
            if duration > remaining:
                form.add_error(None, f"Insufficient balance! You requested {duration} days of {l_type} leave, but only have {remaining} days remaining.")
            else:
                # Workflow rules for status initialization
                if user.role == 'EMPLOYEE':
                    if user.manager:
                        leave.status = 'Pending'
                    else:
                        leave.status = 'Pending HR Approval'
                        messages.info(request, "Since you do not have a manager assigned, your request was auto-forwarded for HR review.")
                else:
                    # Manager or HR request goes directly to HR for review
                    leave.status = 'Pending'
                
                leave.save()
                
                # Audit Log
                AuditLog.objects.create(
                    actor=user,
                    action="LEAVE_SUBMITTED",
                    target_model="LeaveRequest",
                    target_id=leave.id,
                    details=f"Leave request submitted for {duration} days ({l_type}). Status: {leave.status}",
                    ip_address=request.META.get('REMOTE_ADDR')
                )
                
                messages.success(request, "Leave request submitted successfully.")
                return redirect('leave_history')
    else:
        form = LeaveRequestForm()
        
    return render(request, 'leaves/apply.html', {'form': form, 'balance': balance})

@login_required
@role_required(['EMPLOYEE', 'MANAGER', 'HR'])
def leave_history(request):
    user = request.user
    requests_list = LeaveRequest.objects.filter(employee=user).order_by('-created_at')
    
    # Filtering
    leave_type = request.GET.get('leave_type')
    status = request.GET.get('status')
    if leave_type:
        requests_list = requests_list.filter(leave_type=leave_type)
    if status:
        requests_list = requests_list.filter(status=status)
        
    paginator = Paginator(requests_list, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'leaves/history.html', {'page_obj': page_obj})

@login_required
@role_required(['EMPLOYEE', 'MANAGER', 'HR'])
def edit_leave(request, pk):
    leave = get_object_or_404(LeaveRequest, pk=pk, employee=request.user)
    
    if leave.status != 'Pending':
        messages.error(request, "You can only edit pending leave requests.")
        return redirect('leave_history')
        
    current_year = timezone.now().year
    balance, _ = LeaveBalance.objects.get_or_create(user=request.user, year=current_year)
    
    if request.method == 'POST':
        form = LeaveRequestForm(request.POST, instance=leave)
        if form.is_valid():
            edited_leave = form.save(commit=False)
            start_date = form.cleaned_data['start_date']
            end_date = form.cleaned_data['end_date']
            duration = (end_date - start_date).days + 1
            edited_leave.duration_days = duration
            
            # Check balance
            l_type = form.cleaned_data['leave_type']
            remaining = 0
            if l_type == 'Casual':
                remaining = balance.casual_leave_remaining
            elif l_type == 'Sick':
                remaining = balance.sick_leave_remaining
            elif l_type == 'Earned':
                remaining = balance.earned_leave_remaining
                
            if duration > remaining:
                form.add_error(None, f"Insufficient balance! Requested {duration} days, remaining {remaining} days.")
            else:
                edited_leave.save()
                
                # Audit Log
                AuditLog.objects.create(
                    actor=request.user,
                    action="LEAVE_EDITED",
                    target_model="LeaveRequest",
                    target_id=leave.id,
                    details=f"Leave request ID {leave.id} was edited.",
                    ip_address=request.META.get('REMOTE_ADDR')
                )
                
                messages.success(request, "Leave request updated successfully.")
                return redirect('leave_history')
    else:
        form = LeaveRequestForm(instance=leave)
        
    return render(request, 'leaves/apply.html', {'form': form, 'balance': balance, 'is_edit': True})

@login_required
@role_required(['EMPLOYEE', 'MANAGER', 'HR'])
@require_POST
def cancel_leave(request, pk):
    leave = get_object_or_404(LeaveRequest, pk=pk, employee=request.user)
    if leave.status != 'Pending' and leave.status != 'Pending HR Approval':
        messages.error(request, "You can only cancel pending or manager-approved requests.")
    else:
        leave.status = 'Cancelled'
        leave.save()
        
        # Audit Log
        AuditLog.objects.create(
            actor=request.user,
            action="LEAVE_CANCELLED",
            target_model="LeaveRequest",
            target_id=leave.id,
            details=f"Leave request ID {leave.id} was cancelled.",
            ip_address=request.META.get('REMOTE_ADDR')
        )
        
        messages.success(request, "Leave request cancelled successfully.")
    return redirect('leave_history')

@login_required
@role_required(['MANAGER'])
def team_requests_list(request):
    requests_list = LeaveRequest.objects.filter(employee__manager=request.user).order_by('-created_at')
    
    # Filter
    status = request.GET.get('status')
    if status:
        requests_list = requests_list.filter(status=status)
        
    paginator = Paginator(requests_list, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'leaves/team_requests.html', {'page_obj': page_obj})

@login_required
@role_required(['MANAGER'])
def manager_review(request, pk):
    leave = get_object_or_404(LeaveRequest, pk=pk, employee__manager=request.user)
    
    if leave.status != 'Pending':
        messages.error(request, "This request has already been reviewed.")
        return redirect('team_requests_list')
        
    if request.method == 'POST':
        action = request.POST.get('action')
        remarks = request.POST.get('remarks', '')

        if action not in ('approve', 'reject'):
            messages.error(request, "Invalid action.")
            return redirect('team_requests_list')
        
        leave.manager_remarks = remarks
        leave.approved_by_manager = request.user
        
        if action == 'approve':
            leave.status = 'Pending HR Approval'
            messages.success(request, "Leave request approved and forwarded to HR.")
        else:
            leave.status = 'Manager Rejected'
            messages.warning(request, "Leave request rejected.")
            
        leave.save()
        
        # Audit Log
        AuditLog.objects.create(
            actor=request.user,
            action=f"LEAVE_MANAGER_{action.upper()}",
            target_model="LeaveRequest",
            target_id=leave.id,
            details=f"Manager {request.user.username} {action}ed leave request ID {leave.id}.",
            ip_address=request.META.get('REMOTE_ADDR')
        )
        
        return redirect('team_requests_list')
        
    return render(request, 'leaves/approval.html', {'leave': leave, 'review_role': 'MANAGER'})

@login_required
@role_required(['HR'])
def hr_requests_list(request):
    # HR reviews Employee requests that are 'Pending HR Approval'
    # And Manager/HR requests that are 'Pending'
    requests_list = LeaveRequest.objects.filter(
        models.Q(status='Pending HR Approval') |
        models.Q(status='Pending', employee__role__in=['MANAGER', 'HR'])
    ).order_by('-created_at')
    
    paginator = Paginator(requests_list, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'leaves/hr_requests.html', {'page_obj': page_obj})

@login_required
@role_required(['HR'])
def hr_review(request, pk):
    leave = get_object_or_404(LeaveRequest, pk=pk)
    
    # Validation of status
    if leave.employee.role == 'EMPLOYEE' and leave.status != 'Pending HR Approval':
        messages.error(request, "This request is not in a reviewable status for HR.")
        return redirect('hr_requests_list')
    elif leave.employee.role in ['MANAGER', 'HR'] and leave.status != 'Pending':
        messages.error(request, "This request is not in a reviewable status for HR.")
        return redirect('hr_requests_list')
        
    # Check if HR user is self-approving when other HRs exist
    if leave.employee.role == 'HR' and leave.employee == request.user:
        other_hr_exists = User.objects.filter(role='HR', is_active=True).exclude(id=request.user.id).exists()
        if other_hr_exists:
            messages.error(request, "Another HR administrator must approve your leave request.")
            return redirect('hr_requests_list')
            
    if request.method == 'POST':
        action = request.POST.get('action')
        remarks = request.POST.get('remarks', '')

        if action not in ('approve', 'reject'):
            messages.error(request, "Invalid action.")
            return redirect('hr_requests_list')
        
        leave.hr_remarks = remarks
        leave.approved_by_hr = request.user
        
        if action == 'approve':
            # Check balance is still sufficient
            current_year = leave.start_date.year
            balance = LeaveBalance.objects.filter(user=leave.employee, year=current_year).first()
            
            if not balance:
                messages.error(request, f"Employee has no leave balance record for year {current_year}.")
                return redirect('hr_requests_list')
                
            l_type = leave.leave_type
            duration = leave.duration_days
            remaining = 0
            if l_type == 'Casual':
                remaining = balance.casual_leave_remaining
            elif l_type == 'Sick':
                remaining = balance.sick_leave_remaining
            elif l_type == 'Earned':
                remaining = balance.earned_leave_remaining
                
            if duration > remaining:
                messages.error(request, f"Cannot approve! Employee has only {remaining} days remaining of {l_type} leave, but requested {duration} days.")
                return redirect('hr_requests_list')
            
            # Deduct balance
            if l_type == 'Casual':
                balance.casual_leave_remaining -= duration
            elif l_type == 'Sick':
                balance.sick_leave_remaining -= duration
            elif l_type == 'Earned':
                balance.earned_leave_remaining -= duration
            balance.save()
            
            leave.status = 'HR Approved'
            messages.success(request, f"Leave request approved and balance updated. Deducted {duration} days from {l_type}.")
        else:
            leave.status = 'HR Rejected'
            messages.warning(request, "Leave request rejected by HR.")
            
        leave.save()
        
        # Audit Log
        AuditLog.objects.create(
            actor=request.user,
            action=f"LEAVE_HR_{action.upper()}",
            target_model="LeaveRequest",
            target_id=leave.id,
            details=f"HR Admin {request.user.username} {action}ed leave request ID {leave.id}.",
            ip_address=request.META.get('REMOTE_ADDR')
        )
        
        return redirect('hr_requests_list')
        
    return render(request, 'leaves/approval.html', {'leave': leave, 'review_role': 'HR'})
