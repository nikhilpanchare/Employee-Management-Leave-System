from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.db.models import Sum, Count
from django.db.models.functions import ExtractMonth
import json
from hrms.models import User, LeaveRequest, LeavePolicy, LeaveBalance, Department, Notification, EmailLog

# Helper to check permissions
def role_required(roles):
    def decorator(view_func):
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')
            if request.user.role in roles or request.user.is_superuser:
                return view_func(request, *args, **kwargs)
            return render(request, 'common/403.html', status=403)
        return _wrapped_view
    return decorator

@login_required
@role_required(['EMPLOYEE'])
def employee_dashboard(request):
    user = request.user
    current_year = timezone.now().year
    
    # 1. Fetch/Create leave balance
    balance, _ = LeaveBalance.objects.get_or_create(
        user=user,
        year=current_year,
        defaults={'casual_leave_remaining': 12, 'sick_leave_remaining': 10, 'earned_leave_remaining': 15}
    )
    
    # 2. Leave Policy for total values
    policy = LeavePolicy.objects.filter(year=current_year).first()
    total_casual = policy.casual_leave if policy else 12
    total_sick = policy.sick_leave if policy else 10
    total_earned = policy.earned_leave if policy else 15
    total_leaves = total_casual + total_sick + total_earned
    
    # 3. Widget Statistics
    # Used leaves = Sum of HR Approved leaves in this year
    used_leaves = LeaveRequest.objects.filter(
        employee=user,
        status='HR Approved',
        start_date__year=current_year
    ).aggregate(total=Sum('duration_days'))['total'] or 0
    
    # Pending leaves = Sum of Pending/Pending HR Approval requests
    pending_leaves = LeaveRequest.objects.filter(
        employee=user,
        status__in=['Pending', 'Pending HR Approval'],
        start_date__year=current_year
    ).aggregate(total=Sum('duration_days'))['total'] or 0
    
    remaining_leaves = balance.casual_leave_remaining + balance.sick_leave_remaining + balance.earned_leave_remaining
    
    # 4. Leave History (Recent 5)
    recent_leaves = LeaveRequest.objects.filter(employee=user).order_by('-created_at')[:5]
    
    # 5. Charts Data
    # Pie chart: Approved Casual, Sick, Earned
    approved_by_type = LeaveRequest.objects.filter(
        employee=user,
        status='HR Approved',
        start_date__year=current_year
    ).values('leave_type').annotate(total_days=Sum('duration_days'))
    
    pie_labels = ['Casual', 'Sick', 'Earned']
    pie_data = [0, 0, 0]
    for item in approved_by_type:
        if item['leave_type'] == 'Casual':
            pie_data[0] = item['total_days']
        elif item['leave_type'] == 'Sick':
            pie_data[1] = item['total_days']
        elif item['leave_type'] == 'Earned':
            pie_data[2] = item['total_days']
            
    # Monthly trend chart (approved leaves by month)
    monthly_trend = LeaveRequest.objects.filter(
        employee=user,
        status='HR Approved',
        start_date__year=current_year
    ).annotate(month=ExtractMonth('start_date')).values('month').annotate(total_days=Sum('duration_days')).order_by('month')
    
    trend_labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    trend_data = [0] * 12
    for item in monthly_trend:
        m_idx = item['month'] - 1
        if 0 <= m_idx < 12:
            trend_data[m_idx] = item['total_days']

    context = {
        'total_leaves': total_leaves,
        'used_leaves': used_leaves,
        'pending_leaves': pending_leaves,
        'remaining_leaves': remaining_leaves,
        'balance': balance,
        'recent_leaves': recent_leaves,
        'pie_labels_json': json.dumps(pie_labels),
        'pie_data_json': json.dumps(pie_data),
        'trend_labels_json': json.dumps(trend_labels),
        'trend_data_json': json.dumps(trend_data),
    }
    return render(request, 'dashboards/employee.html', context)

