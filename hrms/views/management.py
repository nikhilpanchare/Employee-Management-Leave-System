from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from hrms.models import User, Department, LeavePolicy, AuditLog
from hrms.forms import EmployeeEditForm, DepartmentForm, LeavePolicyForm
from hrms.views.dashboards import role_required

# --- Employee Management ---
@login_required
@role_required(['HR'])
def employee_list(request):
    employees = User.objects.all().order_by('-created_at')
    
    # Filter
    role = request.GET.get('role')
    dept = request.GET.get('department')
    search = request.GET.get('search')
    
    if role:
        employees = employees.filter(role=role)
    if dept:
        employees = employees.filter(department_id=dept)
    if search:
        employees = employees.filter(
            username__icontains=search
        ) | employees.filter(
            first_name__icontains=search
        ) | employees.filter(
            last_name__icontains=search
        )
        
    departments = Department.objects.all()
    return render(request, 'hrms_admin/employees.html', {
        'employees': employees,
        'departments': departments
    })

@login_required
@role_required(['HR'])
def employee_edit(request, pk):
    employee = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        form = EmployeeEditForm(request.POST, request.FILES, instance=employee)
        if form.is_valid():
            form.save()
            
            # Audit log
            AuditLog.objects.create(
                actor=request.user,
                action="EMPLOYEE_UPDATED",
                target_model="User",
                target_id=employee.id,
                details=f"Employee profile for {employee.username} was updated by HR.",
                ip_address=request.META.get('REMOTE_ADDR')
            )
            
            messages.success(request, f"Employee {employee.full_name} updated successfully.")
            return redirect('employee_list')
    else:
        form = EmployeeEditForm(instance=employee)
    return render(request, 'hrms_admin/employee_edit.html', {'form': form, 'employee': employee})

@login_required
@role_required(['HR'])
@require_POST
def employee_delete(request, pk):
    employee = get_object_or_404(User, pk=pk)
    if employee == request.user:
        messages.error(request, "You cannot delete your own account.")
    else:
        # Deactivate instead of deleting to keep history intact
        employee.is_active = False
        employee.save()
        
        # Audit log
        AuditLog.objects.create(
            actor=request.user,
            action="EMPLOYEE_DEACTIVATED",
            target_model="User",
            target_id=employee.id,
            details=f"Employee account {employee.username} was deactivated.",
            ip_address=request.META.get('REMOTE_ADDR')
        )
        
        messages.success(request, f"Employee {employee.full_name} has been deactivated.")
    return redirect('employee_list')


# --- Manager Management ---
@login_required
@role_required(['HR'])
def manager_list(request):
    managers = User.objects.filter(role__in=['MANAGER', 'HR']).order_by('-created_at')
    return render(request, 'hrms_admin/managers.html', {'managers': managers})


# --- Department Management ---
@login_required
@role_required(['HR'])
def department_list(request):
    departments = Department.objects.all().order_by('name')
    if request.method == 'POST':
        form = DepartmentForm(request.POST)
        if form.is_valid():
            dept = form.save()
            
            # Audit log
            AuditLog.objects.create(
                actor=request.user,
                action="DEPARTMENT_CREATED",
                target_model="Department",
                target_id=dept.id,
                details=f"Department {dept.name} ({dept.code}) created.",
                ip_address=request.META.get('REMOTE_ADDR')
            )
            
            messages.success(request, f"Department '{dept.name}' created successfully.")
            return redirect('department_list')
    else:
        form = DepartmentForm()
    return render(request, 'hrms_admin/departments.html', {'departments': departments, 'form': form})

@login_required
@role_required(['HR'])
def department_edit(request, pk):
    dept = get_object_or_404(Department, pk=pk)
    if request.method == 'POST':
        form = DepartmentForm(request.POST, instance=dept)
        if form.is_valid():
            form.save()
            
            # Audit log
            AuditLog.objects.create(
                actor=request.user,
                action="DEPARTMENT_UPDATED",
                target_model="Department",
                target_id=dept.id,
                details=f"Department {dept.name} was updated.",
                ip_address=request.META.get('REMOTE_ADDR')
            )
            
            messages.success(request, f"Department '{dept.name}' updated successfully.")
            return redirect('department_list')
    else:
        form = DepartmentForm(instance=dept)
    return render(request, 'hrms_admin/department_edit.html', {'form': form, 'dept': dept})

@login_required
@role_required(['HR'])
@require_POST
def department_delete(request, pk):
    dept = get_object_or_404(Department, pk=pk)
    dept_name = dept.name
    dept.delete()
    
    # Audit log
    AuditLog.objects.create(
        actor=request.user,
        action="DEPARTMENT_DELETED",
        target_model="Department",
        target_id=pk,
        details=f"Department {dept_name} was deleted.",
        ip_address=request.META.get('REMOTE_ADDR')
    )
    
    messages.success(request, f"Department '{dept_name}' deleted successfully.")
    return redirect('department_list')


# --- Leave Policy Management ---
@login_required
@role_required(['HR'])
def policy_list(request):
    policies = LeavePolicy.objects.all().order_by('-year')
    if request.method == 'POST':
        form = LeavePolicyForm(request.POST)
        if form.is_valid():
            policy = form.save()
            messages.success(request, f"Leave Policy for year {policy.year} created. Leave balances allocated to all employees.")
            return redirect('policy_list')
    else:
        form = LeavePolicyForm()
    return render(request, 'hrms_admin/policies.html', {'policies': policies, 'form': form})

@login_required
@role_required(['HR'])
def policy_edit(request, pk):
    policy = get_object_or_404(LeavePolicy, pk=pk)
    if request.method == 'POST':
        form = LeavePolicyForm(request.POST, instance=policy)
        if form.is_valid():
            form.save()
            messages.success(request, f"Leave Policy for year {policy.year} updated.")
            return redirect('policy_list')
    else:
        form = LeavePolicyForm(instance=policy)
    return render(request, 'hrms_admin/policy_edit.html', {'form': form, 'policy': policy})

@login_required
@role_required(['HR'])
@require_POST
def policy_delete(request, pk):
    policy = get_object_or_404(LeavePolicy, pk=pk)
    year = policy.year
    policy.delete()
    
    # Audit log
    AuditLog.objects.create(
        actor=request.user,
        action="POLICY_DELETED",
        target_model="LeavePolicy",
        target_id=pk,
        details=f"Leave policy for year {year} was deleted.",
        ip_address=request.META.get('REMOTE_ADDR')
    )
    
    messages.success(request, f"Leave Policy for year {year} deleted successfully.")
    return redirect('policy_list')
