"""Smart workflow services (F02, F03, F05, F06, F12, F16) powered strictly by authorized ORM records."""
from datetime import timedelta
import json
import re

from django.conf import settings as django_settings
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.ai_assistant.llm_client import AIConfigurationError, AIProviderError, LLMClient
from apps.events.models import Visitor
from apps.meetings.models import FollowUpTask, Meeting
from apps.members.models import LearningCredit, MemberAvailability, MemberProfile
from apps.organizations.models import ChapterSettings, MemberConnection
from apps.organizations.utils import accessible_organizations, get_chapter_settings
from apps.referrals.models import Referral


def recommend_referral_matches(user, requirement='', category='', location='', organization_id=None, limit=12):
    """F02 Recommend relevant members with transparent match reasons; user confirms before referral creation."""
    orgs = accessible_organizations(user)
    if organization_id:
        orgs = orgs.filter(pk=organization_id)
    qs = MemberProfile.objects.filter(
        organization__in=orgs, status='active',
    ).exclude(user=user).select_related('user', 'organization', 'industry')

    today = timezone.localdate()
    available_ids = set(
        MemberAvailability.objects.filter(
            member__organization__in=orgs, date=today, status='available',
        ).values_list('member_id', flat=True)
    )
    connected_user_ids = set()
    for conn in MemberConnection.objects.filter(
        organization__in=orgs, status='accepted',
    ).filter(Q(requester=user) | Q(recipient=user)).only('requester_id', 'recipient_id'):
        connected_user_ids.add(conn.recipient_id if conn.requester_id == user.pk else conn.requester_id)

    req_terms = [t for t in re.split(r'[\s,/]+', (requirement or '').lower()) if len(t) > 2]
    cat_term = (category or '').strip().lower()
    loc_term = (location or '').strip().lower()

    scored = []
    for mp in qs[:100]:
        reasons = []
        score = 0
        cat_name = (mp.industry.name if mp.industry else '').lower()
        haystack = ' '.join([
            mp.business_name or '',
            mp.designation or '',
            mp.skills or '',
            mp.services or '',
            mp.bio_description or '',
            mp.ideal_customer_profile or '',
            cat_name,
        ]).lower()
        area_text = (mp.service_areas or mp.organization.city or '').lower()

        if cat_term and (cat_term in cat_name or cat_term in haystack):
            score += 35
            reasons.append(f'Matches category "{category.strip()}"')
        if loc_term and loc_term in area_text:
            score += 25
            reasons.append(f'Serves "{location.strip()}"')
        matched_terms = [t for t in req_terms if t in haystack]
        if matched_terms:
            score += min(40, len(matched_terms) * 15)
            reasons.append('Matches keywords: ' + ', '.join(matched_terms[:4]))
        if mp.pk in available_ids:
            score += 15
            reasons.append('Available for referrals/meetings today')
        if mp.user_id in connected_user_ids:
            score += 10
            reasons.append('Verified chapter connection')

        if not (cat_term or loc_term or req_terms):
            score += 5
            if mp.industry:
                reasons.append(f'Category: {mp.industry.name}')
            if mp.services or mp.skills:
                reasons.append(f'Services: {(mp.services or mp.skills)[:60]}')

        if reasons:
            scored.append({
                'score': score,
                'member': mp,
                'name': mp.user.get_full_name() or mp.user.username,
                'business_name': mp.business_name or 'Member Business',
                'category': mp.industry.name if mp.industry else 'General',
                'service_areas': mp.service_areas or mp.organization.city or 'Chapter Area',
                'icp': mp.ideal_customer_profile,
                'organization': mp.organization,
                'is_available_today': mp.pk in available_ids,
                'is_connected': mp.user_id in connected_user_ids,
                'reasons': reasons,
                'create_referral_url': f"{reverse('referral_create')}?recipient={mp.user_id}&organization={mp.organization_id}",
                'showcase_url': reverse('member_showcase', args=[mp.pk]),
            })

    scored.sort(key=lambda item: (-item['score'], item['name']))
    return scored[:limit]


