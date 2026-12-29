-- Bootstrap non-superuser, NOBYPASSRLS runtime DB role on fresh Postgres init.
-- Alembic migrations enforce table/schema grants and RLS policies.
DO $init$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'shiftpulse_app') THEN
        CREATE ROLE shiftpulse_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
            PASSWORD 'shiftpulse-app-local-password';
    END IF;
END
$init$;
GRANT CONNECT ON DATABASE shiftpulse TO shiftpulse_app;
