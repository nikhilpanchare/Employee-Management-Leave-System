import secrets
import hashlib
import string
from datetime import timedelta
from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate, update_session_auth_hash
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.conf import settings

from hrms.forms import (
    EmployeeCreationForm,
    LoginOTPVerifyForm,
    PasswordResetRequestForm,
    PasswordResetConfirmForm,
    ForcePasswordChangeForm
)
from hrms.models import User, AuditLog, OTP
from hrms.email_service import send_html_email

def hash_otp(otp_code):
    return hashlib.sha256(otp_code.encode('utf-8')).hexdigest()

def can_generate_otp(user, purpose):
    five_minutes_ago = timezone.now() - timedelta(minutes=5)
    recent_otps_count = OTP.objects.filter(
        user=user,
        purpose=purpose,
        created_at__gte=five_minutes_ago
    ).count()
    if recent_otps_count >= 5:
        return False, "Too many OTP requests. Please wait a few minutes before trying again."
    return True, ""

def get_cooldown_remaining(user, purpose):
    last_otp = OTP.objects.filter(user=user, purpose=purpose).order_by('-created_at').first()
    if last_otp:
        elapsed = (timezone.now() - last_otp.created_at).total_seconds()
        if elapsed < 60:
            return int(60 - elapsed)
    return 0

def generate_random_password(length=12):
    characters = string.ascii_letters + string.digits + "!@#$%^&*"
    return "".join(secrets.choice(characters) for _ in range(length))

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
                if not user.is_active:
                    messages.error(request, "This account is inactive.")
                    return render(request, 'auth/login.html', {'form': form, 'hide_navigation': True})
                
                allowed, err_msg = can_generate_otp(user, 'login')
                if not allowed:
                    messages.error(request, err_msg)
                    return render(request, 'auth/login.html', {'form': form, 'hide_navigation': True})
                
                otp_code = "".join(secrets.choice("0123456789") for _ in range(6))
                hashed = hash_otp(otp_code)
                
                OTP.objects.create(
                    user=user,
                    otp_hash=hashed,
                    purpose='login',
                    expires_at=timezone.now() + timedelta(minutes=5)
                )
                
                request.session['pre_otp_user_id'] = user.id
                
                context = {
                    'user_name': user.full_name,
                    'otp': otp_code
                }
                send_html_email('login_otp', user.email, 'ELMS Login Verification Code', context)
                
                messages.info(request, "A 6-digit verification code has been sent to your registered email.")
                return redirect('verify_otp')
        else:
            messages.error(request, "Invalid username or password.")
    else:
        form = AuthenticationForm()
    
    return render(request, 'auth/login.html', {'form': form, 'hide_navigation': True})

def verify_otp_view(request):
    user_id = request.session.get('pre_otp_user_id')
    if not user_id:
        messages.error(request, "Please enter your credentials first.")
        return redirect('login')
        
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        messages.error(request, "User does not exist.")
        return redirect('login')
        
    if request.method == 'POST':
        if 'resend' in request.POST:
            remaining = get_cooldown_remaining(user, 'login')
            if remaining > 0:
                messages.error(request, f"Please wait {remaining} seconds before requesting a new OTP.")
                return render(request, 'auth/verify_otp.html', {'form': LoginOTPVerifyForm(), 'hide_navigation': True})
                
            allowed, err_msg = can_generate_otp(user, 'login')
            if not allowed:
                messages.error(request, err_msg)
                return render(request, 'auth/verify_otp.html', {'form': LoginOTPVerifyForm(), 'hide_navigation': True})
                
            otp_code = "".join(secrets.choice("0123456789") for _ in range(6))
            hashed = hash_otp(otp_code)
            
            OTP.objects.create(
                user=user,
                otp_hash=hashed,
                purpose='login',
                expires_at=timezone.now() + timedelta(minutes=5)
            )
            
            context = {
                'user_name': user.full_name,
                'otp': otp_code
            }
            send_html_email('login_otp', user.email, 'ELMS Login Verification Code', context)
            messages.success(request, "A new verification code has been sent to your email.")
            return redirect('verify_otp')
            
        form = LoginOTPVerifyForm(request.POST)
        if form.is_valid():
            otp_code = form.cleaned_data.get('otp_code')
            
            otp_record = OTP.objects.filter(
                user=user,
                purpose='login',
                is_used=False,
                expires_at__gt=timezone.now()
            ).order_by('-created_at').first()
            
            if not otp_record:
                messages.error(request, "Invalid or expired verification code. Please request a new one.")
                return render(request, 'auth/verify_otp.html', {'form': form, 'hide_navigation': True})
                
            if otp_record.otp_hash != hash_otp(otp_code):
                otp_record.failed_attempts += 1
                otp_record.save()
                
                if otp_record.failed_attempts >= 3:
                    otp_record.is_used = True
                    otp_record.save()
                    messages.error(request, "Too many failed attempts. This verification code has been invalidated. Please request a new one.")
                else:
                    remaining = 3 - otp_record.failed_attempts
                    messages.error(request, f"Invalid verification code. You have {remaining} attempts remaining.")
                return render(request, 'auth/verify_otp.html', {'form': form, 'hide_navigation': True})
            
            otp_record.is_used = True
            otp_record.save()
            
            login(request, user)
            
            if 'pre_otp_user_id' in request.session:
                del request.session['pre_otp_user_id']
            
            AuditLog.objects.create(
                actor=user,
                action="USER_LOGIN",
                details=f"User {user.username} logged in successfully via 2FA OTP.",
                ip_address=request.META.get('REMOTE_ADDR')
            )
            
            messages.success(request, f"Welcome back, {user.first_name}!")
            
            if user.must_change_password:
                messages.info(request, "You are logged in with a temporary password. You must change it to proceed.")
                return redirect('change_password')
                
            return redirect('dashboard_routing')
    else:
        form = LoginOTPVerifyForm()
        
    return render(request, 'auth/verify_otp.html', {'form': form, 'hide_navigation': True})

