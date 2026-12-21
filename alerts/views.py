from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from dashboard.services import ensure_seed_data

from .models import Alert


@login_required
def alerts_view(request):
    """Alerts & Notifications management console."""
    ensure_seed_data()

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "mark_all_read":
            Alert.objects.filter(is_read=False).update(is_read=True)
            messages.success(request, "All notifications marked as read.")
        elif action == "acknowledge":
            alert_id = request.POST.get("alert_id")
            alert = get_object_or_404(Alert, pk=alert_id)
            alert.is_read = True
            alert.is_acknowledged = True
            alert.acknowledged_at = timezone.now()
            alert.save()
            messages.info(request, f"Alert '{alert.title}' acknowledged.")
        elif action == "clear_read":
            deleted_count, _ = Alert.objects.filter(is_acknowledged=True).delete()
            messages.info(request, f"Cleared {deleted_count} acknowledged notification(s).")
        return redirect("alerts")

    severity_filter = request.GET.get("severity", "ALL")
    qs = Alert.objects.select_related("device").order_by("-created_at")
    if severity_filter != "ALL":
        qs = qs.filter(severity=severity_filter)

    return render(
        request,
        "alerts.html",
        {
            "active_page": "alerts",
            "alerts_list": qs[:60],
            "severity_filter": severity_filter,
            "counts": {
                "total": Alert.objects.count(),
                "unread": Alert.objects.filter(is_read=False).count(),
                "critical_high": Alert.objects.filter(severity__in=["CRITICAL", "HIGH"]).count(),
                "acknowledged": Alert.objects.filter(is_acknowledged=True).count(),
            },
        },
    )
