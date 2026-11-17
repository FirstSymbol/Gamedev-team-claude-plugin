# Studio — виртуальная IT/геймдев команда агентов для Claude Code

Плагин `studio`: оркестратор, 5 лидов, 23 специалиста и 2 мета-агента (рекрутер и коуч).
Каждая роль — это агент со своей моделью и набором инструментов плюс скилл с базой знаний.
Команда учится на своих ошибках: каждая ошибка записывается в журнал уроков, а коуч
переносит повторяющиеся уроки в плейбуки агентов. Сильнее всего проработаны
**Unity** и **.NET**. Есть доменные модули: **iGaming/казино**, **мобильный F2P/LiveOps**,
**мультиплеер**, **PC/консоли**.

## Установка

Из GitHub (рекомендуется):
```powershell
claude plugin marketplace add FirstSymbol/Gamedev-team-claude-plugin
claude plugin install studio@studio-market --scope user
claude plugin list
```
Внутри сессии то же самое: `/plugin marketplace add FirstSymbol/Gamedev-team-claude-plugin`,
затем `/plugin install studio@studio-market`. Обновление: `claude plugin marketplace update studio-market`.

Если на Windows при добавлении маркетплейса появляется `Filename too long`, значит, путь к
папке конфигурации слишком длинный. Помогает команда `git config --global core.longpaths true`.

Из локальной копии:
```powershell
git clone https://github.com/FirstSymbol/Gamedev-team-claude-plugin.git
claude plugin marketplace add ".\Gamedev-team-claude-plugin"
claude plugin install studio@studio-market --scope user
```

После правок файлов пака перезапустите сессию или выполните `/reload-plugins`.
Чтобы попробовать пак без установки, запустите `claude --plugin-dir "<папка>\plugins\studio"`.

## Как пользоваться

| Что нужно | Как сказать |
|---|---|
| Любая задача для команды | «Команда studio, …» или просто опишите задачу: оркестратор сам выберет роли |
| Фича целиком (спека → код → тесты → ревью) | `/studio:feature ежедневный бонус с таймером` |
| Старт нового проекта | `/studio:kickoff идея: social casino с турнирами` |
| Подключить команду к уже начатому проекту | `/studio:onboard` (или `/studio:onboard docs: docs\GDD.md lessons: notes\ошибки.md`) |
| Обновить кэш проекта после больших изменений | `/studio:onboard --refresh` |
| Баг | `/studio:bugfix <описание/лог>` |
| Готовность к релизу | `/studio:release 0.4.0 Android+iOS` |
| Статус | `/studio:status` |
| Ревью рисков | `/studio:risk-review` |
| Разбор ошибок команды и обновление агентов | `/studio:retro` (или `/studio:retro unity-developer`) |
| Влить опыт проектов в пак (в папке этого репо) | `/studio:retro from D:\Projects\Casino D:\Projects\Puzzle` |
| Учесть ошибки из своего файла заметок | `/studio:retro from D:
otes\ошибки.md` (можно вместе с проектами) |
| Нужен специалист, которого нет в команде | «Команда studio, нам нужен ML-инженер для …» → `team-recruiter` |
| Конкретная роль | «Используй агента studio:economy-monetization-designer …» |

Агенты пишут результаты в папку `.team/` в корне проекта: бриф, доска задач, риски, ADR,
спеки, хэндоффы и отчёты. Между собой агенты передают пути к файлам, а не содержимое.
Это экономит токены и даёт общую «память» команды.

## Состав команды

