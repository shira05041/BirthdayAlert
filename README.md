# BirthdayAlert

Birthday Alert is a simple and efficient tool that sends automated email reminders for upcoming birthdays, ensuring you never miss the chance to celebrate with friends and family.

## Status

🚧 Work in progress — the project is being rebuilt from scratch.

## Planning

- System design and work stages (Hebrew): [docs/PLAN.md](docs/PLAN.md)
- Task checklist (Hebrew): [docs/TASKS.md](docs/TASKS.md)

## Project Structure

```
backend/    Python server (FastAPI)
frontend/   React UI (added in stage 7)
docs/       Planning and documentation
```

## Getting Started

Requires Python 3.13.

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env   # then fill in real values
```

Create or update the database tables:

```powershell
alembic upgrade head
```

Run the server (API docs at http://127.0.0.1:8000/docs):

```powershell
uvicorn app.main:app --reload
```

Send the reminder emails that are due (the daily job). Sending needs `MAIL_USERNAME` and
`MAIL_PASSWORD` in `.env` — for Gmail, create an App Password (requires 2-Step Verification):

```powershell
python -m app.reminders --dry-run           # only show what would be sent
python -m app.reminders                     # send now (respects each user's send hour)
python -m app.reminders --date 2026-12-25   # treat this date as today, ignore send hours
```

After changing the models, create a new migration:

```powershell
alembic revision --autogenerate -m "describe the change"
```

Run the tests:

```powershell
pytest
```
