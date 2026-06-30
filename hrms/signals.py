from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from django.conf import settings
from .models import User, LeavePolicy, LeaveBalance, LeaveRequest, Notification, AuditLog
from hrms.email_service import send_html_email

def _get_login_url():
    """Return the full login URL using SITE_URL from settings (set via env var),
    falling back to localhost for local development."""
    base = getattr(settings, 'SITE_URL', 'http://localhost:8000').rstrip('/')
    return f"{base}/login/"

@receiver(post_save, sender=User)
def handle_new_user(sender, instance, created, **kwargs):
    if created:
        # 1. Create audit log
        AuditLog.objects.create(
            actor=None,
            action="USER_REGISTRATION",
            target_model="User",
            target_id=instance.id,
            details=f"User {instance.username} registered with role {instance.role}."
        )

        # 2. In-app notification
        Notification.objects.create(
            user=instance,
            title="Registration Successful",
            message=f"Welcome {instance.first_name}! Your ELMS account has been successfully created as a {instance.get_role_display()}."
        )

        # 3. Email notification (using email service with HTML template)
        context = {
            'user_name': instance.full_name,
            'username': instance.username,
            'employee_id': instance.employee_id or 'Not Assigned',
            'role': instance.get_role_display(),
            'login_url': _get_login_url(),
        }
        if hasattr(instance, '_temp_password'):
            context['temp_password'] = instance._temp_password
            
        send_html_email(
            email_type='welcome',
            recipient_email=instance.email,
            subject='Welcome to Employee Leave Management System',
            context=context
        )

        # 4. Notify HR of new employee registration
        hr_users = User.objects.filter(role='HR', is_active=True)
        for hr in hr_users:
            Notification.objects.create(
                user=hr,
                title="New Employee Registered",
                message=f"New employee {instance.full_name} ({instance.username}) has registered."
            )

        # 5. Provision leave balance for the current year
        current_year = timezone.now().year
        policy = LeavePolicy.objects.filter(year=current_year).first()
        
        casual = 12
        sick = 10
        earned = 15
        
        if policy:
            casual = policy.casual_leave
            sick = policy.sick_leave
            earned = policy.earned_leave

        LeaveBalance.objects.get_or_create(
            user=instance,
            year=current_year,
            defaults={
                'casual_leave_remaining': casual,
                'sick_leave_remaining': sick,
                'earned_leave_remaining': earned,
            }
        )

@receiver(post_save, sender=LeavePolicy)
def handle_new_policy(sender, instance, created, **kwargs):
    users = User.objects.filter(is_active=True)
    for user in users:
        balance, balance_created = LeaveBalance.objects.get_or_create(
            user=user,
            year=instance.year,
            defaults={
                'casual_leave_remaining': instance.casual_leave,
                'sick_leave_remaining': instance.sick_leave,
                'earned_leave_remaining': instance.earned_leave,
            }
        )

    # Audit log
    AuditLog.objects.create(
        actor=None,
        action="POLICY_UPDATED" if not created else "POLICY_CREATED",
        target_model="LeavePolicy",
        target_id=instance.id,
        details=f"Leave policy for year {instance.year} created/updated."
    )

    action_str = "created" if created else "updated"
    for user in users:
        Notification.objects.create(
            user=user,
            title="Leave Policy Updated",
            message=f"Leave policy for year {instance.year} has been {action_str}."
        )


