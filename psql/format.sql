\set ON_ERROR_STOP on
BEGIN;

DROP SCHEMA public CASCADE;
CREATE SCHEMA public;

\ir init_tables.sql
\ir init_functions.sql
\ir init_procedures.sql

COMMIT;
