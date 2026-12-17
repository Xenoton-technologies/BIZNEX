import mimetypes
import os

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, F, OuterRef, Prefetch, Q, Sum
from decimal import Decimal
from django.core.mail import EmailMultiAlternatives
from django.http import FileResponse, Http404, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import get_valid_filename
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.crm.models import Lead
from apps.events.models import Event, Visitor
from apps.meetings.models import Meeting
from apps.members.models import MemberProfile
from apps.notifications.models import Notification
from apps.referrals.models import Referral

from .models import (
    AuditLog,
    ChapterDocument,
    ChapterEmailCampaign,
    ChapterGoal,
    ChapterMessage,
    ChapterNews,
    GalleryPhoto,
    GroupComment,
    GroupPost,
    MemberConnection,
    MemberTestimonial,
    NetworkGroup,
    Organization,
    OrganizationMembership,
)
from .network_forms import (
    ChapterDocumentForm,
    ChapterEmailForm,
    ChapterGoalForm,
    ChapterGoalProgressForm,
    ChapterMessageForm,
    ChapterNewsForm,
    ConnectionRequestForm,
    GalleryPhotoForm,
    MemberTestimonialForm,
    NetworkGroupForm,
)
from .utils import accessible_organizations


LEADERSHIP_ROLES = ('admin', 'leader')
User = get_user_model()


def _is_chapter_leader(user, organization):
    return user.is_superuser or OrganizationMembership.objects.filter(
        user=user,
        organization=organization,
        is_active=True,
        role__in=LEADERSHIP_ROLES,
    ).exists()


def _chapter_for_request(request, organizations):
    requested_id = request.GET.get('organization') or request.POST.get('organization')
    if requested_id:
        try:
            org_pk = int(requested_id)
        except (TypeError, ValueError):
            return organizations.first()
        return organizations.filter(pk=org_pk).first()
    city = request.GET.get('city', '').strip()
    if city:
        return organizations.filter(city=city).first()
    return organizations.first()


def _chapter_context(organization):
    members = MemberProfile.objects.filter(organization=organization)
    referrals = Referral.objects.filter(organization=organization)
    leads = Lead.objects.filter(organization=organization)
    meetings = Meeting.objects.filter(organization=organization)
    events = Event.objects.filter(organization=organization)
    return {
        'member_count': members.count(),
        'active_member_count': members.filter(status='active').count(),
        'referral_count': referrals.count(),
        'converted_referrals': referrals.filter(status='converted').count(),
        'pending_referrals': referrals.filter(status__in=('new', 'pending', 'in_progress')).count(),
        'meeting_count': meetings.count(),
        'upcoming_meeting_count': meetings.filter(status='scheduled').count(),
        'event_count': events.count(),
        'visitor_count': Visitor.objects.filter(event__organization=organization).count(),
        'lead_count': leads.count(),
        'active_lead_count': leads.exclude(status__in=('won', 'lost')).count(),
        'won_revenue': leads.filter(status='won').aggregate(total=Sum('value'))['total'] or Decimal('0.00'),
    }


@login_required
def network_groups(request):
    organizations = accessible_organizations(request.user)
    member_organization_ids = set(OrganizationMembership.objects.filter(
        organization__in=organizations,
        user=request.user,
        is_active=True,
    ).values_list('organization_id', flat=True))
    if request.user.is_superuser:
        member_organization_ids.update(organizations.values_list('pk', flat=True))
    groups = NetworkGroup.objects.filter(organization__in=organizations).select_related(
        'organization', 'created_by',
    ).annotate(
        member_count=Count('members', distinct=True),
        is_member=Exists(NetworkGroup.members.through.objects.filter(
            networkgroup_id=OuterRef('pk'),
            user_id=request.user.pk,
        )),
    ).order_by('name', 'pk')
    query = request.GET.get('q', '').strip()[:100]
    group_type = request.GET.get('type', '').strip()
    my_groups = request.GET.get('my_groups') == '1'
    valid_group_types = {choice[0] for choice in NetworkGroup.GROUP_TYPE_CHOICES}
    if query:
        groups = groups.filter(
            Q(name__icontains=query)
            | Q(description__icontains=query)
            | Q(organization__name__icontains=query),
        )
    if group_type in valid_group_types:
        groups = groups.filter(group_type=group_type)
    else:
        group_type = ''
    if my_groups:
        groups = groups.filter(members=request.user)
    groups = groups.prefetch_related(Prefetch(
        'members',
        queryset=User.objects.order_by('first_name', 'last_name', 'username')[:3],
        to_attr='preview_members',
    ))
    page_obj = Paginator(groups, 24).get_page(request.GET.get('page'))
    group_cards = []
    for group in page_obj.object_list:
        group_cards.append((group, group.preview_members, group.is_member))
    form = NetworkGroupForm(organizations=organizations)
    if request.method == 'POST':
        form = NetworkGroupForm(request.POST, request.FILES, organizations=organizations)
        if form.is_valid():
            organization = form.cleaned_data['organization']
            if organization.pk not in member_organization_ids:
                messages.error(request, 'Only active members of a chapter can create its groups.')
            else:
                with transaction.atomic():
                    group = form.save(commit=False)
                    group.created_by = request.user
                    group.save()
                    form.save_m2m()
                    AuditLog.objects.create(
                        organization=organization,
                        actor=request.user,
                        action='Network group created',
                        details=group.name,
                    )
                messages.success(request, 'Network group created.')
                return redirect('network_group_detail', pk=group.pk)
    return render(request, 'organizations/network_groups.html', {
        'organizations': organizations,
        'page_obj': page_obj,
        'group_cards': group_cards,
        'form': form,
        'can_create_group': bool(member_organization_ids),
        'search_query': query,
        'selected_type': group_type,
        'my_groups': my_groups,
        'group_types': NetworkGroup.GROUP_TYPE_CHOICES,
        'total_groups': page_obj.paginator.count,
    })