@login_required
def register_view(request):
    if request.user.role != 'HR':
        messages.error(request, "Only HR/Admin users can create employee accounts.")
        return redirect('dashboard_routing')
        
    if request.method == 'POST':
        form = EmployeeCreationForm(request.POST, request.FILES)
        if form.is_valid():
            temp_password = generate_random_password(12)
            user = form.save(commit=False)
            user.set_password(temp_password)
            user.must_change_password = True
            user._temp_password = temp_password
            user.save()
            
            AuditLog.objects.create(
                actor=request.user,
                action="EMPLOYEE_CREATED",
                target_model="User",
                target_id=user.id,
                details=f"Employee {user.username} created by HR with temporary password.",
                ip_address=request.META.get('REMOTE_ADDR')
            )
            
            messages.success(request, f"Employee account for {user.full_name} created successfully! Temporary credentials emailed.")
            return redirect('employee_list')
        else:
            messages.error(request, "Failed to create employee. Please check the form errors.")
    else:
        form = EmployeeCreationForm()
        
    return render(request, 'hrms_admin/employee_create.html', {'form': form})

def logout_view(request):
    if request.user.is_authenticated:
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
        return redirect('employee_dashboard')

def forgot_password(request):
    if request.user.is_authenticated:
        return redirect('dashboard_routing')
        
    if request.method == 'POST':
        form = PasswordResetRequestForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data.get('email')
            user = User.objects.filter(email=email).first()
            if user:
                allowed, err_msg = can_generate_otp(user, 'reset_password')
                if not allowed:
                    messages.error(request, err_msg)
                    return render(request, 'auth/forgot_password.html', {'form': form, 'hide_navigation': True})
                    
                otp_code = "".join(secrets.choice("0123456789") for _ in range(6))
                hashed = hash_otp(otp_code)
                
                OTP.objects.create(
                    user=user,
                    otp_hash=hashed,
                    purpose='reset_password',
                    expires_at=timezone.now() + timedelta(minutes=5)
                )
                
                request.session['reset_password_email'] = email
                
                context = {
                    'user_name': user.full_name,
                    'otp': otp_code
                }
                send_html_email('password_reset_otp', user.email, 'ELMS Password Reset Verification Code', context)
            else:
                # Store a dummy session key so the reset page renders without crashing,
                # but no OTP is created — it will fail gracefully at verification.
                request.session['reset_password_email'] = email

            # Always show the same message to prevent user enumeration.
            messages.success(request, "If an account with that email exists, a verification code has been sent.")
            return redirect('reset_password')
        else:
            messages.error(request, "Please enter a valid email address.")
    else:
        form = PasswordResetRequestForm()
        
    return render(request, 'auth/forgot_password.html', {'form': form, 'hide_navigation': True})

