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
| `DATABASE_URL` | Yes (staging) | Backend | SQLAlchemy URI. Must be MySQL (`mysql+pymysql://...`). |
| `APP_SECRET` | Yes (staging) | Backend | Flask `SECRET_KEY` and JWT signing secret. |
| `SKIP_DB_BOOTSTRAP` | No | Backend | `1` skips `create_all` / `ensure_schema` / `seed` on import. |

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

On first start, leave `SKIP_DB_BOOTSTRAP` unset so tables are created and an admin user is seeded if the database is empty.

Default seeded login (change immediately in staging): `admin` / `admin123`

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

## Deployment blockers

1. You must provision MySQL 8.4 and set `DATABASE_URL`. The app will not run without it.
2. You must set a unique `APP_SECRET` in staging.
3. Reverse-proxy `/api` to Gunicorn; the SPA has no separate API base URL.
4. Persist `backend/uploads/` (including `invoices/`).
5. Adjust Vite `allowedHosts` / HMR if you use `npm run dev` on staging.
6. `pdf2image` / `pytesseract` need Poppler and Tesseract on the host for PDF OCR extract.
7. CORS is open (`origins: *`). Tighten it if the API is exposed on a different origin.

This copy can run independently once MySQL, env vars, Python deps, Node deps, and a reverse proxy (or Vite proxy) are in place.
