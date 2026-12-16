from datetime import date, datetime, time
from decimal import Decimal

from django.conf import settings as django_settings
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.urls import reverse
from django.utils import timezone

from apps.crm.models import Lead
from apps.events.models import Event, Visitor
from apps.meetings.models import Meeting
from apps.members.models import LearningCredit, MemberProfile
from apps.notifications.models import Notification
from apps.organizations.models import BusinessProfile, Organization, OrganizationMembership
from apps.organizations.utils import accessible_organizations
from apps.referrals.models import ClosedBusinessRecord, Referral

VALID_PERIODS = {
    '6m': 'Last 6 Months',
    '12m': 'Last 12 Months',
    'lifetime': 'Lifetime',
}


def normalize_period(raw_period):
    period = (raw_period or '6m').strip().lower()
    return period if period in VALID_PERIODS else '6m'


def _shift_month(year, month, delta):
    zero_based = year * 12 + (month - 1) + delta
    return zero_based // 12, (zero_based % 12) + 1


def _month_end(year, month):
    next_y, next_m = _shift_month(year, month, 1)
    return date(next_y, next_m, 1)


def _format_decimal(value):
    amount = value if isinstance(value, Decimal) else Decimal(str(value or 0))
    quantized = amount.quantize(Decimal('0.01'))
    if quantized == quantized.to_integral():
        return f'{int(quantized):,}'
    return f'{quantized:,.2f}'


def _resolve_dashboard_scope(user):
    """Determine authoritative organization and role scope for dashboard metrics."""
    all_accessible = accessible_organizations(user).select_related('industry')
    profile = getattr(user, 'profile', None)
    profile_role = getattr(profile, 'role', 'visitor')

    if user.is_superuser or profile_role == 'super_admin':
        role_key = 'super_admin'
        role_label = 'Super Admin'
        scoped_orgs = all_accessible
        is_org_wide = True
    else:
        admin_org_ids = list(
            OrganizationMembership.objects.filter(
                user=user,
                organization__in=all_accessible,
                is_active=True,
                role='admin',
            ).values_list('organization_id', flat=True)
        )
        if admin_org_ids:
            role_key = 'organization_admin'
            role_label = 'Organization Admin'
            scoped_orgs = all_accessible.filter(pk__in=admin_org_ids)
            is_org_wide = True
        elif profile_role == 'organization_admin':
            role_key = 'organization_admin'
            role_label = 'Organization Admin'
            scoped_orgs = all_accessible
            is_org_wide = True
        elif profile_role == 'chapter_leader' or OrganizationMembership.objects.filter(
            user=user,
            organization__in=all_accessible,
            is_active=True,
            role='leader',
        ).exists():
            role_key = 'chapter_leader'
            role_label = 'Chapter / Group Leader'
            scoped_orgs = all_accessible
            is_org_wide = True
        else:
            role_key = profile_role or 'member'
            role_label = profile.get_role_display() if profile else 'Member'
            scoped_orgs = all_accessible
            is_org_wide = False

    primary_org = scoped_orgs.first()
    membership = None
    if primary_org:
        membership = OrganizationMembership.objects.filter(
            user=user, organization=primary_org, is_active=True,
        ).select_related('organization').first()

    if not is_org_wide and membership and profile_role == 'visitor':
        role_key = membership.role
        role_label = membership.get_role_display()

    return {
        'role_key': role_key,
        'role_label': role_label,
        'is_org_wide': is_org_wide,
        'organizations': scoped_orgs,
        'primary_org': primary_org,
        'chapter_name': primary_org.industry.name if primary_org and primary_org.industry else '',
        'membership_role': membership.get_role_display() if membership else role_label,
    }


