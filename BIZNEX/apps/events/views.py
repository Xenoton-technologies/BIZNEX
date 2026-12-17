import hashlib

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.crm.models import Lead, LeadActivity
from apps.notifications.models import Notification
from apps.organizations.models import BusinessCategory, OrganizationMembership
from apps.organizations.utils import (
    accessible_organizations,
    get_authorized_organization,
    is_organization_manager,
    record_audit_log,
)
from .models import Event, Visitor


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ['organization', 'title', 'description', 'date', 'time', 'location', 'is_public']
        widgets = {
            'date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
        }


class VisitorForm(forms.ModelForm):
    class Meta:
        model = Visitor
        fields = [
            'name', 'email', 'phone', 'business_category', 'owner',
            'confirmation_status', 'stage', 'attended', 'follow_up_status',
            'next_follow_up_date', 'second_visit_date', 'follow_up_notes',
        ]
        widgets = {
            'next_follow_up_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'second_visit_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'follow_up_notes': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, organizations=None, **kwargs):
        super().__init__(*args, **kwargs)
        for opt in (
            'owner', 'confirmation_status', 'stage', 'follow_up_status',
            'next_follow_up_date', 'second_visit_date', 'follow_up_notes',
        ):
            self.fields[opt].required = False
        if organizations is not None:
            self.fields['owner'].queryset = User.objects.filter(
                organization_memberships__organization__in=organizations,
                organization_memberships__is_active=True,
            ).distinct().order_by('first_name', 'last_name', 'username')

    def clean(self):
        cleaned = super().clean()
        cleaned['confirmation_status'] = cleaned.get('confirmation_status') or 'invited'
        cleaned['stage'] = cleaned.get('stage') or 'invited'
        cleaned['follow_up_status'] = cleaned.get('follow_up_status') or 'new'
        return cleaned


class PublicVisitorRegistrationForm(forms.ModelForm):
    website = forms.CharField(required=False, widget=forms.HiddenInput, label='Leave this field empty')

    class Meta:
        model = Visitor
        fields = ['name', 'email', 'phone', 'business_category']

    def clean_website(self):
        value = self.cleaned_data.get('website', '')
        if value:
            raise ValidationError('Registration could not be completed.')
        return value

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['business_category'].queryset = BusinessCategory.objects.order_by('name')


@login_required
def event_list(request):
    organizations = accessible_organizations(request.user)
    events = Event.objects.filter(organization__in=organizations).select_related('organization', 'created_by')
    return render(request, 'events/list.html', {'events': events})


@login_required
def event_create(request):
    organizations = accessible_organizations(request.user)
    form = EventForm(request.POST or None)
    form.fields['organization'].queryset = organizations
    if request.method == 'POST' and form.is_valid():
        event = form.save(commit=False)
        get_authorized_organization(request.user, event.organization_id)
        event.created_by = request.user
        event.save()
        Notification.objects.bulk_create([
            Notification(
                user=membership.user,
                title='Organization Event Created',
                message=f'{event.title} is scheduled for {event.date}',
                link=f'/events/{event.pk}/',
            )
            for membership in event.organization.memberships.filter(is_active=True).select_related('user')
            if membership.user != request.user
        ])
        messages.success(request, 'Event created.')
        return redirect('event_list')
    return render(request, 'events/form.html', {'form': form})


@login_required
def event_edit(request, pk):
    organizations = accessible_organizations(request.user)
    event = get_object_or_404(Event, pk=pk, organization__in=organizations)
    if event.created_by_id != request.user.pk and not is_organization_manager(request.user, event.organization):
        raise PermissionDenied
    form = EventForm(request.POST or None, instance=event)
    form.fields['organization'].queryset = organizations
    if request.method == 'POST' and form.is_valid():
        updated = form.save()
        record_audit_log(
            updated.organization, request.user, 'Event updated',
            details=updated.title, model_name='Event', object_id=updated.pk,
        )
        messages.success(request, 'Event updated.')
        return redirect('event_detail', pk=updated.pk)
    return render(request, 'events/form.html', {'form': form, 'editing': True, 'event': event})


