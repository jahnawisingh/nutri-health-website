# Nutri × Health Cafe — Flat-file Render deployment

All website files are intentionally kept together in one folder. There are no nested project folders.

## Files
- `main.py`: FastAPI backend and private Gemini operations assistant
- `index.html`, `styles.css`, `app.js`: restaurant website
- `menu.json`: 92-item menu catalogue
- `Nutri_Health_Gemini_Dataset.xlsx`: supplied planning workbook
- `brand-promo.jpg`, `storefront.jpg`, `broccoli-paneer-salad.jpg`, `sandwich.jpg`, `brand-opening-poster.jpg`: restaurant images
- `requirements.txt`, `render.yaml`: Render deployment configuration

## Render deployment
1. Extract this ZIP.
2. Upload all files inside this folder directly to the root of the GitHub repository. Do not upload the outer folder.
3. Connect the repository to Render as a Web Service or Blueprint.
4. Set `GEMINI_API_KEY`, `ADMIN_PASSWORD`, and `SESSION_SECRET` in Render Environment.
5. Deploy with `pip install -r requirements.txt` and `uvicorn main:app --host 0.0.0.0 --port $PORT`.

The backend reads `menu.json` from the same directory as `main.py`, so the earlier missing `data/menu.json` error is avoided. The app uses Render's persistent disk path from `DATABASE_PATH` for SQLite.

The POS is not automatically connected. Sales and stock observations are entered manually in the private owner dashboard until a POS integration is separately implemented. Gemini only answers from the menu and owner-entered records and must not invent missing facts.
