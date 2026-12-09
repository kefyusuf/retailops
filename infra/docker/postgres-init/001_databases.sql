-- Runs once on a fresh pgdata volume (docker-entrypoint-initdb.d).
-- The mock ERP owns a separate database on the same instance (DATA-MODEL).
CREATE DATABASE mock_erp;
