import argparse
import getpass
import warnings

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings
from .database import create_database_engine
from .models import User
from .models.enums import UserRole
from .schemas.users import UserCreate
from .services.users import insert_user


DEMO_ACCOUNTS = (
    ("demo-admin", "Демо-администратор", UserRole.ADMIN),
    ("demo-manager", "Демо-менеджер", UserRole.MANAGER),
    ("demo-warehouse", "Демо-кладовщик", UserRole.WAREHOUSE_KEEPER),
)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Создать администратора или локальные демо-аккаунты.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--username", help="Логин администратора")
    mode.add_argument("--demo", action="store_true", help="Создать три локальные демо-учётные записи")
    parser.add_argument("--full-name", default="Администратор", help="Имя администратора")
    args = parser.parse_args(argv)
    accounts = DEMO_ACCOUNTS if args.demo else ((args.username, args.full_name, UserRole.ADMIN),)

    engine = create_database_engine(Settings())
    try:
        for username, full_name, role in accounts:
            with Session(engine) as db:
                if db.scalar(select(User.id).where(User.username == username)) is not None:
                    print(f"{username}: учётная запись уже существует.")
                    continue

                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("error", getpass.GetPassWarning)
                        password = getpass.getpass(f"Пароль для {username}: ")
                        confirmation = getpass.getpass("Повторите пароль: ")
                except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
                    parser.exit(1, "Введите пароль в интерактивном терминале со скрытым вводом.\n")
                if password != confirmation:
                    parser.exit(1, "Пароли не совпадают.\n")
                try:
                    data = UserCreate(username=username, full_name=full_name, role=role, password=password)
                except ValidationError:
                    parser.exit(1, "Проверьте логин, имя и длину пароля (от 12 до 256 символов).\n")
                user = insert_user(db, data)
                db.commit()
                print(f"{username}: учётная запись создана." if user else f"{username}: учётная запись уже существует.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
