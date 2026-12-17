from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.organizations.models import Organization, OrganizationMembership
from .models import ClosedBusinessRecord, Referral


class ReferralAndClosedBusinessTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('ref_admin', password='Password123!')
        self.sender = User.objects.create_user('ref_sender', password='Password123!')
        self.recipient = User.objects.create_user('ref_recipient', password='Password123!')
        self.uninvolved = User.objects.create_user('ref_uninvolved', password='Password123!')
        self.outsider = User.objects.create_user('ref_outsider', password='Password123!')

        self.org = Organization.objects.create(name='Madurai Central', slug='madurai-central', created_by=self.admin)
        self.other_org = Organization.objects.create(name='Other Chapter', slug='other-chapter', created_by=self.outsider)

        OrganizationMembership.objects.create(organization=self.org, user=self.admin, role='admin', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.sender, role='employee', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.recipient, role='employee', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.uninvolved, role='employee', is_active=True)
        OrganizationMembership.objects.create(organization=self.other_org, user=self.outsider, role='admin', is_active=True)

        self.referral = Referral.objects.create(
            organization=self.org,
            sender=self.sender,
            recipient=self.recipient,
            title='Cloud Security Audit',
            description='Needs compliance consulting.',
        )

    def test_referral_detail_blocks_uninvolved_member_and_allows_org_admin(self):
        detail_url = reverse('referral_detail', args=[self.referral.pk])

        self.client.force_login(self.uninvolved)
        self.assertEqual(self.client.get(detail_url).status_code, 403)

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(detail_url).status_code, 404)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(detail_url).status_code, 200)

        self.client.force_login(self.recipient)
        self.assertEqual(self.client.get(detail_url).status_code, 200)

    def test_recipient_and_admin_approval_flow_for_closed_business(self):
        self.client.force_login(self.sender)
        resp = self.client.post(
            reverse('closed_business_list'),
            {
                'organization': self.org.pk,
                'referral': self.referral.pk,
                'beneficiary': self.recipient.pk,
                'amount': '15000.00',
                'currency': 'INR',
                'closed_date': timezone.localdate().isoformat(),
                'notes': 'Signed annual retainer.',
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        record = ClosedBusinessRecord.objects.get(referral=self.referral)
        self.assertEqual(record.status, 'pending')
        self.assertEqual(record.amount, Decimal('15000.00'))

        # Regular member cannot approve
        self.client.force_login(self.sender)
        forbid = self.client.post(reverse('closed_business_review', args=[record.pk, 'approve']))
        self.assertEqual(forbid.status_code, 403)

        # Chapter admin approves
        self.client.force_login(self.admin)
        approve = self.client.post(reverse('closed_business_review', args=[record.pk, 'approve']))
        self.assertEqual(approve.status_code, 302)
        record.refresh_from_db()
        self.assertEqual(record.status, 'approved')
        self.assertEqual(record.approved_by, self.admin)

    def test_referral_edit_soft_delete_followup_feedback_and_tyfcb_confidentiality(self):
        from .models import ReferralFeedback

        self.client.force_login(self.sender)
        edit_resp = self.client.post(reverse('referral_edit', args=[self.referral.pk]), {
            'organization': self.org.pk,
            'referral_scope': 'inside',
            'recipient': self.recipient.pk,
            'title': 'Updated Cloud Audit',
            'description': 'Expanded scope.',
            'priority': 'high',
            'status': 'pending',
        })
        self.assertEqual(edit_resp.status_code, 302)
        self.referral.refresh_from_db()
        self.assertEqual(self.referral.title, 'Updated Cloud Audit')

        # Follow-up creates a linked FollowUpTask when follow_up_date & note are given
        fu_resp = self.client.post(reverse('referral_followup', args=[self.referral.pk]), {
            'follow_up_date': (timezone.localdate() + timezone.timedelta(days=2)).isoformat(),
            'note': 'Called prospect; sending proposal tomorrow.',
        })
        self.assertEqual(fu_resp.status_code, 302)

        # F11 Private Referral Quality Feedback blocked for uninvolved member, allowed for recipient
        self.client.force_login(self.uninvolved)
        self.assertEqual(
            self.client.post(reverse('referral_feedback', args=[self.referral.pk]), {'contactability': '4'}).status_code,
            403,
        )
        self.client.force_login(self.recipient)
        fb_resp = self.client.post(reverse('referral_feedback', args=[self.referral.pk]), {
            'contactability': '5',
            'relevance': '4',
            'completeness': '5',
            'follow_up_quality': '4',
            'feedback_notes': 'Warm and ready buyer.',
        })
        self.assertEqual(fb_resp.status_code, 302)
        self.assertTrue(ReferralFeedback.objects.filter(referral=self.referral, author=self.recipient).exists())

        # TYFCB confidential record + return + finalize workflow
        self.client.force_login(self.sender)
        self.client.post(reverse('closed_business_list'), {
            'organization': self.org.pk,
            'referral': self.referral.pk,
            'beneficiary': self.recipient.pk,
            'amount': '45000.00',
            'currency': 'INR',
            'business_type': 'new',
            'classification': 'inside',
            'is_confidential': 'on',
            'closed_date': timezone.localdate().isoformat(),
        })
        cb = ClosedBusinessRecord.objects.get(referral=self.referral, amount=Decimal('45000.00'))
        self.assertTrue(cb.is_confidential)

        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.post(reverse('closed_business_review', args=[cb.pk, 'return']), {'reason': 'Attach invoice #'}).status_code,
            302,
        )
        cb.refresh_from_db()
        self.assertEqual(cb.status, 'returned')
        self.assertEqual(cb.review_reason, 'Attach invoice #')

        self.client.post(reverse('closed_business_review', args=[cb.pk, 'approve']))
        self.client.post(reverse('closed_business_review', args=[cb.pk, 'finalize']))
        cb.refresh_from_db()
        self.assertTrue(cb.is_finalized)

        # Soft-delete referral preserves DB auditability while removing from list
        self.client.force_login(self.sender)
        del_resp = self.client.post(reverse('referral_delete', args=[self.referral.pk]))
        self.assertEqual(del_resp.status_code, 302)
        self.referral.refresh_from_db()
        self.assertTrue(self.referral.is_deleted)
        self.assertNotContains(self.client.get(reverse('referral_list')), 'Updated Cloud Audit')
