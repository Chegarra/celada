#!/bin/sh
# Crea los dos roles de Celada al inicializar la base de datos (ADR 0001).
#
# PostgreSQL ejecuta este script una sola vez, con su superusuario, la primera
# vez que arranca con un volumen vacío. Después, ni la app ni las migraciones
# vuelven a usar ese superusuario. Para cambiar una contraseña más adelante hay
# que usar `ALTER ROLE` o recrear el volumen (`docker compose down -v`).
#
# - celada_owner: dueño de la base de datos y del esquema; solo para migraciones.
# - celada_app: usuario de la aplicación; sus permisos sobre las tablas los
#   concede la migración 0001 (solo SELECT, INSERT y DELETE).

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v database="$POSTGRES_DB" \
    -v owner_password="$BD_CLAVE_PROPIETARIO" \
    -v app_password="$BD_CLAVE" <<'SQL'
CREATE ROLE celada_owner LOGIN PASSWORD :'owner_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE celada_app LOGIN PASSWORD :'app_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE;

ALTER DATABASE :"database" OWNER TO celada_owner;
REVOKE ALL ON DATABASE :"database" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"database" TO celada_app;

ALTER SCHEMA public OWNER TO celada_owner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO celada_app;
SQL
