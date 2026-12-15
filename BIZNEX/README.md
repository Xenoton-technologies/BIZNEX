# BIZNEX

BIZNEX is a local MVP for multi-organization business networking, referrals, CRM, meetings and events.

## Windows setup

```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000/

## Demo user

For a ready local demo, run the idempotent seed command below, then sign in as `admin` / `admin12345`, `alice` / `demo12345`, or `bob` / `demo12345`.

```bat
python manage.py shell -c "exec(open('docs/seed_demo.py').read())"
```

## Chapter Operations demo

Open **Operations → Chapter** after signing in. The seeded Madurai chapter includes example groups, connections, testimonials, gallery image, goals, news, a public event and visitor, a private document, and an unread direct message. You can try goal progress, publish chapter news, create a group, join/leave groups, download the private file, and open the event's visitor registration portal.

Chapter email uses Django's console backend locally. A send creates a delivery record and writes messages to the development server console; it does not deliver external email unless SMTP settings are configured in `.env`.

The chapter selector scopes reports, visitors, meetings, goals, news, messages and documents to organizations the signed-in user can access. Public visitor sign-up is available only for upcoming events marked public and uses an unguessable event registration token.