| Группа | Роли | Модель |
|---|---|---|
| Оркестрация | orchestrator (скилл главного потока) | модель сессии |
| Лиды | producer, product-manager, tech-lead-architect, lead-game-designer, qa-lead | Opus |
| Мета-агенты | team-recruiter (создаёт новые роли), team-coach (обновляет агентов по журналу ошибок) | Opus |
| Аналитика | business-analyst, system-analyst, data-analyst | Sonnet |
| Геймдизайн | game-designer, level-designer, narrative-designer, economy-monetization-designer | Sonnet |
| Арт/UX | ux-ui-designer, art-director, technical-artist | Sonnet |
| Арт-производство | creature-designer, hardsurface-designer, environment-designer, audio-designer (спеки ассетов и звука), blender-mcp-artist, blender-mcp-animator (живой Blender через MCP) | Sonnet |
| Платная генерация 3D | tripo-creature-artist (меши существ в веб-студии Tripo через Chrome владельца; план и лимит кредитов, каждый платный шаг — с разрешения) | Opus |
| Разработка (критичные зоны) | code-reviewer, security-engineer, multiplayer-network-engineer | Opus |
| Разработка | unity-developer, dotnet-backend-developer (effort high), frontend-developer, devops-sre-engineer | Sonnet |
| Качество/релиз | qa-engineer, release-platform-manager | Sonnet |
| Рынок/операции | marketing-manager, liveops-manager, compliance-advisor | Sonnet |
| Рутина | technical-writer | Haiku |

Почему так: ревьюер должен быть сильнее автора кода, иначе он пропускает те же ошибки.
Безопасность и неткод — зоны, где ошибка дорогая и плохо ловится тестами. Обычный код пишет
Sonnet по спекам от tech-lead на Opus. Для сложных задач (деньги, конкурентность, миграции,
повторная попытка после неудачи) оркестратор точечно запускает Sonnet-агента с `model: opus`.

Иерархия: главный поток (оркестратор) → лиды → специалисты. Агенты могут вызывать других
агентов на глубину до 3 уровней. Мелкие задачи оркестратор отдаёт сразу одному специалисту,
без лида.

Общие скиллы: `team-protocol` (правила команды, подгружается в каждого агента),
`stack-unity`, `stack-dotnet`, `domain-igaming`, `domain-f2p-liveops`,
`domain-multiplayer`, `domain-pc-console`, `unity-performance` (методика оптимизации Unity:
профилирование, A/B-замеры, перф-тесты и CI-гейты, GC/память, Burst/Jobs, IL2CPP, мобильный
нагрев; подгружается в unity-developer, technical-artist, qa-engineer), `blender-mcp` (работа с
живым Blender через MCP: подключение, безопасные скрипты, бэкап, проверка через look, экспорт FBX,
34 готовых bpy-скрипта в `blender-mcp/scripts/` — QA, бейк, LOD, UV, риг, клипы, экспорт;
подгружается в blender-mcp-artist и blender-mcp-animator), `mcp-live-apps` (работа с живыми
приложениями владельца через MCP: Unity-редактор, Figma, Blender; поиск серверов, проверка, что
открыт именно этот проект, фокус окна, снимки только изнутри приложения, бэкап и проверка после
записи, запасной вариант без сервера; подгружается в technical-artist, ux-ui-designer,
art-director, unity-developer, level-designer, qa-engineer).

**MCP в ролях.** Роли, которым нужны живые приложения, не имеют строки `tools:` и наследуют
MCP-инструменты сессии; лишнее запрещено через `disallowedTools`. Копировать роли в проект как
`<role>-mcp` больше не нужно.

## Хуки (механические ограничители)

Плагин ставит два хука (`plugins/studio/hooks/`, нужен `python` в PATH):
- PreToolUse Bash/PowerShell блокирует запись файлов через heredoc/here-string, `sed -i`,
  `perl -pi` и inline python/node-скрипты, которые пишут файлы (урок G-006). Используйте
  Edit/Write. Коммиты (`git commit -F - <<EOF`) и read-only heredoc разрешены.
- PostToolUse для `*.cs` подсказывает Claude, если редактор-инструмент открывает сцены через
  EditorSceneManager с `[MenuItem]` без `SaveCurrentModifiedScenesIfUserWantsTo` (урок G-107).

Отключить: переменная окружения `STUDIO_GUARD=off`. Тесты: `python tests/test_hooks.py`.

## Существующий проект: /studio:onboard

