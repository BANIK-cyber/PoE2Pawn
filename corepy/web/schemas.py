"""Pydantic-модели входящих запросов HTTP-слоя.

Модели только разбирают тела запросов; ответы остаются прежними словарями.
"""
from pydantic import BaseModel


class ItemRequest(BaseModel):
    text: str


class RefRequest(BaseModel):
    code: str | None = None
    path: str | None = None


class PriceRow(BaseModel):
    key: str
    cat: str
    stats: list[dict] = []


class PricesRequest(BaseModel):
    rows: list[PriceRow]


class OverlayRequest(BaseModel):
    verdict: str = "maybe"
    label: str = ""
    name: str = ""
    reasons: list[str] = []
    seconds: int = 9


class ImportRequest(BaseModel):
    code: str | None = None
    path: str | None = None


class SwitchRequest(BaseModel):
    path: str


class CompareItemsRequest(BaseModel):
    a: str
    b: str
    slot: str | None = None


class OverlaySettings(BaseModel):
    enabled: bool | None = None
    locked: bool | None = None


class ApplyRequest(BaseModel):
    slot: str | None = None
    text: str


class UnapplyRequest(BaseModel):
    slot: str | None = None


class SettingsRequest(BaseModel):
    pobPath: str | None = None
    league: str | None = None
    divineRate: float | None = None


class WhatIfRequest(BaseModel):
    changes: list[dict] = []


class CompareRequest(BaseModel):
    my_xml: str | None = None
    ref_xml: str | None = None
    ref_code: str | None = None