@receiver(post_save, sender=LeaveRequest)
def handle_leave_request_updates(sender, instance, created, **kwargs):
    # Fetch roles
    applicant = instance.employee
    manager = applicant.manager
    hr_users = User.objects.filter(role='HR', is_active=True)
    
    # Track changed fields
    initial_status = getattr(instance, '_initial_status', None)
    initial_start = getattr(instance, '_initial_start_date', None)
    initial_end = getattr(instance, '_initial_end_date', None)
    initial_reason = getattr(instance, '_initial_reason', '')
    
    status_changed = initial_status != instance.status
    date_or_reason_changed = (initial_start != instance.start_date or 
                              initial_end != instance.end_date or 
                              initial_reason != instance.reason)

    # 1. Submission (Created)
    if created:
        # In-app notifications
        Notification.objects.create(
            user=applicant,
            title="Leave Applied",
            message=f"Your {instance.leave_type} leave request from {instance.start_date} to {instance.end_date} has been submitted successfully."
        )
        
        # Email context
        context = {
            'employee_name': applicant.full_name,
            'employee_id': applicant.employee_id or 'Not Assigned',
            'leave_type': instance.leave_type,
            'start_date': instance.start_date,
            'end_date': instance.end_date,
            'duration_days': instance.duration_days,
            'reason': instance.reason,
            'status': instance.status,
            'applied_date': instance.created_at.date() if instance.created_at else timezone.now().date(),
            'login_url': _get_login_url(),
        }
        
        # Email applicant
        send_html_email('leave_applied', applicant.email, 'New Leave Request Submitted', context)

        if applicant.role == 'EMPLOYEE' and manager:
            # Notify Manager
            Notification.objects.create(
                user=manager,
                title="Leave Applied",
                message=f"New leave request submitted by {applicant.full_name} pending your review."
            )
            send_html_email('leave_applied', manager.email, f"New Leave Request - {applicant.full_name}", context)
            
            # Notify HR
            for hr in hr_users:
                Notification.objects.create(
                    user=hr,
                    title="Leave Applied",
                    message=f"New leave request submitted by {applicant.full_name} pending manager review."
                )
                send_html_email('leave_applied', hr.email, f"New Leave Request Notification - {applicant.full_name}", context)
        else:
            # Manager/HR applying directly routes to HR
            for hr in hr_users:
                Notification.objects.create(
                    user=hr,
                    title="Leave Applied",
                    message=f"New leave request submitted by {applicant.full_name} ({applicant.get_role_display()}) pending HR review."
                )
                send_html_email('leave_applied', hr.email, f"New Leave Request - {applicant.full_name}", context)

    # 2. Status Transitions (Existing Request)
    elif status_changed:
        # a. Manager Approval (Pending -> Pending HR Approval)
        if instance.status == 'Pending HR Approval':
            # Notify Employee
            Notification.objects.create(
                user=applicant,
                title="Leave Approved",
                message=f"Your manager {instance.approved_by_manager.full_name if instance.approved_by_manager else 'Manager'} has approved your leave request. It is now pending HR final approval."
            )
            
            context = {
                'employee_name': applicant.full_name,
                'employee_id': applicant.employee_id or 'Not Assigned',
                'leave_type': instance.leave_type,
                'start_date': instance.start_date,
                'end_date': instance.end_date,
                'duration_days': instance.duration_days,
                'manager_remarks': instance.manager_remarks or 'No remarks.',
                'status': instance.status,
                'login_url': _get_login_url(),
            }
            send_html_email('manager_approved', applicant.email, 'Leave Approved by Manager', context)

            # Notify HR
            for hr in hr_users:
                Notification.objects.create(
                    user=hr,
                    title="Leave Approved",
                    message=f"Leave request from {applicant.full_name} has been approved by Manager and is pending your final action."
                )
                send_html_email('manager_approved', hr.email, 'Leave Approved by Manager', context)

        # b. Manager Rejection (Pending -> Manager Rejected)
        elif instance.status == 'Manager Rejected':
            Notification.objects.create(
                user=applicant,
                title="Leave Rejected",
                message=f"Your manager {instance.approved_by_manager.full_name if instance.approved_by_manager else 'Manager'} has rejected your leave request."
            )
            
            context = {
                'employee_name': applicant.full_name,
                'employee_id': applicant.employee_id or 'Not Assigned',
                'leave_type': instance.leave_type,
                'start_date': instance.start_date,
                'end_date': instance.end_date,
                'duration_days': instance.duration_days,
                'manager_remarks': instance.manager_remarks or 'No remarks.',
                'status': instance.status,
                'login_url': _get_login_url(),
            }
            send_html_email('manager_rejected', applicant.email, 'Leave Rejected by Manager', context)

            # Notify HR
            for hr in hr_users:
                send_html_email('manager_rejected', hr.email, 'Leave Rejected by Manager', context)

        # c. HR Final Approval (Pending/Pending HR Approval -> HR Approved)
        elif instance.status == 'HR Approved':
            Notification.objects.create(
                user=applicant,
                title="Leave Approved",
                message="Your leave request has been approved by HR. Enjoy your time off!"
            )
            
            context = {
                'leave_type': instance.leave_type,
                'start_date': instance.start_date,
                'end_date': instance.end_date,
                'duration_days': instance.duration_days,
                'hr_remarks': instance.hr_remarks or 'No remarks.',
                'hr_name': instance.approved_by_hr.full_name if instance.approved_by_hr else 'HR Admin',
                'approval_date': timezone.now().date(),
                'status': instance.status,
                'login_url': _get_login_url(),
            }
            send_html_email('hr_approved', applicant.email, 'Leave Approved', context)

        # d. HR Final Rejection (Pending/Pending HR Approval -> HR Rejected)
        elif instance.status == 'HR Rejected':
            Notification.objects.create(
                user=applicant,
                title="Leave Rejected",
                message="Your leave request was rejected by HR."
            )
            
            context = {
                'leave_type': instance.leave_type,
                'start_date': instance.start_date,
                'end_date': instance.end_date,
                'duration_days': instance.duration_days,
                'hr_remarks': instance.hr_remarks or 'No remarks.',
                'hr_name': instance.approved_by_hr.full_name if instance.approved_by_hr else 'HR Admin',
                'status': instance.status,
                'login_url': _get_login_url(),
            }
            send_html_email('hr_rejected', applicant.email, 'Leave Rejected', context)

        # e. Cancellation (Pending/Pending HR Approval -> Cancelled)
        elif instance.status == 'Cancelled':
            # Notify Applicant
            Notification.objects.create(
                user=applicant,
                title="Leave Cancelled",
                message="Your leave request has been cancelled."
            )
            
            context = {
                'employee_name': applicant.full_name,
                'leave_type': instance.leave_type,
                'start_date': instance.start_date,
                'end_date': instance.end_date,
                'duration_days': instance.duration_days,
                'status': instance.status,
                'login_url': _get_login_url(),
            }
            send_html_email('leave_cancelled', applicant.email, 'Leave Request Cancelled', context)

            # Notify Manager
            if manager:
                Notification.objects.create(
                    user=manager,
                    title="Leave Cancelled",
                    message=f"{applicant.full_name} has cancelled their leave request."
                )
                send_html_email('leave_cancelled', manager.email, f"Leave Request Cancelled - {applicant.full_name}", context)

            # Notify HR
            for hr in hr_users:
                Notification.objects.create(
                    user=hr,
                    title="Leave Cancelled",
                    message=f"{applicant.full_name} has cancelled their leave request."
                )
                send_html_email('leave_cancelled', hr.email, f"Leave Request Cancelled - {applicant.full_name}", context)

    # 3. Update (Dates/Reason changed while Pending)
    elif date_or_reason_changed and instance.status == 'Pending':
        # Notify Applicant
        Notification.objects.create(
            user=applicant,
            title="Leave Updated",
            message=f"You updated your leave request to {instance.start_date} to {instance.end_date}."
        )
        
        context = {
            'employee_name': applicant.full_name,
            'leave_type': instance.leave_type,
            'start_date': instance.start_date,
            'end_date': instance.end_date,
            'duration_days': instance.duration_days,
            'reason': instance.reason,
            'status': instance.status,
            'login_url': _get_login_url(),
        }
        send_html_email('leave_updated', applicant.email, 'Leave Request Updated', context)

        # Notify Manager
        if manager:
            Notification.objects.create(
                user=manager,
                title="Leave Updated",
                message=f"{applicant.full_name} has updated their pending leave request."
            )
            send_html_email('leave_updated', manager.email, f"Leave Request Updated - {applicant.full_name}", context)

        # Notify HR
        for hr in hr_users:
            Notification.objects.create(
                user=hr,
                title="Leave Updated",
                message=f"{applicant.full_name} has updated their pending leave request."
            )
            send_html_email('leave_updated', hr.email, f"Leave Request Updated - {applicant.full_name}", context)

