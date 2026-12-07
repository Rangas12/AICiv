from dataclasses import dataclass


@dataclass
class Effect:
    """Изменение мира, которое применится в apply_effects."""
    pass


@dataclass
class DamageEffect(Effect):
    target_uid: int
    amount: int
    source_uid: int | None = None


@dataclass
class MoveEffect(Effect):
    actor_uid: int
    to_col: int
    to_row: int