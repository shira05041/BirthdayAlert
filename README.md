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

After changing the models, create a new migration:

```powershell
alembic revision --autogenerate -m "describe the change"
```

Run the tests:

```powershell
pytest
```