`/studio:kickoff` рассчитан на проект с нуля: он заново придумает видение и архитектуру.
Если проект уже в работе, запустите в его папке `/studio:onboard`. Команда изучит проект и
сложит результат в `.team/` как кэш. Код при этом не меняется.

| Кто | Что делает | Результат |
|---|---|---|
| главный поток | сканеры Unity/.NET, список документов, `git log` | `.team/reports/scan-*.md` |
| tech-lead-architect | карта проекта, архитектура «как есть», ADR задним числом, техдолг | `.team/context/project-map.md`, `specs/architecture/overview.md`, `decisions/`, `risks.md` |
| qa-engineer | прогон текущих билдов и тестов: исходный уровень, «было ли зелёным до нас» | `.team/reports/baseline.md` |
| producer | что готово, в работе, дальше (по документам, git, TODO) | `.team/status.md`, `specs/plan/roadmap.md` |
| lead-game-designer или product-manager | GDD или PRD «как есть» из существующих документов | `specs/gdd/` или `specs/vision/prd.md` |
| team-coach (если указан `lessons:`) | уроки из ваших заметок об ошибках | `.team/lessons/` |

В конце команда даст короткий отчёт и список вопросов к вам. Дальше работайте как обычно:
`/studio:feature`, `/studio:bugfix` и так далее.

Как работает кэш:
- `project-map.md` — карта проекта до 150 строк: стек и версии, где что лежит, модули,
  точки входа, соглашения, команды сборки и тестов, интеграции, хрупкие места. Каждый агент
  читает её до того, как искать по коду, и не обходит проект заново. Так экономятся токены.
- `meta.md` хранит коммит, на котором собран кэш. `/studio:status` показывает, на сколько
  коммитов и файлов он отстал, и после 30 коммитов или 50 файлов пишет `STALE`.
- `/studio:onboard --refresh` обновляет только изменившиеся части по `git diff` от этого коммита.
- Если агент заметил в карте ошибку, он сообщает о ней и предлагает refresh, но сам карту
  не правит.

## Журнал ошибок: команда учится

Агенты записывают ошибки, с которыми столкнулись, и превращают каждую в правило, чтобы не
повторять её. Хранилище — markdown-таблицы, по файлу на роль:

| Где | Что |
|---|---|
| `.team/lessons/<роль>.md` | уроки этого проекта (`common.md` — для всех ролей) |
| `~/.claude/studio/lessons/<роль>.md` | глобальные уроки, работают во всех проектах |

Как это работает:
1. **Перед работой** агент запускает `lessons.py list --role <роль>` и получает до 25
   правил из проекта и глобального хранилища. Это обязательные правила на эту задачу.
2. **После работы** агент записывает урок, если упал билд или тест, ревьюер, QA или человек
   нашёл дефект, неверное допущение заблокировало работу или исправление заняло больше
   одной попытки. Ревьюер, QA и security записывают урок на роль автора кода. Повторы не
   дублируются: у существующего урока растёт счётчик `Hits`.
3. **`/studio:retro`** запускает `team-coach`. Коуч проверяет уроки по доказательствам,
   склеивает дубли и удаляет разовые. Общие уроки он переносит в глобальное хранилище, а
   повторяющиеся (`Hits ≥ 2`) и критичные (S1) — прямо в плейбуки агентов:
   - кастомные роли проекта: правит `.claude/skills/<роль>/SKILL.md`;
   - если открыт исходник этого пака: правит `plugins/studio/...` и прогоняет валидатор;
   - установленный плагин не трогает (обновление перезапишет его кэш). Вместо этого пишет
     точные правки в `.team/reports/pack-improvements.md` и поднимает урок в глобальное
     хранилище, чтобы он работал уже сейчас.

Оркестратор сам предложит `/studio:retro`, когда у роли накопится 15 и больше уроков или
появится повторяющийся S1. Пример ручного вызова скрипта:
```powershell
python "<плагин>/skills/team-protocol/scripts/lessons.py" list . --role unity-developer
python "<плагин>/skills/team-protocol/scripts/lessons.py" stats .
```

