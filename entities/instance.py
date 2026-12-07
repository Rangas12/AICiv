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
        from game.intents.basic import AttackIntent, IdleIntent
        if not self.alive:
            return None
        if not self.has("has_ai_btree"):
            return IdleIntent(self.uid, self.initiative)
        if self.has("can_attack"):
            target = world.find_adjacent_mob(self)
            if target is not None:
                return AttackIntent(self.uid, self.initiative, target.uid)
        return IdleIntent(self.uid, self.initiative)