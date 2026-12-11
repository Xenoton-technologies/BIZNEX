from .services import AIActionService


class ActionRegistry:
    def __init__(self, user):
        self.service = AIActionService(user)

    def execute(self, action, params=None):
        params = params or {}
        handlers = {
            'search_members': self.service.search_members,
            'search_organizations': self.service.search_organizations,
            'check_member_availability': self.service.check_member_availability,
            'find_matching_businesses': self.service.find_matching_businesses,
            'recommend_referral_recipients': self.service.recommend_referral_recipients,
            'create_referral_draft': self.service.create_referral_draft,
            'submit_referral': self.service.submit_referral,
            'search_meetings': self.service.search_meetings,
            'find_common_meeting_slots': self.service.find_common_meeting_slots,
            'create_meeting': self.service.create_meeting,
            'reschedule_meeting': self.service.reschedule_meeting,
            'cancel_meeting': self.service.cancel_meeting,
            'get_referral_statistics': self.service.get_referral_statistics,
        }
        if action not in handlers:
            raise ValueError('Unsupported AI action.')
        return handlers[action](**params)