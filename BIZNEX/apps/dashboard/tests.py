from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.crm.models import Lead
from apps.events.models import Event, Visitor
from apps.meetings.models import Meeting
from apps.members.models import LearningCredit, MemberProfile
from apps.organizations.models import BusinessCategory, BusinessProfile, Organization, OrganizationMembership
from apps.referrals.models import ClosedBusinessRecord, Referral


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


class DashboardPerformanceTests(TestCase):
    def setUp(self):
        self.super_admin = User.objects.create_user(
            username='dash_super',
            email='super@biznex.test',
            first_name='Super',
            last_name='Admin',
            password='SecurePass123!',
            is_superuser=True,
            is_staff=True,
        )
        self.super_admin.profile.role = 'super_admin'
        self.super_admin.profile.save(update_fields=['role'])

        self.org_admin = User.objects.create_user(
            username='dash_org_admin',
            email='orgadmin@biznex.test',
            first_name='Priya',
            last_name='Admin',
            password='SecurePass123!',
        )
        self.org_admin.profile.role = 'organization_admin'
        self.org_admin.profile.save(update_fields=['role'])

        self.member = User.objects.create_user(
            username='dash_member',
            email='member@biznex.test',
            first_name='Ramesh',
            last_name='Member',
            password='SecurePass123!',
        )
        self.member.profile.role = 'business_owner'
        self.member.profile.phone = '555-0199'
        self.member.profile.city = 'Chennai'
        self.member.profile.bio = 'B2B Technology Partner'
        self.member.profile.save()

        self.other_user = User.objects.create_user(
            username='dash_other',
            email='other@biznex.test',
            first_name='Other',
            last_name='User',
            password='SecurePass123!',
        )

        self.category = BusinessCategory.objects.create(name='Technology')
        self.org_a = Organization.objects.create(
            name='Alpha Business Chapter',
            slug='alpha-chapter',
            industry=self.category,
            created_by=self.super_admin,
        )
        self.org_b = Organization.objects.create(
            name='Beta Business Chapter',
            slug='beta-chapter',
            industry=self.category,
            created_by=self.super_admin,
        )

        OrganizationMembership.objects.create(organization=self.org_a, user=self.org_admin, role='admin', is_active=True)
        OrganizationMembership.objects.create(organization=self.org_a, user=self.member, role='owner', is_active=True)
        OrganizationMembership.objects.create(organization=self.org_b, user=self.other_user, role='admin', is_active=True)

        MemberProfile.objects.create(
            user=self.member,
            organization=self.org_a,
            business_name='Ramesh Tech',
            designation='Founder',
            industry=self.category,
            skills='Django, Analytics',
            status='active',
        )
        BusinessProfile.objects.create(
            organization=self.org_a,
            owner=self.member,
            name='Ramesh Tech',
            category=self.category,
            website='https://rameshtech.example',
        )

    def test_period_filters_6m_12m_lifetime_and_chart_series(self):
        today = timezone.localdate()
        tz = timezone.get_current_timezone()

        # Recent referral (current month)
        ref_recent = Referral.objects.create(
            organization=self.org_a,
            sender=self.member,
            recipient=self.org_admin,
            title='Recent Referral',
            description='Current period referral',
            status='converted',
        )
        # 8-month-old referral (excluded from 6m, included in 12m & lifetime)
        ref_8m = Referral.objects.create(
            organization=self.org_a,
            sender=self.member,
            recipient=self.org_admin,
            title='Eight Month Referral',
            description='Within 12m',
            status='pending',
        )
        dt_8m = timezone.make_aware(datetime.combine(today - timedelta(days=240), time(10, 0)), tz)
        Referral.objects.filter(pk=ref_8m.pk).update(created_at=dt_8m)

        # 18-month-old referral (excluded from 6m & 12m, included in lifetime)
        ref_18m = Referral.objects.create(
            organization=self.org_a,
            sender=self.member,
            recipient=self.org_admin,
            title='Old Lifetime Referral',
            description='Lifetime only',
            status='new',
        )
        dt_18m = timezone.make_aware(datetime.combine(today - timedelta(days=540), time(10, 0)), tz)
        Referral.objects.filter(pk=ref_18m.pk).update(created_at=dt_18m)

        # Won lead in current month for member
        Lead.objects.create(
            organization=self.org_a,
            owner=self.member,
            name='Won Deal A',
            value=Decimal('50000.00'),
            status='won',
        )
        # Other organization record must remain isolated
        Lead.objects.create(
            organization=self.org_b,
            owner=self.other_user,
            name='Beta Secret Deal',
            value=Decimal('999999.00'),
            status='won',
        )

        self.client.force_login(self.member)

        resp_6m = self.client.get(reverse('dashboard_stats'), {'period': '6m'}).json()
        self.assertTrue(resp_6m['success'])
        self.assertEqual(resp_6m['period'], '6m')
        self.assertEqual(len(resp_6m['chart']['labels']), 6)
        self.assertEqual(resp_6m['metrics']['referrals_given'], 1)
        self.assertEqual(resp_6m['metrics']['revenue_received'], 50000.0)
        self.assertEqual(sum(resp_6m['chart']['series']['referrals_given']), 1)

        resp_12m = self.client.get(reverse('dashboard_stats'), {'period': '12m'}).json()
        self.assertEqual(resp_12m['period'], '12m')
        self.assertEqual(len(resp_12m['chart']['labels']), 12)
        self.assertEqual(resp_12m['metrics']['referrals_given'], 2)
        self.assertEqual(sum(resp_12m['chart']['series']['referrals_given']), 2)

        resp_life = self.client.get(reverse('dashboard_stats'), {'period': 'lifetime'}).json()
        self.assertEqual(resp_life['period'], 'lifetime')
        self.assertEqual(resp_life['metrics']['referrals_given'], 3)
        self.assertEqual(sum(resp_life['chart']['series']['referrals_given']), 3)
        self.assertGreaterEqual(len(resp_life['chart']['labels']), 12)

    def test_profile_optimization_and_empty_state(self):
        # Test real partial completion for self.member (missing only avatar = 9/10 = 90%)
        self.client.force_login(self.member)
        resp_member = self.client.get(reverse('dashboard'))
        self.assertEqual(resp_member.status_code, 200)
        self.assertContains(resp_member, '90%')
        self.assertContains(resp_member, 'Profile photo')
        self.assertContains(resp_member, reverse('profile'))
        self.assertContains(resp_member, 'data-kpi="tyfcb_given"')
        self.assertContains(resp_member, 'data-kpi="ceus_total"')

        # Test currency_code + approved ClosedBusinessRecord (TYFCB) + LearningCredit (CEUs)
        self.org_a.currency_code = 'INR'
        self.org_a.save(update_fields=['currency_code'])
        ClosedBusinessRecord.objects.create(
            organization=self.org_a,
            recorded_by=self.member,
            beneficiary=self.org_admin,
            amount=Decimal('25000.00'),
            currency='INR',
            status='approved',
            approved_by=self.org_admin,
            closed_date=timezone.localdate(),
        )
        ClosedBusinessRecord.objects.create(
            organization=self.org_a,
            recorded_by=self.member,
            beneficiary=self.org_admin,
            amount=Decimal('99000.00'),
            currency='INR',
            status='pending',
            closed_date=timezone.localdate(),
        )
        member_profile = MemberProfile.objects.get(user=self.member, organization=self.org_a)
        LearningCredit.objects.create(
            organization=self.org_a,
            member=member_profile,
            title='Leadership Workshop',
            credits=Decimal('4.50'),
            activity_date=timezone.localdate(),
            status='approved',
            approved_by=self.org_admin,
        )
        stats_json = self.client.get(reverse('dashboard_stats'), {'period': '6m'}).json()
        self.assertEqual(stats_json['metrics']['currency_code'], 'INR')
        self.assertEqual(stats_json['metrics']['tyfcb_given'], 25000.0)
        self.assertEqual(stats_json['metrics']['ceus_total'], 4.5)
        self.assertTrue(stats_json['metrics']['tyfcb_supported'])
        self.assertTrue(stats_json['metrics']['ceus_supported'])

        # Test empty state for user with zero organizations/records
        self.client.force_login(self.other_user)
        OrganizationMembership.objects.filter(user=self.other_user).delete()
        resp_empty = self.client.get(reverse('dashboard'))
        self.assertContains(resp_empty, 'No performance records in this period')
        self.assertContains(resp_empty, 'No upcoming meetings or events')

    def test_upcoming_meetings_and_events_excludes_cancelled_and_limits_five(self):
        today = timezone.localdate()
        # Cancelled meeting must be excluded
        Meeting.objects.create(
            organization=self.org_a,
            title='Cancelled Sync',
            date=today + timedelta(days=1),
            time=time(9, 0),
            status='cancelled',
            created_by=self.member,
        )
        # Past meeting must be excluded
        Meeting.objects.create(
            organization=self.org_a,
            title='Past Sync',
            date=today - timedelta(days=2),
            time=time(9, 0),
            status='completed',
            created_by=self.member,
        )
        # Create 4 upcoming meetings + 3 upcoming events = 7 active -> capped at 5 nearest
        for idx in range(1, 5):
            Meeting.objects.create(
                organization=self.org_a,
                title=f'Upcoming Meeting {idx}',
                date=today + timedelta(days=idx * 2),
                time=time(10, 0),
                status='scheduled',
                created_by=self.member,
            )
        for idx in range(1, 4):
            Event.objects.create(
                organization=self.org_a,
                title=f'Upcoming Event {idx}',
                date=today + timedelta(days=idx * 2 - 1),
                time=time(18, 0),
                created_by=self.org_admin,
            )
        # Isolated Org B event must NOT appear for org_a member
        Event.objects.create(
            organization=self.org_b,
            title='Beta Isolated Event',
            date=today + timedelta(days=1),
            time=time(8, 0),
            created_by=self.other_user,
        )

        self.client.force_login(self.member)
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(len(response.context['upcoming_items']), 5)
        self.assertNotContains(response, 'Cancelled Sync')
        self.assertNotContains(response, 'Past Sync')
        self.assertNotContains(response, 'Beta Isolated Event')
        self.assertContains(response, 'Upcoming Event 1')

    def test_role_based_scoping_between_member_org_admin_and_super_admin(self):
        # Referral inside Org A between org_admin and other_user (member is NOT involved)
        OrganizationMembership.objects.create(organization=self.org_a, user=self.other_user, role='employee', is_active=True)
        Referral.objects.create(
            organization=self.org_a,
            sender=self.org_admin,
            recipient=self.other_user,
            title='Admin to Employee Referral',
            description='Org A internal',
        )
        # Referral in Org B
        Referral.objects.create(
            organization=self.org_b,
            sender=self.other_user,
            recipient=self.other_user,
            title='Org B Referral',
            description='Org B internal',
        )
        event_a = Event.objects.create(
            organization=self.org_a,
            title='Alpha Summit',
            date=timezone.localdate() + timedelta(days=3),
            time=time(15, 0),
            created_by=self.org_admin,
        )
        Visitor.objects.create(event=event_a, name='Guest One')

        # Member only sees their own referral count (0), but sees Org A's visitors (1)
        self.client.force_login(self.member)
        member_data = self.client.get(reverse('dashboard_stats')).json()
        self.assertEqual(member_data['metrics']['referrals_given'], 0)
        self.assertEqual(member_data['metrics']['visitors'], 1)

        # Org Admin sees Org A's referral (1), NOT Org B's referral
        self.client.force_login(self.org_admin)
        admin_data = self.client.get(reverse('dashboard_stats')).json()
        self.assertEqual(admin_data['role'], 'organization_admin')
        self.assertEqual(admin_data['metrics']['referrals_given'], 1)

        # Super Admin sees both Org A and Org B referrals (2)
        self.client.force_login(self.super_admin)
        super_data = self.client.get(reverse('dashboard_stats')).json()
        self.assertEqual(super_data['role'], 'super_admin')
        self.assertEqual(super_data['metrics']['referrals_given'], 2)

    def test_smart_features_matching_copilot_coach_planner_notes_and_onboarding(self):
        # Enrich org_admin's member profile with ICP and skills in Org A
        MemberProfile.objects.update_or_create(
            user=self.org_admin,
            organization=self.org_a,
            defaults={
                'business_name': 'Alpha Cloud Audit',
                'skills': 'GST compliance cloud security',
                'services': 'Cloud & Tax Advisory',
                'ideal_customer_profile': 'SaaS exporters in Madurai',
                'service_areas': 'Madurai',
                'status': 'active',
            },
        )
        Referral.objects.create(
            organization=self.org_a,
            sender=self.member,
            recipient=self.org_admin,
            title='Pending Compliance Lead',
            description='Follow up needed.',
            status='pending',
        )

        self.client.force_login(self.member)
        match_resp = self.client.get(reverse('smart_matching'), {'q': 'cloud', 'location': 'Madurai'})
        self.assertEqual(match_resp.status_code, 200)
        self.assertContains(match_resp, 'Alpha Cloud Audit')

        copilot_resp = self.client.get(reverse('followup_copilot'))
        self.assertEqual(copilot_resp.status_code, 200)
        self.assertContains(copilot_resp, 'Pending Compliance Lead')

        coach_resp = self.client.get(reverse('weekly_coach'))
        self.assertEqual(coach_resp.status_code, 200)
        self.assertContains(coach_resp, 'Weekly Networking Rhythm')

        planner_resp = self.client.get(reverse('one_to_one_planner'))
        self.assertEqual(planner_resp.status_code, 200)
        self.assertContains(planner_resp, 'Alpha Cloud Audit')

        notes_resp = self.client.post(reverse('ai_meeting_notes'), {
            'notes': 'Met about Q3 ERP rollout.\nAction: Send proposal deck tomorrow\nFollow up on Friday',
        })
        self.assertEqual(notes_resp.status_code, 200)
        self.assertContains(notes_resp, 'Send proposal deck tomorrow')

        dismiss_resp = self.client.post(reverse('dismiss_onboarding'))
        self.assertEqual(dismiss_resp.status_code, 302)
        self.member.profile.refresh_from_db()
        self.assertTrue(self.member.profile.onboarding_dismissed)
