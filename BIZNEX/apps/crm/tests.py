from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.organizations.models import Organization, OrganizationMembership
from .models import Lead


class LeadSecurityAndWorkflowTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('crm_admin', password='Password123!')
        self.owner = User.objects.create_user('crm_owner', password='Password123!')
        self.peer = User.objects.create_user('crm_peer', password='Password123!')
        self.outsider = User.objects.create_user('crm_outsider', password='Password123!')

        self.org = Organization.objects.create(name='Alpha Chapter', slug='alpha-crm', created_by=self.admin)
        self.other_org = Organization.objects.create(name='Beta Chapter', slug='beta-crm', created_by=self.outsider)

        OrganizationMembership.objects.create(organization=self.org, user=self.admin, role='admin', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.owner, role='employee', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.peer, role='employee', is_active=True)
        OrganizationMembership.objects.create(organization=self.other_org, user=self.outsider, role='admin', is_active=True)

        self.lead = Lead.objects.create(
            organization=self.org,
            owner=self.owner,
            name='Apex Logistics Retainer',
            value='42000.00',
            status='qualified',
        )

    def test_lead_detail_isolates_unrelated_member_and_allows_admin(self):
        detail_url = reverse('lead_detail', args=[self.lead.pk])

        self.client.force_login(self.peer)
        self.assertEqual(self.client.get(detail_url).status_code, 403)

        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(detail_url).status_code, 200)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(detail_url).status_code, 200)

    def test_cannot_assign_lead_to_outsider(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('lead_create'),
            {
                'organization': self.org.pk,
                'assigned_to': self.outsider.pk,
                'name': 'Cross-org Lead Attempt',
                'value': '1000',
                'status': 'new',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Lead.objects.filter(name='Cross-org Lead Attempt').exists())

    def test_lead_edit_and_delete_permissions(self):
        edit_url = reverse('lead_edit', args=[self.lead.pk])
        delete_url = reverse('lead_delete', args=[self.lead.pk])

        self.client.force_login(self.peer)
        self.assertEqual(self.client.get(edit_url).status_code, 403)
        self.assertEqual(self.client.post(delete_url).status_code, 403)

        self.client.force_login(self.owner)
        resp = self.client.post(edit_url, {
            'organization': self.org.pk,
            'name': 'Apex Retainer Renewed',
            'company': 'Apex Logistics',
            'value': '55000.00',
            'status': 'won',
        })
        self.assertEqual(resp.status_code, 302)
        self.lead.refresh_from_db()
        self.assertEqual(self.lead.name, 'Apex Retainer Renewed')
        self.assertEqual(self.lead.status, 'won')

        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(delete_url).status_code, 302)
        self.assertFalse(Lead.objects.filter(pk=self.lead.pk).exists())
