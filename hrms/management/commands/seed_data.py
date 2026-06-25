from django.core.management.base import BaseCommand
from django.utils import timezone
from hrms.models import User, Department, LeavePolicy, LeaveBalance, LeaveRequest, Notification, AuditLog
import datetime

class Command(BaseCommand):
    help = 'Seed the database with rich HRMS company data for testing and evaluation'

    def handle(self, *args, **kwargs):
        self.stdout.write('Clearing existing data...')
        LeaveRequest.objects.all().delete()
        LeaveBalance.objects.all().delete()
        LeavePolicy.objects.all().delete()
        Notification.objects.all().delete()
        AuditLog.objects.all().delete()
        User.objects.all().delete()
        Department.objects.all().delete()

        self.stdout.write('Seeding Departments...')
        dept_hr = Department.objects.create(name='Human Resources', code='HR')
        dept_eng = Department.objects.create(name='Engineering', code='ENG')
        dept_mkt = Department.objects.create(name='Marketing', code='MKT')
        dept_sls = Department.objects.create(name='Sales & Marketing', code='SLS')

        self.stdout.write('Seeding Policies...')
        policy_2026 = LeavePolicy.objects.create(year=2026, casual_leave=12, sick_leave=10, earned_leave=15)
        policy_2027 = LeavePolicy.objects.create(year=2027, casual_leave=15, sick_leave=12, earned_leave=20)

        self.stdout.write('Seeding Users...')
        # HR Admin
        hr_admin = User.objects.create(
            username='hr_admin',
            email='74407518ad@gmail.com',
            first_name='Sarah',
            last_name='Johnson',
            role='HR',
            designation='Chief HR Officer',
            department=dept_hr,
            employee_id='EMP-10001',
            joining_date=datetime.date(2022, 1, 15)
        )
        hr_admin.set_password('admin123')
        hr_admin.save()

        # Managers
        mgr_john = User.objects.create(
            username='manager_john',
            email='74407518ad@gmail.com',
            first_name='John',
            last_name='Doe',
            role='MANAGER',
            designation='Engineering Manager',
            department=dept_eng,
            manager=hr_admin,
            employee_id='EMP-20001',
            joining_date=datetime.date(2023, 3, 10)
        )
        mgr_john.set_password('manager123')
        mgr_john.save()

        mgr_alice = User.objects.create(
            username='manager_alice',
            email='74407518ad@gmail.com',
            first_name='Alice',
            last_name='Smith',
            role='MANAGER',
            designation='Marketing Director',
            department=dept_mkt,
            manager=hr_admin,
            employee_id='EMP-20002',
            joining_date=datetime.date(2023, 6, 20)
        )
        mgr_alice.set_password('manager123')
        mgr_alice.save()

        # Employees
        emp_bob = User.objects.create(
            username='employee_bob',
            email='74407518ad@gmail.com',
            first_name='Bob',
            last_name='Builder',
            role='EMPLOYEE',
            designation='Senior Software Engineer',
            department=dept_eng,
            manager=mgr_john,
            employee_id='EMP-30001',
            joining_date=datetime.date(2024, 2, 1)
        )
        emp_bob.set_password('employee123')
        emp_bob.save()

        emp_charlie = User.objects.create(
            username='employee_charlie',
            email='74407518ad@gmail.com',
            first_name='Charlie',
            last_name='Brown',
            role='EMPLOYEE',
            designation='Frontend Architect',
            department=dept_eng,
            manager=mgr_john,
            employee_id='EMP-30002',
            joining_date=datetime.date(2024, 5, 12)
        )
        emp_charlie.set_password('employee123')
        emp_charlie.save()

        emp_david = User.objects.create(
            username='employee_david',
            email='74407518ad@gmail.com',
            first_name='David',
            last_name='Goliath',
            role='EMPLOYEE',
            designation='Marketing Manager',
            department=dept_mkt,
            manager=mgr_alice,
            employee_id='EMP-30003',
            joining_date=datetime.date(2024, 8, 1)
        )
        emp_david.set_password('employee123')
        emp_david.save()

        emp_emma = User.objects.create(
            username='employee_emma',
            email='74407518ad@gmail.com',
            first_name='Emma',
            last_name='Watson',
            role='EMPLOYEE',
            designation='HR Associate',
            department=dept_hr,
            manager=hr_admin,
            employee_id='EMP-30004',
            joining_date=datetime.date(2025, 1, 1)
        )
        emp_emma.set_password('employee123')
        emp_emma.save()

        # Note: Users created above will trigger post_save signals which provision 2026 balances!
        # Let's verify and also seed 2027 balances for users so they have records for both years
        for user in User.objects.all():
            LeaveBalance.objects.get_or_create(
                user=user,
                year=2027,
                defaults={
                    'casual_leave_remaining': policy_2027.casual_leave,
                    'sick_leave_remaining': policy_2027.sick_leave,
                    'earned_leave_remaining': policy_2027.earned_leave
                }
            )

        self.stdout.write('Seeding Leave Requests...')
        # 1. Bob submits a Casual leave request for 3 days. Status: Pending.
        LeaveRequest.objects.create(
            employee=emp_bob,
            leave_type='Casual',
            start_date=datetime.date(2026, 7, 5),
            end_date=datetime.date(2026, 7, 7),
            duration_days=3,
            reason='Family trip out of town.',
            status='Pending'
        )

        # 2. Charlie submits a Sick leave request for 2 days. Status: Approved by Manager.
        LeaveRequest.objects.create(
            employee=emp_charlie,
            leave_type='Sick',
            start_date=datetime.date(2026, 6, 20),
            end_date=datetime.date(2026, 6, 21),
            duration_days=2,
            reason='Fever and headache.',
            status='Approved by Manager',
            approved_by_manager=mgr_john,
            manager_remarks='Approved. Take rest.'
        )

        # 3. David submits an Earned leave request for 5 days. Status: HR Approved (and balance deducted).
        # We need to manually deduct from balance since signals handle updates on creation but HR views do the deduction logic.
        req_david = LeaveRequest.objects.create(
            employee=emp_david,
            leave_type='Earned',
            start_date=datetime.date(2026, 8, 10),
            end_date=datetime.date(2026, 8, 14),
            duration_days=5,
            reason='Annual vacation trip.',
            status='HR Approved',
            approved_by_manager=mgr_alice,
            approved_by_hr=hr_admin,
            manager_remarks='Enjoy your vacation!',
            hr_remarks='Final approval granted.'
        )
        bal_david = LeaveBalance.objects.get(user=emp_david, year=2026)
        bal_david.earned_leave_remaining -= 5
        bal_david.save()

        # 4. Emma submits a Casual leave request for 1 day. Status: HR Rejected.
        LeaveRequest.objects.create(
            employee=emp_emma,
            leave_type='Casual',
            start_date=datetime.date(2026, 9, 15),
            end_date=datetime.date(2026, 9, 15),
            duration_days=1,
            reason='Personal work at bank.',
            status='HR Rejected',
            approved_by_manager=hr_admin, # HR is also Emma's manager
            approved_by_hr=hr_admin,
            manager_remarks='Approved as manager.',
            hr_remarks='Rejected due to major HR audit on this day.'
        )

        self.stdout.write(self.style.SUCCESS('Successfully seeded database!'))
