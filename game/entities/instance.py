from dataclasses import dataclass, field


@dataclass
class EntityInstance:
    def_id: str
    category: str
    col: int
    row: int
    components: set = field(default_factory=set)
    stats: dict = field(default_factory=dict)
    uid: int = 0
    hp: int = 10
    max_hp: int = 10
    hunger: int = 100
    hunger_max: int = 100
    initiative: int = 0
    state: dict = field(default_factory=dict)

    def has(self, component: str) -> bool:
        return component in self.components

    @property
    def alive(self) -> bool:
        return self.hp > 0

    @classmethod
    def from_def(cls, edef, col: int, row: int) -> "EntityInstance":
        stats = dict(edef.stats)
        inst = cls(
            def_id=edef.id,
            category=edef.category,
            col=col,
            row=row,
            components=set(edef.components),
            stats=stats,
            initiative=int(stats.get("initiative", 0)),
        )
        if inst.has("alive") or inst.has("destructible"):
            inst.max_hp = int(stats.get("HP_MAX", 10))
            inst.hp = inst.max_hp
        if inst.has("hunger"):
            inst.hunger_max = int(stats.get("HUNGER_MAX", 100))
            inst.hunger = inst.hunger_max
        return inst

    def decide(self, world):
        from ..intents.basic import AttackIntent, IdleIntent, MoveIntent
        if not self.alive:
            return None
        # пассивные существа (без ИИ) просто ждут
        if not self.has("has_ai_btree"):
            return IdleIntent(self.uid, self.initiative)
        # агрессор: атакует первого живого соседа (любой категории)
        if self.has("can_attack") and self.has("aggro"):
            target = self._find_adjacent_target(world)
            if target is not None:
                return AttackIntent(self.uid, self.initiative, target.uid)
        # бродяга: случайный шаг, если может двигаться
        if self.has("wander") and self.has("can_move"):
            step = world.random_walk_step(self)
            if step is not None:
                return MoveIntent(self.uid, self.initiative, *step)
        return IdleIntent(self.uid, self.initiative)

    def _find_adjacent_target(self, world):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                for ent in world.entities_at(self.col + dx, self.row + dy):
                    if ent.uid != self.uid and ent.alive and ent.has("alive"):
                        return ent
        return None