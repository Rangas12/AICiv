from collections import defaultdict

from .effects import DamageEffect, MoveEffect
from .combat import FlatDamagePolicy
from .simultaneity import PairAttacksPolicy


class World:
    def __init__(self, cfg):
        self.cfg = cfg
        self.cols = cfg.map_cols
        self.rows = cfg.map_rows
        self.entities: dict[tuple[int, int], list] = defaultdict(list)
        self.uid_to_entity: dict[int, object] = {}
        self.next_uid = 1
        self.tick_num = 1
        self.tick_events: list[str] = []

        self.combat = FlatDamagePolicy()
        self.simultaneity = PairAttacksPolicy()

    def spawn(self, instance) -> None:
        instance.uid = self.next_uid
        self.next_uid += 1
        self.entities[(instance.col, instance.row)].append(instance)
        self.uid_to_entity[instance.uid] = instance

    def entities_at(self, col: int, row: int) -> list:
        return self.entities.get((col, row), [])

    def find_entity(self, uid: int):
        return self.uid_to_entity.get(uid)

    def is_in_bounds(self, col: int, row: int) -> bool:
        return 0 <= col < self.cols and 0 <= row < self.rows

    def is_blocked(self, col: int, row: int, exclude_uid: int | None = None) -> bool:
        """Клетка занята «плотной» сущностью (dense), кроме исключённой.

        По умолчанию мобы могут входить на тайл с любым объектом; блокирует
        только компонент dense (например, у дерева).
        """
        for ent in self.entities_at(col, row):
            if ent.uid == exclude_uid:
                continue
            if ent.has("dense"):
                return True
        return False

    def find_adjacent_mob(self, actor):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                for ent in self.entities_at(actor.col + dx, actor.row + dy):
                    if (ent.category == "mobs"
                            and ent.uid != actor.uid
                            and ent.alive):
                        return ent
        return None

    def random_walk_step(self, actor):
        """Случайная валидная клетка для перемещения (для wander-ИИ)."""
        import random
        options = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                c, r = actor.col + dx, actor.row + dy
                if self.is_in_bounds(c, r) and not self.is_blocked(c, r, exclude_uid=actor.uid):
                    options.append((c, r))
        if not options:
            return None
        return random.choice(options)

    def _remove_entity(self, entity) -> None:
        cell = (entity.col, entity.row)
        if entity in self.entities.get(cell, []):
            self.entities[cell].remove(entity)
            if not self.entities[cell]:
                del self.entities[cell]
        self.uid_to_entity.pop(entity.uid, None)

    def apply_effects(self, effects: list) -> None:
        for e in effects:
            if isinstance(e, DamageEffect):
                target = self.find_entity(e.target_uid)
                if target is None or not target.alive:
                    continue
                target.hp = max(0, target.hp - e.amount)
                self.tick_events.append(
                    f"  damage: {target.def_id}#{target.uid} "
                    f"-{e.amount}hp (now {target.hp}/{target.max_hp})"
                )
                if target.hp == 0:
                    self.tick_events.append(
                        f"  death: {target.def_id}#{target.uid}"
                    )
                    self._remove_entity(target)

            elif isinstance(e, MoveEffect):
                actor = self.find_entity(e.actor_uid)
                if actor is None or not actor.alive:
                    continue
                old = (actor.col, actor.row)
                self.entities[old].remove(actor)
                if not self.entities[old]:
                    del self.entities[old]
                actor.col = e.to_col
                actor.row = e.to_row
                self.entities[(actor.col, actor.row)].append(actor)
                self.tick_events.append(
                    f"  move: {actor.def_id}#{actor.uid} "
                    f"{old}->({actor.col},{actor.row})"
                )

    def _hunger_phase(self) -> list:
        effects = []
        for bucket in list(self.entities.values()):
            for entity in list(bucket):
                if not entity.alive or not entity.has("hunger"):
                    continue
                per_tick = int(entity.stats.get("HUNGER_PER_TICK", 1))
                entity.hunger = max(0, entity.hunger - per_tick)
                if entity.hunger == 0:
                    dmg = int(entity.stats.get("STARVATION_DAMAGE", 2))
                    effects.append(DamageEffect(
                        target_uid=entity.uid,
                        amount=dmg,
                        source_uid=None,
                    ))
                    self.tick_events.append(
                        f"  starvation: {entity.def_id}#{entity.uid}"
                    )
        return effects

    def tick(self, override_intent=None, override_uid=None) -> list[str]:
        self.tick_events = [f"--- tick {self.tick_num} ---"]

        # phase 0: world systems (hunger)
        self.apply_effects(self._hunger_phase())

        # phase 1: collect intents
        intents = []
        for bucket in list(self.entities.values()):
            for entity in list(bucket):
                if not entity.alive:
                    continue
                if entity.uid == override_uid and override_intent is not None:
                    intents.append(override_intent)
                else:
                    it = entity.decide(self)
                    if it is not None:
                        intents.append(it)

        intents.sort(key=lambda i: (
            self.cfg.priority_of(i.tier),
            i.initiative,
            i.actor_id,
        ))

        groups = self.simultaneity.group(intents, self)

        for group in groups:
            effects = []
            for intent in group:
                if not intent.check(self):
                    self.tick_events.append(
                        f"  fizzle: {self._intent_str(intent)}"
                    )
                    continue
                effects.extend(intent.effects(self))
            self.apply_effects(effects)

        self.tick_num += 1
        return self.tick_events

    def _intent_str(self, intent) -> str:
        actor = self.find_entity(intent.actor_id)
        name = f"{actor.def_id}#{actor.uid}" if actor else f"#{intent.actor_id}"
        return f"{name}: {intent.describe()}"