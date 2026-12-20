import secrets
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.calculator import calculate
from backend.database import ROOT, Application, Criterion, Lot, User, engine, hash_password, initialize


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(title="Комплект · Закупки университета", lifespan=lifespan)
sessions = {}


def database():
    with Session(engine, expire_on_commit=False) as db:
        yield db


DB = Annotated[Session, Depends(database)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Quantity = Annotated[int, Field(ge=0, le=1_000_000)]
Money = Annotated[int, Field(gt=0, le=1_000_000_000_000)]


class Credentials(BaseModel):
    login: Name
    password: str


class Category(BaseModel):
    name: Name
    active: bool = True


class Bundle(BaseModel):
    name: Name
    price: Money
    items: dict[str, Quantity]


class Goal(BaseModel):
    target: Quantity
    priority: int = Field(ge=1, le=5)


class Order(BaseModel):
    name: Name
    budget: Money
    goals: dict[str, Goal]


def current_user(db: DB, token: str = Cookie("")):
    if token not in sessions:
        raise HTTPException(401, "Войдите в систему")
    return db.get(User, sessions[token])


Account = Annotated[User, Depends(current_user)]


def admin(user: Account):
    if not user.admin:
        raise HTTPException(403, "Требуются права администратора")


@app.post("/api/login")
def login(data: Credentials, response: Response, db: DB, token: str = Cookie("")):
    user = db.scalar(select(User).where(User.login == data.login))
    if not user or not secrets.compare_digest(
        user.password_hash, hash_password(data.password, user.password_hash.split(":")[0])
    ):
        raise HTTPException(401, "Неверный логин или пароль")
    sessions.pop(token, None)
    token = secrets.token_urlsafe(32)
    sessions[token] = user.id
    response.set_cookie("token", token, httponly=True, samesite="strict")


@app.post("/api/logout")
def logout(response: Response, token: str = Cookie("")):
    sessions.pop(token, None)
    response.delete_cookie("token")


@app.get("/api/data")
def data(db: DB, user: Account):
    return {
        "login": user.login, "admin": user.admin,
        "criteria": db.scalars(select(Criterion).order_by(Criterion.id)).all(),
        "lots": db.scalars(select(Lot).order_by(Lot.id)).all(),
        "orders": db.scalars(select(Application).where(Application.owner == user.id)
                             .order_by(Application.id)).all(),
    }


def get_record(db, model, record_id):
    record = db.get(model, record_id)
    if not record:
        raise HTTPException(404, "Запись не найдена")
    return record


def active_keys(db):
    return {str(i) for i in db.scalars(select(Criterion.id).where(Criterion.active))}


@app.post("/api/criteria", dependencies=[Depends(admin)])
@app.put("/api/criteria/{criterion_id}", dependencies=[Depends(admin)])
def save_criterion(data: Category, db: DB, criterion_id: int | None = None):
    criterion = Criterion() if criterion_id is None else get_record(db, Criterion, criterion_id)
    if db.scalar(select(Criterion).where(Criterion.name == data.name, Criterion.id != criterion_id)):
        raise HTTPException(409, "Такой критерий уже есть")
    criterion.name, criterion.active = data.name, data.active
    db.add(criterion)
    db.commit()


@app.post("/api/lots", dependencies=[Depends(admin)])
@app.put("/api/lots/{lot_id}", dependencies=[Depends(admin)])
def save_lot(data: Bundle, db: DB, lot_id: int | None = None):
    if data.items.keys() != active_keys(db) or not any(data.items.values()):
        raise HTTPException(422, "Укажите состав комплекта по действующим критериям")
    lot = Lot() if lot_id is None else get_record(db, Lot, lot_id)
    lot.name, lot.price = data.name, data.price
    lot.items = (lot.items or {}) | data.items
    db.add(lot)
    db.commit()


@app.delete("/api/lots/{lot_id}", dependencies=[Depends(admin)])
def delete_lot(lot_id: int, db: DB):
    db.delete(get_record(db, Lot, lot_id))
    db.commit()


def own_order(db, user, order_id):
    order = get_record(db, Application, order_id)
    if order.owner != user.id:
        raise HTTPException(404, "Заявка не найдена")
    return order


@app.post("/api/orders")
@app.put("/api/orders/{order_id}")
def save_order(data: Order, db: DB, user: Account, order_id: int | None = None):
    if data.goals.keys() != active_keys(db) or not any(g.target for g in data.goals.values()):
        raise HTTPException(422, "Задайте потребность по действующим критериям")
    order = Application(owner=user.id) if order_id is None else own_order(db, user, order_id)
    order.name, order.budget = data.name, data.budget
    order.goals = (order.goals or {}) | data.model_dump()["goals"]
    db.add(order)
    db.commit()
    return order.id


@app.delete("/api/orders/{order_id}")
def delete_order(order_id: int, db: DB, user: Account):
    db.delete(own_order(db, user, order_id))
    db.commit()


@app.post("/api/orders/{order_id}/calculate")
def solve(order_id: int, db: DB, user: Account):
    order = own_order(db, user, order_id)
    keys = active_keys(db)
    goals = {k: g for k, g in order.goals.items() if k in keys and g["target"]}
    if not goals:
        raise HTTPException(422, "Задайте хотя бы одну действующую цель")
    result = calculate(db.scalars(select(Lot).order_by(Lot.id)).all(), order.budget, goals)
    return result


app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