@login_required
@require_POST
def network_group_join(request, pk, action):
    if action not in {'join', 'leave'}:
        raise Http404
    group = get_object_or_404(
        NetworkGroup.objects.select_related('organization'),
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    chapter_membership = request.user.is_superuser or OrganizationMembership.objects.filter(
        organization=group.organization,
        user=request.user,
        is_active=True,
    ).exists()
    if not chapter_membership:
        messages.error(request, 'You must be an active chapter member to join this group.')
        return redirect('network_group_list')
    if action == 'join':
        already_joined = group.members.filter(pk=request.user.pk).exists()
        if not already_joined:
            group.members.add(request.user)
            AuditLog.objects.create(
                organization=group.organization,
                actor=request.user,
                action='Joined network group',
                details=group.name,
            )
            messages.success(request, f'You joined {group.name}.')
        else:
            messages.info(request, f'You are already a member of {group.name}.')
    else:
        group.members.remove(request.user)
        AuditLog.objects.create(
            organization=group.organization,
            actor=request.user,
            action='Left network group',
            details=group.name,
        )
        messages.success(request, f'You left {group.name}.')
    next_url = request.POST.get('next', '')
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('network_group_list')


@login_required
def network_group_detail(request, pk):
    group = get_object_or_404(
        NetworkGroup.objects.select_related('organization', 'created_by').prefetch_related('members'),
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    is_member = request.user.is_superuser or group.members.filter(pk=request.user.pk).exists() or _is_chapter_leader(request.user, group.organization)
    if request.method == 'POST' and is_member:
        action = request.POST.get('action', '')
        if action == 'create_post':
            body = request.POST.get('body', '').strip()
            if body:
                GroupPost.objects.create(group=group, author=request.user, body=body[:3000])
                messages.success(request, 'Post published to group.')
            return redirect('network_group_detail', pk=group.pk)
        if action == 'add_comment':
            post = get_object_or_404(GroupPost, pk=request.POST.get('post_id'), group=group)
            body = request.POST.get('body', '').strip()
            if body:
                GroupComment.objects.create(post=post, author=request.user, body=body[:1500])
                messages.success(request, 'Comment posted.')
            return redirect('network_group_detail', pk=group.pk)
        if action == 'toggle_like':
            post = get_object_or_404(GroupPost, pk=request.POST.get('post_id'), group=group)
            if post.liked_by.filter(pk=request.user.pk).exists():
                post.liked_by.remove(request.user)
            else:
                post.liked_by.add(request.user)
            return redirect('network_group_detail', pk=group.pk)

    posts = group.posts.select_related('author').prefetch_related('comments__author', 'liked_by')[:25]
    return render(request, 'organizations/network_group_detail.html', {
        'group': group,
        'posts': posts,
        'is_group_member': is_member,
        'can_manage': _is_chapter_leader(request.user, group.organization) or group.created_by_id == request.user.pk,
    })


@login_required
def network_group_image(request, pk):
    group = get_object_or_404(
        NetworkGroup,
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    if not group.image:
        raise Http404('This group does not have an image.')
    return _serve_private_image(group.image, f'network-group-{group.pk}')


@login_required
@require_POST
def network_group_delete(request, pk):
    group = get_object_or_404(
        NetworkGroup,
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    if not (_is_chapter_leader(request.user, group.organization) or group.created_by_id == request.user.pk):
        messages.error(request, 'You do not have permission to delete this group.')
        return redirect('network_group_detail', pk=group.pk)
    organization_id = group.organization_id
    group_name = group.name
    group.delete()
    AuditLog.objects.create(
        organization_id=organization_id,
        actor=request.user,
        action='Network group deleted',
        details=group_name,
    )
    messages.success(request, 'Network group deleted.')
    return redirect('network_group_list')


@login_required
def network_connections(request):
    organizations = accessible_organizations(request.user)
    member_profiles = MemberProfile.objects.filter(
        organization__in=organizations,
        status='active',
        user__organization_memberships__is_active=True,
        user__organization_memberships__organization=F('organization'),
    ).select_related('user', 'organization', 'industry').distinct().order_by(
        'user__first_name', 'user__last_name', 'pk',
    )
    member_page = Paginator(member_profiles, 24).get_page(request.GET.get('page'))
    connections = MemberConnection.objects.filter(organization__in=organizations).filter(
        Q(requester=request.user) | Q(recipient=request.user),
    ).select_related('organization', 'requester', 'recipient')
    connection_map = {}
    for connection in connections:
        other_user_id = connection.recipient_id if connection.requester_id == request.user.pk else connection.requester_id
        connection_map[(connection.organization_id, other_user_id)] = connection
    directory_members = [
        (member, connection_map.get((member.organization_id, member.user_id)))
        for member in member_page.object_list
    ]
    form = ConnectionRequestForm(organizations=organizations)
    if request.method == 'POST':
        form = ConnectionRequestForm(request.POST, organizations=organizations)
        if form.is_valid():
            member = form.cleaned_data['member']
            target = member.user
            if target.pk == request.user.pk:
                form.add_error('member', 'Choose another member to connect with.')
            elif not member.organization.memberships.filter(user=target, is_active=True).exists():
                form.add_error('member', 'This member is not currently active in the chapter.')
            else:
                try:
                    with transaction.atomic():
                        Organization.objects.select_for_update().get(pk=member.organization_id)
                        pair_requests = MemberConnection.objects.filter(
                            organization=member.organization,
                        ).filter(
                            Q(requester=request.user, recipient=target)
                            | Q(requester=target, recipient=request.user),
                        ).order_by('-created_at')
                        if pair_requests.filter(status__in=('pending', 'accepted')).exists():
                            messages.info(request, 'A connection request or connection already exists.')
                            return redirect('network_connections')
                        existing = pair_requests.filter(
                            requester=request.user,
                            recipient=target,
                        ).first() or pair_requests.first()
                        if existing:
                            existing.requester = request.user
                            existing.recipient = target
                            existing.status = 'pending'
                            existing.save(update_fields=['requester', 'recipient', 'status', 'updated_at'])
                            connection = existing
                        else:
                            connection = MemberConnection.objects.create(
                                organization=member.organization,
                                requester=request.user,
                                recipient=target,
                            )
                        Notification.objects.create(
                            user=target,
                            title='New connection request',
                            message=f'{request.user.get_full_name() or request.user.username} wants to connect with you.',
                            link=reverse('network_connections'),
                        )
                        AuditLog.objects.create(
                            organization=member.organization,
                            actor=request.user,
                            action='Connection request sent',
                            details=f'Connection request #{connection.pk}',
                        )
                except IntegrityError:
                    messages.info(request, 'A connection request was already sent. Refresh to see its current status.')
                    return redirect('network_connections')
                messages.success(request, 'Connection request sent.')
                return redirect('network_connections')
    return render(request, 'organizations/network_connections.html', {
        'organizations': organizations,
        'directory_members': directory_members,
        'page_obj': member_page,
        'connection_map': connection_map,
        'incoming_requests': connections.filter(recipient=request.user, status='pending'),
        'my_connections': connections.filter(status='accepted'),
        'form': form,
    })


@login_required
@require_POST
def connection_update(request, pk, action):
    if action not in {'accept', 'decline'}:
        return HttpResponseNotAllowed(['POST'])
    connection = get_object_or_404(
        MemberConnection.objects.select_related('organization'),
        pk=pk,
        organization__in=accessible_organizations(request.user),
        recipient=request.user,
        status='pending',
    )
    connection.status = 'accepted' if action == 'accept' else 'declined'
    connection.save(update_fields=['status', 'updated_at'])
    AuditLog.objects.create(
        organization=connection.organization,
        actor=request.user,
        action=f'Connection request {connection.status}',
        details=f'Connection request #{connection.pk}',
    )
    Notification.objects.create(
        user=connection.requester,
        title='Connection request updated',
        message=f'{request.user.get_full_name() or request.user.username} {connection.get_status_display().lower()} your connection request.',
        link=reverse('network_connections'),
    )
    messages.success(request, f'Connection request {connection.get_status_display().lower()}.')
    return redirect('network_connections')


@login_required
def network_testimonials(request):
    from .utils import get_chapter_settings, record_audit_log
    organizations = accessible_organizations(request.user)
    leader_organization_ids = set(OrganizationMembership.objects.filter(
        organization__in=organizations,
        user=request.user,
        is_active=True,
        role__in=LEADERSHIP_ROLES,
    ).values_list('organization_id', flat=True))
    testimonials = MemberTestimonial.objects.filter(
        organization__in=organizations,
        member__status='active',
    ).select_related('organization', 'member__user', 'author', 'approved_by')
    if not request.user.is_superuser:
        testimonials = testimonials.filter(
            Q(is_approved=True, is_public=True, consent_given=True)
            | Q(author=request.user)
            | Q(member__user=request.user)
            | Q(organization_id__in=leader_organization_ids)
        ).distinct()
    page_obj = Paginator(testimonials, 12).get_page(request.GET.get('page'))
    testimonials_with_permissions = [
        (testimonial, request.user.is_superuser or testimonial.author_id == request.user.pk
         or testimonial.organization_id in leader_organization_ids)
        for testimonial in page_obj.object_list
    ]
    form = MemberTestimonialForm(organizations=organizations)
    if request.method == 'POST':
        form = MemberTestimonialForm(request.POST, organizations=organizations, initial={'author': request.user})
        if form.is_valid():
            member = form.cleaned_data['member']
            if member.user_id == request.user.pk:
                form.add_error('member', 'You cannot write a testimonial for yourself.')
            elif not member.organization.memberships.filter(user=member.user, is_active=True).exists():
                form.add_error('member', 'This member is not currently active in the chapter.')
            else:
                testimonial = form.save(commit=False)
                testimonial.organization = member.organization
                testimonial.author = request.user
                cfg = get_chapter_settings(member.organization)
                if 'consent_given' not in request.POST:
                    testimonial.consent_given = True
                if 'is_public' not in request.POST:
                    testimonial.is_public = True
                if cfg and cfg.require_testimonial_approval and member.organization_id not in leader_organization_ids and not request.user.is_superuser:
                    testimonial.is_approved = False
                else:
                    testimonial.is_approved = True
                    testimonial.approved_by = request.user
                testimonial.save()
                record_audit_log(
                    member.organization, request.user, 'Member testimonial created',
                    details=f'Testimonial for member profile #{member.pk}',
                    model_name='MemberTestimonial', object_id=testimonial.pk,
                )
                messages.success(request, 'Your testimonial has been saved.')
                return redirect('network_testimonials')
    return render(request, 'organizations/network_testimonials.html', {
        'organizations': organizations,
        'testimonials_with_permissions': testimonials_with_permissions,
        'leader_organization_ids': leader_organization_ids,
        'page_obj': page_obj,
        'form': form,
    })


@login_required
@require_POST
def testimonial_review(request, pk, action):
    from django.core.exceptions import PermissionDenied
    from .utils import record_audit_log
    if action not in {'approve', 'hide'}:
        raise Http404
    testimonial = get_object_or_404(
        MemberTestimonial.objects.select_related('organization', 'member'),
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    can_moderate = (
        request.user.is_superuser
        or testimonial.member.user_id == request.user.pk
        or _is_chapter_leader(request.user, testimonial.organization)
    )
    if not can_moderate:
        raise PermissionDenied
    testimonial.is_approved = (action == 'approve')
    testimonial.approved_by = request.user
    testimonial.save(update_fields=['is_approved', 'approved_by'])
    record_audit_log(
        testimonial.organization, request.user, f'Member testimonial {action}d',
        details=f'Testimonial #{testimonial.pk}',
        model_name='MemberTestimonial', object_id=testimonial.pk,
    )
    messages.success(request, f'Testimonial {"approved" if action == "approve" else "hidden"}.')
    return redirect('network_testimonials')


@login_required
@require_POST
def testimonial_delete(request, pk):
    testimonial = get_object_or_404(
        MemberTestimonial.objects.select_related('organization'),
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    if testimonial.author_id != request.user.pk and not _is_chapter_leader(request.user, testimonial.organization):
        messages.error(request, 'You can delete only your own testimonial.')
        return redirect('network_testimonials')
    AuditLog.objects.create(
        organization=testimonial.organization,
        actor=request.user,
        action='Member testimonial removed',
        details=f'Testimonial #{testimonial.pk}',
    )
    testimonial.delete()
    messages.success(request, 'Testimonial removed.')
    return redirect('network_testimonials')


@login_required
def network_gallery(request):
    organizations = accessible_organizations(request.user)
    photos = GalleryPhoto.objects.filter(organization__in=organizations).select_related(
        'organization', 'uploaded_by',
    )
    page_obj = Paginator(photos, 24).get_page(request.GET.get('page'))
    leader_organization_ids = set(OrganizationMembership.objects.filter(
        organization__in=organizations,
        user=request.user,
        is_active=True,
        role__in=LEADERSHIP_ROLES,
    ).values_list('organization_id', flat=True))
    photos_with_permissions = [
        (photo, request.user.is_superuser or photo.uploaded_by_id == request.user.pk
         or photo.organization_id in leader_organization_ids)
        for photo in page_obj.object_list
    ]
    form = GalleryPhotoForm(organizations=organizations)
    if request.method == 'POST':
        form = GalleryPhotoForm(request.POST, request.FILES, organizations=organizations)
        if form.is_valid():
            photo = form.save(commit=False)
            photo.uploaded_by = request.user
            photo.save()
            AuditLog.objects.create(
                organization=photo.organization,
                actor=request.user,
                action='Gallery photo uploaded',
                details=f'Gallery photo #{photo.pk}',
            )
            messages.success(request, 'Photo added to the chapter gallery.')
            return redirect('network_gallery')
    return render(request, 'organizations/network_gallery.html', {
        'organizations': organizations,
        'photos_with_permissions': photos_with_permissions,
        'page_obj': page_obj,
        'form': form,
    })


@login_required
@require_POST
def gallery_photo_delete(request, pk):
    photo = get_object_or_404(
        GalleryPhoto,
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    if photo.uploaded_by_id != request.user.pk and not _is_chapter_leader(request.user, photo.organization):
        messages.error(request, 'You can delete only photos you uploaded.')
        return redirect('network_gallery')
    AuditLog.objects.create(
        organization=photo.organization,
        actor=request.user,
        action='Gallery photo removed',
        details=f'Gallery photo #{photo.pk}',
    )
    photo.image.delete(save=False)
    photo.delete()
    messages.success(request, 'Photo removed from the gallery.')
    return redirect('network_gallery')


def _serve_private_image(image, filename):
    content_type = mimetypes.guess_type(image.name)[0]
    if content_type not in {'image/jpeg', 'image/png', 'image/webp'}:
        content_type = 'application/octet-stream'
    try:
        file_handle = image.open('rb')
    except (FileNotFoundError, OSError, ValueError) as exc:
        raise Http404('Image file not found.') from exc
    response = FileResponse(
        file_handle,
        content_type=content_type,
        as_attachment=False,
        filename=filename,
    )
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, max-age=300'
    return response


def _serve_gallery_photo(photo):
    return _serve_private_image(photo.image, f'chapter-photo-{photo.pk}')


@login_required
def network_gallery_image(request, pk):
    photo = get_object_or_404(
        GalleryPhoto,
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    return _serve_gallery_photo(photo)


@login_required
def gallery_image_by_path(request, image_path):
    photo = get_object_or_404(
        GalleryPhoto,
        image=f'network-gallery/{image_path}',
        organization__in=accessible_organizations(request.user),
    )
    return _serve_gallery_photo(photo)


@login_required
def group_image_by_path(request, image_path):
    group = get_object_or_404(
        NetworkGroup,
        image=f'network-groups/{image_path}',
        organization__in=accessible_organizations(request.user),
    )
    return _serve_private_image(group.image, f'network-group-{group.pk}')


@login_required
def chapter_overview(request):
    organizations = accessible_organizations(request.user)
    organization = _chapter_for_request(request, organizations)
    city = request.GET.get('city', '').strip()
    chapter_cities = list(organizations.exclude(city='').values_list('city', flat=True).distinct().order_by('city'))
    chapter_choices = organizations.filter(city=city) if city else organizations
    context = {
        'organizations': organizations,
        'chapter_choices': chapter_choices,
        'chapter_cities': chapter_cities,
        'selected_city': city or (organization.city if organization else ''),
        'organization': organization,
    }
    if organization:
        context.update(_chapter_context(organization))
        context['chapter_members'] = MemberProfile.objects.filter(
            organization=organization, status='active',
        ).select_related('user', 'industry').order_by('user__first_name', 'user__last_name')[:8]
        context['upcoming_meetings'] = Meeting.objects.filter(
            organization=organization,
            status='scheduled',
            date__gte=timezone.localdate(),
        ).order_by('date', 'time')[:5]
        context['upcoming_events'] = Event.objects.filter(
            organization=organization,
            date__gte=timezone.localdate(),
        ).order_by('date', 'time')[:5]
        context['chapter_updates'] = ChapterNews.objects.filter(
            organization=organization,
            is_published=True,
        ).select_related('author')[:4]
        context['chapter_documents'] = ChapterDocument.objects.filter(
            organization=organization,
        ).select_related('uploaded_by')[:5]
        context['unread_message_count'] = ChapterMessage.objects.filter(
            organization=organization,
            recipient=request.user,
            read_at__isnull=True,
        ).count()
        context['visitor_portal_events'] = Event.objects.filter(
            organization=organization,
            is_public=True,
            date__gte=timezone.localdate(),
        ).order_by('date', 'time')[:5]
    return render(request, 'organizations/chapter_operations.html', context)


@login_required
def chapter_report(request):
    organizations = accessible_organizations(request.user)
    organization = _chapter_for_request(request, organizations)
    context = {'organizations': organizations, 'organization': organization}
    if organization:
        context.update(_chapter_context(organization))
        context['referrals_by_status'] = Referral.objects.filter(
            organization=organization,
        ).values('status').annotate(total=Count('id')).order_by('status')
        context['leads_by_status'] = Lead.objects.filter(
            organization=organization,
        ).values('status').annotate(total=Count('id')).order_by('status')
        context['members_by_industry'] = MemberProfile.objects.filter(
            organization=organization,
        ).values('industry__name').annotate(total=Count('id')).order_by('-total', 'industry__name')
    return render(request, 'organizations/chapter_report.html', context)


@login_required
def chapter_goals(request):
    organizations = accessible_organizations(request.user)
    organization = _chapter_for_request(request, organizations)
    goals = ChapterGoal.objects.filter(organization__in=organizations).select_related('organization', 'owner')
    if organization:
        goals = goals.filter(organization=organization)
    form = ChapterGoalForm(organizations=organizations, initial={'organization': organization})
    if request.method == 'POST':
        form = ChapterGoalForm(request.POST, organizations=organizations)
        if form.is_valid():
            organization = form.cleaned_data['organization']
            if not _is_chapter_leader(request.user, organization):
                messages.error(request, 'Only chapter admins and leaders can create goals.')
            else:
                goal = form.save(commit=False)
                goal.owner = request.user
                goal.save()
                AuditLog.objects.create(
                    organization=organization,
                    actor=request.user,
                    action='Chapter goal created',
                    details=goal.title,
                )
                messages.success(request, 'Chapter goal created.')
                return redirect(f"{reverse('chapter_goals')}?organization={organization.pk}")
    return render(request, 'organizations/chapter_goals.html', {
        'organizations': organizations,
        'organization': organization,
        'goals': goals,
        'goal_forms': {goal.pk: ChapterGoalProgressForm(instance=goal) for goal in goals},
        'form': form,
        'can_manage': bool(organization and _is_chapter_leader(request.user, organization)),
    })


@login_required
@require_POST
def chapter_goal_update(request, pk):
    goal = get_object_or_404(
        ChapterGoal.objects.select_related('organization'),
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    if not _is_chapter_leader(request.user, goal.organization):
        messages.error(request, 'Only chapter admins and leaders can update goals.')
        return redirect('chapter_goals')
    form = ChapterGoalProgressForm(request.POST, instance=goal)
    if form.is_valid():
        form.save()
        AuditLog.objects.create(
            organization=goal.organization,
            actor=request.user,
            action='Chapter goal updated',
            details=goal.title,
        )
        messages.success(request, 'Goal progress updated.')
    else:
        messages.error(request, 'Goal update could not be saved. Check the values and try again.')
    return redirect(f"{reverse('chapter_goals')}?organization={goal.organization_id}")


@login_required
@require_POST
def chapter_goal_delete(request, pk):
    goal = get_object_or_404(
        ChapterGoal,
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    if not _is_chapter_leader(request.user, goal.organization):
        messages.error(request, 'Only chapter admins and leaders can delete goals.')
    else:
        organization_id = goal.organization_id
        title = goal.title
        goal.delete()
        AuditLog.objects.create(
            organization_id=organization_id,
            actor=request.user,
            action='Chapter goal deleted',
            details=title,
        )
        messages.success(request, 'Goal deleted.')
        return redirect(f"{reverse('chapter_goals')}?organization={organization_id}")
    return redirect('chapter_goals')


@login_required
def chapter_news(request):
    organizations = accessible_organizations(request.user)
    organization = _chapter_for_request(request, organizations)
    news = ChapterNews.objects.filter(
        organization__in=organizations,
    ).filter(Q(is_published=True) | Q(author=request.user)).select_related('organization', 'author')
    if organization:
        news = news.filter(organization=organization)
    form = ChapterNewsForm(organizations=organizations, initial={'organization': organization})
    if request.method == 'POST':
        form = ChapterNewsForm(request.POST, organizations=organizations)
        if form.is_valid():
            organization = form.cleaned_data['organization']
            if not _is_chapter_leader(request.user, organization):
                messages.error(request, 'Only chapter admins and leaders can publish chapter news.')
            else:
                post = form.save(commit=False)
                post.author = request.user
                if request.POST.get('save_draft') == '1':
                    post.is_published = False
                post.save()
                AuditLog.objects.create(
                    organization=organization,
                    actor=request.user,
                    action='Chapter news published' if post.is_published else 'Chapter news drafted',
                    details=post.title,
                )
                messages.success(
                    request,
                    'Chapter update published.' if post.is_published else 'Chapter update saved as draft.',
                )
                return redirect(f"{reverse('chapter_news')}?organization={organization.pk}")
    return render(request, 'organizations/chapter_news.html', {
        'organizations': organizations,
        'organization': organization,
        'news_items': news,
        'form': form,
        'can_manage': bool(organization and _is_chapter_leader(request.user, organization)),
    })


@login_required
@require_POST
def chapter_news_publish(request, pk):
    post = get_object_or_404(
        ChapterNews,
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    if post.author_id != request.user.pk and not _is_chapter_leader(request.user, post.organization):
        messages.error(request, 'Only chapter admins and leaders can publish this update.')
    else:
        if not post.is_published:
            post.is_published = True
            post.save(update_fields=['is_published'])
            AuditLog.objects.create(
                organization=post.organization,
                actor=request.user,
                action='Chapter news published',
                details=post.title,
            )
            messages.success(request, 'Chapter draft published.')
        else:
            messages.info(request, 'Chapter update is already published.')
    return redirect(f"{reverse('chapter_news')}?organization={post.organization_id}")


@login_required
@require_POST
def chapter_news_delete(request, pk):
    post = get_object_or_404(
        ChapterNews,
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    organization_id = post.organization_id
    if post.author_id != request.user.pk and not _is_chapter_leader(request.user, post.organization):
        messages.error(request, 'You can remove only your own updates.')
    else:
        title = post.title
        post.delete()
        AuditLog.objects.create(
            organization_id=organization_id,
            actor=request.user,
            action='Chapter news removed',
            details=title,
        )
        messages.success(request, 'Chapter update removed.')
    return redirect(f"{reverse('chapter_news')}?organization={organization_id}")


@login_required
def chapter_email(request):
    organizations = accessible_organizations(request.user)
    organization = _chapter_for_request(request, organizations)
    campaigns = ChapterEmailCampaign.objects.filter(organization__in=organizations).select_related('created_by')
    if organization:
        campaigns = campaigns.filter(organization=organization)
    form = ChapterEmailForm(organizations=organizations, initial={'organization': organization})
    if request.method == 'POST':
        form = ChapterEmailForm(request.POST, organizations=organizations)
        if form.is_valid():
            organization = form.cleaned_data['organization']
            if not _is_chapter_leader(request.user, organization):
                messages.error(request, 'Only chapter admins and leaders can email the full chapter.')
            else:
                recipients = list(organization.memberships.filter(
                    is_active=True,
                    user__is_active=True,
                ).exclude(user__email='').values_list('user__email', flat=True).distinct()[:500])
                if not recipients:
                    messages.error(request, 'No active chapter members have an email address yet.')
                else:
                    campaign = ChapterEmailCampaign.objects.create(
                        organization=organization,
                        subject=form.cleaned_data['subject'],
                        body=form.cleaned_data['body'],
                        created_by=request.user,
                    )
                    sent_count = 0
                    for email_address in recipients:
                        email_message = EmailMultiAlternatives(
                            subject=campaign.subject,
                            body=campaign.body,
                            from_email=None,
                            to=[email_address],
                            headers={'X-BMC-Chapter': str(organization.pk)},
                        )
                        try:
                            sent_count += email_message.send(fail_silently=False)
                        except Exception:
                            continue
                    campaign.recipient_count = sent_count
                    campaign.status = 'sent' if sent_count else 'failed'
                    if sent_count:
                        campaign.sent_at = timezone.now()
                    campaign.save(update_fields=['recipient_count', 'status', 'sent_at'])
                    AuditLog.objects.create(
                        organization=organization,
                        actor=request.user,
                        action='Chapter email sent' if sent_count else 'Chapter email delivery failed',
                        details=f'{campaign.subject} ({sent_count}/{len(recipients)} delivered)',
                    )
                    if sent_count:
                        messages.success(request, f'Email sent to {sent_count} chapter member(s).')
                    else:
                        messages.error(request, 'Email delivery failed. Check the configured email service and try again.')
                    return redirect(f"{reverse('chapter_email')}?organization={organization.pk}")
    return render(request, 'organizations/chapter_email.html', {
        'organizations': organizations,
        'organization': organization,
        'campaigns': campaigns[:10],
        'form': form,
        'can_manage': bool(organization and _is_chapter_leader(request.user, organization)),
    })


@login_required
def chapter_documents(request):
    organizations = accessible_organizations(request.user)
    organization = _chapter_for_request(request, organizations)
    documents = ChapterDocument.objects.filter(
        organization__in=organizations,
    ).select_related('organization', 'uploaded_by')
    if organization:
        documents = documents.filter(organization=organization)
    form = ChapterDocumentForm(organizations=organizations, initial={'organization': organization})
    if request.method == 'POST':
        form = ChapterDocumentForm(request.POST, request.FILES, organizations=organizations)
        if form.is_valid():
            organization = form.cleaned_data['organization']
            if not _is_chapter_leader(request.user, organization):
                messages.error(request, 'Only chapter admins and leaders can upload shared documents.')
            else:
                document = form.save(commit=False)
                document.uploaded_by = request.user
                document.save()
                AuditLog.objects.create(
                    organization=organization,
                    actor=request.user,
                    action='Chapter document uploaded',
                    details=document.title,
                )
                messages.success(request, 'Chapter document uploaded.')
                return redirect(f"{reverse('chapter_documents')}?organization={organization.pk}")
    return render(request, 'organizations/chapter_documents.html', {
        'organizations': organizations,
        'organization': organization,
        'documents': documents,
        'form': form,
        'can_manage': bool(organization and _is_chapter_leader(request.user, organization)),
    })


@login_required
def chapter_document_download(request, pk):
    document = get_object_or_404(
        ChapterDocument,
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    safe_name = get_valid_filename(os.path.basename(document.file.name))
    response = FileResponse(document.file.open('rb'), as_attachment=True, filename=safe_name)
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
def chapter_document_by_path(request, file_path):
    document = get_object_or_404(
        ChapterDocument,
        file=f'chapter-documents/{file_path}',
        organization__in=accessible_organizations(request.user),
    )
    safe_name = get_valid_filename(os.path.basename(document.file.name))
    response = FileResponse(document.file.open('rb'), as_attachment=True, filename=safe_name)
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
@require_POST
def chapter_document_delete(request, pk):
    document = get_object_or_404(
        ChapterDocument,
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    if document.uploaded_by_id != request.user.pk and not _is_chapter_leader(request.user, document.organization):
        messages.error(request, 'You can delete only documents you uploaded.')
        return redirect(f"{reverse('chapter_documents')}?organization={document.organization_id}")
    organization_id = document.organization_id
    title = document.title
    document.file.delete(save=False)
    document.delete()
    AuditLog.objects.create(
        organization_id=organization_id,
        actor=request.user,
        action='Chapter document removed',
        details=title,
    )
    messages.success(request, 'Chapter document removed.')
    return redirect(f"{reverse('chapter_documents')}?organization={organization_id}")


@login_required
def chapter_messages(request):
    organizations = accessible_organizations(request.user)
    organization = _chapter_for_request(request, organizations)
    messages_queryset = ChapterMessage.objects.filter(
        organization__in=organizations,
    ).select_related(
        'organization', 'sender', 'recipient',
    )
    if organization:
        messages_queryset = messages_queryset.filter(organization=organization)
    sent_box = request.GET.get('box') == 'sent'
    if sent_box:
        messages_queryset = messages_queryset.filter(sender=request.user, deleted_by_sender=False)
    else:
        messages_queryset = messages_queryset.filter(recipient=request.user, deleted_by_recipient=False)
    form = ChapterMessageForm(organizations=organizations, user=request.user, initial={'organization': organization})
    if request.method == 'POST':
        form = ChapterMessageForm(request.POST, organizations=organizations, user=request.user)
        if form.is_valid():
            message_record = form.save(commit=False)
            membership = OrganizationMembership.objects.filter(
                organization=message_record.organization,
                user=request.user,
                is_active=True,
            ).exists()
            if not membership:
                messages.error(request, 'You must be an active chapter member to send a message.')
            else:
                message_record.sender = request.user
                message_record.save()
                Notification.objects.create(
                    user=message_record.recipient,
                    title='New chapter message',
                    message=f'{request.user.get_full_name() or request.user.username}: {message_record.subject}',
                    link=reverse('chapter_messages') + f'?organization={message_record.organization_id}',
                )
                AuditLog.objects.create(
                    organization=message_record.organization,
                    actor=request.user,
                    action='Chapter message sent',
                    details=message_record.subject,
                )
                messages.success(request, 'Message sent.')
                return redirect(f"{reverse('chapter_messages')}?organization={message_record.organization_id}")
    return render(request, 'organizations/chapter_messages.html', {
        'organizations': organizations,
        'organization': organization,
        'chapter_messages': messages_queryset[:50],
        'form': form,
        'sent_box': sent_box,
        'unread_message_count': ChapterMessage.objects.filter(
            organization__in=organizations,
            recipient=request.user,
            deleted_by_recipient=False,
            read_at__isnull=True,
        ).count(),
    })


@login_required
def chapter_message_detail(request, pk):
    message_record = get_object_or_404(
        ChapterMessage.objects.select_related('organization', 'sender', 'recipient'),
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    is_sender = message_record.sender_id == request.user.pk and not message_record.deleted_by_sender
    is_recipient = message_record.recipient_id == request.user.pk and not message_record.deleted_by_recipient
    if not (is_sender or is_recipient):
        raise Http404
    if is_recipient and message_record.read_at is None:
        message_record.read_at = timezone.now()
        message_record.save(update_fields=['read_at'])
    return render(request, 'organizations/chapter_message_detail.html', {
        'chapter_message': message_record,
    })


@login_required
@require_POST
def chapter_message_delete(request, pk):
    message_record = get_object_or_404(
        ChapterMessage,
        pk=pk,
        organization__in=accessible_organizations(request.user),
    )
    if request.user.pk not in {message_record.sender_id, message_record.recipient_id}:
        raise Http404
    organization_id = message_record.organization_id
    subject = message_record.subject
    box = request.POST.get('box') or ('inbox' if message_record.recipient_id == request.user.pk else 'sent')
    update_fields = []
    if message_record.sender_id == request.user.pk and not message_record.deleted_by_sender:
        message_record.deleted_by_sender = True
        update_fields.append('deleted_by_sender')
    if message_record.recipient_id == request.user.pk and not message_record.deleted_by_recipient:
        message_record.deleted_by_recipient = True
        update_fields.append('deleted_by_recipient')
    if message_record.deleted_by_sender and message_record.deleted_by_recipient:
        message_record.delete()
    elif update_fields:
        message_record.save(update_fields=update_fields)
    AuditLog.objects.create(
        organization_id=organization_id,
        actor=request.user,
        action='Chapter message deleted',
        details=subject,
    )
    messages.success(request, 'Message deleted.')
    query = f'?organization={organization_id}'
    if box == 'sent':
        query += '&box=sent'
    return redirect(f"{reverse('chapter_messages')}{query}")
