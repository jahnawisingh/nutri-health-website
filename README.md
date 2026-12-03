# Nutri × Health Cafe website + owner forecasting module

This is a flat-root Render project. Keep all files in the repository root; do not place them inside an extra folder.

## What's included
- Public cafe website and menu (92 menu items from the supplied menu file)
- Password-protected owner dashboard
- Manual POS sales observations (there is no live POS integration)
- Ingredient stock counts
- Recipe/BOM entry per menu product, with an owner-verification checkbox
- A transparent 7-day baseline estimate based on owner-entered sales records
- Ingredient purchase estimates only when a recipe is marked verified and the stock count has the exact same unit
- Gemini operations assistant grounded in the menu and owner-entered records

## Important data rules
- Simulated workbook rows are not imported as actual sales.
- Forecasting requires sales recorded on at least 3 distinct dates in the last 14 days.
- The baseline is a simple average, not machine learning and not a validated prediction.
- Recipe quantities must be confirmed by the cafe owner before marking them verified.
- Purchase quantities are estimates. Check supplier pack sizes, wastage, safety stock and actual physical stock before ordering.
- The POS is not connected; staff must enter daily totals manually.

## Render settings
- Build: `pip install -r requirements.txt`
- Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Health check: `/api/health`

Environment variables:
- `GEMINI_API_KEY`: Google AI Studio API key
- `GEMINI_MODEL`: `gemini-3.1-flash-lite` (change only to a model enabled for your key)
- `ADMIN_PASSWORD`: private dashboard password
- `SESSION_SECRET`: long random secret
- `DATABASE_PATH`: `/var/data/restaurant.db` when using a Render persistent disk

## Updating an existing GitHub project
Back up the existing local repository first. Then replace the project files with the contents of this ZIP in the repository root, commit, and push. Render should deploy from the connected branch. Do not delete or reset the existing Render persistent disk/database.
