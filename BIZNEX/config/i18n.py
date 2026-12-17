"""Centralized i18n dictionary and locale formatting helpers for BMC (English & Tamil)."""

TRANSLATIONS = {
    'en': {
        'dashboard': 'Dashboard',
        'network': 'NETWORK',
        'operations': 'OPERATIONS',
        'reports': 'REPORTS',
        'organizations': 'Organizations',
        'members': 'Members',
        'business_directory': 'Business Directory',
        'referrals': 'Referrals',
        'closed_business': 'Closed Business (TYFCB)',
        'learning_credits': 'Learning Credits (CEUs)',
        'calendar': 'Calendar',
        'meetings': 'Meetings',
        'tasks': 'Tasks & Reminders',
        'crm_leads': 'CRM & Leads',
        'events': 'Events',
        'visitors': 'Visitors',
        'visitor_pipeline': 'Visitor Pipeline',
        'ai_assistant': 'AI Assistant',
        'notifications': 'Notifications',
        'settings': 'Settings',
        'logout': 'Logout',
        'create_referral': 'Create referral',
        'record_1to1': 'Record 1-to-1',
        'submit_tyfcb': 'Submit TYFCB',
        'submit_ceu': 'Submit CEU',
        'invite_visitor': 'Invite visitor',
        'search_members': 'Search members',
        'view_reports': 'View reports',
        'palms_reports': 'PALMS Reports',
        'chapter_health': 'Chapter Health',
        'admin_config': 'Admin Console',
        'smart_matching': 'Referral Matching',
        'followup_copilot': 'Follow-up Copilot',
        'weekly_coach': 'Weekly Action Coach',
        'one_to_one_planner': '1-to-1 Planner',
        'analytics': 'Advanced Analytics',
        'language_label': 'Language',
        'welcome': 'Hello',
        'required_field_error': 'This field is required.',
    },
    'ta': {
        'dashboard': 'முகப்பு பலகை',
        'network': 'வலையமைப்பு',
        'operations': 'செயல்பாடுகள்',
        'reports': 'அறிக்கைகள்',
        'organizations': 'அமைப்புகள்',
        'members': 'உறுப்பினர்கள்',
        'business_directory': 'வணிக அடைவு',
        'referrals': 'பரிந்துரைகள்',
        'closed_business': 'நிறைவு வணிகம் (TYFCB)',
        'learning_credits': 'கற்றல் மதிப்பெண்கள் (CEU)',
        'calendar': 'நாட்காட்டி',
        'meetings': 'கூட்டங்கள்',
        'tasks': 'பணிகள் & நினைவூட்டல்கள்',
        'crm_leads': 'வாடிக்கையாளர் (CRM)',
        'events': 'நிகழ்வுகள்',
        'visitors': 'பார்வையாளர்கள்',
        'visitor_pipeline': 'பார்வையாளர் நிலை',
        'ai_assistant': 'AI உதவியாளர்',
        'notifications': 'அறிவிப்புகள்',
        'settings': 'அமைப்புகள்',
        'logout': 'வெளியேறு',
        'create_referral': 'பரிந்துரை உருவாக்கு',
        'record_1to1': '1-க்கு-1 சந்திப்பு',
        'submit_tyfcb': 'TYFCB சமர்ப்பி',
        'submit_ceu': 'CEU சமர்ப்பி',
        'invite_visitor': 'பார்வையாளரை அழை',
        'search_members': 'உறுப்பினர்களை தேடு',
        'view_reports': 'அறிக்கைகள் பார்',
        'palms_reports': 'PALMS அறிக்கை',
        'chapter_health': 'அத்தியாய ஆரோக்கியம்',
        'admin_config': 'நிர்வாக அமைப்பு',
        'smart_matching': 'பரிந்துரை பொருத்தம்',
        'followup_copilot': 'பின்தொடர் உதவியாளர்',
        'weekly_coach': 'வாராந்திர வழிகாட்டி',
        'one_to_one_planner': '1-க்கு-1 திட்டமிடல்',
        'analytics': 'மேம்பட்ட பகுப்பாய்வு',
        'language_label': 'மொழி',
        'welcome': 'வணக்கம்',
        'required_field_error': 'இந்தப் புலம் அவசியம்.',
    },
}


def get_request_language(request):
    """Resolve signed-in profile language, cookie/session override, or English default."""
    if getattr(request, 'user', None) and request.user.is_authenticated:
        lang = getattr(getattr(request.user, 'profile', None), 'language', '')
        if lang in TRANSLATIONS:
            return lang
    cookie_lang = request.COOKIES.get('bmc_lang', '')
    if cookie_lang in TRANSLATIONS:
        return cookie_lang
    return 'en'


def i18n_context(request):
    """Expose translation strings and current language code cleanly without altering API keys."""
    lang = get_request_language(request)
    return {
        'current_lang': lang,
        'supported_languages': [('en', 'English'), ('ta', 'தமிழ் (Tamil)')],
        't': TRANSLATIONS[lang],
    }
