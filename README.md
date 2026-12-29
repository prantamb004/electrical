# Electrical Contractor Management Portal (staging copy)

Independent staging package of the contractor portal. Flask API + React (Vite) SPA + MySQL 8.4.

This copy is meant to run outside MonkeyCode. It does not include live credentials, uploaded files, generated invoices, or the SQLite snapshot `portal.db`.


## Stack

| Layer | Technology |
| --- | --- |
| Frontend | React 18, Vite 5, React Router 6, Recharts, Lucide |
| Backend | Flask 3, Flask-SQLAlchemy, Flask-CORS, PyJWT, Werkzeug |
| Database | MySQL 8.4 via PyMySQL (`utf8mb4` / InnoDB) |
| Documents | ReportLab, openpyxl, xlrd, pdfplumber, pypdf, Pillow, pdf2image, pytesseract |
| Production WSGI | Gunicorn |

## Folder structure

```text
.
├── README.md
├── .env.example
├── .gitignore
├── start.sh                          # local convenience: MySQL + Flask + Vite
├── backend/
│   ├── app.py                        # Flask entry point (app object)
│   ├── models.py
│   ├── attendance.py
│   ├── payroll.py
│   ├── extract.py
│   ├── excel_import.py
│   ├── sheet_import.py
│   ├── reports.py                    # Excel/PDF builders (no external template files)
│   ├── migrate_to_mysql.py           # optional SQLite -> MySQL helper (needs a local portal.db)
│   ├── reset_data.py
│   ├── requirements.txt
│   └── uploads/                      # runtime storage (empty in this package)
│       └── invoices/                 # generated Tax Invoice PDFs
└── frontend/
    ├── package.json
    ├── package-lock.json
    ├── index.html
    ├── vite.config.js
    └── src/                          # pages, components, routes, API client
```

There is no Alembic/Flask-Migrate tree. Schema is created by SQLAlchemy `db.create_all()` plus `ensure_schema()` when the API process starts (unless `SKIP_DB_BOOTSTRAP=1`).

PDFs and Excel workbooks are built in code (`backend/reports.py`). There are no separate `.html` / `.xlsx` template assets to copy.

## Environment variables

| Name | Required | Used by | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | Yes (staging/production) | Backend | SQLAlchemy URI. Must be MySQL (`mysql+pymysql://...`). |
| `APP_SECRET` | Yes (staging/production) | Backend | Flask `SECRET_KEY` and JWT signing secret. |
| `FLASK_ENV` / `APP_ENV` | Recommended | Backend | Set `production` on the live server. Enforces secure config and disables demo seeding by default. |
| `ADMIN_USERNAME` | No | Backend | First admin username (default `admin`). |
| `ADMIN_PASSWORD` | Yes (production bootstrap) | Backend | First admin password when the users table is empty. Required in production. |
| `ADMIN_FULL_NAME` | No | Backend | First admin display name (default `Administrator`). |
| `SEED_DEMO_DATA` | No | Backend | `1` seeds sample demo data into an empty database. Defaults to `0`; keep `0` in production. |
| `UPLOAD_DIR` | Recommended | Backend | Persistent upload directory (default `backend/uploads`, Docker `/data/uploads`). |
| `CORS_ORIGINS` | No | Backend | Comma-separated allowed origins for `/api/*` (default `*`). |
| `SKIP_DB_BOOTSTRAP` | No | Backend | `1` skips `create_all` / `ensure_schema` / admin bootstrap on import. |

Frontend: no `VITE_*` variables. The client calls `/api/...` on the same origin.

Copy `.env.example` and fill in real values. Do not commit `.env`.

## Storage locations

| Path | Contents |
| --- | --- |
| `backend/uploads/` | Uploaded attachments, labourer photos, company-pad image, extract job files |
| `backend/uploads/invoices/` | Issued GST Tax Invoice PDFs (immutable once written) |

Create both directories (they are present, empty, with `.gitkeep`). Persist them across deploys. Back them up together with MySQL.

## Flask entry point and Gunicorn

- Module: `backend/app.py`
- WSGI object: `app`
- Dev: `python3 app.py` binds `0.0.0.0:3001`
- Production (from `backend/`):

```bash
# Install Python dependencies
pip install -r requirements.txt

# Create empty MySQL schema electrical_contractor_portal (utf8mb4 / InnoDB),
# then export DATABASE_URL and APP_SECRET and start:
gunicorn -b 0.0.0.0:3001 --workers 2 --timeout 120 app:app
```

On first start, leave `SKIP_DB_BOOTSTRAP` unset so tables are created and an admin user is bootstrapped only when the database is empty. In production (`FLASK_ENV=production`), `ADMIN_PASSWORD` is required and demo data is not seeded.

