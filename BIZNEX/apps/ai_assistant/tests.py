import os
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.members.models import MemberProfile, MemberAvailability
from apps.meetings.models import Meeting
from apps.organizations.models import Organization, OrganizationMembership, BusinessCategory
from apps.referrals.models import Referral
from .models import AIConversation, AIMessage
from .services import AIActionService


class AIAssistantTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('owner', password='password', first_name='Owner')
        self.other = User.objects.create_user('other', password='password', first_name='Other')
        self.category = BusinessCategory.objects.create(name='Digital Marketing')
        self.org = Organization.objects.create(name='Main Org', slug='main-org', created_by=self.user)
        self.other_org = Organization.objects.create(name='Partner Org', slug='partner-org', created_by=self.other)
        OrganizationMembership.objects.create(organization=self.org, user=self.user, role='owner', is_active=True)
        OrganizationMembership.objects.create(organization=self.other_org, user=self.other, role='owner', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.other, role='owner', is_active=True)
        self.member = MemberProfile.objects.create(
            user=self.other, organization=self.org, business_name='Pixel Partners',
            industry=self.category, skills='SEO, social media', status='active',
        )
        self.service = AIActionService(self.user)
        self.client.login(username='owner', password='password')

    def test_conversation_and_message_creation(self):
        response = self.client.post(reverse('ai_send_message'), {'message': 'Show pending referrals.'})
        self.assertEqual(response.status_code, 200)
        conversation = AIConversation.objects.get(owner=self.user)
        self.assertTrue(AIMessage.objects.filter(conversation=conversation, role='user').exists())

    def test_member_search_uses_real_database_profile(self):
        result = self.service.search_members(category='digital marketing')
        self.assertEqual(result['count'], 1)
        self.assertEqual(result['members'][0]['business_name'], 'Pixel Partners')

    def test_availability_is_not_updated_without_explicit_record(self):
        result = self.service.check_member_availability(member_ids=[self.member.pk])
        self.assertEqual(result['members'][0]['availability']['status'], 'not_updated')

    def test_explicit_availability_status(self):
        MemberAvailability.objects.create(
            member=self.member, date=timezone.localdate(),
            start_time=timezone.datetime.strptime('10:00', '%H:%M').time(),
            end_time=timezone.datetime.strptime('12:00', '%H:%M').time(),
            status='available',
        )
        result = self.service.check_member_availability(member_ids=[self.member.pk])
        self.assertEqual(result['members'][0]['availability']['status'], 'available')

    def test_referral_draft_requires_confirmation_and_submission_saves_record(self):
        draft = self.service.create_referral_draft(
            recipient_id=self.other.pk, title='Website lead',
            description='Customer needs a website', organization_id=self.org.pk,
        )
        self.assertTrue(draft['requires_confirmation'])
        with self.assertRaises(ValidationError):
            self.service.submit_referral(
                recipient_id=self.other.pk, title='Website lead',
                description='Customer needs a website', organization_id=self.org.pk,
                confirmed=False,
            )
        result = self.service.submit_referral(
            recipient_id=self.other.pk, title='Website lead',
            description='Customer needs a website', organization_id=self.org.pk,
            confirmed=True,
        )
        self.assertTrue(Referral.objects.filter(pk=result['referral_id']).exists())

    def test_meeting_creation_confirmed_and_conflict_prevented(self):
        Meeting.objects.create(
            organization=self.org, title='Existing meeting',
            date=timezone.localdate() + timedelta(days=1),
            time=timezone.datetime.strptime('10:00', '%H:%M').time(),
            end_time=timezone.datetime.strptime('11:00', '%H:%M').time(),
            status='scheduled', created_by=self.other,
        ).participants.add(self.other)
        with self.assertRaises(ValidationError):
            self.service.create_meeting(
                title='Conflicting meeting',
                date=(timezone.localdate() + timedelta(days=1)).isoformat(),
                start_time='10:30', end_time='11:30',
                participant_ids=[self.other.pk], organization_id=self.org.pk,
                confirmed=True,
            )

    def test_cancel_requires_confirmation(self):
        meeting = Meeting.objects.create(
            organization=self.org, title='Planning',
            date=timezone.localdate() + timedelta(days=1),
            time=timezone.datetime.strptime('14:00', '%H:%M').time(),
            created_by=self.user,
        )
        with self.assertRaises(ValidationError):
            self.service.cancel_meeting(meeting_id=meeting.pk, confirmed=False)

    def test_missing_api_key_returns_configuration_message(self):
        with override_settings(AI_ENABLED=True, AI_DEMO_MODE=False, AI_API_KEY='', AI_MODEL=''):
            response = self.client.post(reverse('ai_send_message'), {'message': 'What is a good networking strategy?'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('not configured', response.json()['message'])

    def test_user_cannot_access_unrelated_organization(self):
        with self.assertRaises(Exception):
            AIActionService(self.user).search_members(organization_id=self.other_org.pk)

    def test_members_and_calendar_routes_load(self):
        self.assertEqual(self.client.get(reverse('member_list')).status_code, 200)
        self.assertContains(self.client.get(reverse('member_list')), 'Member directory')
        self.assertEqual(self.client.get(reverse('meeting_calendar')).status_code, 200)

    def test_missing_sidebar_pages_load(self):
        for name in ('business_directory', 'visitor_list', 'reports', 'settings'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)