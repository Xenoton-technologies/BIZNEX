from django.shortcuts import render

# Create your views here.
from django.contrib.auth.decorators import login_required
import hashlib
from django.shortcuts import render, redirect, get_object_or_404
from django import forms
from django.contrib import messages
from django.utils import timezone
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.views.decorators.http import require_POST
from .models import Event, Visitor
from apps.crm.models import Lead, LeadActivity
from apps.organizations.utils import accessible_organizations, get_authorized_organization
from apps.notifications.models import Notification
from apps.organizations.models import BusinessCategory


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ['organization','title','description','date','time','location','is_public']
        widgets = {
            'date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'time': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
        }


class VisitorForm(forms.ModelForm):
    class Meta:
        model = Visitor
        fields = ['name', 'email', 'phone', 'business_category', 'confirmation_status', 'attended', 'follow_up_status']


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
    events = Event.objects.filter(organization__in=organizations)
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
def event_detail(request, pk):
    organizations = accessible_organizations(request.user)
    event = Event.objects.filter(pk=pk, organization__in=organizations).first()
    if not event:
        return redirect('event_list')
    form = VisitorForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        visitor = form.save(commit=False)
        visitor.event = event
        visitor.invited_by = request.user
        visitor.save()
        Notification.objects.create(user=event.created_by, title='Visitor Registered', message=f'{visitor.name} registered for {event.title}', link=f'/events/{event.pk}/')
        messages.success(request, 'Visitor registered.')
        return redirect('event_detail', pk=pk)
    return render(request, 'events/detail.html', {'event': event, 'form': form})


@login_required
def visitor_create(request):
    organizations = accessible_organizations(request.user)
    event = get_object_or_404(Event, pk=request.GET.get('event') or request.POST.get('event'), organization__in=organizations)
    form = VisitorForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        visitor = form.save(commit=False)
        visitor.event = event
        visitor.invited_by = request.user
        visitor.save()
        Notification.objects.create(user=event.created_by, title='Visitor Registered', message=f'{visitor.name} registered for {event.title}', link=f'/events/{event.pk}/')
        messages.success(request, 'Visitor registered.')
        return redirect('visitor_list')
    return render(request, 'events/visitor_form.html', {'form': form, 'event': event})


@login_required
def visitor_edit(request, pk):
    organizations = accessible_organizations(request.user)
    visitor = get_object_or_404(Visitor, pk=pk, event__organization__in=organizations)
    form = VisitorForm(request.POST or None, instance=visitor)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Visitor updated.')
        return redirect('visitor_list')
    return render(request, 'events/visitor_form.html', {'form': form, 'event': visitor.event, 'editing': True})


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
        owner=request.user,
        assigned_to=request.user,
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
    visitor.save(update_fields=['converted_lead', 'follow_up_status'])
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
        visitor.save()
        Notification.objects.create(
            user=event.created_by,
            title='Visitor Registered',
            message=f'{visitor.name} registered for {event.title}',
            link=f'/events/{event.pk}/',
        )
        return render(request, 'events/visitor_registration_success.html', {'event': event})
    return render(request, 'events/public_visitor_registration.html', {'event': event, 'form': form})