@login_required
@require_POST
def event_delete(request, pk):
    organizations = accessible_organizations(request.user)
    event = get_object_or_404(Event, pk=pk, organization__in=organizations)
    if event.created_by_id != request.user.pk and not is_organization_manager(request.user, event.organization):
        raise PermissionDenied
    record_audit_log(
        event.organization, request.user, 'Event deleted',
        details=event.title, model_name='Event', object_id=event.pk,
    )
    event.delete()
    messages.success(request, 'Event removed.')
    return redirect('event_list')


def _find_duplicate_visitor(event, email='', phone=''):
    q = Q()
    email = (email or '').strip()
    phone = (phone or '').strip()
    if email:
        q |= Q(email__iexact=email)
    if phone:
        q |= Q(phone=phone)
    if not q:
        return None
    return Visitor.objects.filter(event=event).filter(q).first()


@login_required
def event_detail(request, pk):
    organizations = accessible_organizations(request.user)
    event = Event.objects.filter(pk=pk, organization__in=organizations).select_related('organization', 'created_by').first()
    if not event:
        return redirect('event_list')
    form = VisitorForm(request.POST or None, organizations=organizations.filter(pk=event.organization_id))
    if request.method == 'POST' and form.is_valid():
        dup = _find_duplicate_visitor(event, form.cleaned_data.get('email'), form.cleaned_data.get('phone'))
        if dup:
            messages.warning(request, f'A matching visitor ({dup.name}) is already registered for this event.')
            return redirect('visitor_edit', pk=dup.pk)
        visitor = form.save(commit=False)
        visitor.event = event
        visitor.invited_by = request.user
        visitor.owner = visitor.owner or request.user
        visitor.stage = form.cleaned_data.get('stage') or ('attended' if visitor.attended else 'invited')
        visitor.save()
        Notification.objects.create(
            user=event.created_by,
            title='Visitor Registered',
            message=f'{visitor.name} registered for {event.title}',
            link=f'/events/{event.pk}/',
        )
        messages.success(request, 'Visitor registered.')
        return redirect('event_detail', pk=pk)
    return render(request, 'events/detail.html', {
        'event': event,
        'form': form,
        'can_manage': event.created_by_id == request.user.pk or is_organization_manager(request.user, event.organization),
    })


@login_required
def visitor_create(request):
    organizations = accessible_organizations(request.user)
    events = Event.objects.filter(organization__in=organizations).select_related('organization')
    event_id = request.GET.get('event') or request.POST.get('event')
    if event_id:
        event = get_object_or_404(events, pk=event_id)
    else:
        event = events.first()
        if not event:
            messages.info(request, 'Create an event first before inviting visitors.')
            return redirect('event_create')
    form = VisitorForm(request.POST or None, organizations=organizations.filter(pk=event.organization_id))
    if request.method == 'POST' and form.is_valid():
        dup = _find_duplicate_visitor(event, form.cleaned_data.get('email'), form.cleaned_data.get('phone'))
        if dup:
            messages.warning(request, f'Existing visitor matched ({dup.name}); opened existing record to avoid duplicates.')
            return redirect('visitor_edit', pk=dup.pk)
        visitor = form.save(commit=False)
        visitor.event = event
        visitor.invited_by = request.user
        visitor.owner = visitor.owner or request.user
        visitor.stage = form.cleaned_data.get('stage') or ('attended' if visitor.attended else 'invited')
        visitor.save()
        Notification.objects.create(
            user=event.created_by,
            title='Visitor Registered',
            message=f'{visitor.name} registered for {event.title}',
            link=f'/events/{event.pk}/',
        )
        messages.success(request, 'Visitor registered.')
        return redirect('visitor_list')
    return render(request, 'events/visitor_form.html', {'form': form, 'event': event})


