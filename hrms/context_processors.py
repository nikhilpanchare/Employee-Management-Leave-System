from .models import Notification

def notifications_processor(request):
    if request.user.is_authenticated:
        unread_notifications = Notification.objects.filter(user=request.user, is_read=False).order_by('-created_at')
        all_notifications = Notification.objects.filter(user=request.user).order_by('-created_at')[:5]
        return {
            'unread_notifications_count': unread_notifications.count(),
            'recent_notifications': all_notifications,
        }
    return {
        'unread_notifications_count': 0,
        'recent_notifications': [],
    }
