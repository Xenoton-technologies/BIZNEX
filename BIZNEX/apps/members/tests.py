from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.members.models import MemberProfile
from apps.organizations.models import Organization, OrganizationMembership


class MemberEditFlowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_user(username='org-admin', password='pass')
        self.member_user = user_model.objects.create_user(username='new-member', password='pass')
        self.organization = Organization.objects.create(
            name='Main Organization',
            slug='main-organization',
            created_by=self.admin,
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.admin,
            role='admin',
        )
        self.client.login(username='org-admin', password='pass')

    def test_new_member_details_page_links_to_edit_form(self):
        response = self.client.post(
            reverse('member_create'),
            {
                'user': self.member_user.pk,
                'organization': self.organization.pk,
                'business_name': 'New Business',
                'designation': 'Owner',
                'industry': '',
                'skills': '',
                'status': 'active',
            },
            follow=True,
        )

        member = MemberProfile.objects.get(user=self.member_user, organization=self.organization)
        edit_url = reverse('member_edit', args=[member.pk])
        self.assertContains(response, 'Edit member')
        self.assertContains(response, edit_url)

        edit_response = self.client.get(edit_url)
        self.assertContains(edit_response, 'Edit member')
        self.assertContains(edit_response, 'New Business')

        update_response = self.client.post(
            edit_url,
            {
                'user': self.member_user.pk,
                'organization': self.organization.pk,
                'business_name': 'Updated Business',
                'designation': 'Founder',
                'industry': '',
                'skills': 'Consulting',
                'status': 'active',
            },
            follow=True,
        )
        member.refresh_from_db()
        self.assertContains(update_response, 'Updated Business')
        self.assertEqual(member.business_name, 'Updated Business')