def _calculate_profile_optimization(user, organizations):
    """Compute real profile completion percentage from existing BMC models."""
    profile = getattr(user, 'profile', None)
    member_profile = MemberProfile.objects.filter(
        user=user, organization__in=organizations,
    ).select_related('industry').order_by('-updated_at').first()
    business_profile = BusinessProfile.objects.filter(
        owner=user, organization__in=organizations,
    ).select_related('category').order_by('-updated_at').first()

    checks = [
        ('Profile photo', bool(profile and profile.avatar)),
        ('Full name', bool((user.first_name or '').strip() and (user.last_name or '').strip())),
        ('Email address', bool((user.email or '').strip())),
        ('Phone number', bool(profile and (profile.phone or '').strip())),
        ('City / Address', bool((profile and (profile.city or '').strip()) or (business_profile and (business_profile.location or '').strip()))),
        ('Bio / Description', bool((profile and (profile.bio or '').strip()) or (business_profile and (business_profile.description or '').strip()))),
        ('Business name', bool((member_profile and (member_profile.business_name or '').strip()) or (business_profile and (business_profile.name or '').strip()))),
        ('Business category', bool((member_profile and member_profile.industry_id) or (business_profile and business_profile.category_id))),
        ('Services / Skills', bool(member_profile and (member_profile.skills or '').strip())),
        ('Website', bool(business_profile and (business_profile.website or '').strip())),
    ]

    completed = [label for label, ok in checks if ok]
    missing = [label for label, ok in checks if not ok]
    total = len(checks)
    percentage = round(len(completed) * 100 / total) if total else 0

    return {
        'percentage': percentage,
        'completed_count': len(completed),
        'total_count': total,
        'completed_fields': completed,
        'missing_fields': missing,
    }


def _build_month_buckets(period, today, querysets):
    if period == '6m':
        start_y, start_m = _shift_month(today.year, today.month, -5)
    elif period == '12m':
        start_y, start_m = _shift_month(today.year, today.month, -11)
    else:
        earliest_dates = []
        for qs, field_name in querysets:
            first_val = qs.order_by(field_name).values_list(field_name, flat=True).first()
            if first_val:
                earliest_dates.append(first_val.date() if isinstance(first_val, datetime) else first_val)
        if earliest_dates:
            earliest = min(earliest_dates)
            start_y, start_m = earliest.year, earliest.month
        else:
            start_y, start_m = _shift_month(today.year, today.month, -5)

    buckets = []
    cur_y, cur_m = start_y, start_m
    end_idx = today.year * 12 + (today.month - 1)
    while cur_y * 12 + (cur_m - 1) <= end_idx:
        bucket_date = date(cur_y, cur_m, 1)
        buckets.append({
            'key': f'{cur_y:04d}-{cur_m:02d}',
            'label': bucket_date.strftime('%b %Y'),
            'short_label': bucket_date.strftime('%b %y') if period != '6m' else bucket_date.strftime('%b'),
            'referrals_given': 0,
            'referrals_received': 0,
            'revenue_received': 0.0,
            'meetings_completed': 0,
        })
        cur_y, cur_m = _shift_month(cur_y, cur_m, 1)
    return buckets


