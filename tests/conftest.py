from contextlib import contextmanager
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.schema import CreateSchema, DropSchema

from backend.app.config import PROJECT_ROOT, Settings
from backend.app.database import create_database_engine


@pytest.fixture(scope="session")
def postgres_schema():
    @contextmanager
    def migrate():
        schema = f"officestock_test_{uuid4().hex}"
        engine = create_database_engine(Settings())
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        try:
            config = Config(str(PROJECT_ROOT / "backend" / "alembic.ini"))
            with pytest.MonkeyPatch.context() as environment:
                environment.setenv("PGOPTIONS", f"-c search_path={schema}")
                command.upgrade(config, "head")
            yield engine, schema
        finally:
            with engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
            engine.dispose()

    return migrate
