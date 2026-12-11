from django.test import TestCase

# Create your tests here.
from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from .models import Organization, OrganizationMembership


class OrganizationIsolationTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user('alice', password='test-pass-123')
        self.user_b = User.objects.create_user('bob', password='test-pass-123')
        self.org_a = Organization.objects.create(name='Alpha Group', slug='alpha-group', created_by=self.user_a)
        self.org_b = Organization.objects.create(name='Beta Group', slug='beta-group', created_by=self.user_b)
        OrganizationMembership.objects.create(organization=self.org_a, user=self.user_a, role='admin')

    def test_user_cannot_access_unrelated_organization(self):
        self.client.login(username='alice', password='test-pass-123')
        response = self.client.get(reverse('organization_detail', args=[self.org_b.pk]))
        self.assertEqual(response.status_code, 403)

    def test_organization_member_can_access_owned_record(self):
        self.client.login(username='alice', password='test-pass-123')
        response = self.client.get(reverse('organization_detail', args=[self.org_a.pk]))
        self.assertEqual(response.status_code, 200)

    def test_admin_page_requires_authorization(self):
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 302)
