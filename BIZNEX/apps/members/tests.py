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

    def test_member_availability_and_learning_credit_workflows(self):
        from datetime import date, time
        from decimal import Decimal
        from apps.members.models import LearningCredit, MemberAvailability

        member = MemberProfile.objects.create(
            user=self.member_user,
            organization=self.organization,
            business_name='Alpha Studio',
            status='active',
        )
        OrganizationMembership.objects.create(
            organization=self.organization,
            user=self.member_user,
            role='employee',
            is_active=True,
        )

        # Peer cannot edit another member's profile
        peer = get_user_model().objects.create_user(username='other-peer', password='pass')
        OrganizationMembership.objects.create(organization=self.organization, user=peer, role='employee', is_active=True)
        self.client.force_login(peer)
        self.assertEqual(self.client.get(reverse('member_edit', args=[member.pk])).status_code, 403)

        # Member creates availability slot and submits CEU learning credit
        self.client.force_login(self.member_user)
        avail_resp = self.client.post(
            reverse('member_availability'),
            {
                'member': member.pk,
                'date': date.today().isoformat(),
                'start_time': '09:00',
                'end_time': '11:00',
                'status': 'available',
                'timezone': 'Asia/Kolkata',
                'notes': 'Open for 1-to-1s',
            },
            follow=True,
        )
        self.assertEqual(avail_resp.status_code, 200)
        self.assertTrue(MemberAvailability.objects.filter(member=member, status='available').exists())

        ceu_resp = self.client.post(
            reverse('learning_credit_list'),
            {
                'organization': self.organization.pk,
                'member': member.pk,
                'title': 'BMC Power Referral Mastery',
                'credits': '2.50',
                'activity_date': date.today().isoformat(),
                'notes': 'Completed live session',
            },
            follow=True,
        )
        self.assertEqual(ceu_resp.status_code, 200)
        credit = LearningCredit.objects.get(member=member, title='BMC Power Referral Mastery')
        self.assertEqual(credit.status, 'pending')

        # Member cannot approve own CEU credit; org admin can approve
        self.assertEqual(
            self.client.post(reverse('learning_credit_review', args=[credit.pk, 'approve'])).status_code,
            403,
        )
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.post(reverse('learning_credit_review', args=[credit.pk, 'approve'])).status_code,
            302,
        )
        credit.refresh_from_db()
        self.assertEqual(credit.status, 'approved')
        self.assertEqual(credit.credits, Decimal('2.50'))

        # Availability edit + delete + Member Showcase F10 + soft deactivate
        slot = MemberAvailability.objects.get(member=member)
        self.client.force_login(self.member_user)
        self.assertEqual(
            self.client.post(reverse('availability_edit', args=[slot.pk]), {
                'member': member.pk,
                'date': date.today().isoformat(),
                'start_time': '14:00',
                'end_time': '15:00',
                'status': 'busy',
                'timezone': 'Asia/Kolkata',
                'notes': 'Client call',
            }).status_code,
            302,
        )
        slot.refresh_from_db()
        self.assertEqual(slot.status, 'busy')

        member.is_public_showcase = True
        member.ideal_customer_profile = 'Mid-size SaaS companies'
        member.save(update_fields=['is_public_showcase', 'ideal_customer_profile'])
        showcase_resp = self.client.get(reverse('member_showcase', args=[member.pk]))
        self.assertEqual(showcase_resp.status_code, 200)
        self.assertContains(showcase_resp, 'Mid-size SaaS companies')

        self.assertEqual(self.client.post(reverse('availability_delete', args=[slot.pk])).status_code, 302)
        self.assertFalse(MemberAvailability.objects.filter(pk=slot.pk).exists())

        # CEU return with reason + Member soft deactivation
        ceu2 = LearningCredit.objects.create(
            organization=self.organization,
            member=member,
            title='Podcast Summary',
            credits=Decimal('1.00'),
            activity_date=date.today(),
        )
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.post(reverse('learning_credit_review', args=[ceu2.pk, 'return']), {'reason': 'Add date confirmation'}).status_code,
            302,
        )
        ceu2.refresh_from_db()
        self.assertEqual(ceu2.status, 'returned')

        self.assertEqual(self.client.post(reverse('member_delete', args=[member.pk])).status_code, 302)
        member.refresh_from_db()
        self.assertEqual(member.status, 'inactive')
