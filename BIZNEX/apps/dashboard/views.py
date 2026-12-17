from django.contrib.auth.decorators import login_required
from decimal import Decimal
from django.db.models import Q, Sum
from apps.organizations.models import OrganizationMembership
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.crm.models import Lead
from apps.events.models import Visitor
from apps.meetings.models import Meeting
from apps.members.models import MemberProfile
from apps.organizations.utils import accessible_organizations
from apps.referrals.models import Referral

from django.views.decorators.http import require_POST
from apps.accounts.models import UserProfile
from apps.organizations.models import BusinessCategory
from .services import VALID_PERIODS, build_dashboard_payload
from .smart_services import (
    build_followup_copilot,
    build_onboarding_journey,
    build_weekly_coach,
    extract_meeting_notes,
    recommend_referral_matches,
    suggest_one_to_one_plan,
)


def landing(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'landing.html')


@login_required
def dashboard(request):
    period = request.GET.get('period', '6m')
    payload = build_dashboard_payload(request.user, period)
    context = {
        'period': payload['period'],
        'period_label': payload['period_label'],
        'valid_periods': VALID_PERIODS,
        'today_display': payload['today_display'],
        'scope': payload['scope'],
        'profile_optimization': payload['profile_optimization'],
        'metrics': payload['metrics'],
        'chart_data': payload['chart'],
        'dashboard_bootstrap': {'period': payload['period'], 'chart': payload['chart']},
        'upcoming_items': payload['upcoming_items'],
        'upcoming_meetings': payload['upcoming_meetings'],
        'upcoming_events_list': payload['upcoming_events_list'],
        'recent_referrals': payload['recent_referrals'],
        'recent_activity': payload['recent_activity'],
        'ai_recommendation_status': payload['ai_recommendation_status'],
        'onboarding': build_onboarding_journey(request.user),
        'weekly_coach': build_weekly_coach(request.user),
        # Legacy template aliases
        'org_count': payload['stats']['organizations'],
        'active_org_count': payload['stats']['active_organizations'],
        'member_count': payload['stats']['members'],
        'active_member_count': payload['stats']['active_members'],
        'referral_count': payload['stats']['referrals'],
        'successful_referrals': payload['stats']['successful_referrals'],
        'referral_conversion_rate': payload['stats']['referral_conversion_rate'],
        'pending_referrals': payload['stats']['pending_referrals'],
        'meeting_count': payload['stats']['upcoming_meetings'],
        'upcoming_event_count': payload['stats']['upcoming_events'],
        'visitor_count': payload['stats']['visitors'],
        'lead_count': payload['stats']['leads'],
    }
    return render(request, 'dashboard/dashboard.html', context)


@login_required
def dashboard_stats(request):
    period = request.GET.get('period', '6m')
    payload = build_dashboard_payload(request.user, period)
    return JsonResponse({
        'success': True,
        'period': payload['period'],
        'period_label': payload['period_label'],
        'role': payload['scope']['role_key'],
        'role_label': payload['scope']['role_label'],
        'stats': payload['stats'],
        'metrics': payload['metrics'],
        'chart': payload['chart'],
    })


@login_required
def business_directory(request):
    organizations = accessible_organizations(request.user)
    members = MemberProfile.objects.filter(
        organization__in=organizations,
        status='active',
    ).select_related('user', 'user__profile', 'organization', 'industry')
    query = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    service_area = request.GET.get('location', '').strip()
    org_id = request.GET.get('organization', '').strip()
    if query:
        members = members.filter(
            Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(business_name__icontains=query)
            | Q(skills__icontains=query)
            | Q(services__icontains=query)
            | Q(ideal_customer_profile__icontains=query)
        ).distinct()
    if category:
        members = members.filter(industry__name__icontains=category)
    if service_area:
        members = members.filter(Q(service_areas__icontains=service_area) | Q(organization__city__icontains=service_area))
    if org_id:
        members = members.filter(organization_id=org_id)
    return render(request, 'dashboard/directory.html', {
        'members': members,
        'organizations': organizations,
        'categories': BusinessCategory.objects.order_by('name'),
        'query': query,
        'selected_category': category,
        'selected_location': service_area,
    })


@login_required
def visitors(request):
    organizations = accessible_organizations(request.user)
    visitors = Visitor.objects.filter(event__organization__in=organizations).select_related(
        'event', 'event__organization', 'business_category'
    ).order_by('-created_at')
    organization_id = request.GET.get('organization', '').strip()
    selected_organization = organizations.filter(pk=organization_id).first() if organization_id else None
    if organization_id:
        visitors = visitors.filter(event__organization=selected_organization) if selected_organization else visitors.none()
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    if query:
        visitors = visitors.filter(Q(name__icontains=query) | Q(email__icontains=query) | Q(phone__icontains=query))
    if status:
        visitors = visitors.filter(follow_up_status=status)
    return render(request, 'dashboard/visitors.html', {
        'visitors': visitors,
        'organizations': organizations,
        'selected_organization': selected_organization,
    })