def build_followup_copilot(user):
    """F03 Identify pending & ageing referrals with editable follow-up message drafts."""
    orgs = accessible_organizations(user)
    now = timezone.now()
    today = timezone.localdate()
    open_statuses = ('new', 'pending', 'accepted', 'in_progress')

    refs = Referral.objects.filter(
        organization__in=orgs, is_deleted=False, status__in=open_statuses,
    ).filter(
        Q(sender=user) | Q(recipient=user) | Q(assigned_member=user)
    ).select_related('sender', 'recipient', 'organization').distinct().order_by('updated_at')[:30]

    suggestions = []
    for ref in refs:
        cfg = get_chapter_settings(ref.organization)
        age_days = max(0, (now - ref.updated_at).days)
        is_overdue = bool(ref.follow_up_date and ref.follow_up_date <= today)
        is_ageing = age_days >= (cfg.ageing_referral_days if cfg else 14)

        other_user = ref.recipient if ref.sender_id == user.pk else ref.sender
        other_name = other_user.get_full_name() or other_user.username
        if ref.sender_id == user.pk:
            next_step = 'Check status with recipient or schedule a quick follow-up sync'
            draft = (
                f"Hi {other_name}, checking in on the referral \"{ref.title}\" shared earlier. "
                f"Let me know if you need another introduction or context to move it forward."
            )
        else:
            next_step = 'Contact prospect, update referral status, or confirm next follow-up date'
            draft = (
                f"Hi {other_name}, quick update on \"{ref.title}\": I am following up with the contact "
                f"and will update the referral status in BMC shortly."
            )

        suggestions.append({
            'referral': ref,
            'age_days': age_days,
            'is_ageing': is_ageing,
            'is_overdue': is_overdue,
            'other_name': other_name,
            'role': 'Sent by you' if ref.sender_id == user.pk else 'Received',
            'next_step': next_step,
            'draft_message': draft,
            'suggested_follow_up_date': (today + timedelta(days=3)).isoformat(),
        })
    return suggestions


def build_weekly_coach(user):
    """F05 Weekly Personal Action Coach summarizing authorized 7-day progress & overdue follow-ups."""
    orgs = accessible_organizations(user)
    now = timezone.now()
    today = timezone.localdate()
    week_start = today - timedelta(days=7)

    refs_given_week = Referral.objects.filter(
        organization__in=orgs, is_deleted=False, sender=user, created_at__date__gte=week_start,
    ).count()
    one_to_ones_week = Meeting.objects.filter(
        organization__in=orgs, date__range=(week_start, today),
    ).filter(Q(created_by=user) | Q(participants=user)).exclude(status='cancelled').distinct().count()
    ceus_week = LearningCredit.objects.filter(
        organization__in=orgs, member__user=user, activity_date__gte=week_start,
    ).count()
    visitors_week = Visitor.objects.filter(
        event__organization__in=orgs, invited_by=user, created_at__date__gte=week_start,
    ).count()

    pending_received_refs = Referral.objects.filter(
        organization__in=orgs, is_deleted=False, recipient=user, status__in=('new', 'pending'),
    ).count()
    overdue_tasks = list(
        FollowUpTask.objects.filter(
            organization__in=orgs, assigned_to=user, status='pending', due_at__lt=now,
        ).order_by('due_at')[:10]
    )
    upcoming_tasks = list(
        FollowUpTask.objects.filter(
            organization__in=orgs, assigned_to=user, status='pending', due_at__gte=now,
        ).order_by('due_at')[:10]
    )

    next_steps = []
    if pending_received_refs:
        next_steps.append({
            'title': f'Respond to {pending_received_refs} pending incoming referral(s)',
            'url': reverse('referral_list') + '?box=received&status=new',
            'cta': 'Review Referrals',
        })
    if overdue_tasks:
        next_steps.append({
            'title': f'Complete {len(overdue_tasks)} overdue follow-up task(s)',
            'url': reverse('task_list'),
            'cta': 'Open Tasks',
        })
    if one_to_ones_week == 0:
        next_steps.append({
            'title': 'Schedule a One-to-One meeting this week',
            'url': reverse('one_to_one_planner'),
            'cta': 'Open 1-to-1 Planner',
        })
    if refs_given_week == 0:
        next_steps.append({
            'title': 'Explore smart matches to generate a warm referral',
            'url': reverse('smart_matching'),
            'cta': 'Find Matches',
        })

    return {
        'week_start': week_start,
        'today': today,
        'completed': {
            'referrals_given': refs_given_week,
            'one_to_ones': one_to_ones_week,
            'ceus_logged': ceus_week,
            'visitors_invited': visitors_week,
        },
        'pending_received_refs': pending_received_refs,
        'overdue_tasks': overdue_tasks,
        'upcoming_tasks': upcoming_tasks,
        'next_steps': next_steps,
    }


