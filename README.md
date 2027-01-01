# FoodieHub

Local food discovery and ordering web app built with **Flask**, **MySQL 8**, and **vanilla HTML/CSS/JS**.

## Features
- **Location-aware discovery:** Browser geolocation + Haversine distance search centered on Chennai (`13.0604, 80.2496` fallback), with configurable radius (`5–25 km`) and sorting (`Nearest`, `Top rated`, `Fastest delivery`).
- **Editorial UI & Dark/Light theme:** Split hero banner, trending search pills (`/` shortcut), visual cuisine strip, photo kitchen cards, and saved favorites (`localStorage`).
- **Rich Menus & Cart:** Dish thumbnails with veg/non-veg indicators, in-menu search, category tabs with item counts, `ADD +` morphing quantity steppers, itemized subtotal & delivery fee, and Cash / UPI (demo) payment selection.
- **Orders & Reviews:** Atomic transactional order placement with server-side pricing, 4-step order progress tracker (`Placed → Preparing → Out for delivery → Delivered`), one-click reorder, cancellation of `Placed` orders, and verified ratings + reviews.
- **Admin Panel:** Role-protected **Manage** view (`role = 'admin'`) to add kitchens, add menu items, and update live order statuses.

## Project Structure
```text
foodiehub/
├── api/
│   └── index.py          # Vercel serverless Flask entrypoint
├── static/
│   ├── images/           # Hero, cuisine banners, and square menu thumbnails
│   ├── app.js            # Frontend state, API calls, cart & UI interactions
│   └── style.css         # Responsive dark/light theme styles
├── templates/
│   └── index.html        # Single-page app shell
├── app.py                # Flask API, MySQL connection pool & auth
├── schema.sql            # MySQL tables + 6 sample Chennai kitchens (24 dishes)
├── setup_db.py           # Safe schema initializer & admin creator
├── requirements.txt      # Python dependencies
├── vercel.json           # Vercel rewrite config
└── .env.example          # Environment variable template
```

## Quick Start (Local)

### Requirements
- Python 3.10+
- Running MySQL 8 server

### Setup
1. Install Python dependencies:
   ```bash
   python -m pip install -r requirements.txt
   ```
2. Create `.env` from `.env.example` and set `DB_PASSWORD`, `DB_NAME` (e.g. `foodiehub_v2`), and a random `SECRET_KEY`:
   ```powershell
   Copy-Item .env.example .env
   ```
3. Initialize the database (safe by default; preserves existing data):
   ```bash
   python setup_db.py
   ```
   Optional flags:
   - `python setup_db.py --reset` — drops and recreates the configured database with fresh sample data
   - `python setup_db.py --create-admin` — interactively creates or promotes an admin user
4. Run the Flask server:
   ```bash
   python app.py
   ```
5. Open **http://127.0.0.1:5000** in your browser.

## Deploy to Vercel
Vercel runs Flask as a serverless function (`api/index.py` + `vercel.json`). Because Vercel has no built-in local MySQL server, connect it to a hosted MySQL database (e.g., **TiDB Cloud Serverless**, **Aiven for MySQL**, or **Railway MySQL**).

1. Create a cloud MySQL database and run `schema.sql` against it (or point `.env` at it and run `python setup_db.py`).
2. Push this repository to GitHub and import it at **https://vercel.com/new**.
3. Add these **Environment Variables** in **Vercel Project → Settings → Environment Variables**:
   - `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`
   - `DB_SSL=1` *(if your cloud MySQL requires TLS)*
   - `SECRET_KEY` *(generate with `python -c "import secrets; print(secrets.token_hex(32))"`)*
4. Redeploy and verify `https://<your-app>.vercel.app/api/health` returns `{"database": "connected", "ok": true}`.

> **Note:** Payment is a demo flow — no real money is processed.
"# E-foodiehub-foodiehub" 
