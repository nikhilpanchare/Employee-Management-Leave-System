from django.urls import path
from . import views

urlpatterns = [
    # Auth
    path('', views.landing, name='landing'),
    path('login/', views.login_view, name='login'),
    path('login/verify-otp/', views.verify_otp_view, name='verify_otp'),
    path('register/', views.register_view, name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard_routing, name='dashboard_routing'),
    path('forgot-password/', views.forgot_password, name='forgot_password'),
    path('reset-password/', views.reset_password, name='reset_password'),
    path('change-password/', views.change_password, name='change_password'),


    # Dashboards
    path('dashboard/employee/', views.employee_dashboard, name='employee_dashboard'),
    path('dashboard/manager/', views.manager_dashboard, name='manager_dashboard'),
    path('dashboard/hr/', views.hr_dashboard, name='hr_dashboard'),

    # Leaves Lifecycle
    path('leave/apply/', views.apply_leave, name='apply_leave'),
    path('leave/history/', views.leave_history, name='leave_history'),
    path('leave/edit/<int:pk>/', views.edit_leave, name='edit_leave'),
    path('leave/cancel/<int:pk>/', views.cancel_leave, name='cancel_leave'),
    path('leave/team/', views.team_requests_list, name='team_requests_list'),
    path('leave/team/review/<int:pk>/', views.manager_review, name='manager_review'),
    path('leave/hr/', views.hr_requests_list, name='hr_requests_list'),
    path('leave/hr/review/<int:pk>/', views.hr_review, name='hr_review'),

    # Management
    path('employees/', views.employee_list, name='employee_list'),
    path('employees/edit/<int:pk>/', views.employee_edit, name='employee_edit'),
    path('employees/delete/<int:pk>/', views.employee_delete, name='employee_delete'),
    path('managers/', views.manager_list, name='manager_list'),
    path('departments/', views.department_list, name='department_list'),
    path('departments/edit/<int:pk>/', views.department_edit, name='department_edit'),
    path('departments/delete/<int:pk>/', views.department_delete, name='department_delete'),
    path('policies/', views.policy_list, name='policy_list'),
    path('policies/edit/<int:pk>/', views.policy_edit, name='policy_edit'),
    path('policies/delete/<int:pk>/', views.policy_delete, name='policy_delete'),

    # Common
    path('profile/', views.profile_settings, name='profile_settings'),
    path('notifications/', views.notification_center, name='notification_center'),
    path('reports/', views.reports_and_analytics, name='reports_and_analytics'),
]