@login_required
def reports(request):
    organizations = accessible_organizations(request.user)
    referrals = Referral.objects.filter(organization__in=organizations, is_deleted=False)
    meetings = Meeting.objects.filter(organization__in=organizations)
    leads = Lead.objects.filter(organization__in=organizations)

    # Enforce role-based isolation: non-managers see only their own referrals, meetings & leads
    is_global_or_manager = (
        request.user.is_superuser
        or getattr(getattr(request.user, 'profile', None), 'role', '') == 'super_admin'
        or OrganizationMembership.objects.filter(
            user=request.user, organization__in=organizations, is_active=True, role__in=('admin', 'leader'),
        ).exists()
    )
    if not is_global_or_manager:
        referrals = referrals.filter(
            Q(sender=request.user) | Q(recipient=request.user) | Q(assigned_member=request.user)
        ).distinct()
        meetings = meetings.filter(Q(created_by=request.user) | Q(participants=request.user)).distinct()
        leads = leads.filter(Q(owner=request.user) | Q(assigned_to=request.user)).distinct()

    today = timezone.localdate()
    eligible_referrals = referrals.count()
    conversion_rate = round((referrals.filter(status='converted').count() / eligible_referrals * 100), 1) if eligible_referrals else 0
    total_leads = leads.count()
    lead_conversion_rate = round((leads.filter(status='won').count() / total_leads * 100), 1) if total_leads else 0
    won_revenue = leads.filter(status='won').aggregate(total=Sum('value'))['total'] or Decimal('0.00')
    return render(request, 'dashboard/reports.html', {
        'organizations': organizations,
        'referral_count': referrals.count(),
        'converted_referrals': referrals.filter(status='converted').count(),
        'pending_referrals': referrals.filter(status__in=['new', 'pending', 'in_progress']).count(),
        'meeting_count': meetings.filter(date__gte=today, status='scheduled').count(),
        'lead_count': leads.count(),
        'won_revenue': won_revenue,
        'referral_conversion_rate': conversion_rate,
        'lead_conversion_rate': lead_conversion_rate,
    })


@login_required
def settings(request):
    organizations = accessible_organizations(request.user)
    return render(request, 'dashboard/settings.html', {'organizations': organizations})


@login_required
def smart_matching(request):
    """F02 Smart Referral Matching with transparent reasons & confirmation step."""
    organizations = accessible_organizations(request.user)
    requirement = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    location = request.GET.get('location', '').strip()
    org_id = request.GET.get('organization', '').strip() or None
    matches = recommend_referral_matches(
        request.user, requirement=requirement, category=category, location=location, organization_id=org_id,
    )
    return render(request, 'dashboard/smart_matching.html', {
        'matches': matches,
        'organizations': organizations,
        'categories': BusinessCategory.objects.order_by('name'),
        'requirement': requirement,
        'category': category,
        'location': location,
        'selected_org': org_id or '',
    })


@login_required
def followup_copilot(request):
    """F03 Referral Follow-up Copilot identifying ageing & pending referrals."""
    suggestions = build_followup_copilot(request.user)
    return render(request, 'dashboard/followup_copilot.html', {'suggestions': suggestions})


@login_required
def weekly_coach(request):
    """F05 Weekly Personal Action Coach."""
    coach = build_weekly_coach(request.user)
    return render(request, 'dashboard/weekly_coach.html', {'coach': coach})


@login_required
def one_to_one_planner(request):
    """F06 Smart One-to-One Planner."""
    plans = suggest_one_to_one_plan(request.user)
    return render(request, 'dashboard/one_to_one_planner.html', {'plans': plans})


@login_required
def ai_meeting_notes(request):
    """F12 AI Meeting Notes to Action Items converter."""
    raw_notes = request.POST.get('notes', '') if request.method == 'POST' else ''
    extracted = extract_meeting_notes(request.user, raw_notes) if raw_notes else None
    organizations = accessible_organizations(request.user)
    return render(request, 'dashboard/meeting_notes.html', {
        'raw_notes': raw_notes,
        'extracted': extracted,
        'organizations': organizations,
    })


@login_required
@require_POST
def dismiss_onboarding(request):
    """F16 Dismiss or restore onboarding journey widget."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    profile.onboarding_dismissed = request.POST.get('restore') != '1'
    profile.save(update_fields=['onboarding_dismissed', 'updated_at'])
    return redirect('dashboard')