Default local login (when no admin env vars are supplied): `admin` / `admin123`. Always set a strong `ADMIN_PASSWORD` in production and change the password after first login.

## Frontend install, build, run

```bash
cd frontend
npm ci
```

Development (proxies `/api` to `http://localhost:3001`):

```bash
npm run dev
```

Production build:

```bash
npm run build
```

Serve `frontend/dist` behind a reverse proxy. Forward `/api` to Gunicorn (`http://127.0.0.1:3001`). Example nginx location:

```nginx
location /api/ {
    proxy_pass http://127.0.0.1:3001;
    proxy_set_header Host $host;
    proxy_set_header Authorization $http_authorization;
}

location / {
    root /var/www/portal/dist;
    try_files $uri /index.html;
}
```

`vite.config.js` currently lists MonkeyCode preview hosts and uses `hmr.protocol = 'wss'` with `clientPort: 443`. That is only needed on MonkeyCode. For an independent staging Vite dev server, replace `allowedHosts` with your staging hostname (or `true`) and drop the forced WSS HMR block if you are not behind that preview proxy.

## MySQL

1. Install MySQL 8.4.
2. Create database `electrical_contractor_portal` with `utf8mb4`.
3. Create an application user and grant privileges.
4. Set `DATABASE_URL`. Do not point the app at SQLite.

`backend/migrate_to_mysql.py` copies from a local `portal.db` if you have one. This package does **not** ship `portal.db`. Staging must start from an empty MySQL database (or a dump you restore yourself).

System packages used by document import (optional but required for OCR/PDF rasterisation):

```bash
# Debian/Ubuntu
apt-get install -y tesseract-ocr poppler-utils
```

## Local convenience script

`./start.sh` starts mysqld if port 3306 is free, then Flask on 3001 and Vite on 5173. It still needs MySQL credentials matching `DATABASE_URL`.

## MonkeyCode-specific notes

| Item | Impact on independent staging |
| --- | --- |
| `frontend/vite.config.js` `allowedHosts` includes `.monkeycode-ai.live` / `.monkeycode-ai.online` | Dev-server host allow-list. Change for your domain. |
| `frontend/vite.config.js` HMR `wss` / clientPort `443` | Preview-proxy HMR. Disable for a normal local/staging Vite. |
| No runtime calls to MonkeyCode APIs | Application APIs are self-contained Flask routes. |
| No hardcoded preview URLs in app source | Frontend uses relative `/api`. |

## Production deployment (Docker Compose)

The repository includes a production-ready compose stack:

- `db`: MySQL 8.4 with a persistent named volume `mysql_data`
- `backend`: Gunicorn serving the Flask API, with the `uploads_data` volume mounted at `/data/uploads`
- `frontend`: nginx serving the built React SPA and reverse-proxying `/api/` to the backend

Persistent data is stored in Docker volumes, so database rows, uploaded files and generated invoice PDFs survive container restarts, re-creations and new GitHub commits.

### First-time deployment

```bash
# 1. On the server, clone the repository
git clone https://github.com/prantamb004/electrical.git
cd electrical

# 2. Create the production environment file from the template
cp .env.example .env
chmod 600 .env

# 3. Edit .env and set strong values:
#    MYSQL_PASSWORD, MYSQL_ROOT_PASSWORD, APP_SECRET, ADMIN_PASSWORD
#    FLASK_ENV=production, APP_ENV=production, SEED_DEMO_DATA=0

# 4. Build and start the stack
docker compose up -d --build

# 5. Check health
docker compose ps
curl http://127.0.0.1:8080/api/health
```

Open `http://SERVER_IP:8080` and sign in with the `ADMIN_USERNAME` / `ADMIN_PASSWORD` from `.env`.

The database starts empty. Enter business data through the application UI; all changes are committed to MySQL in the `mysql_data` volume. Re-running `docker compose up -d --build`, pulling new GitHub commits, or restarting the server does not wipe volumes.

### Updating after new GitHub commits

```bash
git pull --ff-only origin main
docker compose up -d --build
```

Schema changes handled by `ensure_schema()` run automatically on backend start. Existing rows and uploaded files are preserved.

### Backups

```bash
# Database dump
docker compose exec -T db sh -c 'mysqldump -u root -p"$MYSQL_ROOT_PASSWORD" "$MYSQL_DATABASE"' > backup.sql

# Uploads and generated invoices
docker compose cp backend:/data/uploads ./uploads-backup
```

Schedule and store these backups outside the server. Named Docker volumes are durable across container lifecycle, but not across loss of the host.

### GitHub Actions

`.github/workflows/ci.yml` builds the frontend and verifies the backend Python syntax on every push and pull request. To deploy automatically, configure repository secrets (`DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`) and the workflow can be extended with an SSH deploy step; the application stack itself is defined in `docker-compose.yml`.

## Legacy notes
