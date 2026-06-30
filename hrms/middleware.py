from hrms.models import AuditLog

class AutoAuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        
        # We only log mutating operations when a user is authenticated
        if request.user.is_authenticated and request.method in ['POST', 'DELETE']:
            # Avoid duplicate logs for actions already tracked in views
            tracked_paths = ['/login/', '/logout/', '/leave/apply/', '/leave/edit/', '/leave/cancel/', '/profile/']
            if not any(path in request.path for path in tracked_paths):
                AuditLog.objects.create(
                    actor=request.user,
                    action=f"HTTP_{request.method}",
                    target_model="URL",
                    target_id=None,
                    details=f"User modified state on URL: {request.path}",
                    ip_address=request.META.get('REMOTE_ADDR')
                )
        return response

from django.shortcuts import redirect
from django.contrib import messages

class ForcePasswordChangeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            if getattr(request.user, 'must_change_password', False):
                # Allowed paths
                allowed_paths = ['/change-password/', '/logout/', '/static/', '/media/']
                if not any(request.path.startswith(p) for p in allowed_paths):
                    messages.warning(request, "You must change your temporary password before accessing the system.")
                    return redirect('change_password')
        return self.get_response(request)

