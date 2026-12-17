from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied as APIPermissionDenied, ValidationError as APIValidationError
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle, UserRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.accounts.models import UserProfile
from apps.ai_assistant.models import AIActionLog, AIConversation, AIMessage, AIUsageLog
from apps.ai_assistant.views import _process_intent
from apps.crm.models import Lead
from apps.dashboard.services import build_dashboard_payload
from apps.dashboard.smart_services import (
    build_onboarding_journey,
    build_weekly_coach,
    recommend_referral_matches,
)
from apps.events.models import Event, Visitor
from apps.meetings.models import FollowUpTask, Meeting, MeetingAttendance
from apps.members.models import LearningCredit, MemberAvailability, MemberProfile
from apps.notifications.models import Notification
from apps.organizations.analytics_services import build_chapter_health, build_palms_summary
from apps.organizations.models import IdempotencyRecord, Organization, OrganizationMembership
from apps.organizations.utils import (
    accessible_organizations,
    get_chapter_settings,
    is_organization_manager,
    record_audit_log,
)
from apps.referrals.models import ClosedBusinessRecord, Referral, ReferralStatusHistory
from .serializers import (
    AIConversationSerializer,
    EventSerializer,
    LeadSerializer,
    MeetingSerializer,
    MemberProfileSerializer,
    NotificationSerializer,
    OrganizationSerializer,
    ProfileSerializer,
    ReferralSerializer,
    UserSummarySerializer,
    VisitorSerializer,
)


def _parse_int_param(value, field_name):
    if value is None or value == '':
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise APIValidationError({field_name: f'Enter a valid numeric {field_name}.'})


def _is_org_member(user, organization):
    return user.is_superuser or OrganizationMembership.objects.filter(
        user=user, organization=organization, is_active=True,
    ).exists()


def _can_manage_organization(user, organization):
    return user.is_superuser or OrganizationMembership.objects.filter(
        user=user, organization=organization, is_active=True,
        role__in=('admin', 'owner'),
    ).exists()


def _get_idempotency_key(request):
    header_val = request.headers.get('Idempotency-Key') or ''
    body_val = request.data.get('client_mutation_id') if hasattr(request, 'data') and isinstance(request.data, dict) else ''
    return str(header_val or body_val or '').strip()[:100]


def _check_idempotency(request, endpoint):
    key = _get_idempotency_key(request)
    if not key or not request.user.is_authenticated:
        return None
    record = IdempotencyRecord.objects.filter(user=request.user, key=key, endpoint=endpoint).first()
    if record:
        return Response(record.response_payload, status=record.status_code)
    return None


def _store_idempotency(request, endpoint, status_code, payload):
    key = _get_idempotency_key(request)
    if not key or not request.user.is_authenticated:
        return
    IdempotencyRecord.objects.get_or_create(
        user=request.user,
        key=key,
        endpoint=endpoint,
        defaults={'status_code': status_code, 'response_payload': payload},
    )


def _check_optimistic_version(request, instance):
    if not hasattr(request, 'data') or not isinstance(request.data, dict):
        return None
    raw_version = request.data.get('version')
    if raw_version in (None, ''):
        return None
    try:
        expected = int(raw_version)
    except (TypeError, ValueError):
        return Response({'version': ['Enter a valid numeric version.']}, status=status.HTTP_400_BAD_REQUEST)
    if expected != getattr(instance, 'version', 1):
        return Response(
            {'detail': 'Record version conflict. Refresh before saving.', 'current_version': instance.version},
            status=status.HTTP_409_CONFLICT,
        )
    return None


class LoginView(TokenObtainPairView):
    permission_classes = (AllowAny,)
    throttle_classes = (AnonRateThrottle, ScopedRateThrottle)
    throttle_scope = 'auth'


class PasswordResetAPIView(APIView):
    permission_classes = (AllowAny,)
    throttle_classes = (AnonRateThrottle, ScopedRateThrottle)
    throttle_scope = 'auth'

    def post(self, request):
        form = PasswordResetForm(data=request.data)
        if not form.is_valid():
            return Response(form.errors, status=status.HTTP_400_BAD_REQUEST)
        form.save(
            request=request._request,
            use_https=request.is_secure(),
            from_email=settings.DEFAULT_FROM_EMAIL,
            email_template_name='registration/password_reset_email.txt',
            subject_template_name='registration/password_reset_subject.txt',
        )
        return Response({
            'detail': 'If an account exists for that email, password reset instructions have been sent.',
        })


class LogoutAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        token = request.data.get('refresh')
        if not token:
            return Response({'detail': 'Refresh token is required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            refresh = RefreshToken(token)
        except TokenError:
            return Response({'detail': 'Refresh token is invalid or already revoked.'}, status=status.HTTP_400_BAD_REQUEST)
        if str(refresh.get('user_id')) != str(request.user.pk):
            raise APIPermissionDenied('You can only revoke your own refresh token.')
        refresh.blacklist()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProfileAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def _get_profile(self, user):
        try:
            return user.profile
        except UserProfile.DoesNotExist:
            profile, _ = UserProfile.objects.get_or_create(user=user)
            return profile

    def get(self, request):
        return Response(ProfileSerializer(self._get_profile(request.user)).data)

    def patch(self, request):
        serializer = ProfileSerializer(self._get_profile(request.user), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class UserViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = UserSummarySerializer

    def get_queryset(self):
        return User.objects.filter(pk=self.request.user.pk)


class OrganizationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = OrganizationSerializer
    search_fields = ('name', 'description', 'city', 'industry__name')
    ordering_fields = ('name', 'created_at')
    ordering = ('name',)

    def get_queryset(self):
        return accessible_organizations(self.request.user).select_related('industry')


class MemberViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    serializer_class = MemberProfileSerializer
    search_fields = ('user__first_name', 'user__last_name', 'business_name', 'skills')
    ordering_fields = ('created_at', 'business_name')
    ordering = ('business_name',)
    http_method_names = ('get', 'post', 'put', 'patch', 'head', 'options')

    def get_queryset(self):
        queryset = MemberProfile.objects.filter(
            organization__in=accessible_organizations(self.request.user),
        ).select_related('user', 'organization', 'industry')
        organization_id = _parse_int_param(self.request.query_params.get('organization'), 'organization')
        if organization_id is not None:
            queryset = queryset.filter(organization_id=organization_id)
        member_status = self.request.query_params.get('status')
        if member_status:
            queryset = queryset.filter(status=member_status)
        return queryset

    def perform_create(self, serializer):
        organization = serializer.validated_data['organization']
        if not _is_org_member(self.request.user, organization):
            raise APIPermissionDenied('You must be an active organization member to create a member profile.')
        extra = {'user': self.request.user}
        if not is_organization_manager(self.request.user, organization):
            extra['status'] = 'active'
        serializer.save(**extra)

    def perform_update(self, serializer):
        member = self.get_object()
        organization = serializer.validated_data.get('organization', member.organization)
        if member.user_id != self.request.user.pk and (
            not _can_manage_organization(self.request.user, member.organization)
            or not _can_manage_organization(self.request.user, organization)
        ):
            raise APIPermissionDenied('Only the profile owner or an organization admin can edit this member.')
        if member.user_id == self.request.user.pk and not _is_org_member(self.request.user, organization):
            raise APIPermissionDenied('You must be an active member of the selected organization.')
        if not is_organization_manager(self.request.user, organization) and 'status' in serializer.validated_data:
            serializer.validated_data['status'] = member.status
        serializer.save()


class BusinessDirectoryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = MemberProfileSerializer
    search_fields = ('user__first_name', 'user__last_name', 'business_name', 'skills', 'industry__name')
    ordering_fields = ('business_name', 'created_at')
    ordering = ('business_name',)

    def get_queryset(self):
        queryset = MemberProfile.objects.filter(
            organization__in=accessible_organizations(self.request.user),
            status='active',
        ).select_related('user', 'organization', 'industry')
        organization_id = _parse_int_param(self.request.query_params.get('organization'), 'organization')
        if organization_id is not None:
            queryset = queryset.filter(organization_id=organization_id)
        category_id = _parse_int_param(self.request.query_params.get('category'), 'category')
        if category_id is not None:
            queryset = queryset.filter(industry_id=category_id)
        return queryset


class ReferralViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    serializer_class = ReferralSerializer
    search_fields = ('title', 'description', 'contact_person')
    ordering_fields = ('created_at', 'referral_date', 'priority')
    ordering = ('-created_at',)
    http_method_names = ('get', 'post', 'put', 'patch', 'head', 'options')

    def get_queryset(self):
        queryset = Referral.objects.filter(
            organization__in=accessible_organizations(self.request.user),
            is_deleted=False,
        ).filter(
            Q(sender=self.request.user)
            | Q(recipient=self.request.user)
            | Q(assigned_member=self.request.user)
        ).select_related('organization', 'sender', 'recipient', 'assigned_member').prefetch_related('history')
        state = self.request.query_params.get('status')
        if state:
            queryset = queryset.filter(status=state)
        organization_id = _parse_int_param(self.request.query_params.get('organization'), 'organization')
        if organization_id is not None:
            queryset = queryset.filter(organization_id=organization_id)
        return queryset.distinct()

    def create(self, request, *args, **kwargs):
        cached = _check_idempotency(request, 'referrals:create')
        if cached is not None:
            return cached
        response = super().create(request, *args, **kwargs)
        if response.status_code in (200, 201):
            _store_idempotency(request, 'referrals:create', response.status_code, response.data)
        return response

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        conflict = _check_optimistic_version(request, instance)
        if conflict is not None:
            return conflict
        return super().update(request, *args, **kwargs)

    def perform_create(self, serializer):
        organization = serializer.validated_data['organization']
        if not _is_org_member(self.request.user, organization):
            raise APIPermissionDenied('You must be an active organization member to create a referral.')
        idem_key = _get_idempotency_key(self.request)
        with transaction.atomic():
            referral = serializer.save(sender=self.request.user, idempotency_key=idem_key)
            ReferralStatusHistory.objects.create(
                referral=referral, status=referral.status, changed_by=self.request.user,
            )
            Notification.objects.create(
                user=referral.recipient, title='New referral received',
                message=referral.title, link=f'/referrals/{referral.pk}/',
            )
            record_audit_log(
                organization,
                self.request.user,
                'Referral created via API',
                referral.title,
                model_name='Referral',
                object_id=referral.pk,
                new_value={'status': referral.status},
                source='api',
            )

    def perform_update(self, serializer):
        referral = self.get_object()
        if referral.sender_id != self.request.user.pk:
            raise APIPermissionDenied('Only the referral sender can edit referral details.')
        updated = serializer.save(version=referral.version + 1)
        record_audit_log(
            updated.organization,
            self.request.user,
            'Referral updated via API',
            updated.title,
            model_name='Referral',
            object_id=updated.pk,
            new_value={'version': updated.version},
            source='api',
        )

    @action(detail=True, methods=('post',))
    def status(self, request, pk=None):
        referral = self.get_object()
        new_status = request.data.get('status')
        if new_status not in dict(Referral.STATUS_CHOICES):
            return Response({'status': ['Choose a valid referral status.']}, status=status.HTTP_400_BAD_REQUEST)
        if request.user.pk not in (referral.sender_id, referral.recipient_id) and not request.user.is_superuser:
            raise APIPermissionDenied('Only the sender or recipient can update referral status.')
        note = request.data.get('note', '').strip()
        with transaction.atomic():
            referral.status = new_status
            referral.notes = note or referral.notes
            referral.save(update_fields=('status', 'notes', 'updated_at'))
            ReferralStatusHistory.objects.create(
                referral=referral, status=new_status, changed_by=request.user, note=note,
            )
            target = referral.sender if request.user.pk == referral.recipient_id else referral.recipient
            Notification.objects.create(
                user=target, title='Referral status updated',
                message=f'{referral.title}: {new_status}', link=f'/referrals/{referral.pk}/',
            )
        return Response(self.get_serializer(referral).data)


class MeetingViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    serializer_class = MeetingSerializer
    search_fields = ('title', 'location', 'notes')
    ordering_fields = ('date', 'time', 'created_at')
    ordering = ('date', 'time')
    http_method_names = ('get', 'post', 'put', 'patch', 'head', 'options')

    def get_queryset(self):
        queryset = Meeting.objects.filter(
            organization__in=accessible_organizations(self.request.user),
        ).filter(
            Q(created_by=self.request.user) | Q(participants=self.request.user),
        ).select_related('organization', 'created_by').prefetch_related('participants').distinct()
        organization_id = _parse_int_param(self.request.query_params.get('organization'), 'organization')
        if organization_id is not None:
            queryset = queryset.filter(organization_id=organization_id)
        meeting_status = self.request.query_params.get('status')
        if meeting_status:
            queryset = queryset.filter(status=meeting_status)
        date = self.request.query_params.get('date')
        start = self.request.query_params.get('start')
        end = self.request.query_params.get('end')
        try:
            if date:
                queryset = queryset.filter(date=datetime.strptime(date, '%Y-%m-%d').date())
            if start:
                queryset = queryset.filter(date__gte=datetime.strptime(start, '%Y-%m-%d').date())
            if end:
                queryset = queryset.filter(date__lte=datetime.strptime(end, '%Y-%m-%d').date())
        except ValueError:
            raise APIValidationError({'date': 'Use YYYY-MM-DD for date filters.'})
        return queryset

    def perform_create(self, serializer):
        organization = serializer.validated_data['organization']
        if not _is_org_member(self.request.user, organization):
            raise APIPermissionDenied('You must be an active organization member to schedule a meeting.')
        meeting = serializer.save(created_by=self.request.user)
        Notification.objects.bulk_create([
            Notification(
                user=participant, title='New Meeting Scheduled',
                message=f'{meeting.title} is scheduled for {meeting.date} at {meeting.time}',
                link='/meetings/',
            )
            for participant in meeting.participants.exclude(pk=self.request.user.pk)
        ])

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        conflict = _check_optimistic_version(request, instance)
        if conflict is not None:
            return conflict
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        meeting = self.get_object()
        organization = serializer.validated_data.get('organization', meeting.organization)
        if meeting.created_by_id == self.request.user.pk:
            if not _is_org_member(self.request.user, organization):
                raise APIPermissionDenied('You must be an active member of the selected organization.')
        elif (
            not _can_manage_organization(self.request.user, meeting.organization)
            or not _can_manage_organization(self.request.user, organization)
        ):
            raise APIPermissionDenied('Only the meeting creator or admins of both organizations can edit this meeting.')
        updated = serializer.save(version=meeting.version + 1)
        Notification.objects.bulk_create([
            Notification(
                user=participant, title='Meeting Rescheduled',
                message=f'{updated.title} was updated for {updated.date} at {updated.time}',
                link='/meetings/',
            )
            for participant in updated.participants.exclude(pk=self.request.user.pk)
        ])

    @action(detail=True, methods=('post',))
    def cancel(self, request, pk=None):
        meeting = self.get_object()
        if meeting.created_by_id != request.user.pk and not meeting.participants.filter(pk=request.user.pk).exists():
            raise APIPermissionDenied('Only a meeting participant can cancel this meeting.')
        meeting.status = 'cancelled'
        meeting.save(update_fields=('status',))
        Notification.objects.bulk_create([
            Notification(
                user=participant, title='Meeting Cancelled',
                message=f'{meeting.title} scheduled for {meeting.date} was cancelled',
                link='/meetings/',
            )
            for participant in meeting.participants.exclude(pk=request.user.pk)
        ])
        return Response(self.get_serializer(meeting).data)


class CalendarViewSet(MeetingViewSet):
    def get_queryset(self):
        return super().get_queryset().filter(status='scheduled')


class LeadViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    serializer_class = LeadSerializer
    search_fields = ('name', 'company', 'email', 'phone', 'source')
    ordering_fields = ('created_at', 'value', 'follow_up', 'status')
    ordering = ('-created_at',)
    http_method_names = ('get', 'post', 'put', 'patch', 'head', 'options')

    def get_queryset(self):
        orgs = accessible_organizations(self.request.user)
        queryset = Lead.objects.filter(organization__in=orgs).select_related('organization', 'owner', 'assigned_to')
        if not self.request.user.is_superuser:
            queryset = queryset.filter(
                Q(owner=self.request.user)
                | Q(assigned_to=self.request.user)
                | Q(
                    organization__memberships__user=self.request.user,
                    organization__memberships__is_active=True,
                    organization__memberships__role__in=('admin', 'leader'),
                )
            ).distinct()
        state = self.request.query_params.get('status')
        if state:
            queryset = queryset.filter(status=state)
        organization_id = _parse_int_param(self.request.query_params.get('organization'), 'organization')
        if organization_id is not None:
            queryset = queryset.filter(organization_id=organization_id)
        return queryset

    def perform_create(self, serializer):
        organization = serializer.validated_data['organization']
        if not _is_org_member(self.request.user, organization):
            raise APIPermissionDenied('You must be an active organization member to add a lead.')
        serializer.save(owner=self.request.user)

    def perform_update(self, serializer):
        lead = self.get_object()
        organization = serializer.validated_data.get('organization', lead.organization)
        if lead.owner_id != self.request.user.pk and (
            not _can_manage_organization(self.request.user, lead.organization)
            or not _can_manage_organization(self.request.user, organization)
        ):
            raise APIPermissionDenied('Only the lead owner or an organization admin can edit this lead.')
        if lead.owner_id == self.request.user.pk and not _is_org_member(self.request.user, organization):
            raise APIPermissionDenied('You must be an active member of the selected organization.')
        serializer.save()


class EventViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    serializer_class = EventSerializer
    search_fields = ('title', 'description', 'location')
    ordering_fields = ('date', 'time', 'created_at')
    ordering = ('date', 'time')
    http_method_names = ('get', 'post', 'put', 'patch', 'head', 'options')

    def get_queryset(self):
        queryset = Event.objects.filter(
            organization__in=accessible_organizations(self.request.user),
        ).select_related('organization', 'created_by')
        organization_id = _parse_int_param(self.request.query_params.get('organization'), 'organization')
        if organization_id is not None:
            queryset = queryset.filter(organization_id=organization_id)
        return queryset

    def perform_create(self, serializer):
        organization = serializer.validated_data['organization']
        if not _is_org_member(self.request.user, organization):
            raise APIPermissionDenied('You must be an active organization member to create an event.')
        event = serializer.save(created_by=self.request.user)
        Notification.objects.bulk_create([
            Notification(
                user=membership.user, title='Organization Event Created',
                message=f'{event.title} is scheduled for {event.date}',
                link=f'/events/{event.pk}/',
            )
            for membership in organization.memberships.filter(is_active=True).select_related('user')
            if membership.user_id != self.request.user.pk
        ])

    def perform_update(self, serializer):
        event = self.get_object()
        organization = serializer.validated_data.get('organization', event.organization)
        if (
            not _can_manage_organization(self.request.user, event.organization)
            or not _can_manage_organization(self.request.user, organization)
        ):
            raise APIPermissionDenied('Only admins of the source and selected organizations can update events.')
        serializer.save()


class VisitorViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    serializer_class = VisitorSerializer
    search_fields = ('name', 'email', 'phone')
    ordering_fields = ('created_at', 'name', 'follow_up_status')
    ordering = ('-created_at',)
    http_method_names = ('get', 'post', 'put', 'patch', 'head', 'options')

    def get_queryset(self):
        queryset = Visitor.objects.filter(
            event__organization__in=accessible_organizations(self.request.user),
        ).select_related('event', 'business_category')
        organization_id = _parse_int_param(self.request.query_params.get('organization'), 'organization')
        if organization_id is not None:
            queryset = queryset.filter(event__organization_id=organization_id)
        event_id = _parse_int_param(self.request.query_params.get('event'), 'event')
        if event_id is not None:
            queryset = queryset.filter(event_id=event_id)
        follow_up_status = self.request.query_params.get('status')
        if follow_up_status:
            queryset = queryset.filter(follow_up_status=follow_up_status)
        return queryset

    def perform_create(self, serializer):
        visitor = serializer.save()
        Notification.objects.create(
            user=visitor.event.created_by, title='Visitor Registered',
            message=f'{visitor.name} registered for {visitor.event.title}',
            link=f'/events/{visitor.event_id}/',
        )

    def perform_update(self, serializer):
        visitor = self.get_object()
        event = serializer.validated_data.get('event', visitor.event)
        if (
            not _can_manage_organization(self.request.user, visitor.event.organization)
            or not _can_manage_organization(self.request.user, event.organization)
        ):
            raise APIPermissionDenied('Only admins of the source and selected organizations can update visitor records.')
        serializer.save()


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer
    ordering = ('-created_at',)

    def get_queryset(self):
        queryset = Notification.objects.filter(user=self.request.user)
        unread = self.request.query_params.get('unread')
        if unread in ('true', '1'):
            queryset = queryset.filter(is_read=False)
        return queryset

    @action(detail=True, methods=('post',))
    def read(self, request, pk=None):
        notification = self.get_object()
        notification.is_read = True
        notification.save(update_fields=('is_read',))
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=('post',), url_path='mark-all-read')
    def mark_all_read(self, request):
        self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({'success': True})


class ReportSummaryAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        organizations = accessible_organizations(request.user)
        organization_id = _parse_int_param(request.query_params.get('organization'), 'organization')
        if organization_id is not None:
            organizations = organizations.filter(pk=organization_id)
        period = request.query_params.get('period')
        referrals = Referral.objects.filter(organization__in=organizations)
        leads = Lead.objects.filter(organization__in=organizations)
        is_manager = (
            request.user.is_superuser
            or getattr(getattr(request.user, 'profile', None), 'role', '') == 'super_admin'
            or OrganizationMembership.objects.filter(
                user=request.user, organization__in=organizations, is_active=True, role__in=('admin', 'leader'),
            ).exists()
        )
        if not is_manager:
            referrals = referrals.filter(
                Q(sender=request.user) | Q(recipient=request.user) | Q(assigned_member=request.user)
            ).distinct()
            leads = leads.filter(Q(owner=request.user) | Q(assigned_to=request.user)).distinct()

        today = timezone.localdate()
        total_referrals = referrals.count()
        total_leads = leads.count()
        converted = referrals.filter(status='converted').count()
        won = leads.filter(status='won').count()
        data = {
            'organizations': organizations.count(),
            'active_organizations': organizations.filter(is_active=True).count(),
            'members': MemberProfile.objects.filter(organization__in=organizations).count(),
            'active_members': MemberProfile.objects.filter(organization__in=organizations, status='active').count(),
            'referrals': total_referrals,
            'converted_referrals': converted,
            'referral_conversion_rate': round(converted * 100 / total_referrals, 1) if total_referrals else 0,
            'upcoming_meetings': Meeting.objects.filter(
                organization__in=organizations, date__gte=today, status='scheduled',
            ).filter(Q(created_by=request.user) | Q(participants=request.user)).distinct().count(),
            'upcoming_events': Event.objects.filter(organization__in=organizations, date__gte=today).count(),
            'visitors': Visitor.objects.filter(event__organization__in=organizations).count(),
            'leads': total_leads,
            'won_leads': won,
            'lead_conversion_rate': round(won * 100 / total_leads, 1) if total_leads else 0,
            'won_revenue': leads.filter(status='won').aggregate(total=Sum('value'))['total'] or 0,
        }
        if period in ('6m', '12m', 'lifetime'):
            data['dashboard'] = build_dashboard_payload(request.user, period)
        return Response(data)


class AIConversationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AIConversationSerializer
    ordering = ('-updated_at',)

    def get_queryset(self):
        return AIConversation.objects.filter(owner=self.request.user).prefetch_related('messages')


class AIChatAPIView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_classes = (UserRateThrottle, ScopedRateThrottle)
    throttle_scope = 'ai'

    def post(self, request):
        text = request.data.get('message', '')
        if not isinstance(text, str) or not text.strip():
            return Response({'message': ['Enter a message.']}, status=status.HTTP_400_BAD_REQUEST)
        text = text.strip()
        if len(text) > 2000:
            return Response({'message': ['Message must be 2,000 characters or fewer.']}, status=status.HTTP_400_BAD_REQUEST)
        conversation_id = request.data.get('conversation_id')
        if conversation_id:
            conversation = get_object_or_404(
                AIConversation, pk=conversation_id, owner=request.user,
            )
        else:
            conversation = AIConversation.objects.create(owner=request.user)
        payload = request.data.get('action_payload') or None
        if payload is not None and not isinstance(payload, dict):
            return Response({'action_payload': ['Expected an object.']}, status=status.HTTP_400_BAD_REQUEST)

        AIMessage.objects.create(conversation=conversation, role='user', content=text)
        try:
            processed = _process_intent(
                SimpleNamespace(user=request.user), conversation, text, payload,
            )
            usage = processed[4] if len(processed) > 4 else None
            answer, data, action_type, action_status = processed[:4]
        except (PermissionDenied, ValidationError, ValueError) as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        AIMessage.objects.create(
            conversation=conversation, role='assistant', content=answer,
            action_type=action_type, action_status=action_status, action_payload=data,
        )
        AIActionLog.objects.create(
            conversation=conversation, actor=request.user,
            action_type=action_type, status=action_status, details=data,
        )
        if usage:
            AIUsageLog.objects.create(
                conversation=conversation, provider='openai-compatible',
                model=usage.get('model', ''), input_tokens=usage.get('prompt_tokens', 0),
                output_tokens=usage.get('completion_tokens', 0),
            )
        conversation.title = text[:200]
        conversation.save(update_fields=('title', 'updated_at'))
        return Response({
            'conversation_id': conversation.pk,
            'message': answer,
            'data': data,
            'action_type': action_type,
            'status': action_status,
        })


class DashboardAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        period = request.query_params.get('period', '6m')
        payload = build_dashboard_payload(request.user, period)
        return Response({
            'period': payload['period'],
            'period_label': payload['period_label'],
            'role': payload['scope']['role_key'],
            'role_label': payload['scope']['role_label'],
            'metrics': payload['metrics'],
            'stats': payload['stats'],
            'chart': payload['chart'],
            'profile_optimization': payload['profile_optimization'],
        })


class MemberAvailabilityAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        orgs = accessible_organizations(request.user)
        slots = MemberAvailability.objects.filter(
            member__organization__in=orgs,
        ).select_related('member__user', 'member__organization').order_by('-date', 'start_time')[:50]
        return Response({
            'results': [
                {
                    'id': s.pk,
                    'member_id': s.member_id,
                    'member_name': s.member.user.get_full_name() or s.member.user.username,
                    'organization': s.member.organization.name,
                    'date': s.date.isoformat(),
                    'start_time': s.start_time.strftime('%H:%M'),
                    'end_time': s.end_time.strftime('%H:%M'),
                    'status': s.status,
                    'notes': s.notes,
                }
                for s in slots
            ]
        })

    def post(self, request):
        cached = _check_idempotency(request, 'availability:create')
        if cached is not None:
            return cached
        orgs = accessible_organizations(request.user)
        member_id = _parse_int_param(request.data.get('member_id'), 'member_id')
        if member_id is not None:
            member = get_object_or_404(MemberProfile, pk=member_id, organization__in=orgs, is_active=True)
            if member.user_id != request.user.pk and not _can_manage_organization(request.user, member.organization):
                raise APIPermissionDenied('You cannot set availability for another member.')
        else:
            member = MemberProfile.objects.filter(user=request.user, organization__in=orgs, is_active=True).first()
            if not member:
                return Response({'detail': 'Active member profile not found.'}, status=status.HTTP_400_BAD_REQUEST)
        slot_date = parse_date(str(request.data.get('date') or ''))
        start_raw = str(request.data.get('start_time') or '').strip()
        end_raw = str(request.data.get('end_time') or '').strip()
        slot_status = str(request.data.get('status') or 'available').strip()
        if slot_status not in dict(MemberAvailability.STATUS_CHOICES):
            return Response({'status': ['Invalid availability status.']}, status=status.HTTP_400_BAD_REQUEST)
        try:
            start_time = datetime.strptime(start_raw[:5], '%H:%M').time()
            end_time = datetime.strptime(end_raw[:5], '%H:%M').time()
        except ValueError:
            return Response({'time': ['Provide start_time and end_time in HH:MM format.']}, status=status.HTTP_400_BAD_REQUEST)
        if not slot_date or end_time <= start_time:
            return Response({'detail': 'Valid date and end_time after start_time are required.'}, status=status.HTTP_400_BAD_REQUEST)
        slot = MemberAvailability.objects.create(
            member=member,
            date=slot_date,
            start_time=start_time,
            end_time=end_time,
            status=slot_status,
            notes=str(request.data.get('notes') or '').strip()[:255],
        )
        record_audit_log(
            member.organization,
            request.user,
            'Availability created via API',
            f'{slot.date} {slot.start_time}-{slot.end_time}',
            model_name='MemberAvailability',
            object_id=slot.pk,
            source='api',
        )
        payload = {
            'id': slot.pk,
            'member_id': slot.member_id,
            'date': slot.date.isoformat(),
            'start_time': slot.start_time.strftime('%H:%M'),
            'end_time': slot.end_time.strftime('%H:%M'),
            'status': slot.status,
            'notes': slot.notes,
        }
        _store_idempotency(request, 'availability:create', status.HTTP_201_CREATED, payload)
        return Response(payload, status=status.HTTP_201_CREATED)


class ClosedBusinessAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        orgs = accessible_organizations(request.user)
        qs = ClosedBusinessRecord.objects.filter(organization__in=orgs).select_related(
            'organization', 'beneficiary', 'recorded_by',
        ).order_by('-closed_date')[:50]
        results = []
        for r in qs:
            can_view_amount = (
                not r.is_confidential
                or r.recorded_by_id == request.user.pk
                or r.beneficiary_id == request.user.pk
                or is_organization_manager(request.user, r.organization)
            )
            results.append({
                'id': r.pk,
                'organization': r.organization.name,
                'organization_id': r.organization_id,
                'beneficiary': r.beneficiary.get_full_name() or r.beneficiary.username,
                'recorded_by': r.recorded_by.get_full_name() or r.recorded_by.username,
                'amount': float(r.amount) if can_view_amount else None,
                'amount_hidden': not can_view_amount,
                'currency': r.currency,
                'business_type': r.business_type,
                'classification': r.classification,
                'is_confidential': r.is_confidential,
                'is_finalized': r.is_finalized,
                'review_reason': r.review_reason,
                'status': r.status,
                'version': r.version,
                'closed_date': r.closed_date.isoformat(),
            })
        return Response({'results': results})

    def post(self, request):
        action_name = str(request.data.get('action') or 'create').strip().lower()
        if action_name in ('approve', 'reject', 'return', 'finalize'):
            record_id = _parse_int_param(request.data.get('record_id'), 'record_id')
            record = get_object_or_404(ClosedBusinessRecord, pk=record_id)
            if not is_organization_manager(request.user, record.organization):
                raise APIPermissionDenied('Only chapter managers can review TYFCB records.')
            conflict = _check_optimistic_version(request, record)
            if conflict is not None:
                return conflict
            if record.is_finalized and action_name != 'finalize':
                return Response({'detail': 'Finalized TYFCB records cannot be altered.'}, status=status.HTTP_400_BAD_REQUEST)
            reason = str(request.data.get('reason') or '').strip()
            if action_name in ('reject', 'return') and not reason:
                return Response({'reason': ['Provide a reason when returning or rejecting a TYFCB record.']}, status=status.HTTP_400_BAD_REQUEST)
            if action_name == 'finalize':
                record.is_finalized = True
            else:
                record.status = {'approve': 'approved', 'reject': 'rejected', 'return': 'returned'}[action_name]
                record.review_reason = reason
                record.approved_by = request.user
            record.version += 1
            record.save()
            record_audit_log(
                record.organization,
                request.user,
                f'TYFCB {action_name} via API',
                reason or record.status,
                model_name='ClosedBusinessRecord',
                object_id=record.pk,
                new_value={'status': record.status, 'is_finalized': record.is_finalized, 'version': record.version},
                reason=reason,
                source='api',
            )
            return Response({'id': record.pk, 'status': record.status, 'is_finalized': record.is_finalized, 'version': record.version})

        cached = _check_idempotency(request, 'closed_business:create')
        if cached is not None:
            return cached
        orgs = accessible_organizations(request.user)
        org_id = _parse_int_param(request.data.get('organization'), 'organization')
        organization = get_object_or_404(orgs, pk=org_id) if org_id else orgs.first()
        if not organization or not _is_org_member(request.user, organization):
            return Response({'detail': 'Valid active organization membership required.'}, status=status.HTTP_400_BAD_REQUEST)
        beneficiary_id = _parse_int_param(request.data.get('beneficiary'), 'beneficiary')
        beneficiary = get_object_or_404(User, pk=beneficiary_id)
        if not OrganizationMembership.objects.filter(user=beneficiary, organization=organization, is_active=True).exists():
            return Response({'beneficiary': ['Beneficiary must belong to the selected organization.']}, status=status.HTTP_400_BAD_REQUEST)
        try:
            amount = Decimal(str(request.data.get('amount') or ''))
        except (InvalidOperation, TypeError, ValueError):
            return Response({'amount': ['Enter a valid monetary amount.']}, status=status.HTTP_400_BAD_REQUEST)
        if amount <= 0:
            return Response({'amount': ['Amount must be greater than zero.']}, status=status.HTTP_400_BAD_REQUEST)
        closed_date = parse_date(str(request.data.get('closed_date') or '')) or timezone.localdate()
        chapter_settings = get_chapter_settings(organization)
        currency = str(request.data.get('currency') or chapter_settings.currency_code or organization.currency_code or 'INR')[:10]
        record = ClosedBusinessRecord.objects.create(
            organization=organization,
            beneficiary=beneficiary,
            recorded_by=request.user,
            amount=amount,
            currency=currency,
            business_type=str(request.data.get('business_type') or 'new') if str(request.data.get('business_type') or 'new') in dict(ClosedBusinessRecord.BUSINESS_TYPE_CHOICES) else 'new',
            classification=str(request.data.get('classification') or 'inside') if str(request.data.get('classification') or 'inside') in dict(ClosedBusinessRecord.CLASSIFICATION_CHOICES) else 'inside',
            is_confidential=bool(request.data.get('is_confidential', False)),
            closed_date=closed_date,
            notes=str(request.data.get('notes') or '').strip(),
            idempotency_key=_get_idempotency_key(request),
        )
        Notification.objects.create(
            user=beneficiary,
            title='TYFCB recorded',
            message=f'{record.currency} {record.amount} submitted',
            link='/referrals/closed-business/',
        )
        record_audit_log(
            organization,
            request.user,
            'TYFCB created via API',
            f'{record.currency} {record.amount}',
            model_name='ClosedBusinessRecord',
            object_id=record.pk,
            source='api',
        )
        payload = {'id': record.pk, 'status': record.status, 'version': record.version, 'currency': record.currency, 'amount': float(record.amount)}
        _store_idempotency(request, 'closed_business:create', status.HTTP_201_CREATED, payload)
        return Response(payload, status=status.HTTP_201_CREATED)


class LearningCreditAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        orgs = accessible_organizations(request.user)
        qs = LearningCredit.objects.filter(organization__in=orgs).select_related(
            'organization', 'member__user',
        ).order_by('-activity_date')[:50]
        return Response({
            'results': [
                {
                    'id': c.pk,
                    'organization': c.organization.name,
                    'organization_id': c.organization_id,
                    'member': c.member.user.get_full_name() or c.member.user.username,
                    'title': c.title,
                    'activity_type': c.activity_type,
                    'credits': float(c.credits),
                    'status': c.status,
                    'review_reason': c.review_reason,
                    'activity_date': c.activity_date.isoformat(),
                }
                for c in qs
            ]
        })

    def post(self, request):
        action_name = str(request.data.get('action') or 'create').strip().lower()
        if action_name in ('approve', 'reject', 'return'):
            credit_id = _parse_int_param(request.data.get('credit_id'), 'credit_id')
            credit = get_object_or_404(LearningCredit, pk=credit_id)
            if not is_organization_manager(request.user, credit.organization):
                raise APIPermissionDenied('Only chapter managers can review CEU submissions.')
            reason = str(request.data.get('reason') or '').strip()
            if action_name in ('reject', 'return') and not reason:
                return Response({'reason': ['Provide a reason when returning or rejecting a CEU record.']}, status=status.HTTP_400_BAD_REQUEST)
            credit.status = {'approve': 'approved', 'reject': 'rejected', 'return': 'returned'}[action_name]
            credit.review_reason = reason
            credit.approved_by = request.user
            credit.save()
            record_audit_log(
                credit.organization,
                request.user,
                f'CEU {action_name} via API',
                credit.title,
                model_name='LearningCredit',
                object_id=credit.pk,
                reason=reason,
                source='api',
            )
            return Response({'id': credit.pk, 'status': credit.status, 'review_reason': credit.review_reason})

        cached = _check_idempotency(request, 'learning_credits:create')
        if cached is not None:
            return cached
        orgs = accessible_organizations(request.user)
        org_id = _parse_int_param(request.data.get('organization'), 'organization')
        organization = get_object_or_404(orgs, pk=org_id) if org_id else orgs.first()
        member = MemberProfile.objects.filter(user=request.user, organization=organization, is_active=True).first()
        if not organization or not member:
            return Response({'detail': 'Active member profile in organization required.'}, status=status.HTTP_400_BAD_REQUEST)
        title = str(request.data.get('title') or '').strip()
        if not title:
            return Response({'title': ['Enter a learning activity title.']}, status=status.HTTP_400_BAD_REQUEST)
        try:
            raw_credits = Decimal(str(request.data.get('credits') or '1'))
        except (InvalidOperation, TypeError, ValueError):
            return Response({'credits': ['Enter valid numeric credits.']}, status=status.HTTP_400_BAD_REQUEST)
        if raw_credits <= 0:
            return Response({'credits': ['Credits must be positive.']}, status=status.HTTP_400_BAD_REQUEST)
        chapter_settings = get_chapter_settings(organization)
        credits_val = (raw_credits * chapter_settings.ceu_credit_multiplier).quantize(Decimal('0.01'))
        activity_date = parse_date(str(request.data.get('activity_date') or '')) or timezone.localdate()
        activity_type = str(request.data.get('activity_type') or 'workshop')
        if activity_type not in dict(LearningCredit.ACTIVITY_TYPE_CHOICES):
            activity_type = 'workshop'
        credit = LearningCredit.objects.create(
            organization=organization,
            member=member,
            title=title[:150],
            activity_type=activity_type,
            credits=credits_val,
            activity_date=activity_date,
            notes=str(request.data.get('notes') or '').strip(),
        )
        record_audit_log(
            organization,
            request.user,
            'CEU submitted via API',
            f'{credit.title} ({credit.credits})',
            model_name='LearningCredit',
            object_id=credit.pk,
            source='api',
        )
        payload = {'id': credit.pk, 'title': credit.title, 'credits': float(credit.credits), 'status': credit.status}
        _store_idempotency(request, 'learning_credits:create', status.HTTP_201_CREATED, payload)
        return Response(payload, status=status.HTTP_201_CREATED)


class FollowUpTaskAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        orgs = accessible_organizations(request.user)
        qs = FollowUpTask.objects.filter(organization__in=orgs).filter(
            Q(owner=request.user) | Q(assigned_to=request.user),
        ).select_related('organization', 'assigned_to').order_by('status', 'due_at', '-created_at').distinct()
        task_status = request.query_params.get('status')
        if task_status in dict(FollowUpTask.STATUS_CHOICES):
            qs = qs.filter(status=task_status)
        return Response({
            'results': [
                {
                    'id': t.pk,
                    'title': t.title,
                    'organization_id': t.organization_id,
                    'assigned_to': t.assigned_to.get_full_name() or t.assigned_to.username,
                    'due_at': t.due_at.isoformat(),
                    'reminder_at': t.reminder_at.isoformat() if t.reminder_at else None,
                    'status': t.status,
                    'version': t.version,
                    'notes': t.notes,
                }
                for t in qs[:100]
            ]
        })

    def post(self, request):
        orgs = accessible_organizations(request.user)
        action_name = str(request.data.get('action') or 'create').strip().lower()
        if action_name == 'toggle':
            task_id = _parse_int_param(request.data.get('task_id'), 'task_id')
            task = get_object_or_404(
                FollowUpTask.objects.filter(organization__in=orgs).filter(Q(owner=request.user) | Q(assigned_to=request.user)),
                pk=task_id,
            )
            task.status = 'completed' if task.status != 'completed' else 'pending'
            task.version += 1
            task.save(update_fields=('status', 'version', 'updated_at'))
            return Response({'id': task.pk, 'status': task.status, 'version': task.version})
        if action_name == 'delete':
            task_id = _parse_int_param(request.data.get('task_id'), 'task_id')
            task = get_object_or_404(
                FollowUpTask.objects.filter(organization__in=orgs).filter(Q(owner=request.user) | Q(assigned_to=request.user)),
                pk=task_id,
            )
            task.delete()
            return Response({'deleted': True})

        cached = _check_idempotency(request, 'tasks:create')
        if cached is not None:
            return cached
        title = str(request.data.get('title') or '').strip()
        if not title:
            return Response({'title': ['Enter a task title.']}, status=status.HTTP_400_BAD_REQUEST)
        org_id = _parse_int_param(request.data.get('organization'), 'organization')
        org = get_object_or_404(orgs, pk=org_id) if org_id is not None else orgs.first()
        if not org:
            return Response({'organization': ['Active organization required.']}, status=status.HTTP_400_BAD_REQUEST)
        due_raw = str(request.data.get('due_at') or '').strip()
        due_at = parse_datetime(due_raw) if due_raw else None
        if due_at is None and due_raw:
            parsed_d = parse_date(due_raw)
            if parsed_d:
                due_at = timezone.make_aware(datetime.combine(parsed_d, datetime.min.time().replace(hour=10)))
        if due_at is None:
            due_at = timezone.now() + timezone.timedelta(days=1)
        elif timezone.is_naive(due_at):
            due_at = timezone.make_aware(due_at)
        assigned_id = _parse_int_param(request.data.get('assigned_to'), 'assigned_to')
        assigned_user = request.user
        if assigned_id is not None:
            assigned_user = get_object_or_404(User, pk=assigned_id)
            if not _is_org_member(assigned_user, org):
                return Response({'assigned_to': ['Assignee must be an active member of this organization.']}, status=status.HTTP_400_BAD_REQUEST)
        task = FollowUpTask.objects.create(
            owner=request.user,
            assigned_to=assigned_user,
            organization=org,
            title=title[:200],
            due_at=due_at,
            notes=str(request.data.get('notes') or '').strip(),
        )
        payload = {
            'id': task.pk,
            'title': task.title,
            'organization_id': task.organization_id,
            'due_at': task.due_at.isoformat(),
            'status': task.status,
            'version': task.version,
        }
        _store_idempotency(request, 'tasks:create', status.HTTP_201_CREATED, payload)
        return Response(payload, status=status.HTTP_201_CREATED)


class MeetingQRCheckinAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, pk):
        orgs = accessible_organizations(request.user)
        meeting = get_object_or_404(Meeting, pk=pk, organization__in=orgs)
        attendance = MeetingAttendance.objects.filter(meeting=meeting).select_related('user')
        can_see_code = meeting.created_by_id == request.user.pk or _can_manage_organization(request.user, meeting.organization)
        return Response({
            'meeting_id': meeting.pk,
            'title': meeting.title,
            'date': meeting.date.isoformat(),
            'checkin_code': meeting.checkin_code if can_see_code else None,
            'attendees': [
                {
                    'user_id': a.user_id,
                    'username': a.user.username,
                    'status': a.status,
                    'checkin_method': a.checkin_method,
                    'checked_in_at': a.checked_in_at.isoformat() if a.checked_in_at else None,
                }
                for a in attendance
            ],
        })

    def post(self, request, pk):
        orgs = accessible_organizations(request.user)
        meeting = get_object_or_404(Meeting, pk=pk, organization__in=orgs)
        if not _is_org_member(request.user, meeting.organization):
            raise APIPermissionDenied('Active organization membership is required to check in.')
        code = str(request.data.get('code') or '').strip().upper()
        if meeting.checkin_code and code != meeting.checkin_code.upper():
            return Response({'code': ['Invalid meeting check-in code.']}, status=status.HTTP_400_BAD_REQUEST)
        att, created = MeetingAttendance.objects.get_or_create(
            meeting=meeting,
            user=request.user,
            defaults={'status': 'attended', 'checkin_method': 'qr', 'checked_in_at': timezone.now()},
        )
        if not created and att.status == 'attended':
            return Response({'already_checked_in': True, 'status': att.status, 'checked_in_at': att.checked_in_at})
        att.status = 'attended'
        att.checkin_method = 'qr'
        att.checked_in_at = timezone.now()
        att.save(update_fields=('status', 'checkin_method', 'checked_in_at'))
        record_audit_log(
            meeting.organization,
            request.user,
            'Meeting QR check-in via API',
            meeting.title,
            model_name='MeetingAttendance',
            object_id=att.pk,
            source='api',
        )
        return Response({'already_checked_in': False, 'status': att.status, 'checked_in_at': att.checked_in_at})


class SmartMatchingAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        matches = recommend_referral_matches(
            request.user,
            requirement=request.query_params.get('q', ''),
            category=request.query_params.get('category', ''),
            location=request.query_params.get('location', ''),
            organization_id=_parse_int_param(request.query_params.get('organization'), 'organization'),
            limit=12,
        )
        return Response({
            'results': [
                {
                    'member_id': m['member'].pk,
                    'user_id': m['member'].user_id,
                    'name': m['name'],
                    'business_name': m['business_name'],
                    'category': m['category'],
                    'service_areas': m['service_areas'],
                    'icp': m['icp'],
                    'organization_id': m['organization'].pk,
                    'organization_name': m['organization'].name,
                    'is_available_today': m['is_available_today'],
                    'is_connected': m['is_connected'],
                    'score': m['score'],
                    'reasons': m['reasons'],
                    'create_referral_url': m['create_referral_url'],
                    'showcase_url': m['showcase_url'],
                }
                for m in matches
            ]
        })


class WeeklyCoachAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        coach = build_weekly_coach(request.user)
        onboarding = build_onboarding_journey(request.user)
        return Response({
            'coach': {
                'week_start': coach['week_start'].isoformat(),
                'today': coach['today'].isoformat(),
                'completed': coach['completed'],
                'pending_received_refs': coach['pending_received_refs'],
                'overdue_tasks': [
                    {'id': t.pk, 'title': t.title, 'due_at': t.due_at.isoformat(), 'status': t.status}
                    for t in coach['overdue_tasks']
                ],
                'upcoming_tasks': [
                    {'id': t.pk, 'title': t.title, 'due_at': t.due_at.isoformat(), 'status': t.status}
                    for t in coach['upcoming_tasks']
                ],
                'next_steps': coach['next_steps'],
            },
            'onboarding': onboarding,
        })


class PalmsReportAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        orgs = accessible_organizations(request.user)
        org_id = _parse_int_param(request.query_params.get('organization'), 'organization')
        org = get_object_or_404(orgs, pk=org_id) if org_id else orgs.first()
        if not org:
            return Response({'detail': 'No accessible organization found.'}, status=status.HTTP_404_NOT_FOUND)
        start_date = parse_date(str(request.query_params.get('start_date') or ''))
        end_date = parse_date(str(request.query_params.get('end_date') or ''))
        summary = build_palms_summary(request.user, org, start_date=start_date, end_date=end_date)
        return Response({
            'organization': {'id': org.pk, 'name': org.name, 'slug': org.slug},
            'start_date': summary['start_date'].isoformat(),
            'end_date': summary['end_date'].isoformat(),
            'period_key': summary['period_key'],
            'lock': {
                'status': summary['lock'].status,
                'period_key': summary['lock'].period_key,
            } if summary['lock'] else None,
            'currency_code': summary['currency_code'],
            'hide_peer_amounts': summary['hide_peer_amounts'],
            'totals': {
                k: float(v) if hasattr(v, 'quantize') else v
                for k, v in summary['totals'].items()
            },
            'rows': summary['rows'],
        })


class ChapterHealthAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        orgs = accessible_organizations(request.user)
        org_id = _parse_int_param(request.query_params.get('organization'), 'organization')
        org = get_object_or_404(orgs, pk=org_id) if org_id else orgs.first()
        if not org:
            return Response({'detail': 'No accessible organization found.'}, status=status.HTTP_404_NOT_FOUND)
        health = build_chapter_health(org)
        return Response({
            'organization': {'id': org.pk, 'name': org.name},
            'indicators': health['indicators'],
        })


class SyncDeltaAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        orgs = accessible_organizations(request.user)
        since_raw = request.query_params.get('since')
        since_dt = parse_datetime(since_raw) if since_raw else None
        if since_dt is None and since_raw:
            parsed_d = parse_date(since_raw)
            if parsed_d:
                since_dt = timezone.make_aware(datetime.combine(parsed_d, datetime.min.time()))
        referrals = Referral.objects.filter(
            organization__in=orgs,
        ).filter(
            Q(sender=request.user) | Q(recipient=request.user) | Q(assigned_member=request.user),
        )
        meetings = Meeting.objects.filter(organization__in=orgs).filter(
            Q(created_by=request.user) | Q(participants=request.user),
        ).distinct()
        tasks = FollowUpTask.objects.filter(organization__in=orgs).filter(
            Q(owner=request.user) | Q(assigned_to=request.user),
        ).distinct()
        notifications = Notification.objects.filter(user=request.user)
        if since_dt:
            referrals = referrals.filter(updated_at__gte=since_dt)
            meetings = meetings.filter(created_at__gte=since_dt)
            tasks = tasks.filter(updated_at__gte=since_dt)
            notifications = notifications.filter(created_at__gte=since_dt)
        return Response({
            'server_time': timezone.now().isoformat(),
            'since': since_dt.isoformat() if since_dt else None,
            'referrals': [
                {'id': r.pk, 'title': r.title, 'status': r.status, 'is_deleted': r.is_deleted, 'version': r.version, 'updated_at': r.updated_at.isoformat()}
                for r in referrals[:100]
            ],
            'meetings': [
                {'id': m.pk, 'title': m.title, 'date': m.date.isoformat(), 'status': m.status, 'version': m.version, 'updated_at': m.created_at.isoformat()}
                for m in meetings[:100]
            ],
            'tasks': [
                {'id': t.pk, 'title': t.title, 'status': t.status, 'due_at': t.due_at.isoformat(), 'version': t.version, 'updated_at': t.updated_at.isoformat()}
                for t in tasks[:100]
            ],
            'notifications': [
                {'id': n.pk, 'title': n.title, 'is_read': n.is_read, 'created_at': n.created_at.isoformat()}
                for n in notifications[:100]
            ],
        })
