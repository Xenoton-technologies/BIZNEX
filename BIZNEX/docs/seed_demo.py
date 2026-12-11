from django.contrib.auth.models import User
from apps.accounts.models import UserProfile
from apps.organizations.models import Organization, OrganizationMembership, BusinessCategory
from apps.members.models import MemberProfile
from apps.referrals.models import Referral
from apps.crm.models import Lead
from apps.meetings.models import Meeting
from apps.events.models import Event
from datetime import date, time, timedelta

admin_user, created = User.objects.get_or_create(username='admin', defaults={'email':'admin@biznex.local','is_staff':True,'is_superuser':True})
if created:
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
print('Demo data seeded. Sign in: admin / admin12345')
