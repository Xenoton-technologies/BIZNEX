from django.shortcuts import render

# Create your views here.
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from .models import Notification


@login_required
def notification_list(request):
    notifications = Notification.objects.filter(user=request.user)
    return render(request, 'notifications/list.html', {'notifications': notifications})


@login_required
def notification_read(request, pk):
    notification = get_object_or_404(Notification, pk=pk, user=request.user)
    notification.is_read = True
    notification.save()
    return redirect(notification.link or 'notification_list')


@login_required
@require_POST
def notification_mark_all(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return JsonResponse({'success': True, 'count': 0})


def notification_count(request):
    if not request.user.is_authenticated:
        return JsonResponse(
            {'detail': 'Authentication credentials were not provided.', 'authenticated': False},
            status=401,
        )
    return JsonResponse({'count': Notification.objects.filter(user=request.user, is_read=False).count()})
