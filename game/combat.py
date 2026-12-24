from .effects import DamageEffect


class CombatPolicy:
    """Решает, сколько урона наносит атака. Возвращает эффекты."""
    def resolve(self, attacker, target, world) -> list[DamageEffect]:
        raise NotImplementedError


class FlatDamagePolicy(CombatPolicy):
    """MVP: фиксированный урон из стата атакующего.

    Реестр сущностей складывает UPPERCASE-константы в stats как есть,
    поэтому поддерживаем и 'damage', и 'DAMAGE' (по умолчанию 5).
    """
    def resolve(self, attacker, target, world):
        dmg = attacker.stats.get("damage", attacker.stats.get("DAMAGE", 5))
        return [DamageEffect(
            target_uid=target.uid,
            amount=int(dmg),
            source_uid=attacker.uid,
        )]