@login_required
def visitor_edit(request, pk):
    organizations = accessible_organizations(request.user)
    visitor = get_object_or_404(Visitor, pk=pk, event__organization__in=organizations)
    form = VisitorForm(
        request.POST or None,
        instance=visitor,
        organizations=organizations.filter(pk=visitor.event.organization_id),
    )
    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        if not form.cleaned_data.get('stage'):
            updated.stage = visitor.stage
        if updated.stage == 'attended' or updated.attended:
            updated.attended = True
        if updated.stage == 'thank_you' and not updated.thank_you_sent_at:
            updated.thank_you_sent_at = timezone.now()
        updated.save()
        record_audit_log(
            visitor.event.organization, request.user, 'Visitor record updated',
            details=f'{visitor.name} ({visitor.get_stage_display()})',
            model_name='Visitor', object_id=visitor.pk,
        )
        messages.success(request, 'Visitor updated.')
        return redirect('visitor_list')
    return render(request, 'events/visitor_form.html', {'form': form, 'event': visitor.event, 'visitor': visitor, 'editing': True})


@login_required
@require_POST
def visitor_delete(request, pk):
    organizations = accessible_organizations(request.user)
    visitor = get_object_or_404(Visitor, pk=pk, event__organization__in=organizations)
    if visitor.invited_by_id != request.user.pk and not is_organization_manager(request.user, visitor.event.organization):
        raise PermissionDenied
    record_audit_log(
        visitor.event.organization, request.user, 'Visitor deleted',
        details=visitor.name, model_name='Visitor', object_id=visitor.pk,
    )
    visitor.delete()
    messages.success(request, 'Visitor removed.')
    return redirect('visitor_list')


@login_required
def visitor_pipeline(request):
    """F04 Visual Visitor CRM Pipeline grouped by lifecycle stage."""
    organizations = accessible_organizations(request.user)
    qs = Visitor.objects.filter(event__organization__in=organizations).select_related(
        'event', 'event__organization', 'business_category', 'owner', 'invited_by', 'converted_lead',
    ).order_by('-created_at')
    org_id = request.GET.get('organization', '').strip()
    if org_id:
        try:
            org = get_authorized_organization(request.user, org_id)
            qs = qs.filter(event__organization=org)
        except PermissionDenied:
            qs = qs.none()
    all_visitors = list(qs[:150])
    columns = []
    for key, label in Visitor.STAGE_CHOICES:
        items = [v for v in all_visitors if (v.stage or ('attended' if v.attended else 'registered')) == key]
        columns.append({'key': key, 'label': label, 'items': items})
    return render(request, 'events/visitor_pipeline.html', {
        'columns': columns,
        'organizations': organizations,
        'selected_org': org_id,
        'stage_choices': Visitor.STAGE_CHOICES,
    })


@login_required
@require_POST
def visitor_stage_update(request, pk):
    organizations = accessible_organizations(request.user)
    visitor = get_object_or_404(Visitor.objects.select_related('event__organization'), pk=pk, event__organization__in=organizations)
    new_stage = request.POST.get('stage', '')
    if new_stage not in dict(Visitor.STAGE_CHOICES):
        messages.error(request, 'Select a valid visitor stage.')
        return redirect('visitor_pipeline')
    prev_stage = visitor.stage
    visitor.stage = new_stage
    if new_stage in ('attended', 'thank_you', 'follow_up', 'second_visit', 'application', 'joined'):
        visitor.attended = True
    if new_stage == 'thank_you' and not visitor.thank_you_sent_at:
        visitor.thank_you_sent_at = timezone.now()
    if new_stage == 'joined':
        visitor.follow_up_status = 'closed'
    elif new_stage in ('follow_up', 'second_visit', 'application'):
        visitor.follow_up_status = 'qualified'
    notes = request.POST.get('follow_up_notes', '').strip()
    if notes:
        visitor.follow_up_notes = notes
    next_date = request.POST.get('next_follow_up_date', '').strip()
    if next_date:
        visitor.next_follow_up_date = next_date
    visitor.save()
    record_audit_log(
        visitor.event.organization, request.user, 'Visitor pipeline stage updated',
        details=f'{visitor.name}: {prev_stage} -> {new_stage}',
        model_name='Visitor', object_id=visitor.pk,
        previous_value={'stage': prev_stage}, new_value={'stage': new_stage},
    )
    messages.success(request, f'{visitor.name} moved to {visitor.get_stage_display()}.')
    return redirect('visitor_pipeline')


