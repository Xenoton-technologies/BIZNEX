from datetime import datetime
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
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
from apps.events.models import Event, Visitor
from apps.meetings.models import Meeting
from apps.members.models import LearningCredit, MemberAvailability, MemberProfile
from apps.notifications.models import Notification
from apps.organizations.models import Organization, OrganizationMembership
from apps.organizations.utils import accessible_organizations, is_organization_manager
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

    def perform_create(self, serializer):
        organization = serializer.validated_data['organization']
        if not _is_org_member(self.request.user, organization):
            raise APIPermissionDenied('You must be an active organization member to create a referral.')
        with transaction.atomic():
            referral = serializer.save(sender=self.request.user)
            ReferralStatusHistory.objects.create(
                referral=referral, status=referral.status, changed_by=self.request.user,
            )
            Notification.objects.create(
                user=referral.recipient, title='New referral received',
                message=referral.title, link=f'/referrals/{referral.pk}/',
            )

    def perform_update(self, serializer):
        referral = self.get_object()
        if referral.sender_id != self.request.user.pk:
            raise APIPermissionDenied('Only the referral sender can edit referral details.')
        serializer.save()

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
        updated = serializer.save()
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


class ClosedBusinessAPIView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        orgs = accessible_organizations(request.user)
        qs = ClosedBusinessRecord.objects.filter(organization__in=orgs).select_related(
            'organization', 'beneficiary', 'recorded_by',
        ).order_by('-closed_date')[:50]
        return Response({
            'results': [
                {
                    'id': r.pk,
                    'organization': r.organization.name,
                    'beneficiary': r.beneficiary.get_full_name() or r.beneficiary.username,
                    'recorded_by': r.recorded_by.get_full_name() or r.recorded_by.username,
                    'amount': float(r.amount),
                    'currency': r.currency,
                    'status': r.status,
                    'closed_date': r.closed_date.isoformat(),
                }
                for r in qs
            ]
        })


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
                    'member': c.member.user.get_full_name() or c.member.user.username,
                    'title': c.title,
                    'credits': float(c.credits),
                    'status': c.status,
                    'activity_date': c.activity_date.isoformat(),
                }
                for c in qs
            ]
        })
