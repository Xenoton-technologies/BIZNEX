from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.notifications.models import Notification
from apps.organizations.models import Organization
from apps.organizations.utils import (
    accessible_organizations,
    get_authorized_organization,
    is_organization_manager,
)
from .models import Meeting, MeetingAttendance


class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = [
            'organization', 'title', 'date', 'time', 'end_time',
            'location', 'participants', 'notes', 'action_items',
            'status', 'meeting_type', 'reminder_minutes', 'timezone',
        ]
        widgets = {
            'date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
            'end_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
            'participants': forms.SelectMultiple(attrs={'class': 'meeting-participants-select'}),
        }

    def __init__(self, *args, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if organizations is None:
            organizations = Organization.objects.none()
        self.organizations = organizations
        self.fields['organization'].queryset = organizations
        self.fields['participants'].queryset = User.objects.filter(
            organization_memberships__organization__in=organizations,
            organization_memberships__is_active=True,
        ).distinct().order_by('first_name', 'last_name', 'username')

    def clean(self):
        cleaned_data = super().clean()
        organization = cleaned_data.get('organization')
        participants = cleaned_data.get('participants')
        start_time = cleaned_data.get('time')
        end_time = cleaned_data.get('end_time')
        if start_time and end_time and end_time <= start_time:
            self.add_error('end_time', 'End time must be after the start time.')
        if organization and organization not in self.organizations:
            self.add_error('organization', 'Choose one of your accessible chapters.')
        if organization and participants is not None:
            participant_ids = list(participants.values_list('pk', flat=True))
            active_member_ids = set(organization.memberships.filter(
                is_active=True,
                user_id__in=participant_ids,
            ).values_list('user_id', flat=True))
            invalid_member_ids = set(participant_ids) - active_member_ids
            if invalid_member_ids:
                self.add_error('participants', 'All participants must be active members of the selected chapter.')
        return cleaned_data


def _has_participant_conflict(meeting, participant_ids, exclude_pk=None):
    """Detect overlapping scheduled meetings for the creator or any selected participant."""
    if not participant_ids:
        return False
    start = meeting.time
    end = meeting.end_time or meeting.time
    candidates = Meeting.objects.filter(
        organization=meeting.organization,
        date=meeting.date,
        status='scheduled',
    ).filter(
        Q(created_by_id__in=participant_ids) | Q(participants__id__in=participant_ids)
    ).distinct()
    if exclude_pk:
        candidates = candidates.exclude(pk=exclude_pk)
    for item in candidates:
        item_start = item.time
        item_end = item.end_time or item.time
        if start == item_start:
            return True
        if start < item_end and end > item_start:
            return True
    return False


@login_required
def meeting_list(request):
    organizations = accessible_organizations(request.user)
    meetings = (
        Meeting.objects.filter(organization__in=organizations)
        .filter(Q(created_by=request.user) | Q(participants=request.user))
        .select_related('organization', 'created_by')
        .prefetch_related('participants')
        .distinct()
    )
    organization_id = request.GET.get('organization', '').strip()
    selected_organization = None
    if organization_id:
        try:
            org_pk = int(organization_id)
        except ValueError:
            org_pk = None
        selected_organization = organizations.filter(pk=org_pk).first() if org_pk else None
        if selected_organization:
            if is_organization_manager(request.user, selected_organization):
                meetings = Meeting.objects.filter(organization=selected_organization).select_related('organization', 'created_by').prefetch_related('participants')
            else:
                meetings = meetings.filter(organization=selected_organization)
        else:
            meetings = Meeting.objects.none()
    paginator = Paginator(meetings, 20)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'meetings/list.html', {
        'meetings': page_obj,
        'page_obj': page_obj,
        'today': timezone.localdate(),
        'organizations': organizations,
        'selected_organization': selected_organization,
    })


@login_required
def meeting_create(request):
    organizations = accessible_organizations(request.user)
    form = MeetingForm(request.POST or None, organizations=organizations)
    if request.method == 'GET' and request.GET.get('organization'):
        try:
            requested_org = organizations.filter(pk=int(request.GET.get('organization'))).first()
            if requested_org:
                form.initial['organization'] = requested_org.pk
        except (TypeError, ValueError):
            pass
    if request.method == 'GET' and request.GET.get('date'):
        form.initial['date'] = request.GET.get('date')
    if request.method == 'GET' and request.GET.get('participant'):
        try:
            form.initial['participants'] = [int(request.GET.get('participant'))]
        except (TypeError, ValueError):
            pass

    if request.method == 'POST' and form.is_valid():
        meeting = form.save(commit=False)
        get_authorized_organization(request.user, meeting.organization_id)
        meeting.created_by = request.user
        participants = list(form.cleaned_data['participants'])
        check_ids = {request.user.pk} | {u.pk for u in participants}
        if _has_participant_conflict(meeting, check_ids):
            messages.error(request, 'This meeting conflicts with an existing scheduled meeting for a participant.')
            return render(request, 'meetings/form.html', {'form': form})
        meeting.save()
        form.save_m2m()
        Notification.objects.bulk_create([
            Notification(
                user=participant,
                title='New Meeting Scheduled',
                message=f'{meeting.title} is scheduled for {meeting.date} at {meeting.time}',
                link='/meetings/',
            )
            for participant in participants if participant != request.user
        ])
        messages.success(request, 'Meeting scheduled.')
        return redirect('meeting_list')
    return render(request, 'meetings/form.html', {'form': form})


