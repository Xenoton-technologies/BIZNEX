"""Centralized BMC (Business Master Communion) product brand configuration."""

BRAND = {
    'code': 'BMC',
    'name': 'BMC',
    'full_name': 'Business Master Communion',
    'title': 'BMC – Business Master Communion',
    'tagline': 'Unified Business Networking Platform',
    'chapter_default': 'Madurai',
    'ai_name': 'BMC AI Assistant',
    'ai_short_name': 'BMC AI',
    'support_email': 'noreply@bmc.local',
    'copyright': '© 2026 BMC – Business Master Communion',
    'logo_static': 'img/bmc-logo-tight.png',
    'full_logo_static': 'img/bmc-logo.png',
    'mark_static': 'img/bmc-mark.png',
    'favicon_static': 'img/bmc-favicon.png',
    'colors': {
        'primary': '#064E2B',
        'primary_deep': '#163F13',
        'primary_hover': '#04381E',
        'primary_light': '#E9F5EE',
        'secondary': '#65A30D',
        'white': '#FFFFFF',
        'gold': '#D4A017',
    },
}


def brand_context(request):
    """Expose centralized BMC branding metadata to all Django templates."""
    return {'brand': BRAND}
