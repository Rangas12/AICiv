from abc import ABC, abstractmethod

from game.effects import Effect


class Intent(ABC):
    tier: str = "idle"

    def __init__(self, actor_uid: int, initiative: int = 0):
        self.actor_id = actor_uid
        self.initiative = initiative

    @abstractmethod
    def check(self, world) -> bool:
        """True — можно применять. False — физзл."""

    @abstractmethod
    def effects(self, world) -> list[Effect]:
        """Заявка на изменения. НЕ мутирует мир."""

    def describe(self) -> str:
        return self.__class__.__name__