@login_required
@role_required(['MANAGER'])
def manager_dashboard(request):
    user = request.user
    current_year = timezone.now().year
    
    # 1. Team stats
    team_members = User.objects.filter(manager=user)
    team_count = team_members.count()
    team_requests = LeaveRequest.objects.filter(employee__manager=user)
    
    pending_team_requests = team_requests.filter(status='Pending').count()
    approved_team_requests = team_requests.filter(status='HR Approved', start_date__year=current_year).count()
    rejected_team_requests = team_requests.filter(status='HR Rejected', start_date__year=current_year).count()
    recent_team_requests = team_requests.order_by('-created_at')[:5]
    
    # 2. Manager's own leave statistics
    balance, _ = LeaveBalance.objects.get_or_create(
        user=user,
        year=current_year,
        defaults={'casual_leave_remaining': 12, 'sick_leave_remaining': 10, 'earned_leave_remaining': 15}
    )
    
    policy = LeavePolicy.objects.filter(year=current_year).first()
    total_casual = policy.casual_leave if policy else 12
    total_sick = policy.sick_leave if policy else 10
    total_earned = policy.earned_leave if policy else 15
    total_leaves = total_casual + total_sick + total_earned
    
    used_leaves = LeaveRequest.objects.filter(
        employee=user,
        status='HR Approved',
        start_date__year=current_year
    ).aggregate(total=Sum('duration_days'))['total'] or 0
    
    pending_leaves = LeaveRequest.objects.filter(
        employee=user,
        status='Pending',
        start_date__year=current_year
    ).aggregate(total=Sum('duration_days'))['total'] or 0
    
    remaining_leaves = balance.casual_leave_remaining + balance.sick_leave_remaining + balance.earned_leave_remaining
    recent_leaves = LeaveRequest.objects.filter(employee=user).order_by('-created_at')[:5]

    # Charts data (Team)
    team_stats = LeaveRequest.objects.filter(
        employee__manager=user,
        status='HR Approved',
        start_date__year=current_year
    ).values('employee__first_name', 'employee__last_name').annotate(total_days=Sum('duration_days'))
    
    bar_labels = []
    bar_data = []
    for item in team_stats:
        bar_labels.append(f"{item['employee__first_name']} {item['employee__last_name']}")
        bar_data.append(item['total_days'])
        
    monthly_trend = LeaveRequest.objects.filter(
        employee__manager=user,
        status='HR Approved',
        start_date__year=current_year
    ).annotate(month=ExtractMonth('start_date')).values('month').annotate(total_days=Sum('duration_days')).order_by('month')
    
    trend_labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    trend_data = [0] * 12
    for item in monthly_trend:
        m_idx = item['month'] - 1
        if 0 <= m_idx < 12:
            trend_data[m_idx] = item['total_days']

    context = {
        'team_count': team_count,
        'pending_team_requests': pending_team_requests,
        'approved_team_requests': approved_team_requests,
        'rejected_team_requests': rejected_team_requests,
        'recent_team_requests': recent_team_requests,
        
        # Manager own stats
        'balance': balance,
        'total_leaves': total_leaves,
        'used_leaves': used_leaves,
        'pending_leaves': pending_leaves,
        'remaining_leaves': remaining_leaves,
        'recent_leaves': recent_leaves,
        
        # Chart JSONs
        'bar_labels_json': json.dumps(bar_labels),
        'bar_data_json': json.dumps(bar_data),
        'trend_labels_json': json.dumps(trend_labels),
        'trend_data_json': json.dumps(trend_data),
    }
    return render(request, 'dashboards/manager.html', context)

@login_required
@role_required(['HR'])
def hr_dashboard(request):
    current_year = timezone.now().year
    
    # Widgets
    total_employees = User.objects.filter(is_active=True).count()
    total_managers = User.objects.filter(role__in=['MANAGER', 'HR'], is_active=True).count()
    
    # Pending requests split
    pending_employee_requests = LeaveRequest.objects.filter(
        status='Pending HR Approval',
        employee__role='EMPLOYEE'
    ).count()
    
    pending_manager_requests = LeaveRequest.objects.filter(
        status='Pending',
        employee__role__in=['MANAGER', 'HR']
    ).count()
    
    # Total pending
    pending_requests = pending_employee_requests + pending_manager_requests
    approved_requests = LeaveRequest.objects.filter(status='HR Approved', start_date__year=current_year).count()
    
    # Recent requests split
    recent_employee_requests = LeaveRequest.objects.filter(
        status='Pending HR Approval',
        employee__role='EMPLOYEE'
    ).order_by('-created_at')[:5]
    
    recent_manager_requests = LeaveRequest.objects.filter(
        status='Pending',
        employee__role__in=['MANAGER', 'HR']
    ).order_by('-created_at')[:5]

    # Company charts
    dept_stats = LeaveRequest.objects.filter(
        status='HR Approved',
        start_date__year=current_year,
        employee__department__isnull=False
    ).values('employee__department__name').annotate(total_days=Sum('duration_days'))
    
    dept_labels = []
    dept_data = []
    for item in dept_stats:
        dept_labels.append(item['employee__department__name'])
        dept_data.append(item['total_days'])
        
    dist_stats = LeaveRequest.objects.filter(
        status='HR Approved',
        start_date__year=current_year
    ).values('leave_type').annotate(total_days=Sum('duration_days'))
    
    dist_labels = ['Casual', 'Sick', 'Earned']
    dist_data = [0, 0, 0]
    for item in dist_stats:
        if item['leave_type'] == 'Casual':
            dist_data[0] = item['total_days']
        elif item['leave_type'] == 'Sick':
            dist_data[1] = item['total_days']
        elif item['leave_type'] == 'Earned':
            dist_data[2] = item['total_days']
            
    monthly_trend = LeaveRequest.objects.filter(
        status='HR Approved',
        start_date__year=current_year
    ).annotate(month=ExtractMonth('start_date')).values('month').annotate(total_days=Sum('duration_days')).order_by('month')
    
    trend_labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    trend_data = [0] * 12
    for item in monthly_trend:
        m_idx = item['month'] - 1
        if 0 <= m_idx < 12:
            trend_data[m_idx] = item['total_days']

    # Count failed emails
    failed_email_count = EmailLog.objects.filter(status='Failed').count()

    context = {
        'total_employees': total_employees,
        'total_managers': total_managers,
        'pending_requests': pending_requests,
        'pending_employee_requests': pending_employee_requests,
        'pending_manager_requests': pending_manager_requests,
        'approved_requests': approved_requests,
        'recent_employee_requests': recent_employee_requests,
        'recent_manager_requests': recent_manager_requests,
        'dept_labels_json': json.dumps(dept_labels),
        'dept_data_json': json.dumps(dept_data),
        'dist_labels_json': json.dumps(dist_labels),
        'dist_data_json': json.dumps(dist_data),
        'trend_labels_json': json.dumps(trend_labels),
        'trend_data_json': json.dumps(trend_data),
        'failed_email_count': failed_email_count,
    }
    return render(request, 'dashboards/hr.html', context)

