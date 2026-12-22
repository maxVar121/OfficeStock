from logging.config import fileConfig

from alembic import context

from backend.app import models  # Регистрирует таблицы в Base.metadata для автогенерации.
from backend.app.config import Settings
from backend.app.database import Base, create_database_engine


if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

settings = Settings()

if context.is_offline_mode():
    context.configure(
        url=settings.database_url,
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_database_engine(settings)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
