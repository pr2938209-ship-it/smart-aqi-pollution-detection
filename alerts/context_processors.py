from .models import Alert


def unread_alerts_context(request):
    """Inject unread alert count and top recent notifications for the global SaaS navbar."""
    if not request.user.is_authenticated:
        return {"unread_alerts_count": 0, "navbar_recent_alerts": []}
    try:
        unread_qs = Alert.objects.filter(is_read=False)
        return {
            "unread_alerts_count": unread_qs.count(),
            "navbar_recent_alerts": list(Alert.objects.order_by("-created_at")[:5]),
        }
    except Exception:
        return {"unread_alerts_count": 0, "navbar_recent_alerts": []}