## Как залить обученную команду в git

Опыт команды лежит в нескольких местах, и всё это можно собрать в этот репозиторий:

| Что | Где копится | Как попадает в репозиторий |
|---|---|---|
| Глобальные уроки | `~/.claude/studio/lessons/` | `lessons.py export lessons` → папка `lessons/` репозитория |
| Уроки и правки к паку из проектов | `<проект>/.team/lessons/`, `.team/reports/pack-improvements.md` | `/studio:retro from <пути к проектам>` |
| Кастомные роли из проектов | `<проект>/.claude/agents/`, `.claude/skills/` | тот же retro предложит перенести их в пак |
| Свои заметки в любом формате | любой файл: md, txt, json, yaml, csv, `CLAUDE.md`, лог ревью | `/studio:retro from <путь к файлу>` |
| Плейбуки агентов | `plugins/studio/` | коуч правит их напрямую |

Порядок действий:
1. Откройте Claude Code в папке этого репозитория.
2. Запустите `/studio:retro from D:\Projects\Casino D:\Projects\Puzzle`, перечислив проекты,
   где работала команда. Коуч сделает следующее:
   - импортирует `lessons/` в глобальное хранилище;
   - соберёт уроки и `pack-improvements.md` из проектов;
   - перенесёт устоявшиеся правила в плейбуки и прогонит валидатор;
   - экспортирует вычищенные глобальные уроки обратно в `lessons/`.

   Если в проектах есть кастомные роли, retro спросит, какие из них добавить в пак, и
   перенесёт выбранные через `team-recruiter`.
3. Проверьте `git diff`, поднимите версию в `plugins/studio/.claude-plugin/plugin.json`,
   затем закоммитьте и запушьте.
4. На каждой машине выполните `claude plugin marketplace update studio-market`.

**Свои файлы не по шаблону.** В `from` можно передавать не только папки проектов, но и
отдельные файлы в любом текстовом формате. Коуч:
- читает файл, а если он больше 1500 строк, ищет места про ошибки и исправления;
- превращает каждую описанную ошибку и её решение в правило «Делай X, когда Y»;
- сам выбирает роль, критичность и теги, а в доказательство пишет `src: файл:строка`;
- отбрасывает разовые факты, секреты и личные данные;
- если роль или смысл непонятны, урок не придумывает, а пишет в отчёт.

Дальше извлечённые уроки проходят обычную чистку и попадают в плейбуки. Исходный файл не
меняется. Что взято и что отброшено, видно в `.team/reports/retro-<дата>.md`.

Перенос уроков на новую машину или коллеге (из клона репозитория):
```powershell
python plugins/studio/skills/team-protocol/scripts/lessons.py import lessons   # в глобальное хранилище
python plugins/studio/skills/team-protocol/scripts/lessons.py export lessons   # бэкап обратно в репо
```
Все правки уроков идут через скрипт: `add`, `bump`, `move --to common`, `delete --reason`,
`promote`, `export` и `import`. Руками файлы не редактируются.

Синхронизация сливает уроки по тексту правила. `Hits` берётся по максимуму и не
суммируется, поэтому повторный import или export ничего не дублирует. `export --replace`
делает папку точной копией хранилища, retro использует этот режим после чистки.
Папка `.team/` этого репозитория добавлена в `.gitignore`: рабочие отчёты retro в коммит
не попадают.

**Индекс переносов: старые уроки повторно не читаются.** Исходные проекты retro не меняет.
Вместо этого коуч отмечает каждый обработанный урок в `~/.claude/studio/lessons/_harvested.md`:
проект, роль, номер, `Hits` на момент переноса, итог (`embedded`, `global`, `project`,
`covered` или `dropped`) и ссылку на глобальное правило. Индекс локальный и в git не попадает
(`lessons/_harvested.md` в `.gitignore`); `export`/`import` копируют его только с флагом
`--with-index`, если нужно вручную перенести его на другую машину.