def suggest_one_to_one_plan(user, limit=8):
    """F06 Recommend chapter peers for 1-to-1s along with agenda topics; requires user confirmation."""
    orgs = accessible_organizations(user)
    since_60 = timezone.localdate() - timedelta(days=60)
    recent_partner_ids = set()
    for mtg in Meeting.objects.filter(organization__in=orgs, date__gte=since_60).filter(
        Q(created_by=user) | Q(participants=user)
    ).prefetch_related('participants'):
        recent_partner_ids.add(mtg.created_by_id)
        for p in mtg.participants.all():
            recent_partner_ids.add(p.pk)
    recent_partner_ids.discard(user.pk)

    my_profile = MemberProfile.objects.filter(user=user, organization__in=orgs).select_related('industry').first()
    peers = MemberProfile.objects.filter(
        organization__in=orgs, status='active',
    ).exclude(user=user).select_related('user', 'organization', 'industry')[:40]

    plans = []
    for mp in peers:
        met_recently = mp.user_id in recent_partner_ids
        peer_name = mp.user.get_full_name() or mp.user.username
        topics = []
        if mp.ideal_customer_profile:
            topics.append(f'Understand {peer_name}\'s Ideal Customer Profile: {mp.ideal_customer_profile[:90]}')
        if mp.services or mp.skills:
            topics.append(f'Explore synergies with {mp.services or mp.skills}')
        if my_profile and my_profile.ideal_customer_profile:
            topics.append(f'Share referral triggers for {my_profile.business_name or "your business"}')
        if not topics:
            topics.append('Exchange 3 target client introductions and upcoming referral opportunities')

        agenda_str = ' | '.join(topics[:2])
        plans.append({
            'member': mp,
            'name': peer_name,
            'business_name': mp.business_name or 'Chapter Member',
            'category': mp.industry.name if mp.industry else 'General',
            'organization': mp.organization,
            'met_recently': met_recently,
            'topics': topics,
            'agenda_summary': agenda_str,
            'schedule_url': f"{reverse('meeting_create')}?participant={mp.user_id}&organization={mp.organization_id}",
        })

    plans.sort(key=lambda item: (item['met_recently'], item['name']))
    return plans[:limit]


