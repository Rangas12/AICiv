from dataclasses import dataclass, fields, field
from pathlib import Path


_WARNED_TIERS: set[str] = set()


def _parse_color(value: str) -> tuple[int, int, int]:
    v = value.strip()
    if v.startswith("#"):
        h = v[1:]
        if len(h) == 6:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        raise ValueError(f"bad hex color: {value!r}")
    parts = [p.strip() for p in v.split(",")]
    if len(parts) == 3:
        return (int(parts[0]), int(parts[1]), int(parts[2]))
    raise ValueError(f"bad color: {value!r}")


def _color_to_str(c: tuple[int, int, int]) -> str:
    return f"#{c[0]:02X}{c[1]:02X}{c[2]:02X}"


@dataclass
class Config:
    map_cols: int = 64
    map_rows: int = 64
    tile_size: int = 64
    window_width: int = 1280
    window_height: int = 800
    fps: int = 60

    inspect_panel_width: int = 320
    inspect_panel_min_width: int = 200

    bg_color: tuple = (20, 24, 30)
    tile_color_a: tuple = (40, 60, 50)
    tile_color_b: tuple = (35, 52, 44)
    grid_color: tuple = (20, 30, 25)
    hover_color: tuple = (90, 130, 110)
    selected_outline_color: tuple = (255, 220, 120)
    selected_outline_width: int = 3

    panel_bg_color: tuple = (28, 30, 36)
    panel_border_color: tuple = (60, 65, 75)
    panel_title_color: tuple = (200, 220, 210)
    panel_text_color: tuple = (220, 225, 230)
    panel_text_dim_color: tuple = (150, 160, 170)

    tab_color: tuple = (45, 50, 60)
    tab_active_color: tuple = (80, 120, 160)
    slot_color: tuple = (55, 60, 72)
    slot_selected_color: tuple = (110, 160, 90)
    slot_hover_color: tuple = (80, 90, 110)

    category_colors: dict = field(default_factory=lambda: {
        "mobs": (200, 120, 120),
        "items": (200, 180, 120),
        "objects": (120, 180, 140),
    })

    priorities: dict = field(default_factory=lambda: {
        "hazard": 0,
        "combat": 1,
        "movement": 2,
        "item": 3,
        "social": 4,
        "idle": 5,
    })
    default_priority: int = 100

    def priority_of(self, tier: str) -> int:
        if tier in self.priorities:
            return self.priorities[tier]
        if tier not in _WARNED_TIERS:
            print(f"[config] unknown priority tier '{tier}', "
                  f"using default_priority={self.default_priority}")
            _WARNED_TIERS.add(tier)
        return self.default_priority


def _cast(value: str, target_type):
    if target_type is int:
        return int(value)
    if target_type is float:
        return float(value)
    if target_type is bool:
        return value.strip().lower() in ("1", "true", "yes", "on")
    if target_type is tuple:
        return _parse_color(value)
    return value


def save_config(cfg: Config, path: str | Path = "config.txt") -> None:
    lines = [
        "# llm-civ config. Edit and restart to apply.\n",
        "# Colors: #RRGGBB or R,G,B.\n\n",
    ]
    for f in fields(cfg):
        if f.name == "category_colors":
            lines.append("\n# Per-category colors\n")
            for cat, col in cfg.category_colors.items():
                lines.append(f"category_color.{cat} = {_color_to_str(col)}\n")
            continue
        if f.name == "priorities":
            lines.append("\n# Priority ladder. Lower = earlier in tick.\n")
            for tier, num in cfg.priorities.items():
                lines.append(f"priority.{tier} = {num}\n")
            continue
        val = getattr(cfg, f.name)
        if isinstance(val, tuple) and len(val) == 3:
            val_str = _color_to_str(val)
        else:
            val_str = str(val)
        lines.append(f"{f.name} = {val_str}\n")
    try:
        Path(path).write_text("".join(lines), encoding="utf-8")
    except OSError as e:
        print(f"[config] cannot write {path}: {e}")


def load_config(path: str | Path = "config.txt") -> Config:
    cfg = Config()
    p = Path(path)
    if not p.exists():
        print(f"[config] {path} not found, writing defaults")
        save_config(cfg, p)
        return cfg
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as e:
        print(f"[config] cannot read {path}: {e}, using defaults")
        return cfg

    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if key.startswith("category_color."):
            cat = key.split(".", 1)[1].strip()
            try:
                cfg.category_colors[cat] = _parse_color(value)
            except ValueError as e:
                print(f"[config] line {lineno}: {e}")
            continue

        if key.startswith("priority."):
            tier = key.split(".", 1)[1].strip()
            try:
                cfg.priorities[tier] = int(value)
            except ValueError:
                print(f"[config] line {lineno}: priority.{tier} not int: {value!r}")
            continue

        if not hasattr(cfg, key):
            print(f"[config] line {lineno}: unknown key '{key}', skipped")
            continue
        try:
            setattr(cfg, key, _cast(value, type(getattr(cfg, key))))
        except (ValueError, TypeError) as e:
            print(f"[config] line {lineno}: bad value for '{key}': {value!r} ({e})")

    return cfg