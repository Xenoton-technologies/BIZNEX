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

For a ready local demo, run the seed command described below, then sign in as `admin` / `admin12345`.

```bat
python manage.py shell -c "exec(open('docs/seed_demo.py').read())"
```
