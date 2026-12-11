from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class DashboardPresentationTests(TestCase):
    def test_dashboard_greets_user_and_has_no_refresh_control(self):
        user = User.objects.create_user(
            username='dashboarduser',
            first_name='Asha',
            password='SecurePass123!',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('dashboard'))

        self.assertContains(response, 'Hello, Asha')
        self.assertNotContains(response, 'Refresh')
        self.assertNotContains(response, 'dashboardRefresh')
