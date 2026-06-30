from .auth import landing, login_view, verify_otp_view, register_view, logout_view, dashboard_routing, forgot_password, reset_password, change_password
from .dashboards import employee_dashboard, manager_dashboard, hr_dashboard
from .leaves import apply_leave, leave_history, edit_leave, cancel_leave, team_requests_list, manager_review, hr_requests_list, hr_review
from .management import employee_list, employee_edit, employee_delete, manager_list, department_list, department_edit, department_delete, policy_list, policy_edit, policy_delete
from .reports import profile_settings, notification_center, reports_and_analytics
