from django.contrib.auth.models import User
from apps.accounts.models import UserProfile
from apps.organizations.models import Organization, OrganizationMembership, BusinessCategory
from apps.members.models import MemberProfile
from apps.referrals.models import Referral
from apps.crm.models import Lead
from apps.meetings.models import Meeting
from apps.events.models import Event, Visitor
from apps.notifications.models import Notification
from apps.organizations.models import (
    AuditLog,
    ChapterDocument,
    ChapterEmailCampaign,
    ChapterGoal,
    ChapterMessage,
    ChapterNews,
    GalleryPhoto,
    MemberConnection,
    MemberTestimonial,
    NetworkGroup,
)
from datetime import date, time, timedelta
from django.core.files.base import ContentFile
from io import BytesIO
from PIL import Image

admin_user, created = User.objects.get_or_create(username='admin', defaults={'email':'admin@biznex.local','is_staff':True,'is_superuser':True})
admin_user.email = admin_user.email or 'admin@biznex.local'
admin_user.is_staff = True
admin_user.is_superuser = True
admin_user.is_active = True
admin_user.set_password('admin12345')
admin_user.save()
admin_user.profile.role = 'super_admin'
admin_user.profile.save()

alice, _ = User.objects.get_or_create(username='alice', defaults={'first_name':'Alice','last_name':'Morgan','email':'alice@biznex.local'})
alice.set_password('demo12345')
alice.save()
bob, _ = User.objects.get_or_create(username='bob', defaults={'first_name':'Bob','last_name':'Taylor','email':'bob@biznex.local'})
bob.set_password('demo12345')
bob.save()

category, _ = BusinessCategory.objects.get_or_create(name='Professional Services')
org, _ = Organization.objects.get_or_create(slug='capital-network', defaults={'name':'Capital Business Network','description':'A curated network of local business leaders.','industry':category,'city':'Chennai','created_by':admin_user})
OrganizationMembership.objects.get_or_create(organization=org,user=admin_user,defaults={'role':'admin'})
OrganizationMembership.objects.get_or_create(organization=org,user=alice,defaults={'role':'owner'})
OrganizationMembership.objects.get_or_create(organization=org,user=bob,defaults={'role':'employee'})
MemberProfile.objects.get_or_create(user=alice,organization=org,defaults={'business_name':'Morgan Advisory','designation':'Founder','industry':category,'skills':'Strategy, Finance'})
MemberProfile.objects.get_or_create(user=bob,organization=org,defaults={'business_name':'Taylor IT Solutions','designation':'Director','industry':category,'skills':'Technology, Automation'})

Referral.objects.get_or_create(organization=org,sender=alice,recipient=bob,title='Opportunity: regional expansion',
defaults={'description':'A growing retailer is seeking a technology partner for a regional expansion project.','contact_person':'Priya Raman','contact_details':'priya@example.com','priority':'high','status':'pending'})
Lead.objects.get_or_create(organization=org,owner=alice,name='Greenleaf Retail',defaults={'company':'Greenleaf Retail','email':'team@greenleaf.example','source':'Referral','value':125000,'status':'qualified','follow_up':date.today()+timedelta(days=3)})
Meeting.objects.get_or_create(organization=org,title='Quarterly member networking',date=date.today()+timedelta(days=7),time=time(10,30),defaults={'location':'Network Hub','created_by':alice,'status':'scheduled'})
Event.objects.get_or_create(organization=org,title='Business Growth Forum',date=date.today()+timedelta(days=14),time=time(18,0),defaults={'location':'Grand Conference Hall','created_by':admin_user,'is_public':True})

# Chapter Operations and Network demo workspace. All records use get_or_create so the seed is safe to rerun.
chapter, _ = Organization.objects.get_or_create(
    slug='bni-chanakyaas-madurai',
    defaults={
        'name': 'BNI Chanakyaas',
        'description': 'A sample Madurai chapter workspace for demonstrating BIZNEX networking and chapter operations.',
        'industry': category,
        'city': 'Madurai',
        'created_by': admin_user,
    },
)
OrganizationMembership.objects.update_or_create(
    organization=chapter, user=admin_user,
    defaults={'role': 'admin', 'is_active': True},
)
OrganizationMembership.objects.update_or_create(
    organization=chapter, user=alice,
    defaults={'role': 'leader', 'is_active': True},
)
OrganizationMembership.objects.update_or_create(
    organization=chapter, user=bob,
    defaults={'role': 'owner', 'is_active': True},
)
alice_chapter_profile, _ = MemberProfile.objects.update_or_create(
    user=alice,
    organization=chapter,
    defaults={'business_name': 'Morgan Advisory', 'designation': 'Founder', 'industry': category, 'skills': 'Referrals, Strategy', 'status': 'active'},
)
bob_chapter_profile, _ = MemberProfile.objects.update_or_create(
    user=bob,
    organization=chapter,
    defaults={'business_name': 'Taylor IT Solutions', 'designation': 'Technology Partner', 'industry': category, 'skills': 'Technology, Automation', 'status': 'active'},
)

