# User-data reset and exchange reminders

## Back up and reset student data

The reset tool accepts only the configured PostgreSQL database named
`skill_exchange_db`. It creates a PostgreSQL custom-format backup, verifies it
with `pg_restore --list`, then requires the exact confirmation phrase. It
deletes user-owned records and accounts in a transaction, while preserving the
`skills` catalog. It never drops tables. Do not remove the verified backup
until the reset is checked and the archive has been stored safely.

Open PowerShell and first take a verified backup without changing the database:

```powershell
Set-Location 'C:\Users\jhema\OneDrive\Desktop\Skill exchange\skill-exchange-platform\backend'
$preflightBackup = "..\skill_exchange_db-pre-reset-$(Get-Date -Format 'yyyyMMddTHHmmssZ').backup"
.\venv\Scripts\python.exe -m scripts.reset_users --backup-file $preflightBackup --backup-only
```

The tool reads the backend `.env`; verify that `DATABASE_URL` targets the
intended PostgreSQL instance before running it. It refuses to overwrite an
existing backup. Apply the additive migration below after this preflight
backup and before the confirmed reset. The reset tool then creates and
verifies another fresh backup immediately before deleting rows, and requires
this exact confirmation phrase:

```powershell
$resetBackup = "..\skill_exchange_db-before-user-reset-$(Get-Date -Format 'yyyyMMddTHHmmssZ').backup"
.\venv\Scripts\python.exe -m scripts.reset_users --backup-file $resetBackup --confirm 'RESET skill_exchange_db'
```

Afterward, verify the reported account count is zero and the skill count is
unchanged. To inspect the preflight archive manually:

```powershell
& 'C:\Program Files\PostgreSQL\15\bin\pg_restore.exe' --list $preflightBackup
```

## Apply the additive migration

Only apply this to the intended PostgreSQL database, after taking and
verifying a backup. The migration is transactional and additive; it does not
drop tables or delete data. It aborts if case-insensitive duplicate user
emails would prevent the unique index from being created.

```powershell
Set-Location 'C:\Users\jhema\OneDrive\Desktop\Skill exchange\skill-exchange-platform'
& 'C:\Program Files\PostgreSQL\15\bin\psql.exe' -h localhost -p 5432 -U skill_user -d skill_exchange_db -v ON_ERROR_STOP=1 -f '.\database\additive_migration.sql'
```

Enter the PostgreSQL password at the prompt; do not put it in the command
line. Verify the migration completed and inspect the resulting application
schema before restarting the backend. `Base.metadata.create_all()` is not a
replacement for this migration.

## Run the application and reminder worker

Keep the backend, frontend and reminder worker in separate PowerShell
terminals. Set real SMTP host, port, sender and credentials in the private
backend `.env`; do not commit that file. Email delivery is disabled until
`EMAIL_BACKEND=smtp`, `SMTP_HOST`, and a sender address are configured.
`SMTP_USERNAME` requires `SMTP_PASSWORD`.

Backend:

```powershell
Set-Location 'C:\Users\jhema\OneDrive\Desktop\Skill exchange\skill-exchange-platform\backend'
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Frontend:

```powershell
Set-Location 'C:\Users\jhema\OneDrive\Desktop\Skill exchange\skill-exchange-platform\frontend'
npm run dev -- --host 127.0.0.1
```

Reminder worker (start only one instance; PostgreSQL advisory locking also
prevents a second worker from running concurrently):

```powershell
Set-Location 'C:\Users\jhema\OneDrive\Desktop\Skill exchange\skill-exchange-platform\backend'
.\venv\Scripts\python.exe -m app.services.session_reminders --run
```

Test SMTP delivery with an address you control before relying on reminders:

```powershell
.\venv\Scripts\python.exe -m app.services.session_reminders --test-email 'you@example.com'
```
