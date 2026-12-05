"""The building file: what a project contains, and how a file from outside is cleaned.

Lengths are metres, times are seconds. On the plan x runs to the right and y runs down. Floors are
listed from the lowest to the highest. Doors and exits are tied to a wall: they store the edge they
sit on and how far along it (0 to 1), so they move with the wall.
"""
from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

_PERSONAL = [
    re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),  # e-mail address
    re.compile(r"\+?(?:\d[\s()/.-]*){9,}"),  # phone number
    re.compile(r"(?:[A-Za-z]:)?[\\/](?:Users|home)[\\/]\S*", re.I),  # home folder
]


def clean_text(value):
    """Names are free text, so this is where personal data could slip in (requirement Q-8)."""
    if not isinstance(value, str):
        return value
    for pattern in _PERSONAL:
        value = pattern.sub("", value)
    return " ".join(value.split())[:60]


Name = Annotated[str, BeforeValidator(clean_text)]
Ident = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
Coord = Annotated[float, Field(ge=-50, le=550, allow_inf_nan=False)]
Point = tuple[Coord, Coord]
Share = Annotated[float, Field(ge=0, le=1)]


class Base(BaseModel):
    """Anything a file contains beyond these fields is dropped, never stored."""

    model_config = ConfigDict(extra="ignore")


class Room(Base):
    id: Ident
    name: Name = "Shop"
    kind: Literal["shop", "food", "closed"] = "shop"
    points: list[Point] = Field(min_length=3, max_length=60)
    draw: float = Field(1.0, ge=0, le=20)  # people per square metre compared with an ordinary shop
    fixed: int | None = Field(None, ge=0, le=20000)  # exact number of people, if the user knows it


class Void(Base):
    id: Ident
    points: list[Point] = Field(min_length=3, max_length=60)


class Wall(Base):
    id: Ident
    points: list[Point] = Field(min_length=2, max_length=2)


class Door(Base):
    id: Ident
    host: Ident  # a room or a wall
    edge: int = Field(0, ge=0, le=59)
    t: Share = 0.5
    width: float = Field(1.6, ge=0.4, le=30)


class Exit(Base):
    id: Ident
    name: Name = "Exit"
    edge: int = Field(0, ge=0, le=59)
    t: Share = 0.5
    width: float = Field(2.0, ge=0.4, le=30)
    open: bool = True
    main: bool = False  # visitors come in here, so they know it


class Floor(Base):
    id: Ident
    name: Name = "Floor"
    height: float = Field(5.0, ge=2.2, le=15)
    draw: float = Field(1.0, ge=0, le=20)
    outline: list[Point] = Field(min_length=3, max_length=60)
    rooms: list[Room] = Field([], max_length=400)
    voids: list[Void] = Field([], max_length=100)
    walls: list[Wall] = Field([], max_length=400)
    doors: list[Door] = Field([], max_length=800)
    exits: list[Exit] = Field([], max_length=60)


class Link(Base):
    """A stair or an escalator from floor `lower` to the floor above it."""

    id: Ident
    name: Name = "Stair"
    kind: Literal["stair", "escalator"] = "stair"
    shape: Literal["straight", "turning"] = "straight"
    state: Literal["open", "down", "up", "stopped", "closed"] = "open"
    width: float = Field(1.6, ge=0.6, le=10)
    x: Coord
    y: Coord
    rot: Literal[0, 90, 180, 270] = 0
    lower: Ident

    @model_validator(mode="after")
    def _fits(self):
        if self.kind == "stair" and self.state not in ("open", "closed"):
            raise ValueError("a stair is open or closed")
        if self.kind == "escalator" and (self.state == "open" or self.shape != "straight"):
            raise ValueError("an escalator is straight, and runs down, runs up, is stopped or closed")
        return self


class Version(Base):
    id: Ident
    name: Name = "Version"
    floors: list[Floor] = Field(min_length=1, max_length=12)
    links: list[Link] = Field([], max_length=100)

    @model_validator(mode="after")
    def _consistent(self):
        ids = [o.id for f in self.floors for o in (f, *f.rooms, *f.voids, *f.walls, *f.doors, *f.exits)]
        ids += [k.id for k in self.links]
        if len(ids) != len(set(ids)):
            raise ValueError("two parts of the building have the same id")
        lower = {f.id for f in self.floors[:-1]}
        if any(k.lower not in lower for k in self.links):
            raise ValueError("a stair leads to a floor that does not exist")
        return self


class People(Base):
    mode: Literal["typed", "predicted"] = "typed"
    count: int = Field(600, ge=1, le=20000)
    corridor: Share = 0.25  # share of people who are in the corridors, not in a shop
    opens: float = Field(10, ge=0, le=23.5)
    closes: float = Field(21, ge=0.5, le=24)
    visitors: int = Field(6000, ge=1, le=500000)
    stay_min: float = Field(55, ge=2, le=720)
    spread: float = Field(0.25, ge=0, le=1)  # how much busy and quiet days differ
    moment: Literal["busiest", "hour", "any"] = "busiest"
    hour: float = Field(17.5, ge=0, le=24)
    regulars: Share = 0.4
    react_s: float = Field(45, ge=0, le=900)  # half of the people have started to leave by then
    react_spread: Literal["alike", "typical", "mixed"] = "typical"

    @model_validator(mode="after")
    def _hours(self):
        if self.closes <= self.opens:
            raise ValueError("the building must close after it opens")
        return self


class Rules(Base):
    """Limits typed by the user. ClowdSafe knows no country's building code (decision Q5)."""

    door_min: float = Field(0.9, ge=0, le=10)
    exit_min: float = Field(1.2, ge=0, le=10)
    stair_min: float = Field(1.2, ge=0, le=10)


class Project(Base):
    id: Ident
    name: Name = "New building"
    versions: list[Version] = Field(min_length=1, max_length=12)
    people: People = People()
    rules: Rules = Rules()
    runs: int = Field(10, ge=1, le=200)
    seed: int = Field(1, ge=1, le=10**6)
