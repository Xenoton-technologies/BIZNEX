from datetime import datetime, timedelta
import hashlib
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
    record_audit_log,
)
from .models import FollowUpTask, Meeting, MeetingAttendance


class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = [
            'organization', 'title', 'date', 'time', 'end_time',
            'meeting_mode', 'location', 'topics', 'participants',
            'business_opportunities', 'follow_up_actions', 'notes',
            'action_items', 'status', 'meeting_type', 'reminder_minutes', 'timezone',
        ]
        widgets = {
            'date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
            'end_time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
            'participants': forms.SelectMultiple(attrs={'class': 'meeting-participants-select'}),
            'business_opportunities': forms.Textarea(attrs={'rows': 2}),
            'follow_up_actions': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        for opt in ('meeting_mode', 'topics', 'business_opportunities', 'follow_up_actions'):
            self.fields[opt].required = False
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
        cleaned_data['meeting_mode'] = cleaned_data.get('meeting_mode') or 'in_person'
        organization = cleaned_data.get('organization')
        participants = cleaned_data.get('participants')
        start = cleaned_data.get('time')
        end = cleaned_data.get('end_time')
        if start and end and end <= start:
            self.add_error('end_time', 'End time must be after start time.')
        if organization and participants is not None:
            participant_ids = [user.pk for user in participants]
            valid_member_ids = set(
                organization.memberships.filter(
                    user_id__in=participant_ids, is_active=True,
                ).values_list('user_id', flat=True)
            )
            invalid_member_ids = [uid for uid in participant_ids if uid not in valid_member_ids]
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


def _deterministic_qr_matrix(payload):
    """Generate a crisp 21x21 visual code matrix for QR fallback badges without external APIs."""
    size = 21
    grid = [[False] * size for _ in range(size)]

    def _finder(r0, c0):
        for r in range(7):
            for c in range(7):
                border = r in (0, 6) or c in (0, 6)
                center = 2 <= r <= 4 and 2 <= c <= 4
                grid[r0 + r][c0 + c] = border or center

    _finder(0, 0)
    _finder(0, size - 7)
    _finder(size - 7, 0)
    digest = hashlib.sha256(payload.encode('utf-8')).digest()
    bit_idx = 0
    for r in range(size):
        for c in range(size):
            in_tl = r < 8 and c < 8
            in_tr = r < 8 and c >= size - 8
            in_bl = r >= size - 8 and c < 8
            if in_tl or in_tr or in_bl:
                continue
            byte_val = digest[(bit_idx // 8) % len(digest)]
            grid[r][c] = bool((byte_val >> (bit_idx % 8)) & 1)
            bit_idx += 1
    return grid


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
def one_to_one_history(request):
    """Dedicated One-to-One workspace showing 1-to-1s, discussion topics, opportunities & stats."""
    organizations = accessible_organizations(request.user)
    meetings = (
        Meeting.objects.filter(organization__in=organizations)
        .filter(Q(created_by=request.user) | Q(participants=request.user))
        .select_related('organization', 'created_by')
        .prefetch_related('participants', 'attendance_records')
        .distinct()
        .order_by('-date', '-time')
    )
    completed_count = meetings.filter(status='completed').count()
    scheduled_count = meetings.filter(status='scheduled').count()
    return render(request, 'meetings/one_to_ones.html', {
        'meetings': meetings[:40],
        'completed_count': completed_count,
        'scheduled_count': scheduled_count,
    })


@login_required
def meeting_create(request):
    organizations = accessible_organizations(request.user)
    initial = {}
    if request.method == 'GET':
        if request.GET.get('organization'):
            try:
                requested_org = organizations.filter(pk=int(request.GET.get('organization'))).first()
                if requested_org:
                    initial['organization'] = requested_org.pk
            except (TypeError, ValueError):
                pass
        if request.GET.get('date'):
            initial['date'] = request.GET.get('date')
        if request.GET.get('participant'):
            try:
                initial['participants'] = [int(request.GET.get('participant'))]
            except (TypeError, ValueError):
                pass
        for field_name in ('title', 'topics', 'action_items'):
            if request.GET.get(field_name):
                initial[field_name] = request.GET.get(field_name)

    form = MeetingForm(request.POST or None, initial=initial, organizations=organizations)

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
        record_audit_log(
            meeting.organization, request.user, 'Meeting scheduled',
            details=f'{meeting.title} on {meeting.date}',
            model_name='Meeting', object_id=meeting.pk,
        )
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
    tasks = FollowUpTask.objects.filter(
        organization__in=organizations, assigned_to=request.user, status='pending',
    ).order_by('due_at')[:10]
    return render(request, 'meetings/calendar.html', {
        'meetings': meetings,
        'tasks': tasks,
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
        updated.version = (meeting.version or 1) + 1
        updated.save()
        form.save_m2m()
        record_audit_log(
            updated.organization, request.user, 'Meeting updated',
            details=updated.title, model_name='Meeting', object_id=updated.pk,
        )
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
    meeting.version = (meeting.version or 1) + 1
    meeting.save(update_fields=['status', 'version'])
    record_audit_log(
        meeting.organization, request.user, 'Meeting cancelled',
        details=meeting.title, model_name='Meeting', object_id=meeting.pk,
    )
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
    if record.status == 'attended' and attendance_status == 'attended' and not is_manager:
        messages.info(request, 'Attendance is already checked in for this meeting.')
        return redirect('meeting_list')
    record.status = attendance_status
    record.checkin_method = request.POST.get('method', 'manual') if request.POST.get('method') in ('manual', 'qr', 'code') else 'manual'
    record.checked_in_at = timezone.now() if attendance_status == 'attended' else None
    record.save(update_fields=['status', 'checkin_method', 'checked_in_at'])
    record_audit_log(
        meeting.organization, request.user, 'Meeting attendance recorded',
        details=f'{target_user.username}: {attendance_status} ({record.checkin_method})',
        model_name='MeetingAttendance', object_id=record.pk,
    )
    messages.success(request, f'Attendance updated ({record.get_status_display()}).')
    return redirect('meeting_list')


@login_required
def meeting_qr(request, pk):
    """F08 Display Meeting QR check-in code, short fallback code, and attendance roster."""
    organizations = accessible_organizations(request.user)
    meeting = get_object_or_404(
        Meeting.objects.filter(organization__in=organizations).select_related('organization', 'created_by'),
        pk=pk,
    )
    is_manager = is_organization_manager(request.user, meeting.organization)
    is_participant = meeting.created_by_id == request.user.pk or meeting.participants.filter(pk=request.user.pk).exists()
    if not is_manager and not is_participant:
        raise PermissionDenied
    checkin_url = request.build_absolute_uri(f"/meetings/checkin/?code={meeting.checkin_code}")
    qr_matrix = _deterministic_qr_matrix(checkin_url)
    attendance_rows = meeting.attendance_records.select_related('user').order_by('-checked_in_at')
    members = User.objects.filter(
        organization_memberships__organization=meeting.organization,
        organization_memberships__is_active=True,
    ).distinct().order_by('first_name', 'last_name', 'username')
    return render(request, 'meetings/qr_checkin.html', {
        'meeting': meeting,
        'checkin_url': checkin_url,
        'qr_matrix': qr_matrix,
        'attendance_rows': attendance_rows,
        'is_manager': is_manager,
        'members': members,
    })


@login_required
def meeting_checkin(request):
    """F08 QR / short-code check-in with authorization and duplicate check-in prevention."""
    code = (request.POST.get('code') or request.GET.get('code') or '').strip().upper()
    organizations = accessible_organizations(request.user)
    if request.method == 'POST' and code:
        meeting = Meeting.objects.filter(
            organization__in=organizations, checkin_code__iexact=code,
        ).exclude(status='cancelled').first()
        if not meeting:
            messages.error(request, 'Invalid or unauthorized meeting check-in code.')
            return redirect('meeting_checkin')
        is_participant = (
            meeting.created_by_id == request.user.pk
            or meeting.participants.filter(pk=request.user.pk).exists()
            or is_organization_manager(request.user, meeting.organization)
            or meeting.organization.memberships.filter(user=request.user, is_active=True).exists()
        )
        if not is_participant:
            raise PermissionDenied
        existing = MeetingAttendance.objects.filter(meeting=meeting, user=request.user).first()
        if existing and existing.status == 'attended':
            messages.info(request, f'You have already checked in to "{meeting.title}".')
            return redirect('meeting_qr', pk=meeting.pk)
        method = 'qr' if request.POST.get('source') == 'qr' else 'code'
        record, _ = MeetingAttendance.objects.get_or_create(meeting=meeting, user=request.user)
        record.status = 'attended'
        record.checkin_method = method
        record.checked_in_at = timezone.now()
        record.save(update_fields=['status', 'checkin_method', 'checked_in_at'])
        record_audit_log(
            meeting.organization, request.user, f'Meeting {method.upper()} check-in',
            details=f'{meeting.title} ({meeting.checkin_code})',
            model_name='MeetingAttendance', object_id=record.pk,
        )
        messages.success(request, f'Checked in to "{meeting.title}" successfully.')
        return redirect('meeting_qr', pk=meeting.pk)
    return render(request, 'meetings/checkin_portal.html', {'prefill_code': code})


class FollowUpTaskForm(forms.ModelForm):
    class Meta:
        model = FollowUpTask
        fields = ['organization', 'assigned_to', 'title', 'due_at', 'reminder_at', 'notes']
        widgets = {
            'due_at': forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'}),
            'reminder_at': forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'}),
            'notes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['reminder_at'].required = False
        if organizations is not None:
            self.fields['organization'].queryset = organizations
            self.fields['assigned_to'].queryset = User.objects.filter(
                organization_memberships__organization__in=organizations,
                organization_memberships__is_active=True,
            ).distinct().order_by('first_name', 'last_name', 'username')


@login_required
def task_list(request):
    """F09 Unified Calendar & Follow-Up Tasks with timezone-aware reminders."""
    organizations = accessible_organizations(request.user)
    tasks_qs = FollowUpTask.objects.filter(organization__in=organizations).filter(
        Q(owner=request.user) | Q(assigned_to=request.user)
    ).select_related('organization', 'assigned_to', 'owner').distinct()

    form = FollowUpTaskForm(
        request.POST or None,
        initial={'assigned_to': request.user.pk, 'due_at': (timezone.now() + timedelta(days=1)).replace(minute=0, second=0, microsecond=0)},
        organizations=organizations,
    )
    if request.method == 'POST' and form.is_valid():
        task = form.save(commit=False)
        get_authorized_organization(request.user, task.organization_id)
        task.owner = request.user
        task.save()
        if task.assigned_to_id != request.user.pk:
            Notification.objects.create(
                user=task.assigned_to,
                title='New Follow-up Task Assigned',
                message=f'{task.title} (due {task.due_at.strftime("%Y-%m-%d %H:%M")})',
                link='/meetings/tasks/',
            )
        record_audit_log(
            task.organization, request.user, 'Follow-up task created',
            details=task.title, model_name='FollowUpTask', object_id=task.pk,
        )
        messages.success(request, 'Task created.')
        return redirect('task_list')

    return render(request, 'meetings/tasks.html', {
        'tasks': tasks_qs[:50],
        'form': form,
        'now': timezone.now(),
    })


@login_required
@require_POST
def task_toggle(request, pk):
    organizations = accessible_organizations(request.user)
    task = get_object_or_404(
        FollowUpTask.objects.filter(organization__in=organizations).filter(Q(owner=request.user) | Q(assigned_to=request.user)),
        pk=pk,
    )
    task.status = 'completed' if task.status != 'completed' else 'pending'
    task.version = (task.version or 1) + 1
    task.save(update_fields=['status', 'version', 'updated_at'])
    messages.success(request, f'Task marked {task.get_status_display().lower()}.')
    return redirect('task_list')


@login_required
@require_POST
def task_delete(request, pk):
    organizations = accessible_organizations(request.user)
    task = get_object_or_404(
        FollowUpTask.objects.filter(organization__in=organizations).filter(Q(owner=request.user) | Q(assigned_to=request.user)),
        pk=pk,
    )
    task.delete()
    messages.success(request, 'Task deleted.')
    return redirect('task_list')
