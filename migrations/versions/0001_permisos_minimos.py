"""Permisos mínimos de la aplicación sobre las tablas del propietario.

`celada_app` solo puede leer, insertar y borrar (ADR 0001): no puede modificar
filas ni crear, vaciar o borrar tablas. Los permisos por defecto hacen que las
tablas que se creen en migraciones futuras nazcan ya con esos permisos.

Los roles los crea `docker/postgres/init-roles.sh` al inicializar la base de
datos; esta migración solo concede permisos.

Revisión: 0001
Anterior: ninguna
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Concede a `celada_app` SELECT, INSERT y DELETE sobre tablas nuevas."""
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT SELECT, INSERT, DELETE ON TABLES TO celada_app"
    )


def downgrade() -> None:
    """Retira esos permisos por defecto."""
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "REVOKE SELECT, INSERT, DELETE ON TABLES FROM celada_app"
    )
