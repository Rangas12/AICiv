from game.effects import DamageEffect


class CombatPolicy:
    """Решает, сколько урона наносит атака. Возвращает эффекты."""
    def resolve(self, attacker, target, world) -> list[DamageEffect]:
        raise NotImplementedError


class FlatDamagePolicy(CombatPolicy):
    """MVP: фиксированный урон из стата 'damage' (по умолчанию 5)."""
    def resolve(self, attacker, target, world):
        dmg = attacker.stats.get("damage", 5)
        return [DamageEffect(
            target_uid=target.uid,
            amount=dmg,
            source_uid=attacker.uid,
        )]