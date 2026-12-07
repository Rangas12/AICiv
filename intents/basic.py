from game.effects import MoveEffect
from game.intents.base import Intent


class MoveIntent(Intent):
    tier = "movement"

    def __init__(self, actor_uid, initiative, to_col, to_row):
        super().__init__(actor_uid, initiative)
        self.to_col = to_col
        self.to_row = to_row

    def check(self, world):
        actor = world.find_entity(self.actor_id)
        if actor is None or not actor.alive:
            return False
        if not actor.has("can_move"):
            return False
        if not (0 <= self.to_col < world.cols and 0 <= self.to_row < world.rows):
            return False
        return True

    def effects(self, world):
        return [MoveEffect(self.actor_id, self.to_col, self.to_row)]

    def describe(self):
        return f"move -> ({self.to_col},{self.to_row})"


class AttackIntent(Intent):
    tier = "combat"

    def __init__(self, actor_uid, initiative, target_uid):
        super().__init__(actor_uid, initiative)
        self.target_uid = target_uid

    def check(self, world):
        actor = world.find_entity(self.actor_id)
        target = world.find_entity(self.target_uid)
        if actor is None or not actor.alive:
            return False
        if not actor.has("can_attack"):
            return False
        if target is None or not target.alive:
            return False
        dx = abs(actor.col - target.col)
        dy = abs(actor.row - target.row)
        if max(dx, dy) > 1:
            return False
        return True

    def effects(self, world):
        actor = world.find_entity(self.actor_id)
        target = world.find_entity(self.target_uid)
        return world.combat.resolve(actor, target, world)

    def describe(self):
        return f"attack -> #{self.target_uid}"


class IdleIntent(Intent):
    tier = "idle"

    def check(self, world):
        return True

    def effects(self, world):
        return []

    def describe(self):
        return "idle"