def _month_key_from_trunc(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime('%Y-%m')
    return value.strftime('%Y-%m')


def build_dashboard_payload(user, raw_period='6m'):
    """Build role-scoped, period-aware dashboard analytics from live ORM records."""
    period = normalize_period(raw_period)
    scope = _resolve_dashboard_scope(user)
    organizations = scope['organizations']
    today = timezone.localdate()

    # Period boundaries
    if period == '6m':
        start_y, start_m = _shift_month(today.year, today.month, -5)
        start_date = date(start_y, start_m, 1)
    elif period == '12m':
        start_y, start_m = _shift_month(today.year, today.month, -11)
        start_date = date(start_y, start_m, 1)
    else:
        start_date = None

    current_tz = timezone.get_current_timezone()
    start_dt = timezone.make_aware(datetime.combine(start_date, time.min), current_tz) if start_date else None
    period_end_date = _month_end(today.year, today.month)

    # Base organization-isolated querysets
    base_referrals = Referral.objects.filter(organization__in=organizations)
    base_leads = Lead.objects.filter(organization__in=organizations)
    base_meetings = Meeting.objects.filter(organization__in=organizations).exclude(status='cancelled')
    base_events = Event.objects.filter(organization__in=organizations)
    base_visitors = Visitor.objects.filter(event__organization__in=organizations)

    if scope['is_org_wide']:
        referrals_given_all = base_referrals
        referrals_received_all = base_referrals
        leads_all = base_leads
        meetings_all = base_meetings
    else:
        referrals_given_all = base_referrals.filter(sender=user)
        referrals_received_all = base_referrals.filter(
            Q(recipient=user) | Q(assigned_member=user),
        ).distinct()
        leads_all = base_leads.filter(Q(owner=user) | Q(assigned_to=user)).distinct()
        meetings_all = base_meetings.filter(Q(created_by=user) | Q(participants=user)).distinct()

    if start_dt:
        referrals_given = referrals_given_all.filter(created_at__gte=start_dt)
        referrals_received = referrals_received_all.filter(created_at__gte=start_dt)
        leads_period = leads_all.filter(created_at__gte=start_dt)
        visitors_period = base_visitors.filter(created_at__gte=start_dt)
        meetings_period = meetings_all.filter(date__gte=start_date, date__lt=period_end_date)
    else:
        referrals_given = referrals_given_all
        referrals_received = referrals_received_all
        leads_period = leads_all
        visitors_period = base_visitors
        meetings_period = meetings_all

    # Core metrics (Decimal-safe)
    won_leads_period = leads_period.filter(status='won')
    won_revenue = won_leads_period.aggregate(total=Coalesce(Sum('value'), Decimal('0.00')))['total'] or Decimal('0.00')

    closed_qs = ClosedBusinessRecord.objects.filter(organization__in=organizations, status='approved')
    ceus_qs = LearningCredit.objects.filter(organization__in=organizations, status='approved')
    if not scope['is_org_wide']:
        closed_qs = closed_qs.filter(Q(recorded_by=user) | Q(beneficiary=user)).distinct()
        ceus_qs = ceus_qs.filter(member__user=user)
    if start_dt:
        closed_qs = closed_qs.filter(closed_date__gte=start_date, closed_date__lt=period_end_date)
        ceus_qs = ceus_qs.filter(activity_date__gte=start_date, activity_date__lt=period_end_date)
    tyfcb_total = closed_qs.aggregate(total=Coalesce(Sum('amount'), Decimal('0.00')))['total'] or Decimal('0.00')
    ceus_total = ceus_qs.aggregate(total=Coalesce(Sum('credits'), Decimal('0.00')))['total'] or Decimal('0.00')
    configured_currency = (
        organizations.exclude(currency_code='').values_list('currency_code', flat=True).first() or ''
    )

    referrals_given_count = referrals_given.count()
    referrals_received_count = referrals_received.count()
    pending_referrals_count = (
        base_referrals.filter(status__in=['new', 'pending', 'in_progress'])
        if scope['is_org_wide']
        else base_referrals.filter(
            Q(sender=user) | Q(recipient=user) | Q(assigned_member=user),
            status__in=['new', 'pending', 'in_progress'],
        ).distinct()
    )
    if start_dt:
        pending_referrals_count = pending_referrals_count.filter(created_at__gte=start_dt)
    pending_count = pending_referrals_count.count()

    total_referrals_scope = (
        referrals_given_count
        if scope['is_org_wide']
        else base_referrals.filter(
            Q(sender=user) | Q(recipient=user) | Q(assigned_member=user),
            **({'created_at__gte': start_dt} if start_dt else {}),
        ).distinct().count()
    )
    converted_referrals = (
        referrals_given.filter(status='converted').count()
        if scope['is_org_wide']
        else base_referrals.filter(
            Q(sender=user) | Q(recipient=user) | Q(assigned_member=user),
            status='converted',
            **({'created_at__gte': start_dt} if start_dt else {}),
        ).distinct().count()
    )
    conversion_rate = round(converted_referrals * 100 / total_referrals_scope, 1) if total_referrals_scope else 0

    visitors_count = visitors_period.count()
    meetings_count = meetings_period.count()
    meetings_completed_count = meetings_period.filter(status='completed').count()
    leads_count = leads_period.count()
    won_deals_count = won_leads_period.count()

    # Monthly trend series (TruncMonth aggregation, zero N+1)
    buckets = _build_month_buckets(
        period,
        today,
        [
            (referrals_given, 'created_at'),
            (referrals_received, 'created_at'),
            (won_leads_period, 'created_at'),
            (meetings_period, 'date'),
        ],
    )
    bucket_map = {item['key']: item for item in buckets}

    for row in referrals_given.annotate(month=TruncMonth('created_at')).values('month').annotate(total=Count('id')):
        key = _month_key_from_trunc(row['month'])
        if key in bucket_map:
            bucket_map[key]['referrals_given'] = row['total']

    for row in referrals_received.annotate(month=TruncMonth('created_at')).values('month').annotate(total=Count('id')):
        key = _month_key_from_trunc(row['month'])
        if key in bucket_map:
            bucket_map[key]['referrals_received'] = row['total']

    for row in won_leads_period.annotate(month=TruncMonth('created_at')).values('month').annotate(
        total=Coalesce(Sum('value'), Decimal('0.00')),
    ):
        key = _month_key_from_trunc(row['month'])
        if key in bucket_map:
            bucket_map[key]['revenue_received'] = float(row['total'] or 0)

    for row in meetings_period.filter(status='completed').annotate(month=TruncMonth('date')).values('month').annotate(
        total=Count('id'),
    ):
        key = _month_key_from_trunc(row['month'])
        if key in bucket_map:
            bucket_map[key]['meetings_completed'] = row['total']

    # Upcoming Meetings & Events (max 5 combined, nearest date first, exclude cancelled)
    upcoming_meetings_qs = (
        meetings_all.filter(date__gte=today)
        .select_related('organization')
        .order_by('date', 'time')[:5]
    )
    upcoming_events_qs = (
        base_events.filter(date__gte=today)
        .select_related('organization')
        .order_by('date', 'time')[:5]
    )

    upcoming_items = []
    for meeting in upcoming_meetings_qs:
        upcoming_items.append({
            'kind': 'meeting',
            'kind_label': '1-to-1 / Meeting' if meeting.meeting_type else 'Meeting',
            'title': meeting.title,
            'date': meeting.date,
            'date_display': meeting.date.strftime('%b %d, %Y'),
            'time_display': meeting.time.strftime('%H:%M'),
            'location': meeting.location or 'Online / Location TBD',
            'organization': meeting.organization.name,
            'status': meeting.get_status_display(),
            'detail_url': reverse('meeting_list'),
        })
    for event in upcoming_events_qs:
        upcoming_items.append({
            'kind': 'event',
            'kind_label': 'Event',
            'title': event.title,
            'date': event.date,
            'date_display': event.date.strftime('%b %d, %Y'),
            'time_display': event.time.strftime('%H:%M'),
            'location': event.location or 'Venue TBD',
            'organization': event.organization.name,
            'status': 'Public Event' if event.is_public else 'Chapter Event',
            'detail_url': reverse('event_detail', args=[event.pk]),
        })
    upcoming_items.sort(key=lambda item: (item['date'], item['time_display']))
    upcoming_items = upcoming_items[:5]

    members_qs = MemberProfile.objects.filter(organization__in=organizations)
    org_count = organizations.count()
    active_org_count = organizations.filter(is_active=True).count()
    member_count = members_qs.count()
    active_member_count = members_qs.filter(status='active').count()
    upcoming_meetings_count = meetings_all.filter(date__gte=today).count()
    upcoming_events_count = base_events.filter(date__gte=today).count()

    if django_settings.AI_DEMO_MODE:
        ai_recommendation_status = 'Demo mode is active; no live AI recommendations are being generated.'
    elif django_settings.AI_ENABLED and django_settings.AI_MODEL and django_settings.AI_API_KEY:
        ai_recommendation_status = 'AI provider is configured. Ask BMC AI for recommendations from your authorized records.'
    else:
        ai_recommendation_status = 'Live AI is not configured yet. Dashboard analytics below use real BMC records.'

    # Preserve legacy flat stats keys for backward-compatible /api/dashboard-stats/ consumers
    legacy_stats = {
        'organizations': org_count,
        'active_organizations': active_org_count,
        'active_members': active_member_count,
        'members': member_count,
        'referrals': total_referrals_scope,
        'pending_referrals': pending_count,
        'successful_referrals': converted_referrals,
        'upcoming_meetings': upcoming_meetings_count,
        'upcoming_events': upcoming_events_count,
        'visitors': visitors_count,
        'leads': leads_count,
        'referral_conversion_rate': conversion_rate,
    }

    metrics = {
        'revenue_received': float(won_revenue),
        'revenue_received_display': f"{configured_currency} {_format_decimal(won_revenue)}".strip() if configured_currency else _format_decimal(won_revenue),
        'won_deals_count': won_deals_count,
        'currency_configured': bool(configured_currency),
        'currency_code': configured_currency,
        'referrals_received': referrals_received_count,
        'referrals_given': referrals_given_count,
        'pending_referrals': pending_count,
        'converted_referrals': converted_referrals,
        'referral_conversion_rate': conversion_rate,
        'visitors': visitors_count,
        'one_to_one_meetings': meetings_count,
        'meetings_completed': meetings_completed_count,
        'tyfcb_supported': True,
        'tyfcb_given': float(tyfcb_total),
        'tyfcb_given_display': f"{configured_currency} {_format_decimal(tyfcb_total)}".strip() if configured_currency else _format_decimal(tyfcb_total),
        'ceus_supported': True,
        'ceus_total': float(ceus_total),
        'ceus_display': _format_decimal(ceus_total),
        'leads_count': leads_count,
        'organizations': org_count,
        'active_members': active_member_count,
    }

    return {
        'period': period,
        'period_label': VALID_PERIODS[period],
        'today': today,
        'today_display': today.strftime('%A, %b %d, %Y'),
        'scope': scope,
        'profile_optimization': _calculate_profile_optimization(user, organizations),
        'metrics': metrics,
        'stats': legacy_stats,
        'chart': {
            'labels': [b['short_label'] for b in buckets],
            'full_labels': [b['label'] for b in buckets],
            'series': {
                'referrals_given': [b['referrals_given'] for b in buckets],
                'referrals_received': [b['referrals_received'] for b in buckets],
                'revenue_received': [b['revenue_received'] for b in buckets],
                'meetings_completed': [b['meetings_completed'] for b in buckets],
            },
            'has_records': any(
                b['referrals_given'] or b['referrals_received'] or b['revenue_received'] or b['meetings_completed']
                for b in buckets
            ),
        },
        'upcoming_items': upcoming_items,
        'upcoming_meetings': upcoming_meetings_qs,
        'upcoming_events_list': upcoming_events_qs,
        'recent_referrals': (
            base_referrals.select_related('sender', 'recipient').order_by('-created_at')[:5]
            if scope['is_org_wide']
            else base_referrals.filter(
                Q(sender=user) | Q(recipient=user) | Q(assigned_member=user),
            ).select_related('sender', 'recipient').distinct().order_by('-created_at')[:5]
        ),
        'recent_activity': Notification.objects.filter(user=user).order_by('-created_at')[:5],
        'ai_recommendation_status': ai_recommendation_status,
    }
