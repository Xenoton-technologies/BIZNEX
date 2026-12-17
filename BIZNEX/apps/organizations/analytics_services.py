"""Configurable PALMS reporting, Chapter Health (F07), and Advanced Analytics (F13) services."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, F, Q, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone

from apps.events.models import Event, Visitor
from apps.meetings.models import FollowUpTask, Meeting, MeetingAttendance
from apps.members.models import LearningCredit, MemberAvailability, MemberProfile
from apps.organizations.models import ChapterGoal, ChapterSettings, OrganizationMembership, PalmsReportLock
from apps.organizations.utils import get_chapter_settings, is_organization_manager
from apps.referrals.models import ClosedBusinessRecord, Referral


def build_palms_summary(user, organization, start_date=None, end_date=None):
    """Build configurable Summary PALMS and per-member table respecting ChapterSettings."""
    cfg = get_chapter_settings(organization)
    today = timezone.localdate()
    if start_date is None:
        start_date = today.replace(day=1) if cfg.palms_period_type == 'monthly' else today - timedelta(days=7)
    if end_date is None:
        end_date = today

    current_tz = timezone.get_current_timezone()
    start_dt = timezone.make_aware(datetime.combine(start_date, time.min), current_tz)
    end_dt = timezone.make_aware(datetime.combine(end_date, time.max), current_tz)
    is_manager = is_organization_manager(user, organization)
    hide_peer_amounts = cfg.hide_tyfcb_amounts_from_peers and not is_manager

    members_qs = MemberProfile.objects.filter(
        organization=organization, status='active',
    ).select_related('user', 'industry').order_by('user__first_name', 'user__last_name', 'user__username')

    ref_qs = Referral.objects.filter(
        organization=organization, is_deleted=False, created_at__range=(start_dt, end_dt),
    )
    meeting_qs = Meeting.objects.filter(
        organization=organization, date__range=(start_date, end_date),
    ).exclude(status='cancelled')
    attendance_qs = MeetingAttendance.objects.filter(
        meeting__organization=organization, meeting__date__range=(start_date, end_date), status='attended',
    )
    tyfcb_qs = ClosedBusinessRecord.objects.filter(
        organization=organization, status='approved', closed_date__range=(start_date, end_date),
    )
    ceu_qs = LearningCredit.objects.filter(
        organization=organization, status='approved', activity_date__range=(start_date, end_date),
    )
    visitor_qs = Visitor.objects.filter(
        event__organization=organization, event__date__range=(start_date, end_date),
    )

    rows = []
    totals = {
        'present': 0,
        'absent': 0,
        'referrals_given_inside': 0,
        'referrals_given_outside': 0,
        'referrals_received': 0,
        'one_to_ones': 0,
        'visitors': 0,
        'tyfcb_amount': Decimal('0.00'),
        'ceus': Decimal('0.00'),
    }

    for mp in members_qs:
        uid = mp.user_id
        present_cnt = attendance_qs.filter(user_id=uid).count()
        given_in = ref_qs.filter(sender_id=uid, referral_scope__in=('inside', 'tier_1')).count()
        given_out = ref_qs.filter(sender_id=uid, referral_scope__in=('outside', 'tier_2')).count()
        received_cnt = ref_qs.filter(Q(recipient_id=uid) | Q(assigned_member_id=uid)).distinct().count()
        one_to_ones = meeting_qs.filter(Q(created_by_id=uid) | Q(participants__id=uid)).distinct().count()
        visitors_cnt = visitor_qs.filter(invited_by_id=uid).count()
        user_tyfcb = tyfcb_qs.filter(recorded_by_id=uid)
        tyfcb_sum = user_tyfcb.aggregate(total=Coalesce(Sum('amount'), Decimal('0.00')))['total'] or Decimal('0.00')
        ceu_sum = ceu_qs.filter(member=mp).aggregate(total=Coalesce(Sum('credits'), Decimal('0.00')))['total'] or Decimal('0.00')

        can_see_amount = (not hide_peer_amounts) or (uid == user.pk)
        rows.append({
            'member_id': mp.pk,
            'user_id': uid,
            'name': mp.user.get_full_name() or mp.user.username,
            'business_name': mp.business_name,
            'present': present_cnt,
            'referrals_given_inside': given_in,
            'referrals_given_outside': given_out,
            'referrals_given': given_in + given_out,
            'referrals_received': received_cnt,
            'one_to_ones': one_to_ones,
            'visitors': visitors_cnt,
            'tyfcb_amount': float(tyfcb_sum) if can_see_amount else None,
            'tyfcb_display': f'{cfg.currency_code} {tyfcb_sum:,.2f}' if can_see_amount else 'Restricted',
            'ceus': float(ceu_sum),
        })

        totals['present'] += present_cnt
        totals['referrals_given_inside'] += given_in
        totals['referrals_given_outside'] += given_out
        totals['referrals_received'] += received_cnt
        totals['one_to_ones'] += one_to_ones
        totals['visitors'] += visitors_cnt
        totals['tyfcb_amount'] += tyfcb_sum
        totals['ceus'] += ceu_sum

    period_key = start_date.strftime('%Y-%m')
    lock = PalmsReportLock.objects.filter(organization=organization, period_key=period_key).first()

    return {
        'organization': organization,
        'settings': cfg,
        'start_date': start_date,
        'end_date': end_date,
        'period_key': period_key,
        'lock': lock,
        'rows': rows,
        'totals': totals,
        'currency_code': cfg.currency_code or organization.currency_code or 'INR',
        'hide_peer_amounts': hide_peer_amounts,
    }


def build_chapter_health(organization):
    """F07 Chapter Health Dashboard with transparent rule explanations."""
    cfg = get_chapter_settings(organization)
    today = timezone.localdate()
    since_30 = today - timedelta(days=30)
    ageing_cutoff = timezone.now() - timedelta(days=cfg.ageing_referral_days)

    active_members = MemberProfile.objects.filter(organization=organization, status='active').count()
    active_submitters = Referral.objects.filter(
        organization=organization, is_deleted=False, created_at__date__gte=since_30,
    ).values('sender_id').distinct().count()
    participation_pct = round(active_submitters * 100 / active_members, 1) if active_members else 0

    total_visitors = Visitor.objects.filter(event__organization=organization).count()
    followed_up_visitors = Visitor.objects.filter(
        event__organization=organization,
    ).exclude(follow_up_status='new').count()
    visitor_followup_pct = round(followed_up_visitors * 100 / total_visitors, 1) if total_visitors else 100.0

    ageing_referrals = Referral.objects.filter(
        organization=organization,
        is_deleted=False,
        status__in=['new', 'pending', 'accepted', 'in_progress'],
        updated_at__lt=ageing_cutoff,
    ).count()

    pending_tyfcb = ClosedBusinessRecord.objects.filter(organization=organization, status='pending').count()
    pending_ceus = LearningCredit.objects.filter(organization=organization, status='pending').count()
    pending_approvals = pending_tyfcb + pending_ceus

    recent_meetings = Meeting.objects.filter(
        organization=organization, date__range=(since_30, today),
    ).exclude(status='cancelled')
    att_total = MeetingAttendance.objects.filter(meeting__in=recent_meetings).count()
    att_present = MeetingAttendance.objects.filter(meeting__in=recent_meetings, status='attended').count()
    attendance_pct = round(att_present * 100 / att_total, 1) if att_total else 0

    return {
        'organization': organization,
        'settings': cfg,
        'indicators': [
            {
                'label': 'Active Referral Participation (30d)',
                'value': f'{participation_pct}%',
                'detail': f'{active_submitters} of {active_members} active members submitted a referral in the last 30 days',
                'formula': 'Distinct active senders (30d) / Total active members × 100',
                'tone': 'success' if participation_pct >= 50 else 'warning',
            },
            {
                'label': 'Visitor Follow-up Coverage',
                'value': f'{visitor_followup_pct}%',
                'detail': f'{followed_up_visitors} of {total_visitors} visitors progressed beyond initial status',
                'formula': 'Visitors with follow-up recorded / Total visitors × 100',
                'tone': 'success' if visitor_followup_pct >= 75 else 'warning',
            },
            {
                'label': f'Ageing Open Referrals (>{cfg.ageing_referral_days}d)',
                'value': ageing_referrals,
                'detail': f'Open referrals without an update for more than {cfg.ageing_referral_days} days',
                'formula': f'Count of open referrals with updated_at < today - {cfg.ageing_referral_days}d',
                'tone': 'success' if ageing_referrals == 0 else 'danger',
            },
            {
                'label': 'Pending Approval Queue',
                'value': pending_approvals,
                'detail': f'{pending_tyfcb} TYFCB records and {pending_ceus} CEU submissions awaiting review',
                'formula': 'Pending TYFCB + Pending CEU submissions',
                'tone': 'info' if pending_approvals > 0 else 'success',
            },
            {
                'label': 'Meeting Attendance Rate (30d)',
                'value': f'{attendance_pct}%',
                'detail': f'{att_present} attended out of {att_total} recorded attendance entries',
                'formula': 'Attended check-ins (30d) / Recorded attendance entries × 100',
                'tone': 'success' if attendance_pct >= 75 else 'warning',
            },
        ],
    }


def build_advanced_analytics(user, organizations, org_id=None, period='6m'):
    """F13 Trend analytics for referrals, conversion rate, TYFCB, 1-to-1s, visitor returns, participation."""
    scoped_orgs = organizations.filter(pk=org_id) if org_id else organizations
    today = timezone.localdate()
    months = 12 if period == '12m' else (60 if period == 'lifetime' else 6)
    start_date = (today.replace(day=1) - timedelta(days=30 * (months - 1))).replace(day=1)

    refs = Referral.objects.filter(organization__in=scoped_orgs, is_deleted=False, created_at__date__gte=start_date)
    total_refs = refs.count()
    converted_refs = refs.filter(status='converted')
    conv_rate = round(converted_refs.count() * 100 / total_refs, 1) if total_refs else 0

    avg_conv_days = None
    conv_durations = [
        max(0, (r.updated_at.date() - r.created_at.date()).days)
        for r in converted_refs.only('created_at', 'updated_at')[:200]
    ]
    if conv_durations:
        avg_conv_days = round(sum(conv_durations) / len(conv_durations), 1)

    tyfcb_monthly = list(
        ClosedBusinessRecord.objects.filter(
            organization__in=scoped_orgs, status='approved', closed_date__gte=start_date,
        )
        .annotate(month=TruncMonth('closed_date'))
        .values('month')
        .annotate(total=Coalesce(Sum('amount'), Decimal('0.00')), count=Count('id'))
        .order_by('month')
    )
    one_to_one_monthly = list(
        Meeting.objects.filter(organization__in=scoped_orgs, date__gte=start_date)
        .exclude(status='cancelled')
        .annotate(month=TruncMonth('date'))
        .values('month')
        .annotate(count=Count('id'))
        .order_by('month')
    )
    total_visitors = Visitor.objects.filter(event__organization__in=scoped_orgs, created_at__date__gte=start_date).count()
    returning_visitors = Visitor.objects.filter(
        event__organization__in=scoped_orgs, created_at__date__gte=start_date,
    ).filter(Q(second_visit_date__isnull=False) | Q(stage__in=('second_visit', 'application', 'joined'))).count()
    visitor_return_rate = round(returning_visitors * 100 / total_visitors, 1) if total_visitors else 0

    return {
        'total_referrals': total_refs,
        'conversion_rate': conv_rate,
        'avg_conversion_days': avg_conv_days,
        'visitor_return_rate': visitor_return_rate,
        'returning_visitors': returning_visitors,
        'total_visitors': total_visitors,
        'tyfcb_monthly': [
            {'label': row['month'].strftime('%b %Y'), 'total': float(row['total']), 'count': row['count']}
            for row in tyfcb_monthly if row['month']
        ],
        'one_to_one_monthly': [
            {'label': row['month'].strftime('%b %Y'), 'count': row['count']}
            for row in one_to_one_monthly if row['month']
        ],
    }
