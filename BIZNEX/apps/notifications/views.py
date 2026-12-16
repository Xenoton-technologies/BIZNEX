from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import Notification


@login_required
def notification_list(request):
    notifications = Notification.objects.filter(user=request.user).order_by('-created_at')
    paginator = Paginator(notifications, 25)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'notifications/list.html', {
        'notifications': page_obj,
        'page_obj': page_obj,
    })


@login_required
def notification_read(request, pk):
    notification = get_object_or_404(Notification, pk=pk, user=request.user)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=['is_read'])
    target = notification.link or ''
    if target and target.startswith('/') and url_has_allowed_host_and_scheme(
        target,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(target)
    return redirect('notification_list')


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
