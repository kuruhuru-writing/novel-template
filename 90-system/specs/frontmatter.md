---
type: specification
description: "Минимальные схемы frontmatter для файлов проекта."
---

# Frontmatter

## Общие правила

- Использовать YAML-frontmatter между строками `---`.
- Служебные ключи — на английском.
- Текстовые значения могут быть на русском.
- Не дублировать цифровой порядок в поле `order`.
- Не добавлять поля без практической необходимости.

## Процессный или справочный файл

```yaml
---
type: writing_log
description: "Краткое назначение файла."
---
```

`description` объясняет назначение файла, а не пересказывает его текущее содержание.

## Сцена

```yaml
---
type: scene
summary: "Краткое содержание конкретной сцены."
status: planned
scene_kind: action
pov: ""
include_in_manuscript: true
---
```

Допустимые `status`:

```text
idea | planned | draft | revision | done | archived
```

Допустимые `scene_kind`:

```text
action | reaction | mixed | transition
```

## Структурная единица

```yaml
---
type: manuscript_unit
unit_type: chapter
description: "Паспорт главы."
title: "Название"
summary: ""
status: planned
include_in_manuscript: true
include_title: true
---
```

Допустимые `unit_type`:

```text
book | part | chapter | section
```

## Значения по умолчанию

Если `include_in_manuscript` отсутствует, сборщик считает его равным `true`.

Если `include_title` отсутствует у папки, сборщик считает его равным `true`.
