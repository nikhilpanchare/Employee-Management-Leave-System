from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.mail import send_mail
from django.conf import settings
from hrms.forms import UserRegistrationForm
from hrms.models import User, AuditLog

def landing(request):
    if request.user.is_authenticated:
        return redirect('dashboard_routing')
    return render(request, 'landing.html', {'hide_navigation': True})

def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard_routing')
    
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(username=username, password=password)
            if user is not None:
                login(request, user)
                
                # Log action
                AuditLog.objects.create(
                    actor=user,
                    action="USER_LOGIN",
                    details=f"User {user.username} logged in successfully.",
                    ip_address=request.META.get('REMOTE_ADDR')
                )
                
                messages.success(request, f"Welcome back, {user.first_name}!")
                return redirect('dashboard_routing')
        else:
            messages.error(request, "Invalid username or password.")
    else:
        form = AuthenticationForm()
    
    return render(request, 'auth/login.html', {'form': form, 'hide_navigation': True})

def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard_routing')
        
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            messages.success(request, "Registration successful! You can now log in.")
            return redirect('login')
        else:
            messages.error(request, "Registration failed. Please correct the errors below.")
    else:
        form = UserRegistrationForm()
    return render(request, 'auth/register.html', {'form': form, 'hide_navigation': True})

def logout_view(request):
    if request.user.is_authenticated:
        # Log action before logging out
        AuditLog.objects.create(
            actor=request.user,
            action="USER_LOGOUT",
            details=f"User {request.user.username} logged out.",
            ip_address=request.META.get('REMOTE_ADDR')
        )
        logout(request)
        messages.info(request, "You have been logged out.")
    return redirect('landing')

@login_required
def dashboard_routing(request):
    if request.user.role == 'EMPLOYEE':
        return redirect('employee_dashboard')
    elif request.user.role == 'MANAGER':
        return redirect('manager_dashboard')
    elif request.user.role == 'HR':
        return redirect('hr_dashboard')
    else:
        # Default fallback
        return redirect('employee_dashboard')

from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from hrms.email_service import send_html_email

def forgot_password(request):
    if request.method == 'POST':
        email = request.POST.get('email')
        user = User.objects.filter(email=email).first()
        if user:
            uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            reset_link = f"http://{request.get_host()}/reset-password/{uidb64}/{token}/"
            
            context = {
                'user': user,
                'reset_link': reset_link,
                'login_url': f"http://{request.get_host()}/login/"
            }
            send_html_email('password_reset', user.email, 'ELMS Password Reset Request', context)
            messages.success(request, "A password reset link has been sent to your email address.")
        else:
            messages.error(request, "No account was found with that email address.")
    return render(request, 'auth/forgot_password.html', {'hide_navigation': True})

def reset_password(request, uidb64, token):
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and default_token_generator.check_token(user, token):
        if request.method == 'POST':
            new_password = request.POST.get('password')
            confirm_password = request.POST.get('confirm_password')
            if new_password == confirm_password:
                user.set_password(new_password)
                user.save()
                
                # Log action
                AuditLog.objects.create(
                    actor=user,
                    action="PASSWORD_RESET",
                    details=f"User {user.username} reset password successfully.",
                    ip_address=request.META.get('REMOTE_ADDR')
                )
                
                messages.success(request, "Password reset successful! You can now log in.")
                return redirect('login')
            else:
                messages.error(request, "Passwords do not match.")
        return render(request, 'auth/reset_password.html', {'hide_navigation': True})
    else:
        messages.error(request, "The password reset link is invalid or has expired.")
        return redirect('login')
