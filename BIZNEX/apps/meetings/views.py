from django.shortcuts import render

# Create your views here.
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django import forms
from django.contrib import messages
from django.contrib.auth.models import User
from django.utils import timezone
from django.db.models import Q
from django.views.decorators.http import require_POST
from django.core.exceptions import PermissionDenied
from apps.organizations.models import Organization
from .models import Meeting
from apps.organizations.utils import accessible_organizations, get_authorized_organization
from apps.notifications.models import Notification


class MeetingForm(forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ['organization','title','date','time','end_time','location','participants','notes','status','meeting_type','reminder_minutes','timezone']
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
        if organization and organization not in self.organizations:
            self.add_error('organization', 'Choose one of your accessible chapters.')
        if organization and participants is not None:
            active_member_ids = set(organization.memberships.filter(
                is_active=True,
                user_id__in=participants.values_list('pk', flat=True),
            ).values_list('user_id', flat=True))
            invalid_member_ids = set(participants.values_list('pk', flat=True)) - active_member_ids
            if invalid_member_ids:
                self.add_error('participants', 'All participants must be active members of the selected chapter.')
        return cleaned_data


@login_required
def meeting_list(request):
    organizations = accessible_organizations(request.user)
    meetings = Meeting.objects.filter(organization__in=organizations).filter(Q(created_by=request.user) | Q(participants=request.user)).distinct()
    organization_id = request.GET.get('organization', '').strip()
    selected_organization = organizations.filter(pk=organization_id).first() if organization_id else None
    if organization_id:
        meetings = Meeting.objects.filter(organization=selected_organization) if selected_organization else Meeting.objects.none()
    return render(request, 'meetings/list.html', {
        'meetings': meetings,
        'today': timezone.localdate(),
        'organizations': organizations,
        'selected_organization': selected_organization,
    })


@login_required
def meeting_create(request):
    organizations = accessible_organizations(request.user)
    form = MeetingForm(request.POST or None, organizations=organizations)
    requested_organization = organizations.filter(pk=request.GET.get('organization')).first() if request.method == 'GET' and request.GET.get('organization') else None
    if requested_organization:
        form.initial['organization'] = requested_organization.pk
    if request.method == 'GET' and request.GET.get('date'):
        form.initial['date'] = request.GET.get('date')
    if request.method == 'POST' and form.is_valid():
        meeting = form.save(commit=False)
        get_authorized_organization(request.user, meeting.organization_id)
        meeting.created_by = request.user
        meeting_end = meeting.end_time or meeting.time
        conflict = next((item for item in Meeting.objects.filter(
            organization=meeting.organization, date=meeting.date, status='scheduled'
        ) if meeting.time < (item.end_time or item.time) and meeting_end > item.time), None)
        if conflict:
            messages.error(request, 'This meeting conflicts with an existing calendar event.')
            return render(request, 'meetings/form.html', {'form': form})
        meeting.save()
        form.save_m2m()
        for participant in meeting.participants.all():
            if participant != request.user:
                Notification.objects.create(user=participant, title='New Meeting Scheduled', message=f'{meeting.title} is scheduled for {meeting.date} at {meeting.time}', link='/meetings/')
        messages.success(request, 'Meeting scheduled.')
        return redirect('meeting_list')
    return render(request, 'meetings/form.html', {'form': form})


@login_required
def meeting_calendar(request):
    organizations = accessible_organizations(request.user)
    meetings = Meeting.objects.filter(
        organization__in=organizations
    ).filter(Q(created_by=request.user) | Q(participants=request.user)).distinct().order_by('date', 'time')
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
    form = MeetingForm(request.POST or None, instance=meeting, organizations=organizations)
    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        get_authorized_organization(request.user, updated.organization_id)
        updated_end = updated.end_time or updated.time
        conflict = next((item for item in Meeting.objects.filter(
            organization=updated.organization, date=updated.date, status='scheduled'
        ).exclude(pk=meeting.pk) if updated.time < (item.end_time or item.time) and updated_end > item.time), None)
        if conflict:
            messages.error(request, 'This meeting conflicts with an existing calendar event.')
            return render(request, 'meetings/form.html', {'form': form, 'editing': True, 'meeting': meeting})
        updated.save()
        form.save_m2m()
        for participant in updated.participants.all():
            if participant != request.user:
                Notification.objects.create(user=participant, title='Meeting Rescheduled', message=f'{updated.title} was updated for {updated.date} at {updated.time}', link='/meetings/')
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
    if meeting.created_by != request.user and not meeting.participants.filter(pk=request.user.pk).exists():
        raise PermissionDenied
    meeting.status = 'cancelled'
    meeting.save(update_fields=['status'])
    for participant in meeting.participants.all():
        if participant != request.user:
            Notification.objects.create(user=participant, title='Meeting Cancelled', message=f'{meeting.title} scheduled for {meeting.date} was cancelled', link='/meetings/')
    messages.success(request, 'Meeting cancelled.')
    return redirect('meeting_list')