| Команда | Что делает |
|---|---|
| `lessons.py pending <проект>` | показывает только новые уроки и те, у которых вырос `Hits` (ошибка повторилась) |
| `lessons.py mark <проект> --id L-1,L-2 --outcome global --ref G-012` | записывает урок в индекс |
| `lessons.py list` в самом проекте | скрывает уроки, которые уже перенесены в пак или глобальные, чтобы агенты не читали одно правило дважды |

Проект опознаётся по адресу git-репозитория (`origin`), а если его нет, то по пути. Поэтому
перенесённый `--with-index` индекс работает и на другой машине, если проект там тоже под git. Связанные
git worktree (`git worktree add`) считаются тем же проектом, что и основная папка, поэтому
уроки, скопированные в worktree, повторно не собираются.

## Новые роли: team-recruiter

Если задаче нужен специалист, которого нет в составе, оркестратор зовёт `team-recruiter`.
Рекрутер:
1. Проверяет, нет ли уже подходящей роли. Если существующая роль покрывает потребность
   примерно на 70% или задача разовая, новую роль он не создаёт и называет подходящую.
2. Изучает предметную область и пишет агента и плейбук по стандарту `AUTHORING.md`:
   минимальные инструменты, обоснованная модель, источники, бюджеты.
3. По умолчанию кладёт роль в проект: `.claude/agents/<роль>.md` и
   `.claude/skills/<роль>/SKILL.md`, а также регистрирует её в `.team/roles.md`. Если открыт
   исходник пака, добавляет роль в сам пак вместе с ростером, оркестратором и валидатором.

Новый проектный агент подхватывается после `/agents` или перезапуска сессии. До этого
оркестратор запускает его через `general-purpose` с инструкцией прочитать файлы роли.

## Как устроена экономия токенов

1. **Постепенная подгрузка.** В контексте всегда лежат только короткие описания скиллов.
   Основной файл роли (SKILL.md) занимает не больше ~120 строк. Глубокие справочники
   (`references/*.md`) агент читает только по конкретному поводу.
2. **Командные сценарии скрыты** (`disable-model-invocation`): `/studio:feature` и другие
   не занимают место в контексте, пока вы их не вызовете.
3. **Изоляция контекста.** Каждый агент работает в своём окне и возвращает до 15 строк
   (STATUS/ARTIFACTS/…). Содержимое файлов обратно не пересылается.
4. **Модели по уровням.** Opus у лидов, мета-агентов и трёх критичных ролей (ревью,
   безопасность, неткод), у остальных исполнителей Sonnet, у рутины Haiku. Набор
   инструментов у каждой роли минимальный.
8. **Короткий журнал уроков.** `lessons.py list` выдаёт не больше 25 строк. Коуч держит
   не больше 40 уроков на роль и переносит устоявшиеся правила в плейбуки.
5. **Скрипты вместо обхода проекта.** `scan_unity_project.py` и `scan_dotnet_solution.py`
   дают сводку проекта в несколько десятков строк, вместо того чтобы агент читал сотни файлов.
6. **Английский внутри скиллов.** Токенов выходит примерно в 2–3 раза меньше, чем на
   русском. Отвечают агенты на языке пользователя.
7. **Правило «минимум ролей».** Оркестратор не зовёт роль, чей результат никому не нужен.
   Тривиальную задачу он делает сам.

Дополнительно можно скрыть описания редко используемых скиллов через `skillOverrides`
(`"name-only"`) в настройках и проверить стоимость контекста командой `/skill-doctor`.

## Режим Agent Teams (экспериментальный, по желанию)

Если специалистам нужно спорить между собой (например, GD ↔ экономист ↔ аналитик), включите
`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`. Этот режим работает только в интерактивной сессии и
дороже по токенам. Учтите, что в нём участники игнорируют поле `skills:`. Каждый агент тогда
сам вызывает свой скилл: это прописано в теле агента.

## Структура