@login_required
@require_POST
def visitor_convert_to_lead(request, pk):
    organizations = accessible_organizations(request.user)
    visitor = get_object_or_404(
        Visitor.objects.select_related('event__organization'),
        pk=pk,
        event__organization__in=organizations,
    )
    if visitor.converted_lead_id:
        messages.info(request, 'Visitor has already been converted to a CRM lead.')
        return redirect('lead_detail', pk=visitor.converted_lead_id)
    lead = Lead.objects.create(
        organization=visitor.event.organization,
        owner=visitor.owner or request.user,
        assigned_to=visitor.owner or request.user,
        name=visitor.name,
        email=visitor.email,
        phone=visitor.phone,
        source=f'Event Visitor: {visitor.event.title}',
        status='qualified',
        notes=f'Converted from visitor record #{visitor.pk}',
    )
    LeadActivity.objects.create(lead=lead, actor=request.user, activity='Converted from Event Visitor')
    visitor.converted_lead = lead
    visitor.follow_up_status = 'closed'
    visitor.stage = 'application' if visitor.stage not in ('joined', 'not_proceeding') else visitor.stage
    visitor.save(update_fields=['converted_lead', 'follow_up_status', 'stage'])
    record_audit_log(
        visitor.event.organization, request.user, 'Visitor converted to CRM Lead',
        details=f'Visitor #{visitor.pk} -> Lead #{lead.pk}',
        model_name='Visitor', object_id=visitor.pk,
    )
    messages.success(request, f'Visitor {visitor.name} converted to CRM Lead.')
    return redirect('lead_detail', pk=lead.pk)


def public_visitor_registration(request, token):
    event = get_object_or_404(
        Event.objects.select_related('organization'),
        registration_token=token,
        is_public=True,
        organization__is_active=True,
        date__gte=timezone.localdate(),
    )
    form = PublicVisitorRegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        ip_address = request.META.get('REMOTE_ADDR', 'unknown')
        ip_digest = hashlib.sha256(ip_address.encode('utf-8')).hexdigest()[:24]
        cache_key = f'visitor-registration:{event.registration_token}:{ip_digest}'
        if cache.add(cache_key, 1, timeout=600):
            submission_count = 1
        else:
            try:
                submission_count = cache.incr(cache_key)
            except ValueError:
                cache.set(cache_key, 2, timeout=600)
                submission_count = 2
        if submission_count > 10:
            form.add_error(None, 'Too many registration attempts. Please try again in a few minutes.')
            return render(request, 'events/public_visitor_registration.html', {'event': event, 'form': form}, status=429)
        email = (form.cleaned_data.get('email') or '').strip()
        if email and Visitor.objects.filter(event=event, email__iexact=email).exists():
            return render(request, 'events/visitor_registration_success.html', {'event': event, 'already_registered': True})
        visitor = form.save(commit=False)
        visitor.event = event
        visitor.stage = 'registered'
        visitor.save()
        Notification.objects.create(
            user=event.created_by,
            title='Visitor Registered',
            message=f'{visitor.name} registered for {event.title}',
            link=f'/events/{event.pk}/',
        )
        return render(request, 'events/visitor_registration_success.html', {'event': event})
    return render(request, 'events/public_visitor_registration.html', {'event': event, 'form': form})
