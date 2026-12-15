from django.shortcuts import render, redirect
from django.http import JsonResponse

# Create your views here.
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.conf import settings as django_settings
from apps.organizations.utils import accessible_organizations
from apps.members.models import MemberProfile
from apps.referrals.models import Referral
from apps.crm.models import Lead
from apps.meetings.models import Meeting
from apps.notifications.models import Notification
from apps.events.models import Visitor
from apps.events.models import Event


def landing(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'landing.html')


@login_required
def dashboard(request):
    organizations = accessible_organizations(request.user)
    member_ids = MemberProfile.objects.filter(organization__in=organizations)
    referrals = Referral.objects.filter(organization__in=organizations)
    leads = Lead.objects.filter(organization__in=organizations)
    meetings = Meeting.objects.filter(organization__in=organizations)
    events = Event.objects.filter(organization__in=organizations)
    visitors = Visitor.objects.filter(event__organization__in=organizations)
    today = timezone.localdate()
    monthly_referrals = list(
        referrals.annotate(month=TruncMonth('created_at'))
        .values('month').annotate(total=Count('id')).order_by('-month')[:6]
    )
    monthly_referrals.reverse()
    highest_monthly_referrals = max((item['total'] for item in monthly_referrals), default=0)
    for item in monthly_referrals:
        item['label'] = item['month'].strftime('%b %Y')
        item['width'] = round(item['total'] * 100 / highest_monthly_referrals) if highest_monthly_referrals else 0
    total_referrals = referrals.count()
    successful_referrals = referrals.filter(status='converted').count()
    if django_settings.AI_DEMO_MODE:
        ai_recommendation_status = 'Demo mode is active; no live AI recommendations are being generated.'
    elif django_settings.AI_ENABLED and django_settings.AI_MODEL and django_settings.AI_API_KEY:
        ai_recommendation_status = 'AI provider is configured. Ask BIZNEX AI for recommendations from your authorized records.'
    else:
        ai_recommendation_status = 'Live AI is not configured yet. Dashboard analytics below use real BIZNEX records.'
    context = {
        'org_count': organizations.count(),
        'active_org_count': organizations.filter(is_active=True).count(),
        'member_count': member_ids.count(),
        'active_member_count': member_ids.filter(status='active').count(),
        'referral_count': total_referrals,
        'successful_referrals': successful_referrals,
        'referral_conversion_rate': round(successful_referrals * 100 / total_referrals, 1) if total_referrals else 0,
        'pending_referrals': referrals.filter(status__in=['new','pending']).count(),
        'lead_count': leads.count(),
        'active_deals': leads.exclude(status__in=['won','lost']).count(),
        'closed_deals': leads.filter(status='won').count(),
        'won_revenue': sum((lead.value for lead in leads.filter(status='won')), start=0),
        'meeting_count': meetings.filter(date__gte=today, status='scheduled').count(),
        'upcoming_event_count': events.filter(date__gte=today).count(),
        'visitor_count': visitors.count(),
        'recent_referrals': referrals.order_by('-created_at')[:5],
        'upcoming_meetings': meetings.filter(date__gte=today, status='scheduled').order_by('date','time')[:5],
        'upcoming_events_list': events.filter(date__gte=today).order_by('date', 'time')[:5],
        'recent_activity': Notification.objects.filter(user=request.user).order_by('-created_at')[:5],
        'monthly_referrals': monthly_referrals,
        'ai_recommendation_status': ai_recommendation_status,
    }
    return render(request, 'dashboard/dashboard.html', context)


@login_required
def dashboard_stats(request):
    organizations = accessible_organizations(request.user)
    today = timezone.localdate()
    data = {
        'organizations': organizations.count(),
        'active_organizations': organizations.filter(is_active=True).count(),
        'active_members': MemberProfile.objects.filter(organization__in=organizations, status='active').count(),
        'members': MemberProfile.objects.filter(organization__in=organizations).count(),
        'referrals': Referral.objects.filter(organization__in=organizations).count(),
        'pending_referrals': Referral.objects.filter(organization__in=organizations, status__in=['new','pending','in_progress']).count(),
        'successful_referrals': Referral.objects.filter(organization__in=organizations, status='converted').count(),
        'upcoming_meetings': Meeting.objects.filter(organization__in=organizations, date__gte=today, status='scheduled').count(),
        'upcoming_events': Event.objects.filter(organization__in=organizations, date__gte=today).count(),
        'visitors': Visitor.objects.filter(event__organization__in=organizations).count(),
        'leads': Lead.objects.filter(organization__in=organizations).count(),
    }
    data['referral_conversion_rate'] = round(
        data['successful_referrals'] * 100 / data['referrals'], 1,
    ) if data['referrals'] else 0
    return JsonResponse({'success': True, 'stats': data})


@login_required
def business_directory(request):
    organizations = accessible_organizations(request.user)
    members = MemberProfile.objects.filter(
        organization__in=organizations,
        status='active',
    ).select_related('user', 'organization', 'industry')
    query = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    if query:
        members = members.filter(
            Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(business_name__icontains=query)
            | Q(skills__icontains=query)
        )
    if category:
        members = members.filter(industry__name__icontains=category)
    return render(request, 'dashboard/directory.html', {
        'members': members,
        'organizations': organizations,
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
    query = request.GET.get('q','').strip()
    status = request.GET.get('status','').strip()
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
    referrals = Referral.objects.filter(organization__in=organizations)
    meetings = Meeting.objects.filter(organization__in=organizations)
    leads = Lead.objects.filter(organization__in=organizations)
    today = timezone.localdate()
    eligible_referrals = referrals.count()
    conversion_rate = round((referrals.filter(status='converted').count() / eligible_referrals * 100), 1) if eligible_referrals else 0
    total_leads = leads.count()
    lead_conversion_rate = round((leads.filter(status='won').count() / total_leads * 100), 1) if total_leads else 0
    return render(request, 'dashboard/reports.html', {
        'organizations': organizations,
        'referral_count': referrals.count(),
        'converted_referrals': referrals.filter(status='converted').count(),
        'pending_referrals': referrals.filter(status__in=['new', 'pending', 'in_progress']).count(),
        'meeting_count': meetings.filter(date__gte=today, status='scheduled').count(),
        'lead_count': leads.count(),
        'won_revenue': sum((lead.value for lead in leads.filter(status='won')), start=0),
        'referral_conversion_rate': conversion_rate,
        'lead_conversion_rate': lead_conversion_rate,
    })


@login_required
def settings(request):
    organizations = accessible_organizations(request.user)
    return render(request, 'dashboard/settings.html', {'organizations': organizations})
