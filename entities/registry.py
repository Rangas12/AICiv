from dataclasses import dataclass, field
from pathlib import Path
import importlib.util


@dataclass
class EntityDef:
    id: str
    category: str
    display_name: str
    components: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    path: Path | None = None


def _load_module(path: Path):
    spec = importlib.util.spec_from_file_location(
        f"_llmciv_{path.parent.name}_{path.stem}_{id(path)}", path
    )
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as e:
        print(f"[registry] error in {path}: {e}")
        return None
    return module


def scan_entities(root):
    root = Path(root)
    result: dict[str, list[EntityDef]] = {}
    if not root.exists():
        print(f"[registry] no entities dir at {root}")
        return result

    for category_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        category = category_dir.name
        entities = []
        for entity_dir in sorted(p for p in category_dir.iterdir() if p.is_dir()):
            components: list[str] = []
            stats: dict = {}
            display_name = entity_dir.name

            for py in sorted(entity_dir.glob("*.py")):
                components.append(py.stem)
                module = _load_module(py)
                if module is None:
                    continue
                for name in dir(module):
                    if not name.isupper():
                        continue
                    value = getattr(module, name)
                    if name == "DISPLAY_NAME":
                        display_name = str(value)
                    elif name == "INITIATIVE":
                        stats["initiative"] = int(value)
                    else:
                        stats[name] = value

            if not components:
                continue
            entities.append(EntityDef(
                id=entity_dir.name,
                category=category,
                display_name=display_name,
                components=components,
                stats=stats,
                path=entity_dir,
            ))

        if entities:
            result[category] = entities

    total = sum(len(v) for v in result.values())
    print(f"[registry] loaded {total} entities in {list(result.keys())}")
    return result