group, _ = NetworkGroup.objects.get_or_create(
    organization=chapter,
    name='Madurai Growth Circle',
    defaults={'group_type': 'industry', 'description': 'Local founders exchanging warm introductions, expertise and referrals.', 'created_by': admin_user},
)
group.members.add(alice, bob)
MemberConnection.objects.get_or_create(
    organization=chapter,
    requester=alice,
    recipient=bob,
    defaults={'status': 'accepted'},
)
MemberTestimonial.objects.get_or_create(
    organization=chapter,
    member=bob_chapter_profile,
    author=alice,
    defaults={'content': 'Bob is a reliable technology partner who makes complex work simple for local businesses.'},
)
gallery_photo, created_gallery_photo = GalleryPhoto.objects.get_or_create(
    organization=chapter,
    caption='Madurai chapter networking breakfast',
    defaults={'uploaded_by': admin_user},
)
if created_gallery_photo or not gallery_photo.image:
    image_buffer = BytesIO()
    Image.new('RGB', (960, 560), color=(181, 31, 51)).save(image_buffer, format='JPEG', quality=82)
    gallery_photo.image.save('madurai-chapter-demo.jpg', ContentFile(image_buffer.getvalue()), save=True)

ChapterGoal.objects.get_or_create(
    organization=chapter,
    title='Create 20 warm introductions',
    defaults={
        'description': 'Help members meet qualified local business prospects this month.',
        'metric': 'Warm introductions',
        'target_value': 20,
        'current_value': 8,
        'start_date': date.today().replace(day=1),
        'end_date': date.today() + timedelta(days=21),
        'status': 'active',
        'owner': alice,
    },
)
ChapterNews.objects.get_or_create(
    organization=chapter,
    title='Welcome to the Madurai chapter workspace',
    defaults={
        'body': 'This sample update demonstrates the chapter bulletin. Add news, upcoming meetings and member opportunities here.',
        'author': admin_user,
        'is_published': True,
    },
)

chapter_event, _ = Event.objects.get_or_create(
    organization=chapter,
    title='Madurai Business Connect',
    date=date.today() + timedelta(days=7),
    time=time(18, 30),
    defaults={
        'description': 'An open chapter networking evening for local business owners.',
        'location': 'Madurai Business Centre',
        'created_by': admin_user,
        'is_public': True,
    },
)
Visitor.objects.get_or_create(
    event=chapter_event,
    name='Kavitha Demo Visitor',
    defaults={'email': 'kavitha.visitor@example.test', 'phone': '0452 555 0180', 'follow_up_status': 'new'},
)

document, created_document = ChapterDocument.objects.get_or_create(
    organization=chapter,
    title='Madurai Chapter Welcome Guide',
    defaults={'description': 'Sample private chapter document for testing authenticated downloads.', 'uploaded_by': admin_user},
)
if created_document or not document.file:
    document.file.save(
        'madurai-chapter-welcome.txt',
        ContentFile('Welcome to the BIZNEX Madurai chapter. Use this sample file to test private chapter document downloads.\n'.encode()),
        save=True,
    )

ChapterMessage.objects.get_or_create(
    organization=chapter,
    sender=alice,
    recipient=bob,
    subject='Follow up on the local retailer referral',
    defaults={'body': 'Hi Bob, can we catch up this week to discuss the warm introduction?', 'read_at': None},
)
ChapterEmailCampaign.objects.get_or_create(
    organization=chapter,
    subject='Sample: Madurai chapter monthly update',
    defaults={
        'body': 'This is a demo draft record only; it was not sent to anyone. Use Create Email to test delivery.',
        'recipient_count': 0,
        'status': 'draft',
        'created_by': admin_user,
    },
)
Notification.objects.get_or_create(
    user=alice,
    title='Sample chapter update',
    defaults={'message': 'The Madurai chapter has a new networking update.', 'link': '/organizations/chapter/'},
)
print('Demo data seeded. Sign in: admin / admin12345 or alice / demo12345 or bob / demo12345')