```
.claude-plugin/marketplace.json     локальный маркетплейс
plugins/studio/
  .claude-plugin/plugin.json
  AUTHORING.md                      стандарт оформления скиллов (бюджеты, структура)
  agents/*.md                       30 агентов-ролей
  skills/<роль>/SKILL.md            плейбук роли
  skills/<роль>/references/*.md     глубокая база знаний
  skills/<роль>/templates/*.md      шаблоны артефактов
  skills/team-protocol/scripts/     сканеры проекта, статус команды и кэша, журнал уроков (lessons.py)
  skills/onboard/templates/         шаблон карты проекта (project-map.md)
lessons/                            глобальные уроки команды и индекс переносов в git (export/import)
tests/
  validate_pack.py                  проверка структуры и бюджетов
  run_triggers.py + trigger_cases.json   проверка маршрутизации (RU/EN запросы)
  sandbox/                          тестовый .NET 10 + Unity-подобный проект
```

## Тесты

```powershell
python tests/validate_pack.py --strict              # структура, бюджеты, ссылки
claude plugin validate "plugins/studio"             # официальный валидатор
python tests/run_triggers.py --jobs 4               # маршрутизация (тратит токены)
```

Результаты на 2026-11-18 (v1.12.0):
- Новая роль `tripo-creature-artist` (перенесена из проектной роли, обобщена): меши существ в веб-студии
  Tripo через Chrome владельца, план/лимит/журнал кредитов, проверка условий Tripo через
  compliance-advisor, передача на гейты blender-mcp-artist. Добавлена в маршрутизацию и пайплайн арта.
- Ретро по локальным проектам: игровой Unity-проект (основная ветка + ~60 worktree) и два клиентских
  проекта — ~600 строк разобраны (370 встроены в плейбуки, 117 стали глобальными уроками, 86 оставлены
  проекту, 33 покрыты или отброшены). Новые глобальные уроки G-212…G-362; правила в unity-developer,
  stack-unity, unity-performance, blender-*, technical-artist, art-director, audio-, creature-,
  environment-designer, multiplayer, devops, dotnet, stack-dotnet, ux-ui.

Результаты на 2026-11-15 (v1.11.0):
- FBX Blender → Unity перемерен в Unity 6000.3.28f1 (batch-режим, 10 импортов пробника): старое G-125
  (`axis_forward=Z` + Bake Axis Conversion) разворачивало статику на −Z, а ригам давало масштаб 100.
  Новый единый пресет для статики и ригов: `-Z` + `FBX_SCALE_ALL` + Bake Axis Conversion **OFF**
  (фронт −Y в Blender → +Z в Unity, масштаб 1, root motion вперёд). Обновлены G-125,
  `export-verify.md`, `unity-export.md`, `rigging.md`, справочники technical-artist и китов.
  Пробник для повторных замеров — `technical-artist/scripts/fbx-axis-probe/` + `references/fbx-axis-probe.md`.
  Проекты, где ассеты уже идут на старом пресете, остаются на нём до ADR.
