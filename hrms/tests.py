from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from django.core import mail
from hrms.models import User, Department, LeavePolicy, LeaveBalance, LeaveRequest, EmailLog, OTP
from hrms.email_service import send_html_email
from unittest.mock import patch
import datetime


class ELMSTests(TestCase):
    def setUp(self):
        self.client = Client()
        
        # 1. Create Department
        self.dept = Department.objects.create(name="Engineering", code="ENG")
        
        # 2. Create Policy for current year
        self.current_year = timezone.now().year
        self.policy = LeavePolicy.objects.create(
            year=self.current_year,
            casual_leave=12,
            sick_leave=10,
            earned_leave=15
        )
        
        # 3. Create HR Admin
        self.hr_user = User.objects.create_user(
            username='hr_test',
            email='hr@test.com',
            password='password123',
            first_name='Sarah',
            last_name='Tester',
            role='HR',
            department=self.dept
        )
        
        # 4. Create Manager
        self.manager_user = User.objects.create_user(
            username='manager_test',
            email='manager@test.com',
            password='password123',
            first_name='John',
            last_name='Tester',
            role='MANAGER',
            manager=self.hr_user,
            department=self.dept
        )

        # 5. Create Employee
        self.employee_user = User.objects.create_user(
            username='employee_test',
            email='employee@test.com',
            password='password123',
            first_name='Bob',
            last_name='Tester',
            role='EMPLOYEE',
            manager=self.manager_user,
            department=self.dept
        )

    def test_landing_page(self):
        response = self.client.get(reverse('landing'))
        self.assertEqual(response.status_code, 200)

    def test_leave_balance_auto_provision(self):
        # Verify that signals automatically provisioned leave balances for our users
        balance = LeaveBalance.objects.filter(user=self.employee_user, year=self.current_year).first()
        self.assertIsNotNone(balance)
        self.assertEqual(balance.casual_leave_remaining, 12)
        self.assertEqual(balance.sick_leave_remaining, 10)
        self.assertEqual(balance.earned_leave_remaining, 15)

    def test_leave_request_duration(self):
        # Start: Today, End: In 3 days (Duration = 4 days)
        today = timezone.now().date()
        end = today + datetime.timedelta(days=3)
        
        request = LeaveRequest.objects.create(
            employee=self.employee_user,
            leave_type='Casual',
            start_date=today,
            end_date=end,
            duration_days=0, # will be computed in save()
            reason='Testing leave request.'
        )
        self.assertEqual(request.duration_days, 4)
        self.assertEqual(request.status, 'Pending')

    def test_rbac_dashboard_redirects(self):
        # Log in as employee
        self.client.login(username='employee_test', password='password123')
        
        # Request employee dashboard - should load
        response = self.client.get(reverse('employee_dashboard'))
        self.assertEqual(response.status_code, 200)
        
        # Try to access HR dashboard - should return 403 Forbidden
        response = self.client.get(reverse('hr_dashboard'))
        self.assertEqual(response.status_code, 403)

    def test_leave_approval_workflow_and_deduction(self):
        # 1. Employee submits a Casual Leave for 3 days
        today = timezone.now().date()
        end = today + datetime.timedelta(days=2)
        
        req = LeaveRequest.objects.create(
            employee=self.employee_user,
            leave_type='Casual',
            start_date=today,
            end_date=end,
            duration_days=3,
            reason='Casual leave test.'
        )
        
        # 2. Manager reviews and approves request
        self.client.login(username='manager_test', password='password123')
        review_url = reverse('manager_review', args=[req.id])
        response = self.client.post(review_url, {'action': 'approve', 'remarks': 'Manager Approved remarks.'})
        self.assertEqual(response.status_code, 302) # Redirects to team requests list
        
        req.refresh_from_db()
        self.assertEqual(req.status, 'Pending HR Approval')
        self.assertEqual(req.manager_remarks, 'Manager Approved remarks.')
        self.assertEqual(req.approved_by_manager, self.manager_user)
        
        # Verify no balance deducted yet
        balance = LeaveBalance.objects.get(user=self.employee_user, year=self.current_year)
        self.assertEqual(balance.casual_leave_remaining, 12)

        # 3. HR Admin reviews and grants final approval
        self.client.login(username='hr_test', password='password123')
        hr_review_url = reverse('hr_review', args=[req.id])
        response = self.client.post(hr_review_url, {'action': 'approve', 'remarks': 'HR Approved remarks.'})
        self.assertEqual(response.status_code, 302)
        
        req.refresh_from_db()
        self.assertEqual(req.status, 'HR Approved')
        self.assertEqual(req.hr_remarks, 'HR Approved remarks.')
        self.assertEqual(req.approved_by_hr, self.hr_user)

        # Verify that balance was deducted on final HR approval
        balance.refresh_from_db()
        self.assertEqual(balance.casual_leave_remaining, 9) # 12 - 3 = 9

    def test_manager_leave_workflow(self):
        # Manager applies for leave
        self.client.login(username='manager_test', password='password123')
        today = timezone.now().date()
        end = today + datetime.timedelta(days=1)
        
        apply_url = reverse('apply_leave')
        response = self.client.post(apply_url, {
            'leave_type': 'Sick',
            'start_date': today.strftime('%Y-%m-%d'),
            'end_date': end.strftime('%Y-%m-%d'),
            'reason': 'Manager sick leave.'
        })
        self.assertEqual(response.status_code, 302)
        
        # Verify request is created with 'Pending' status
        req = LeaveRequest.objects.filter(employee=self.manager_user, leave_type='Sick').first()
        self.assertIsNotNone(req)
        self.assertEqual(req.status, 'Pending')
        self.assertEqual(req.duration_days, 2)
        
        # Log in as HR and approve it
        self.client.login(username='hr_test', password='password123')
        hr_review_url = reverse('hr_review', args=[req.id])
        response = self.client.post(hr_review_url, {'action': 'approve', 'remarks': 'Approved manager request.'})
        self.assertEqual(response.status_code, 302)
        
        req.refresh_from_db()
        self.assertEqual(req.status, 'HR Approved')
        balance = LeaveBalance.objects.get(user=self.manager_user, year=self.current_year)
        self.assertEqual(balance.sick_leave_remaining, 8) # 10 - 2 = 8

    def test_hr_leave_workflow_other_hr_approves(self):
        # Create another HR user
        other_hr = User.objects.create_user(
            username='hr_test_2',
            email='hr2@test.com',
            password='password123',
            first_name='Dave',
            last_name='Tester',
            role='HR',
            department=self.dept
        )
        
        # Log in as hr_test and submit leave
        self.client.login(username='hr_test', password='password123')
        today = timezone.now().date()
        end = today + datetime.timedelta(days=2)
        
        apply_url = reverse('apply_leave')
        response = self.client.post(apply_url, {
            'leave_type': 'Earned',
            'start_date': today.strftime('%Y-%m-%d'),
            'end_date': end.strftime('%Y-%m-%d'),
            'reason': 'HR test leave.'
        })
        self.assertEqual(response.status_code, 302)
        
        req = LeaveRequest.objects.filter(employee=self.hr_user, leave_type='Earned').first()
        self.assertIsNotNone(req)
        self.assertEqual(req.status, 'Pending')
        
        # Try to approve own request as hr_test - should be blocked
        hr_review_url = reverse('hr_review', args=[req.id])
        response = self.client.post(hr_review_url, {'action': 'approve', 'remarks': 'Self approving.'})
        self.assertEqual(response.status_code, 302)
        req.refresh_from_db()
        self.assertEqual(req.status, 'Pending') # Still Pending
        
        # Log in as hr_test_2 and approve it - should succeed
        self.client.login(username='hr_test_2', password='password123')
        response = self.client.post(hr_review_url, {'action': 'approve', 'remarks': 'Approved by peer HR.'})
        self.assertEqual(response.status_code, 302)
        
        req.refresh_from_db()
        self.assertEqual(req.status, 'HR Approved')
        balance = LeaveBalance.objects.get(user=self.hr_user, year=self.current_year)
        self.assertEqual(balance.earned_leave_remaining, 12) # 15 - 3 = 12

    def test_hr_leave_self_approval_fallback(self):
        # Log in as hr_test (only active HR) and submit leave
        self.client.login(username='hr_test', password='password123')
        today = timezone.now().date()
        end = today + datetime.timedelta(days=0)
        
        apply_url = reverse('apply_leave')
        response = self.client.post(apply_url, {
            'leave_type': 'Casual',
            'start_date': today.strftime('%Y-%m-%d'),
            'end_date': end.strftime('%Y-%m-%d'),
            'reason': 'HR casual leave.'
        })
        self.assertEqual(response.status_code, 302)
        
        req = LeaveRequest.objects.filter(employee=self.hr_user, leave_type='Casual').first()
        self.assertIsNotNone(req)
        
        # Since no other HR exists, self-approving should succeed
        hr_review_url = reverse('hr_review', args=[req.id])
        response = self.client.post(hr_review_url, {'action': 'approve', 'remarks': 'Self approving fallback.'})
        self.assertEqual(response.status_code, 302)
        
        req.refresh_from_db()
        self.assertEqual(req.status, 'HR Approved')
        balance = LeaveBalance.objects.get(user=self.hr_user, year=self.current_year)
        self.assertEqual(balance.casual_leave_remaining, 11) # 12 - 1 = 11

    def test_registration_welcome_email(self):
        # Create a new user via ORM which fires signal
        mail.outbox.clear()
        EmailLog.objects.all().delete()
        
        new_employee = User.objects.create_user(
            username='temp_emp',
            email='temp@test.com',
            password='password123',
            first_name='Temp',
            last_name='User',
            role='EMPLOYEE',
            department=self.dept
        )
        
        # Verify EmailLog entry
        log_entry = EmailLog.objects.filter(recipient='temp@test.com', email_type='welcome').first()
        self.assertIsNotNone(log_entry)
        self.assertEqual(log_entry.status, 'Success')
        
        # Verify outbox
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['temp@test.com'])
        self.assertIn('Welcome to Employee Leave Management System', mail.outbox[0].subject)

    def test_leave_submission_emails(self):
        mail.outbox.clear()
        EmailLog.objects.all().delete()
        
        # Employee submits a Casual Leave request
        # This triggers signals to Employee, Manager, and HR
        today = timezone.now().date()
        end = today + datetime.timedelta(days=1)
        
        LeaveRequest.objects.create(
            employee=self.employee_user,
            leave_type='Casual',
            start_date=today,
            end_date=end,
            duration_days=2,
            reason='Casual leave test.'
        )
        
        # Log counts: 1 (Applicant) + 1 (Manager) + 1 (HR Admin) = 3 logs
        # Check that EmailLog counts match
        logs = EmailLog.objects.filter(email_type='leave_applied')
        self.assertEqual(logs.filter(status='Success').count(), 3)
        self.assertEqual(len(mail.outbox), 3)

    def test_email_validation_checks(self):
        mail.outbox.clear()
        EmailLog.objects.all().delete()
        
        # 1. Invalid email format
        success = send_html_email('welcome', 'invalid-email-format', 'Test Subject', {})
        self.assertFalse(success)
        log = EmailLog.objects.filter(recipient='invalid-email-format').first()
        self.assertIsNotNone(log)
        self.assertEqual(log.status, 'Failed')
        self.assertIn('Invalid email format', log.error_message)

        # 2. Non-existent user
        success = send_html_email('welcome', 'nonexistent@test.com', 'Test Subject', {})
        self.assertFalse(success)
        log = EmailLog.objects.filter(recipient='nonexistent@test.com').first()
        self.assertIsNotNone(log)
        self.assertEqual(log.status, 'Failed')
        self.assertIn('No active user matches email', log.error_message)

    @patch('django.core.mail.message.EmailMultiAlternatives.send')
    def test_smtp_retry_mechanism(self, mock_send):
        mail.outbox.clear()
        EmailLog.objects.all().delete()
        
        # Setup mock to fail twice then succeed
        mock_send.side_effect = [ConnectionError("SMTP disconnected"), ConnectionError("SMTP disconnected"), None]
        
        # Send welcome email to valid employee
        context = {
            'user_name': self.employee_user.full_name,
            'username': self.employee_user.username,
            'employee_id': self.employee_user.employee_id or 'Not Assigned',
            'role': self.employee_user.get_role_display(),
            'login_url': 'http://localhost:8000/login/',
        }
        success = send_html_email('welcome', self.employee_user.email, 'Welcome to ELMS', context, max_retries=3)
        
        self.assertTrue(success)
        self.assertEqual(mock_send.call_count, 3) # Retry 3 times
        log = EmailLog.objects.filter(recipient=self.employee_user.email, email_type='welcome').first()
        self.assertIsNotNone(log)
        self.assertEqual(log.status, 'Success')

    @patch('django.core.mail.message.EmailMultiAlternatives.send')
    def test_smtp_failed_after_retries(self, mock_send):
        mail.outbox.clear()
        EmailLog.objects.all().delete()
        
        # Setup mock to fail always
        mock_send.side_effect = ConnectionError("SMTP server down")
        
        # Send welcome email
        context = {
            'user_name': self.employee_user.full_name,
            'username': self.employee_user.username,
            'employee_id': self.employee_user.employee_id or 'Not Assigned',
            'role': self.employee_user.get_role_display(),
            'login_url': 'http://localhost:8000/login/',
        }
        success = send_html_email('welcome', self.employee_user.email, 'Welcome to ELMS', context, max_retries=3)
        
        self.assertFalse(success)
        self.assertEqual(mock_send.call_count, 3) # Attempted 3 times
        log = EmailLog.objects.filter(recipient=self.employee_user.email, email_type='welcome').first()
        self.assertIsNotNone(log)
        self.assertEqual(log.status, 'Failed')
        self.assertIn('Attempt 3 failed', log.error_message)

    def test_secure_password_reset_otp_flow(self):
        mail.outbox.clear()
        EmailLog.objects.all().delete()
        OTP.objects.all().delete()
        
        # 1. Request password reset
        forgot_url = reverse('forgot_password')
        response = self.client.post(forgot_url, {'email': self.employee_user.email})
        self.assertEqual(response.status_code, 302) # Redirects to reset_password
        self.assertRedirects(response, reverse('reset_password'))
        
        # Verify EmailLog entry & mail box
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('ELMS Password Reset Verification Code', mail.outbox[0].subject)
        
        # 2. Extract OTP from DB or session
        otp_record = OTP.objects.filter(user=self.employee_user, purpose='reset_password').first()
        self.assertIsNotNone(otp_record)
        
        # Find the code from email content.
        email_html = mail.outbox[0].alternatives[0][0]
        import re
        match = re.search(r'class="otp-box">\s*(\d{6})\s*</div>', email_html)
        self.assertTrue(match)
        otp_code = match.group(1)
        
        # Try entering invalid OTP
        reset_url = reverse('reset_password')
        response = self.client.post(reset_url, {
            'otp_code': '999999',
            'new_password': 'newpassword123@#$',
            'confirm_password': 'newpassword123@#$'
        })
        self.assertEqual(response.status_code, 200) # Renders page with error
        
        # Enter valid OTP & matching password
        response = self.client.post(reset_url, {
            'otp_code': otp_code,
            'new_password': 'newpassword123@#$',
            'confirm_password': 'newpassword123@#$'
        })
        self.assertEqual(response.status_code, 302) # Redirects to login
        self.assertRedirects(response, reverse('login'))
        
        # Verify password is changed
        self.employee_user.refresh_from_db()
        self.assertTrue(self.employee_user.check_password('newpassword123@#$'))

    def test_login_2fa_otp_flow(self):
        mail.outbox.clear()
        OTP.objects.all().delete()
        
        # 1. Post valid credentials
        login_url = reverse('login')
        response = self.client.post(login_url, {
            'username': self.employee_user.username,
            'password': 'password123'
        })
        self.assertEqual(response.status_code, 302) # Redirects to verify_otp
        self.assertRedirects(response, reverse('verify_otp'))
        
        # 2. Verify OTP code sent
        self.assertEqual(len(mail.outbox), 1)
        email_html = mail.outbox[0].alternatives[0][0]
        import re
        match = re.search(r'class="otp-box">\s*(\d{6})\s*</div>', email_html)
        self.assertTrue(match)
        otp_code = match.group(1)
        
        # 3. Verify OTP
        verify_url = reverse('verify_otp')
        response = self.client.post(verify_url, {
            'otp_code': otp_code
        })
        self.assertEqual(response.status_code, 302) # Redirects to dashboard_routing
        
        # Verify user is logged in
        self.assertTrue('_auth_user_id' in self.client.session)

    def test_force_password_change_middleware(self):
        # Create a user with must_change_password=True
        new_user = User.objects.create_user(
            username='must_change_user',
            email='must_change@test.com',
            password='password123',
            first_name='Must',
            last_name='Change',
            role='EMPLOYEE',
            department=self.dept
        )
        new_user.must_change_password = True
        new_user.save()
        
        # Log in directly
        self.client.force_login(new_user)
        
        # Try accessing dashboard
        response = self.client.get(reverse('employee_dashboard'))
        self.assertEqual(response.status_code, 302) # Redirects to change password
        self.assertRedirects(response, reverse('change_password'))
        
        # Update password
        response = self.client.post(reverse('change_password'), {
            'old_password': 'password123',
            'new_password': 'newpassword123@#$',
            'confirm_password': 'newpassword123@#$'
        })
        self.assertEqual(response.status_code, 302)
        
        # Check that flag is now False
        new_user.refresh_from_db()
        self.assertFalse(new_user.must_change_password)

    def test_hr_restricted_employee_creation(self):
        # Log in as manager (should fail)
        self.client.force_login(self.manager_user)
        
        create_url = reverse('register')
        response = self.client.get(create_url)
        self.assertEqual(response.status_code, 302) # Redirected
        
        # Log in as HR
        self.client.force_login(self.hr_user)
        response = self.client.get(create_url)
        self.assertEqual(response.status_code, 200) # Renders form
        
        # Create employee
        response = self.client.post(create_url, {
            'first_name': 'New',
            'last_name': 'Emp',
            'username': 'new_emp_123',
            'email': 'new_emp_123@test.com',
            'role': 'EMPLOYEE',
            'designation': 'Software Engineer'
        })
        self.assertEqual(response.status_code, 302) # Redirects to list
        
        # Verify employee is in DB
        created_user = User.objects.filter(username='new_emp_123').first()
        self.assertIsNotNone(created_user)
        self.assertTrue(created_user.must_change_password)

    def test_hr_employee_edit_email_uniqueness(self):
        self.client.force_login(self.hr_user)
        
        edit_url = reverse('employee_edit', args=[self.employee_user.id])
        response = self.client.post(edit_url, {
            'first_name': 'Bob',
            'last_name': 'Tester-Edited',
            'email': 'bob_new@test.com',
            'role': 'EMPLOYEE',
        })
        self.assertEqual(response.status_code, 302)
        
        self.employee_user.refresh_from_db()
        self.assertEqual(self.employee_user.last_name, 'Tester-Edited')
        self.assertEqual(self.employee_user.email, 'bob_new@test.com')

        # Try changing email to manager's email (exists)
        response = self.client.post(edit_url, {
            'first_name': 'Bob',
            'last_name': 'Tester-Edited',
            'email': self.manager_user.email,
            'role': 'EMPLOYEE',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'email', 'A user with this email address already exists.')

    def test_cancel_leave_http_methods(self):
        today = timezone.now().date()
        req = LeaveRequest.objects.create(
            employee=self.employee_user,
            leave_type='Casual',
            start_date=today,
            end_date=today,
            duration_days=1,
            reason='To cancel.'
        )
        self.client.force_login(self.employee_user)
        cancel_url = reverse('cancel_leave', args=[req.id])
        
        response = self.client.get(cancel_url)
        self.assertEqual(response.status_code, 405)
        
        response = self.client.post(cancel_url)
        self.assertEqual(response.status_code, 302)
        req.refresh_from_db()
        self.assertEqual(req.status, 'Cancelled')

    def test_hr_delete_endpoints_http_methods(self):
        self.client.force_login(self.hr_user)
        
        emp_url = reverse('employee_delete', args=[self.employee_user.id])
        self.assertEqual(self.client.get(emp_url).status_code, 405)
        self.assertEqual(self.client.post(emp_url).status_code, 302)
        self.employee_user.refresh_from_db()
        self.assertFalse(self.employee_user.is_active)
        
        dept_url = reverse('department_delete', args=[self.dept.id])
        self.assertEqual(self.client.get(dept_url).status_code, 405)
        self.assertEqual(self.client.post(dept_url).status_code, 302)
        self.assertFalse(Department.objects.filter(id=self.dept.id).exists())
        
        policy_url = reverse('policy_delete', args=[self.policy.id])
        self.assertEqual(self.client.get(policy_url).status_code, 405)
        self.assertEqual(self.client.post(policy_url).status_code, 302)
        self.assertFalse(LeavePolicy.objects.filter(id=self.policy.id).exists())



