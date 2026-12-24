# AICiv

Пошаговая симуляция мира (MVP): сетка тайлов, сущности из компонентов,
интенты -> эффекты, боевые политики и вселение в тело моба. Движок: Python + Pygame.

## Запуск

```bash
pip install -r requirements.txt
python main.py                 # окно игры
python main.py --ticks 50      # headless-прогон симуляции без монитора
```

Управление:
- ЛКМ по карте - выбрать тайл (обзорная панель); при вселении - шаг в соседнюю клетку
- WASD / стрелки - камера, Пробел - ручной тик, Esc - выйти из тела / закрыть игру
- Нижняя панель - вкладки категорий, выбор существа, кнопка "Спаун"
- Обзорная панель - кнопки "Вселиться", "Атака", "Ждать", "Выйти"
- Верхняя панель - режим Пауза/Авто и интервал тика

## Структура

```
main.py               # точка входа, класс Game (окно, ввод, possession, рендер)
game/
  game_config.py      # Config (dataclass) + load/save config.txt
  world.py            # World: клетки, uid-реестр, фазы тика, apply_effects
  effects.py          # Effect / DamageEffect / MoveEffect
  combat.py           # CombatPolicy, FlatDamagePolicy
  simultaneity.py     # SimultaneityPolicy, PairAttacksPolicy
  entities/
    instance.py       # EntityInstance + примитивный ИИ decide()
    registry.py       # data-driven загрузка определений из entities_data/
  intents/
    base.py, basic.py # Intent (Command), Move/Attack/Idle
  ui/
    pygame_shim.py    # импорт pygame с graceful fallback
    top_bar.py        # пауза/авто, интервал тика
    spawn_menu.py     # нижняя панель спавна (+ кнопка "Спаун")
    inspect_panel.py  # правая панель: статы, вселение, атака
entities_data/
  mobs/wolf/ deer/    # определения: *.py = компонент, UPPERCASE = статы
  objects/rock/
config.txt            # автогенерируемый конфиг (цвета, приоритеты, карта)
```

## Модель хода (World.tick)

1. Фаза голода (starvation-урон).
2. Все живые сущности генерируют интенты; интент одержимого можно переопределить.
3. Сортировка: приоритет тира -> инициатива -> uid.
4. SimultaneityPolicy группирует встречные атаки в одну группу.
5. Группа проходит check() (невалидные физзлятся), валидные порождают
   эффекты, которые применяет только apply_effects().

## Добавление существа

Создайте директорию entities_data/<category>/<id>/, положите в неё .py-файлы:
имена становятся компонентами (can_move, can_attack, hunger, has_ai_btree,
aggro, wander, controllable, block_move, ...), а UPPERCASE-константы внутри
файлов - статами (HP_MAX, damage, INITIATIVE, HUNGER_MAX, STARVATION_DAMAGE,
DISPLAY_NAME).

<!-- touch: trigger GitHub publish -->