def reset_password(request):
    if request.user.is_authenticated:
        return redirect('dashboard_routing')
        
    email = request.session.get('reset_password_email')
    if not email:
        messages.error(request, "Please enter your registered email address first.")
        return redirect('forgot_password')
        
    # Use filter().first() instead of get() to handle the edge case where
    # duplicate email records exist in the database (no DB-level unique
    # constraint on email in the initial schema).  This matches the same
    # record that forgot_password already picked via .first(), keeping both
    # views consistent and preventing MultipleObjectsReturned crashes.
    user = User.objects.filter(email=email).first()
    if user is None:
        messages.error(request, "User not found.")
        return redirect('forgot_password')
        
    if request.method == 'POST':
        if 'resend' in request.POST:
            remaining = get_cooldown_remaining(user, 'reset_password')
            if remaining > 0:
                messages.error(request, f"Please wait {remaining} seconds before requesting a new OTP.")
                return render(request, 'auth/reset_password.html', {'form': PasswordResetConfirmForm(user), 'hide_navigation': True})
                
            allowed, err_msg = can_generate_otp(user, 'reset_password')
            if not allowed:
                messages.error(request, err_msg)
                return render(request, 'auth/reset_password.html', {'form': PasswordResetConfirmForm(user), 'hide_navigation': True})
                
            otp_code = "".join(secrets.choice("0123456789") for _ in range(6))
            hashed = hash_otp(otp_code)
            
            OTP.objects.create(
                user=user,
                otp_hash=hashed,
                purpose='reset_password',
                expires_at=timezone.now() + timedelta(minutes=5)
            )
            
            context = {
                'user_name': user.full_name,
                'otp': otp_code
            }
            send_html_email('password_reset_otp', user.email, 'ELMS Password Reset Verification Code', context)
            messages.success(request, "A new password reset code has been sent to your email.")
            return redirect('reset_password')
            
        form = PasswordResetConfirmForm(user, request.POST)
        if form.is_valid():
            otp_code = form.cleaned_data.get('otp_code')
            new_password = form.cleaned_data.get('new_password')
            
            otp_record = OTP.objects.filter(
                user=user,
                purpose='reset_password',
                is_used=False,
                expires_at__gt=timezone.now()
            ).order_by('-created_at').first()
            
            if not otp_record:
                messages.error(request, "Invalid or expired verification code. Please request a new one.")
                return render(request, 'auth/reset_password.html', {'form': form, 'hide_navigation': True})
                
            if otp_record.otp_hash != hash_otp(otp_code):
                otp_record.failed_attempts += 1
                otp_record.save()
                
                if otp_record.failed_attempts >= 3:
                    otp_record.is_used = True
                    otp_record.save()
                    messages.error(request, "Too many failed attempts. This verification code has been invalidated. Please request a new one.")
                else:
                    remaining = 3 - otp_record.failed_attempts
                    messages.error(request, f"Invalid verification code. You have {remaining} attempts remaining.")
                return render(request, 'auth/reset_password.html', {'form': form, 'hide_navigation': True})
                
            otp_record.is_used = True
            otp_record.save()
            
            user.set_password(new_password)
            user.must_change_password = False
            user.save()
            
            AuditLog.objects.create(
                actor=user,
                action="PASSWORD_RESET",
                details=f"User {user.username} reset password successfully via OTP.",
                ip_address=request.META.get('REMOTE_ADDR')
            )
            
            if 'reset_password_email' in request.session:
                del request.session['reset_password_email']
            
            confirm_context = {
                'user_name': user.full_name,
                'login_url': f"http://{request.get_host()}/login/"
            }
            send_html_email('password_reset_confirm', user.email, 'ELMS Password Changed Successfully', confirm_context)
            
            messages.success(request, "Password reset successful! You can now log in.")
            return redirect('login')
        else:
            messages.error(request, "Verification failed. Please check the errors below.")
    else:
        form = PasswordResetConfirmForm(user)
        
    return render(request, 'auth/reset_password.html', {'form': form, 'hide_navigation': True})

@login_required
def change_password(request):
    user = request.user
    if request.method == 'POST':
        form = ForcePasswordChangeForm(user, request.POST)
        if form.is_valid():
            new_password = form.cleaned_data.get('new_password')
            user.set_password(new_password)
            user.must_change_password = False
            user.save()
            
            update_session_auth_hash(request, user)
            
            AuditLog.objects.create(
                actor=user,
                action="PASSWORD_CHANGED",
                details=f"User {user.username} updated their temporary password.",
                ip_address=request.META.get('REMOTE_ADDR')
            )
            
            messages.success(request, "Password changed successfully! You now have full access.")
            return redirect('dashboard_routing')
        else:
            messages.error(request, "Password change failed. Please check the errors below.")
    else:
        form = ForcePasswordChangeForm(user)
        
    return render(request, 'auth/change_password.html', {'form': form, 'hide_navigation': True})
