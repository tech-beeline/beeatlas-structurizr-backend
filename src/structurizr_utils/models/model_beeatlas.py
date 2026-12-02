from collections.abc import Iterable
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class SystemLink(BaseModel):
    code: str


class TechnicalCapability(BaseModel):
    code: str
    name: str
    description: str
    author: str
    status: str
    parents: List[dict]
    system: SystemLink
    owner: str
    version: str
    goal_from: str
    goal_to: str


class Method(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    implements: Optional[str] = None
    rps: Optional[float] = None
    latency: Optional[float] = None
    error_rate: Optional[float] = None


class Interface(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    version: Optional[str] = None
    status: Optional[str] = None
    protocol: Optional[str] = None
    implements: Optional[str] = None
    specification: Optional[str] = None
    methods: Optional[List[Method]] = None
    self: Optional[str] = None


class Container(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    version: Optional[str] = None
    interfaces: Optional[List[Interface]] = None


class System(BaseModel):
    code: str
    name: Optional[str] = None
    description: Optional[str] = None
    version: Optional[str] = None
    author: Optional[str] = None
    ea_guid: Optional[str] = None
    FQName: Optional[str] = None
    status: Optional[str] = None
    modifiedDate: Optional[datetime] = None
    containers: Optional[List[Container]] = None
    links: Optional[dict] = None


class SystemPurpose(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = None
    code: Optional[str] = None
    children: Optional[List["SystemPurpose"]] = list
    href: Optional[str] = None

    def as_set(self) -> set:
        result = set()

        def walk_purpose(purpose: "SystemPurpose", result: set):
            if hasattr(purpose, "code"):
                if purpose.code is not None:
                    if purpose.type is not None:
                        if purpose.type.lower() == "TechnicalCapability".lower():
                            result.add(purpose.code)

            if hasattr(purpose, "children"):
                if purpose.children is not None:
                    if isinstance(purpose.children, Iterable):
                        for p in purpose.children:
                            if p is not None:
                                walk_purpose(purpose=p, result=result)

        walk_purpose(purpose=self, result=result)
        return result