@login_required
def meeting_calendar(request):
    organizations = accessible_organizations(request.user)
    meetings = (
        Meeting.objects.filter(organization__in=organizations)
        .filter(Q(created_by=request.user) | Q(participants=request.user))
        .distinct()
        .order_by('date', 'time')
    )
    return render(request, 'meetings/calendar.html', {
        'meetings': meetings,
        'today': timezone.localdate(),
    })


@login_required
def meeting_edit(request, pk):
    organizations = accessible_organizations(request.user)
    meeting = get_object_or_404(
        Meeting.objects.filter(organization__in=organizations).filter(
            Q(created_by=request.user) | Q(participants=request.user)
        ).distinct(),
        pk=pk,
    )
    if meeting.created_by_id != request.user.pk and not is_organization_manager(request.user, meeting.organization):
        if not meeting.participants.filter(pk=request.user.pk).exists():
            raise PermissionDenied
    form = MeetingForm(request.POST or None, instance=meeting, organizations=organizations)
    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        get_authorized_organization(request.user, updated.organization_id)
        participants = list(form.cleaned_data['participants'])
        check_ids = {updated.created_by_id or request.user.pk} | {u.pk for u in participants}
        if _has_participant_conflict(updated, check_ids, exclude_pk=meeting.pk):
            messages.error(request, 'This meeting conflicts with an existing scheduled meeting for a participant.')
            return render(request, 'meetings/form.html', {'form': form, 'editing': True, 'meeting': meeting})
        updated.save()
        form.save_m2m()
        Notification.objects.bulk_create([
            Notification(
                user=participant,
                title='Meeting Rescheduled',
                message=f'{updated.title} was updated for {updated.date} at {updated.time}',
                link='/meetings/',
            )
            for participant in participants if participant != request.user
        ])
        messages.success(request, 'Meeting updated.')
        return redirect('meeting_list')
    return render(request, 'meetings/form.html', {'form': form, 'editing': True, 'meeting': meeting})


@login_required
@require_POST
def meeting_cancel(request, pk):
    organizations = accessible_organizations(request.user)
    meeting = get_object_or_404(
        Meeting.objects.filter(organization__in=organizations),
        pk=pk,
    )
    if (
        meeting.created_by != request.user
        and not meeting.participants.filter(pk=request.user.pk).exists()
        and not is_organization_manager(request.user, meeting.organization)
    ):
        raise PermissionDenied
    meeting.status = 'cancelled'
    meeting.save(update_fields=['status'])
    Notification.objects.bulk_create([
        Notification(
            user=participant,
            title='Meeting Cancelled',
            message=f'{meeting.title} scheduled for {meeting.date} was cancelled',
            link='/meetings/',
        )
        for participant in meeting.participants.all() if participant != request.user
    ])
    messages.success(request, 'Meeting cancelled.')
    return redirect('meeting_list')


@login_required
@require_POST
def meeting_attendance(request, pk):
    organizations = accessible_organizations(request.user)
    meeting = get_object_or_404(Meeting.objects.filter(organization__in=organizations), pk=pk)
    is_participant = meeting.created_by_id == request.user.pk or meeting.participants.filter(pk=request.user.pk).exists()
    is_manager = is_organization_manager(request.user, meeting.organization)
    if not is_participant and not is_manager:
        raise PermissionDenied
    target_user_id = request.POST.get('user_id')
    if target_user_id and is_manager:
        target_user = get_object_or_404(User, pk=target_user_id)
    else:
        target_user = request.user
    attendance_status = request.POST.get('status', 'attended')
    if attendance_status not in dict(MeetingAttendance.STATUS_CHOICES):
        attendance_status = 'attended'
    record, _ = MeetingAttendance.objects.get_or_create(meeting=meeting, user=target_user)
    record.status = attendance_status
    record.checked_in_at = timezone.now() if attendance_status == 'attended' else None
    record.save(update_fields=['status', 'checked_in_at'])
    messages.success(request, f'Attendance updated ({record.get_status_display()}).')
    return redirect('meeting_list')
