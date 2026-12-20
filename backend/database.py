import hashlib
import os
import secrets
from pathlib import Path

from sqlalchemy import JSON, ForeignKey, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = os.getenv("SPPR_DB_PATH", ROOT / "sppr.db")
engine = create_engine(f"sqlite:///{DB_PATH}")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    admin: Mapped[bool]


class Criterion(Base):
    __tablename__ = "criteria"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    active: Mapped[bool] = mapped_column(default=True)


class Lot(Base):
    __tablename__ = "lots"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    price: Mapped[int]
    items: Mapped[dict] = mapped_column(JSON)


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str]
    budget: Mapped[int]
    goals: Mapped[dict] = mapped_column(JSON)


def hash_password(password, salt):
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return salt + ":" + digest.hex()


def initialize():
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        if db.scalar(select(User.id)):
            return
        admin = User(login="admin", admin=True, password_hash=hash_password("admin123", secrets.token_hex(16)))
        user = User(login="user", admin=False, password_hash=hash_password("user123", secrets.token_hex(16)))
        db.add_all([admin, user])
        names = ["Компьютеры", "Мониторы", "Клавиатуры", "Мыши", "Принтеры", "Проекторы", "Маршрутизаторы"]
        criteria = [Criterion(name=name) for name in names]
        db.add_all(criteria)
        db.flush()
        keys = [str(c.id) for c in criteria]
        for name, price, items in [
            ("Учебный класс", 320000, [6, 6, 6, 6, 0, 0, 1]),
            ("Лаборатория", 215000, [4, 3, 4, 4, 0, 0, 0]),
            ("Рабочие станции", 180000, [4, 0, 0, 0, 0, 0, 0]),
            ("Периферия", 58000, [0, 4, 6, 6, 0, 0, 0]),
            ("Мультимедиа", 92000, [0, 0, 0, 0, 0, 2, 1]),
            ("Печать и сеть", 45000, [0, 0, 0, 0, 2, 0, 2]),
            ("Кафедра", 124000, [2, 2, 2, 2, 1, 0, 0]),
            ("Лекторий", 78000, [0, 1, 1, 1, 0, 1, 1]),
        ]:
            db.add(Lot(name=name, price=price, items=dict(zip(keys, items))))
        goals = {k: {"target": t, "priority": p} for k, t, p in
                 zip(keys, [10, 10, 10, 10, 2, 2, 2], [1, 1, 2, 2, 3, 3, 2])}
        for account in (user, admin):
            db.add(Application(owner=account.id, name="Аудитория 312", budget=620000, goals=goals))
        db.commit()
