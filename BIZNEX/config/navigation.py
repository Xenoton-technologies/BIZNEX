"""Centralized page breadcrumb and safe fallback Back navigation metadata for BMC."""

from django.urls import NoReverseMatch, reverse


def _safe_reverse(url_name, kwargs=None, query=None):
    try:
        url = reverse(url_name, kwargs=kwargs or {})
    except NoReverseMatch:
        return ''
    if query:
        return f'{url}?{query}'
    return url


def _crumb(label, url_name=None, kwargs=None, query=None):
    url = _safe_reverse(url_name, kwargs=kwargs, query=query) if url_name else ''
    return {'label': label, 'url': url}


def navigation_context(request):
    """Build clickable breadcrumb trail and safe fallback Back URL for nested BMC pages."""
    user = getattr(request, 'user', None)
    resolver_match = getattr(request, 'resolver_match', None)
    if not user or not user.is_authenticated or not resolver_match or not resolver_match.url_name:
        return {'bmc_nav': None}

    url_name = resolver_match.url_name
    kwargs = resolver_match.kwargs or {}
    pk = kwargs.get('pk')

    org_id = (request.GET.get('organization') or '').strip()
    org_query = f'organization={org_id}' if org_id.isdigit() else ''

    dashboard = _crumb('Dashboard', 'dashboard')
    trail = None
    back_url = ''
    back_label = 'Back'

    # Network subtree
    if url_name == 'network_group_detail':
        trail = [dashboard, _crumb('Network', 'network_group_list'), _crumb('Groups', 'network_group_list'), _crumb('Group Details')]
        back_url = _safe_reverse('network_group_list')
        back_label = 'Back to Groups'
    elif url_name == 'network_connections':
        trail = [dashboard, _crumb('Network', 'network_group_list'), _crumb('Connections')]
        back_url = _safe_reverse('network_group_list')
        back_label = 'Back to Network'
    elif url_name == 'network_testimonials':
        trail = [dashboard, _crumb('Network', 'network_group_list'), _crumb('Testimonials')]
        back_url = _safe_reverse('network_group_list')
        back_label = 'Back to Network'
    elif url_name == 'network_gallery':
        trail = [dashboard, _crumb('Network', 'network_group_list'), _crumb('Picture Gallery')]
        back_url = _safe_reverse('network_group_list')
        back_label = 'Back to Network'
    elif url_name == 'smart_matching':
        trail = [dashboard, _crumb('Network', 'network_group_list'), _crumb('Referral Matching')]
        back_url = _safe_reverse('business_directory')
        back_label = 'Back to Directory'
    elif url_name == 'one_to_one_planner':
        trail = [dashboard, _crumb('Network', 'network_group_list'), _crumb('1-to-1 Planner')]
        back_url = _safe_reverse('meeting_list')
        back_label = 'Back to Meetings'

    # Operations subtree (chapter_overview keeps its built-in hero breadcrumb)
    elif url_name == 'chapter_goals':
        trail = [dashboard, _crumb('Operations', 'chapter_overview', query=org_query), _crumb('Chapter Goals')]
        back_url = _safe_reverse('chapter_overview', query=org_query)
        back_label = 'Back to Operations'
    elif url_name == 'chapter_news':
        trail = [dashboard, _crumb('Operations', 'chapter_overview', query=org_query), _crumb('Chapter Bulletin')]
        back_url = _safe_reverse('chapter_overview', query=org_query)
        back_label = 'Back to Operations'
    elif url_name == 'chapter_documents':
        trail = [dashboard, _crumb('Operations', 'chapter_overview', query=org_query), _crumb('Shared Documents')]
        back_url = _safe_reverse('chapter_overview', query=org_query)
        back_label = 'Back to Operations'
    elif url_name == 'chapter_messages':
        trail = [dashboard, _crumb('Operations', 'chapter_overview', query=org_query), _crumb('Member Inbox')]
        back_url = _safe_reverse('chapter_overview', query=org_query)
        back_label = 'Back to Operations'
    elif url_name == 'chapter_message_detail':
        trail = [dashboard, _crumb('Operations', 'chapter_overview'), _crumb('Member Inbox', 'chapter_messages'), _crumb('Message Details')]
        back_url = _safe_reverse('chapter_messages')
        back_label = 'Back to Inbox'
    elif url_name == 'chapter_email':
        trail = [dashboard, _crumb('Operations', 'chapter_overview', query=org_query), _crumb('Chapter Email')]
        back_url = _safe_reverse('chapter_overview', query=org_query)
        back_label = 'Back to Operations'
    elif url_name == 'one_to_one_history':
        trail = [dashboard, _crumb('Operations', 'chapter_overview', query=org_query), _crumb('1-to-1 History')]
        back_url = _safe_reverse('meeting_list')
        back_label = 'Back to Meetings'
    elif url_name == 'task_list':
        trail = [dashboard, _crumb('Operations', 'chapter_overview', query=org_query), _crumb('Tasks & Reminders')]
        back_url = _safe_reverse('chapter_overview', query=org_query)
        back_label = 'Back to Operations'
    elif url_name == 'visitor_pipeline':
        trail = [dashboard, _crumb('Operations', 'chapter_overview', query=org_query), _crumb('Visitors', 'visitor_list'), _crumb('Visitor Pipeline')]
        back_url = _safe_reverse('visitor_list')
        back_label = 'Back to Visitors'
    elif url_name in ('meeting_checkin', 'meeting_qr'):
        trail = [dashboard, _crumb('Operations', 'chapter_overview'), _crumb('Meetings', 'meeting_list'), _crumb('QR Check-in')]
        back_url = _safe_reverse('meeting_list')
        back_label = 'Back to Meetings'
    elif url_name == 'ai_meeting_notes':
        trail = [dashboard, _crumb('Operations', 'chapter_overview'), _crumb('Meeting Notes AI')]
        back_url = _safe_reverse('chapter_overview')
        back_label = 'Back to Operations'
    elif url_name == 'audit_log_list':
        trail = [dashboard, _crumb('Operations', 'chapter_overview'), _crumb('Audit Logs')]
        back_url = _safe_reverse('organization_list')
        back_label = 'Back to Organizations'

    # Reports subtree
    elif url_name == 'chapter_report':
        trail = [dashboard, _crumb('Reports', 'reports'), _crumb('Chapter Report')]
        back_url = _safe_reverse('reports')
        back_label = 'Back to Reports'
    elif url_name == 'palms_report':
        trail = [dashboard, _crumb('Reports', 'reports'), _crumb('PALMS Reports')]
        back_url = _safe_reverse('reports')
        back_label = 'Back to Reports'
    elif url_name == 'chapter_health':
        trail = [dashboard, _crumb('Reports', 'reports'), _crumb('Chapter Health')]
        back_url = _safe_reverse('reports')
        back_label = 'Back to Reports'
    elif url_name == 'advanced_analytics':
        trail = [dashboard, _crumb('Reports', 'reports'), _crumb('Advanced Analytics')]
        back_url = _safe_reverse('reports')
        back_label = 'Back to Reports'
    elif url_name == 'followup_copilot':
        trail = [dashboard, _crumb('Reports', 'reports'), _crumb('Follow-up Copilot')]
        back_url = _safe_reverse('reports')
        back_label = 'Back to Reports'
    elif url_name == 'weekly_coach':
        trail = [dashboard, _crumb('Reports', 'reports'), _crumb('Weekly Action Coach')]
        back_url = _safe_reverse('reports')
        back_label = 'Back to Reports'
    elif url_name == 'admin_config_console':
        trail = [dashboard, _crumb('Reports', 'reports'), _crumb('Admin Console')]
        back_url = _safe_reverse('organization_list')
        back_label = 'Back to Organizations'

    # Organizations create / detail / edit
    elif url_name == 'organization_create':
        trail = [dashboard, _crumb('Organizations', 'organization_list'), _crumb('New Organization')]
        back_url = _safe_reverse('organization_list')
        back_label = 'Back to Organizations'
    elif url_name == 'organization_detail':
        trail = [dashboard, _crumb('Organizations', 'organization_list'), _crumb('Organization Details')]
        back_url = _safe_reverse('organization_list')
        back_label = 'Back to Organizations'
    elif url_name == 'organization_edit':
        detail_url = _safe_reverse('organization_detail', kwargs={'pk': pk}) if pk else ''
        trail = [
            dashboard,
            _crumb('Organizations', 'organization_list'),
            {'label': 'Organization Details', 'url': detail_url} if detail_url else _crumb('Organization Details'),
            _crumb('Edit Organization'),
        ]
        back_url = detail_url or _safe_reverse('organization_list')
        back_label = 'Back to Organization'

    # Members create / detail / edit / showcase / credits / availability
    elif url_name == 'member_create':
        trail = [dashboard, _crumb('Members', 'member_list'), _crumb('Add Member')]
        back_url = _safe_reverse('member_list')
        back_label = 'Back to Members'
    elif url_name == 'member_detail':
        trail = [dashboard, _crumb('Members', 'member_list'), _crumb('Member Profile')]
        back_url = _safe_reverse('member_list')
        back_label = 'Back to Members'
    elif url_name == 'member_edit':
        detail_url = _safe_reverse('member_detail', kwargs={'pk': pk}) if pk else ''
        trail = [
            dashboard,
            _crumb('Members', 'member_list'),
            {'label': 'Member Profile', 'url': detail_url} if detail_url else _crumb('Member Profile'),
            _crumb('Edit Member'),
        ]
        back_url = detail_url or _safe_reverse('member_list')
        back_label = 'Back to Profile'
    elif url_name == 'member_showcase':
        detail_url = _safe_reverse('member_detail', kwargs={'pk': pk}) if pk else ''
        trail = [
            dashboard,
            _crumb('Members', 'member_list'),
            {'label': 'Member Profile', 'url': detail_url} if detail_url else _crumb('Member Profile'),
            _crumb('Business Showcase'),
        ]
        back_url = detail_url or _safe_reverse('member_list')
        back_label = 'Back to Profile'
    elif url_name == 'learning_credit_list':
        trail = [dashboard, _crumb('Members', 'member_list'), _crumb('Learning Credits (CEUs)')]
        back_url = _safe_reverse('member_list')
        back_label = 'Back to Members'
    elif url_name in ('member_availability', 'availability_edit'):
        items = [dashboard, _crumb('Members', 'member_list')]
        if url_name == 'availability_edit':
            items.extend([_crumb('My Availability', 'member_availability'), _crumb('Edit Slot')])
            back_url = _safe_reverse('member_availability')
            back_label = 'Back to Availability'
        else:
            items.append(_crumb('My Availability'))
            back_url = _safe_reverse('member_list')
            back_label = 'Back to Members'
        trail = items

    # Profile & Password
    elif url_name == 'profile':
        trail = [dashboard, _crumb('Settings', 'settings'), _crumb('My Profile')]
        back_url = _safe_reverse('settings')
        back_label = 'Back to Settings'
    elif url_name in ('password_change', 'password_change_done'):
        trail = [
            dashboard,
            _crumb('Settings', 'settings'),
            _crumb('My Profile', 'profile'),
            _crumb('Change Password'),
        ]
        back_url = _safe_reverse('profile')
        back_label = 'Back to Profile'

    # Referrals create / detail / edit / closed business
    elif url_name == 'referral_create':
        trail = [dashboard, _crumb('Referrals', 'referral_list'), _crumb('Create Referral')]
        back_url = _safe_reverse('referral_list')
        back_label = 'Back to Referrals'
    elif url_name == 'referral_detail':
        trail = [dashboard, _crumb('Referrals', 'referral_list'), _crumb('Referral Details')]
        back_url = _safe_reverse('referral_list')
        back_label = 'Back to Referrals'
    elif url_name == 'referral_edit':
        detail_url = _safe_reverse('referral_detail', kwargs={'pk': pk}) if pk else ''
        trail = [
            dashboard,
            _crumb('Referrals', 'referral_list'),
            {'label': 'Referral Details', 'url': detail_url} if detail_url else _crumb('Referral Details'),
            _crumb('Edit Referral'),
        ]
        back_url = detail_url or _safe_reverse('referral_list')
        back_label = 'Back to Referral'
    elif url_name == 'closed_business_list':
        trail = [dashboard, _crumb('Referrals', 'referral_list'), _crumb('Closed Business (TYFCB)')]
        back_url = _safe_reverse('referral_list')
        back_label = 'Back to Referrals'

    # Meetings create / edit / attendance
    elif url_name == 'meeting_create':
        trail = [dashboard, _crumb('Meetings', 'meeting_list'), _crumb('Schedule Meeting')]
        back_url = _safe_reverse('meeting_list')
        back_label = 'Back to Meetings'
    elif url_name in ('meeting_edit', 'meeting_attendance'):
        label = 'Edit Meeting' if url_name == 'meeting_edit' else 'Meeting Attendance'
        trail = [dashboard, _crumb('Meetings', 'meeting_list'), _crumb(label)]
        back_url = _safe_reverse('meeting_list')
        back_label = 'Back to Meetings'

    # CRM & Leads create / detail / edit
    elif url_name == 'lead_create':
        trail = [dashboard, _crumb('CRM & Leads', 'lead_list'), _crumb('Add Lead')]
        back_url = _safe_reverse('lead_list')
        back_label = 'Back to Leads'
    elif url_name == 'lead_detail':
        trail = [dashboard, _crumb('CRM & Leads', 'lead_list'), _crumb('Lead Details')]
        back_url = _safe_reverse('lead_list')
        back_label = 'Back to Leads'
    elif url_name == 'lead_edit':
        detail_url = _safe_reverse('lead_detail', kwargs={'pk': pk}) if pk else ''
        trail = [
            dashboard,
            _crumb('CRM & Leads', 'lead_list'),
            {'label': 'Lead Details', 'url': detail_url} if detail_url else _crumb('Lead Details'),
            _crumb('Edit Lead'),
        ]
        back_url = detail_url or _safe_reverse('lead_list')
        back_label = 'Back to Lead'

    # Events create / detail / edit
    elif url_name == 'event_create':
        trail = [dashboard, _crumb('Events', 'event_list'), _crumb('Create Event')]
        back_url = _safe_reverse('event_list')
        back_label = 'Back to Events'
    elif url_name == 'event_detail':
        trail = [dashboard, _crumb('Events', 'event_list'), _crumb('Event Details')]
        back_url = _safe_reverse('event_list')
        back_label = 'Back to Events'
    elif url_name == 'event_edit':
        detail_url = _safe_reverse('event_detail', kwargs={'pk': pk}) if pk else ''
        trail = [
            dashboard,
            _crumb('Events', 'event_list'),
            {'label': 'Event Details', 'url': detail_url} if detail_url else _crumb('Event Details'),
            _crumb('Edit Event'),
        ]
        back_url = detail_url or _safe_reverse('event_list')
        back_label = 'Back to Event'

    # Visitors create / edit
    elif url_name == 'visitor_create':
        trail = [dashboard, _crumb('Visitors', 'visitor_list'), _crumb('Add Visitor')]
        back_url = _safe_reverse('visitor_list')
        back_label = 'Back to Visitors'
    elif url_name == 'visitor_edit':
        trail = [dashboard, _crumb('Visitors', 'visitor_list'), _crumb('Edit Visitor')]
        back_url = _safe_reverse('visitor_list')
        back_label = 'Back to Visitors'

    if not trail:
        return {'bmc_nav': None}

    return {
        'bmc_nav': {
            'trail': trail,
            'back_url': back_url,
            'back_label': back_label,
        }
    }
