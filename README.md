# OLMS - Online Learning Management System

A complete e-learning platform built with **Django 5.1** and **Tailwind CSS**. It has a 3D glass interface (three.js) and full light and dark themes, and it works on phones, tablets and desktops.

Students browse and buy courses with **bKash**, learn lesson by lesson, chat with their instructor and earn **verifiable certificates**. Teachers publish courses, verify payments, run coupons and track student progress. Admins see platform-wide analytics.

**Live demo:** https://olms-nafees.azurewebsites.net

> Hosted on Azure's free plan, so the first visit may be slow while it wakes up.

| Dark theme | Light theme |
|---|---|
| ![Home, dark](docs/screenshots/home-dark.jpg) | ![Home, light](docs/screenshots/home-light.jpg) |
| ![Teacher dashboard](docs/screenshots/teacher-dashboard.jpg) | ![Admin dashboard](docs/screenshots/admin-dashboard.jpg) |

<p align="center"><img src="docs/screenshots/mobile.jpg" alt="Mobile screens" width="720"></p>

---

## Features

| Area | What's included |
|---|---|
| **Design** | Tailwind CSS design system, iridescent 3D glass background (three.js) that follows the light/dark theme, 3D tilt cards, scroll reveals, self-hosted fonts, mobile drawer menu, printable invoices and certificates |
| **Accounts** | Sign up as student or teacher (admin can't be self-assigned), log in with username **or** email, "keep me signed in", lockout after repeated failed logins, password change and reset by email, profile photo and bio, public instructor pages |
| **Courses** | Catalog with search, category/level/price filters and 5 sort orders. Rich course pages (outcomes, requirements, curriculum, related courses), auto-generated covers, draft/published states |
| **Lessons** | PDF (inline viewer and download), **video links from any site** (YouTube, Vimeo, Facebook, Google Drive, Loom…) shown as a preview card that opens the video in a new tab (YouTube links show their real thumbnail, which also becomes the course cover when no image is uploaded), written articles. Ordering, durations, free preview lessons. **YouTube video lessons are always free**: anyone can watch them without enrolling or paying |
| **Learning** | Per-lesson progress tracking, progress bars, next/previous navigation, automatic **certificate** on completion with a public verification page |
| **Quizzes** | Teachers add multiple-choice questions to any lesson; students get instant scores and explanations. Teachers can export student progress to CSV |
| **Community** | 1–5★ reviews (enrolled students only), wishlist, course announcements, real-time-style chat (sends without reload and polls for new messages) with unread badges |
| **Payments** | Free courses unlock instantly. Paid courses use bKash with Bangladeshi number validation, **single-use Transaction IDs**, and a **teacher/admin verification queue** (verify/reject with a note, resubmit). Percentage coupons (course-specific or site-wide, usage limits, expiry; 100% coupons enroll instantly). Invoices with unique numbers |
| **Dashboards** | Student: continue learning, certificates, announcements, recommendations. Teacher: students, earnings, ratings, monthly chart, payments to verify. Admin: users, revenue, enrollments charts, top courses, newest members |
| **Security** | Secrets in `.env`, secure cookies, HSTS and SSL redirect in production, POST-only logout and state changes, role-based permissions (403 for the wrong role), PDF magic-byte check and upload size limits, lesson PDFs served only to people with access, no inline scripts |
| **Quality** | 56 automated tests, GitHub Actions CI, `seed_demo` command, custom 403/404/500 pages |

---

## Run it on your computer

You need **Python 3.10+** (3.12 recommended).

### Get the code
```bash
git clone https://github.com/nafeesalmahadi/OLMS-Online-Learning-Management-System.git
cd OLMS-Online-Learning-Management-System
```

### Windows (PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open **http://127.0.0.1:8000**.

### Demo accounts (local computer only)
`seed_demo` creates these accounts. On the live site they use a private password, so the password below does not work there.

| Role | Username | Password |
|---|---|---|
| Admin (also opens `/admin/`) | `admin` | `Demo@12345` |
| Teacher | `farzana` (also `rahim`, `nadia`) | `Demo@12345` |
| Student | `amena` (also `tanvir`, `sumaiya`, `arif`) | `Demo@12345` |

To create your own admin instead: `python manage.py createsuperuser`

### Try the main flows
1. Sign in as **arif**, open *UI/UX Design Fundamentals* (payment under review), then sign in as **rahim**, go to **Payment reviews** and verify it.
2. As a student, enroll in a paid course, use coupon **WELCOME20** (20% off) or **MLHALF** (50% off the ML course), and submit a TrxID such as `8XK2PLMN45`.
3. Mark all lessons complete to get a certificate, then check it at **Verify**.
4. Open the chat between **amena** and **farzana** in two browsers. New messages show up automatically.

### See it on your phone (same Wi-Fi)
1. Find your computer's IP (`ipconfig` on Windows, `hostname -I` on Linux).
2. Add it in `.env`: `ALLOWED_HOSTS=localhost,127.0.0.1,192.168.0.110`
3. Run `python manage.py runserver 0.0.0.0:8000` and open `http://192.168.0.110:8000` on your phone.

### Run the tests
```bash
python manage.py test
```

---

## Deployment (Azure App Service, free F1 plan)

The live demo runs on Azure App Service (Linux, Python 3.12). Run these in [Azure Cloud Shell](https://shell.azure.com) (Bash). Choose your own app name, and a region your subscription allows.

```bash
git clone https://github.com/nafeesalmahadi/OLMS-Online-Learning-Management-System.git
cd OLMS-Online-Learning-Management-System
APP=your-app-name

az group create -n olms-rg -l eastasia
az appservice plan create -g olms-rg -n olms-plan -l eastasia --is-linux --sku F1
az webapp create -g olms-rg -p olms-plan -n $APP --runtime "PYTHON:3.12"
```

Set a private password for the demo accounts (10+ characters). Run this line on its own:

```bash
read -s -p "Admin password: " PW
```

Then configure and deploy:

```bash
HOST=$(az webapp show -g olms-rg -n $APP --query defaultHostName -o tsv)
KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(50))")

az webapp config appsettings set -g olms-rg -n $APP -o none --settings \
  SCM_DO_BUILD_DURING_DEPLOYMENT=true SECRET_KEY="$KEY" DEBUG=0 DEMO_PASSWORD="$PW" \
  ALLOWED_HOSTS="$HOST" CSRF_TRUSTED_ORIGINS="https://$HOST" \
  DATABASE_URL="sqlite:////home/olms.sqlite3" MEDIA_ROOT="/home/media"

az webapp config set -g olms-rg -n $APP -o none --startup-file \
  "python manage.py migrate --no-input && python manage.py seed_demo && gunicorn --bind=0.0.0.0:8000 olms_project.wsgi"

git archive -o ~/app.zip HEAD
az webapp deploy -g olms-rg -n $APP --src-path ~/app.zip --type zip
```

The free plan sleeps when idle and has daily CPU limits, so use it for demos only. SQLite and uploads are kept under `/home`. For real users, use PostgreSQL (`DATABASE_URL`).

### Other hosts
`render.yaml` is included for a Render Blueprint (its free disk is temporary). On any other host set `SECRET_KEY`, `DEBUG=0`, `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`, then run:

```bash
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate
gunicorn olms_project.wsgi
```

Static files are served by WhiteNoise. Uploaded media is served by Django by default (`SERVE_MEDIA=1`).

> GitHub Pages only hosts static sites, so it can't run Django.

---

## Payments: demo mode vs real mode

| `PAYMENT_AUTO_APPROVE` | Behaviour |
|---|---|
| `0` (default) | The student submits their bKash number and TrxID. The course teacher or an admin compares it with the bKash statement and clicks **Verify** (or **Reject** with a reason). Each TrxID can only be used once. |
| `1` | Payments are approved immediately. Use this for client demos. |

Set your merchant number with `BKASH_MERCHANT_NUMBER`. If you later want fully automatic checkout, `Payment.mark_verified()` is the single place to call from a bKash Tokenized Checkout callback.

---

## Changing the design

The compiled stylesheet `static/css/app.css` is committed, so **Node isn't needed to run the site**. Rebuild it only if you edit `assets/tailwind.css`, the templates' classes or `tailwind.config.js`:

```bash
npm install
npm run build:css      # or: npm run watch:css  while editing
```

- Colours and glass effects are CSS variables at the top of `assets/tailwind.css` (`:root` for light, `.dark` for dark).
- The 3D scene is `static/js/bg3d.js`: shapes, colours and positions are in the `defs` list. It caps itself at 30 fps, pauses in background tabs, falls back to a still frame on slow devices, and respects "reduce motion".
- Interface behaviour (theme switch, menus, chat, wishlist, progress) is in `static/js/app.js`.

---

## Upgrading from the previous version

Your existing `db.sqlite3` upgrades in place. `python manage.py migrate` adds the new tables and fields, and a data migration marks old successful payments as **verified** so existing students keep their access. URL changes: login, register and dashboard now live under `/accounts/` (`/accounts/login/` and so on).

## Project structure
```
olms_project/   settings (env-driven), urls, wsgi
core/           home page, icons/template helpers, validators, role decorators, seed_demo
accounts/       custom user, auth, dashboards, profiles, instructors
courses/        courses, lessons, progress, reviews, wishlist, announcements, certificates
payments/       enrollments, bKash checkout, verification queue, coupons, invoices
messaging/      conversations, chat, unread counts
templates/      base layout, shared partials, error pages, password emails
assets/         Tailwind source CSS
static/         compiled CSS, JS (app, 3D background), three.js, fonts, favicon
```

## Licenses
three.js (MIT) and the Sora and Plus Jakarta Sans fonts (SIL Open Font License) are bundled. Their licence files are in `static/js/vendor/` and `static/fonts/`.