- Из [achimala/dream-loop](https://github.com/achimala/dream-loop) (MIT): цикл «целевой скриншот →
  свежий судья по рубрике 0-10 → правки», правила застоя и выхода — `art-director/references/target-image-loop.md`.

Результаты на 2026-11-15 (v1.10.0):
- Интеграция [EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills) v1.3.1 (MIT):
  34 проверенных bpy-скрипта скопированы без изменений в `blender-mcp/scripts/` (лицензия и
  происхождение — `LICENSE-blender-agent-skills.txt`, `VENDORED.md`); каталог и правила —
  `blender-mcp/references/scripts.md`, таблица API 4.x→5.3 — `references/api-changes-5x.md`.
  Знания влиты в справочники blender-mcp-artist и blender-mcp-animator, скрипты вписаны в их
  процедуры (`qa_check.py` — обязательный гейт). Новых описаний скиллов нет — расход токенов на
  каждом ходу не вырос. Наши правила главнее дефолтов скриптов (Unity FBX: `axis_forward=Z`, G-125).
- Из [arjun988/blender-skills](https://github.com/arjun988/blender-skills) (MIT) взяты только
  растительность и коллайдеры; остальное — неглубокие чек-листы.
- Из [scenario-labs/skills](https://github.com/scenario-labs/skills) (MIT) — только знания, без кода:
  Unity 6.3-семейство → unity-developer (gameplay, animation runtime, UI implementation), stack-unity
  (web-platform, unity-6.3-traps, Unity CLI вместо устаревшего Unity MCP), technical-artist
  (shader-recipes-urp17, lighting-tiers), unity-performance (bound-and-hitch-attribution),
  level-designer (world-building-unity), ux-ui-designer (unity-ui-field-rules); Blender-семейство →
  `blender-mcp/references/expert-loop.md`, round-trip-проверка экспорта, 22 ловушки API 5.2.
  Их замеры сделаны на macOS — помечены `(verify: Windows)`.
- Открыто: для ригов их замер в Unity 6000.3 противоречит G-125 (оси FBX) — прогнать тестовый
  риг из 3 костей в обоих вариантах (`blender-mcp-animator/references/unity-export.md`).

Результаты на 2026-11-15 (v1.9.1):
- Карты `## Read before you work` теперь у всех ролей со справочниками: добавлены 15 ролей
  (dotnet-backend, frontend, security, tech-lead, system-, business-, data-analyst, producer,
  product-manager, qa-lead, release-platform, marketing, liveops, compliance, technical-writer).
  Детали из `SKILL.md` перенесены в справочники; валидатор `--strict` — 0 ошибок, 0 предупреждений.

Результаты на 2026-11-15 (v1.9.0):
- Карта обязательного чтения: в `SKILL.md` раздел `## Read before you work` (тип задачи →
  справочники), агент перечисляет прочитанное в `REFS READ`, оркестратор возвращает ответ без
  него. Знания растут в справочниках, `SKILL.md` ≤ 6000 символов. Переведены 12 дизайнерских и
  арт-ролей (остальные роли — следующим патчем); снято ~150 пометок `(verify)`.

Результаты на 2026-11-15 (v1.8.0):
- Обучение 12 дизайнерских и арт-ролей по бесплатным курсам, книгам, статьям и докладам:
  creature-, hardsurface-, environment-, audio-, level-, game-, lead-game-, narrative-,
  ux-ui-, economy-monetization-designer, blender-mcp-artist, blender-mcp-animator. У каждой
  `references/learning-sources.md` (20-44 проверенных бесплатных источника с лицензией и тем,
  что брать), выжимка в тематических справочниках и 5-6 ключевых правил в `SKILL.md`.
- Новые роли выросли с 250-450 до 780-1150 строк знаний; общий справочник
  `blender-mcp/references/bpy-performance.md`.
- Проверка на пробных задачах (environment, level, audio): правила из `SKILL.md` применяются.

Результаты на 2026-11-14 (v1.7.0):
- Общий скилл `mcp-live-apps`; technical-artist, ux-ui-designer, art-director, unity-developer,
  level-designer, qa-engineer наследуют MCP-инструменты (`disallowedTools` вместо `tools:`).
- Хуки против записи файлов через heredoc/sed (G-006) и подсказка по сценам в editor-тулах
  (G-107); `tests/test_hooks.py`: 58/58.

Результаты на 2026-11-14 (v1.6.0):
- Retro по 6 проектам: 100 исходных уроков, глобальных стало 199 (было 142), 15 правил
  вписаны в плейбуки (team-protocol, unity-developer, multiplayer-network-engineer,
  dotnet-backend-developer, stack-dotnet, security-engineer, code-reviewer и др.).
- 6 новых ролей перенесены из проекта: creature-designer, hardsurface-designer,
  environment-designer, audio-designer (спеки ассетов и звука), blender-mcp-artist,
  blender-mcp-animator (живой Blender через MCP) и общий скилл `blender-mcp`.
- `lessons.py`: связанные git worktree ключуются по основной папке проекта.
- Проверки: `validate_pack.py --strict` даёт 0 ошибок и 0 предупреждений (54 скилла, 36 агентов).

Результаты на 2026-11-10 (v1.4.0):
- Первый настоящий retro: 102 урока из Unity-проекта плагинов. 82 стали 75 глобальными
  правилами, 31 вписан в плейбуки 8 ролей, 16 проектных уроков остались в проекте, 4 уже
  были в паке. Индекс переносов: 102 из 102 отмечены.
- Новый общий скилл `unity-performance` (6 справочников), его подгружают unity-developer,
  technical-artist и qa-engineer.
- Проверки: `validate_pack.py --strict` и `claude plugin validate` дают 0 ошибок и
  0 предупреждений (47 скиллов, 30 агентов). Индекс переносов проверен в песочнице: отметки,
  `pending`, скрытие в `list`, повторное появление при росте `Hits`, синхронизация на вторую
  машину.

Результаты на 2026-11-08 (v1.3.0):
- `validate_pack.py --strict` и `claude plugin validate`: 0 ошибок, 0 предупреждений
  (46 скиллов, 30 агентов).
- Прогон `team-coach` на тестовом файле заметок в свободной форме:
  - извлечено 4 урока, отброшено 3 записи (пароль, разовая встреча, расплывчатая запись);
    пароль никуда не скопирован, его место помечено для смены;
  - уроки, которые уже есть в плейбуках, удалены как покрытые;
  - повторяющаяся ошибка (3 раза) ушла в предложения к паку.

  По 11 найденным неясностям инструкции коуча и `lessons.py` доработаны.
- Устаревание кэша контекста проверено на временном git-репозитории.
- `/studio:onboard` целиком на реальном проекте ещё не прогонялся. Добавлены кейсы маршрутизации для `team-recruiter` и
  `team-coach`; полный прогон `run_triggers.py` после этих изменений не делался.
- `lessons.py`: проверены add/дубли/bump/list/stats/promote и синхронизация двух машин
  через папку (import/export идемпотентны, `--replace` удаляет лишнее).

Результаты на 2026-11-07 (v1.0.0):
- `validate_pack.py --strict` и `claude plugin validate --strict`: 0 ошибок, 0 предупреждений.
- Маршрутизация: 31 из 34 запросов (91%). Все 28 ролей правильно находятся по явной просьбе
  к команде. Если пак в запросе не упомянут, главный поток иногда отвечает сам.
- Сквозной тест `/studio:feature` (ежедневный бонус, .NET + Unity): 10 из 10 проверок,
  `dotnet build` и `dotnet test` зелёные, около 13 минут и $4.65. Цепочка: экономист →
  системный аналитик → комплаенс → бэкенд + Unity параллельно → QA → код-ревью → исправления
  → техписатель.

## Как добавить роль

Проще всего попросить команду: «Команда studio, добавь в пак роль <кто> для <чего>». Сессию
нужно запускать в папке этого репозитория, тогда `team-recruiter` сам выполнит шаги ниже.
Вручную:

1. Прочитайте `plugins/studio/AUTHORING.md`.
2. Создайте `skills/<role>/SKILL.md` (+ `references/`) и `agents/<role>.md`.
3. Добавьте роль в таблицу маршрутизации `skills/orchestrator/SKILL.md`, в `ROSTER`
   в `tests/validate_pack.py` и в раздел Roster в `AUTHORING.md`.
4. Запустите `python tests/validate_pack.py --strict`.

## Ограничения

- Юридические выводы (`compliance-advisor`, `domain-igaming`) носят справочный характер.
  Решения go/no-go должен принимать юрист.
- Unity Editor агенты запустить не могут, если он не установлен или не подключён MCP.
  Компиляцию и PlayMode-проверки в этом случае нужно делать вручную или в CI (см. `stack-unity`).
- Требования сторов, консолей и законы быстро меняются. Пункты с пометкой `(verify: …)`
  нужно проверить по первоисточнику.