def extract_meeting_notes(user, raw_notes):
    """F12 Convert user-submitted meeting notes to summary, action items, assignees & follow-up draft."""
    text = (raw_notes or '').strip()
    if not text:
        return {'mode': 'empty', 'summary': '', 'action_items': [], 'draft_followup': '', 'notice': 'Enter meeting notes first.'}

    if getattr(django_settings, 'AI_ENABLED', False) and getattr(django_settings, 'AI_API_KEY', '').strip() and not getattr(django_settings, 'AI_DEMO_MODE', False):
        try:
            prompt = (
                "Extract structured JSON from these business networking meeting notes with keys: "
                "summary (string), action_items (list of {task, owner, due_hint}), draft_followup (string). "
                "Notes:\n" + text[:3500]
            )
            content, _ = LLMClient().chat([
                {'role': 'system', 'content': 'Return valid JSON only.'},
                {'role': 'user', 'content': prompt},
            ])
            parsed = json.loads(content)
            return {
                'mode': 'ai_provider',
                'summary': parsed.get('summary', ''),
                'action_items': parsed.get('action_items', []),
                'draft_followup': parsed.get('draft_followup', ''),
                'notice': 'Generated via configured AI provider. Review before saving.',
            }
        except (AIConfigurationError, AIProviderError, ValueError, TypeError):
            pass

    # Deterministic structured extractor fallback (honestly labeled)
    lines = [ln.strip(" -*\t") for ln in text.splitlines() if ln.strip()]
    action_items = []
    summary_lines = []
    for ln in lines:
        low = ln.lower()
        if any(k in low for k in ('action', 'todo', 'follow up', 'follow-up', 'send ', 'schedule ', 'share ', 'prepare ', 'intro', 'call ')):
            due_hint = 'Within 7 days'
            if 'tomorrow' in low:
                due_hint = 'Tomorrow'
            elif 'week' in low or 'friday' in low:
                due_hint = 'End of week'
            action_items.append({'task': ln[:180], 'owner': user.get_full_name() or user.username, 'due_hint': due_hint})
        else:
            summary_lines.append(ln)
    if not action_items and lines:
        action_items.append({'task': lines[0][:180], 'owner': user.get_full_name() or user.username, 'due_hint': 'Within 7 days'})

    summary = ' '.join(summary_lines[:3]) if summary_lines else lines[0]
    draft = (
        f"Thanks for connecting today! Quick summary: {summary[:180]}\n"
        f"Next steps: " + '; '.join(item['task'] for item in action_items[:3])
    )
    return {
        'mode': 'structured_parser',
        'summary': summary[:400],
        'action_items': action_items[:6],
        'draft_followup': draft,
        'notice': 'Parsed locally (live AI provider disabled or unconfigured). Review before saving.',
    }


def build_onboarding_journey(user):
    """F16 Calculate Member Onboarding progress directly from real database records."""
    orgs = accessible_organizations(user)
    profile = getattr(user, 'profile', None)
    mp = MemberProfile.objects.filter(user=user, organization__in=orgs).order_by('-updated_at').first()

    has_personal = bool((user.first_name or '').strip() and (user.last_name or '').strip() and (user.email or '').strip())
    has_business = bool(mp and (mp.business_name or '').strip() and (mp.industry_id or mp.services or mp.skills))
    has_icp = bool(mp and (mp.ideal_customer_profile or '').strip())
    has_discovery = MemberConnection.objects.filter(organization__in=orgs).filter(Q(requester=user) | Q(recipient=user)).exists()
    has_referral = Referral.objects.filter(organization__in=orgs, is_deleted=False, sender=user).exists()
    has_one_to_one = Meeting.objects.filter(organization__in=orgs).filter(Q(created_by=user) | Q(participants=user)).exclude(status='cancelled').exists()
    has_ceu = LearningCredit.objects.filter(organization__in=orgs, member__user=user).exists()

    steps = [
        {'key': 'personal', 'label': 'Complete personal profile & contact details', 'done': has_personal, 'url': reverse('profile')},
        {'key': 'business', 'label': 'Add business profile, category & services', 'done': has_business, 'url': reverse('member_edit', args=[mp.pk]) if mp else reverse('member_create')},
        {'key': 'icp', 'label': 'Define your Ideal Customer Profile (ICP)', 'done': has_icp, 'url': reverse('member_edit', args=[mp.pk]) if mp else reverse('member_create')},
        {'key': 'discover', 'label': 'Discover members & connect inside your chapter', 'done': has_discovery, 'url': reverse('network_connections')},
        {'key': 'referral', 'label': 'Submit your first tracked referral', 'done': has_referral, 'url': reverse('referral_create')},
        {'key': 'one_to_one', 'label': 'Schedule or complete your first One-to-One', 'done': has_one_to_one, 'url': reverse('one_to_one_planner')},
        {'key': 'ceu', 'label': 'Log a learning credit (CEU) activity', 'done': has_ceu, 'url': reverse('learning_credit_list')},
    ]
    completed_count = sum(1 for s in steps if s['done'])
    pct = round(completed_count * 100 / len(steps))
    return {
        'steps': steps,
        'completed_count': completed_count,
        'total_count': len(steps),
        'percentage': pct,
        'dismissed': bool(getattr(profile, 'onboarding_dismissed', False)),
    }
