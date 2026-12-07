class SimultaneityPolicy:
    def group(self, intents, world) -> list[list]:
        return [[i] for i in intents]


class PairAttacksPolicy(SimultaneityPolicy):
    """Если A атакует B и B атакует A — они в одной группе."""
    def group(self, intents, world):
        from game.intents.basic import AttackIntent

        groups = []
        used: set[int] = set()
        for i, intent in enumerate(intents):
            if i in used:
                continue
            if isinstance(intent, AttackIntent):
                for j in range(i + 1, len(intents)):
                    if j in used:
                        continue
                    other = intents[j]
                    if (isinstance(other, AttackIntent)
                            and other.actor_id == intent.target_uid
                            and other.target_uid == intent.actor_id):
                        groups.append([intent, other])
                        used.add(i)
                        used.add(j)
                        break
                else:
                    groups.append([intent])
                    used.add(i)
            else:
                groups.append([intent])
                used.add(i)
        return groups