#!/usr/bin/env python3
"""Tests for plugins/studio/hooks/route_hint.py (UserPromptSubmit routing hint, prototype).
Run: python tests/test_route_hint.py   (exit 1 on failure)   or   python -m pytest tests/test_route_hint.py
Stdlib only. Bulk cases call the module in-process; format, skips and latency run it as a subprocess.
The prompts below are written from each agent's own domain; tests/trigger_cases.json (the held-out
routing eval set) is deliberately not used here."""
import importlib.util
import json
import os
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_hooks import PLUGIN, HOOKS, find_shell, run_hook_command, _Skip, _skip  # noqa: E402

HINT = os.path.join(HOOKS, "route_hint.py")
# The registration this prototype is meant for (NOT in the repo's hooks.json yet).
ROUTE_CMD = 'STUDIO_HOOK="${CLAUDE_PLUGIN_ROOT}/hooks/route_hint.py" . "${CLAUDE_PLUGIN_ROOT}/hooks/run_python.sh"'

sys.dont_write_bytecode = True  # no __pycache__ inside plugins/studio/hooks
_spec = importlib.util.spec_from_file_location("route_hint", HINT)
rh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rh)

# (expected role among the candidates, prompt) - one EN and one RU per role
POSITIVE = [
    ("art-director", "Write an art bible for our cozy farming game: palette, shape language, do and don't sheet"),
    ("art-director", "Нужен стайлгайд и визуальный стиль для нашей мобильной игры"),
    ("audio-designer", "We need a list of sound effects and loudness targets for the combat"),
    ("audio-designer", "Подбери звуки шагов и музыку для пещеры, громкость по LUFS"),
    ("blender-mcp-animator", "Rig this wolf model and make a walk cycle for Unity"),
    ("blender-mcp-animator", "Сделай риг для паука и анимацию атаки"),
    ("blender-mcp-animator", "Retarget this mocap onto our hero and clean the feet"),
    ("blender-mcp-animator", "Перенеси мокап на нашего персонажа"),
    ("blender-mcp-artist", "Make a low poly crate with UV unwrap and LODs, export FBX"),
    ("blender-mcp-artist", "Сделай 3D модель бочки с развёрткой и лодами"),
    ("business-analyst", "Write user stories with Gherkin acceptance criteria for the withdrawal flow"),
    ("business-analyst", "Собери бизнес-требования к бэк-офису платежей и опиши процесс в BPMN"),
    ("code-reviewer", "Review my changes in the PlayerInventory C# diff before I merge"),
    ("code-reviewer", "Сделай ревью кода в этом пулл реквесте"),
    ("compliance-advisor", "Are loot boxes legal in Belgium and the Netherlands for our game?"),
    ("compliance-advisor", "Нужна политика конфиденциальности и проверка по GDPR для приложения"),
    ("creature-designer", "Design the anatomy and moveset for a six-legged creature boss"),
    ("creature-designer", "Продумай анатомию и походку для четвероногого монстра"),
    ("data-analyst", "Calculate D1/D7 retention by cohort and set up an A/B test for the new tutorial"),
    ("data-analyst", "Посчитай ретеншн по когортам и воронку конверсии в покупку"),
    ("devops-sre-engineer", "Set up a CI/CD pipeline with GitHub Actions for the Unity build and the .NET server"),
    ("devops-sre-engineer", "Настрой деплой сервера в Kubernetes и алерты по SLO"),
    ("dotnet-backend-developer", "Add an idempotent purchase endpoint in ASP.NET Core with EF Core"),
    ("dotnet-backend-developer", "Сделай сервис кошелька на бэкенде с идемпотентностью"),
    ("economy-monetization-designer", "Design the gacha pity system and drop rates for our hero banner"),
    ("economy-monetization-designer", "Спроектируй экономику игры: мягкая и твёрдая валюта, источники и стоки"),
    ("environment-designer", "Plan a modular kit and set dressing for an abandoned subway station"),
    ("environment-designer", "Нужно оформление локации: модульный набор и расстановка пропсов для таверны"),
    ("frontend-developer", "Build an admin panel page for player search and bans in React"),
    ("frontend-developer", "Сделай админку со списком игроков и фильтрами"),
    ("game-designer", "Balance the weapon damage and cooldowns, the progression feels too slow"),
    ("game-designer", "Придумай механику прокачки и кривую опыта для героев"),
    ("hardsurface-designer", "Spec a sci-fi rifle: moving parts, viewmodel framing and sockets"),
    ("hardsurface-designer", "Опиши винтовку для FPS: подвижные детали и вьюмодель"),
    ("lead-game-designer", "I have an idea for a new game about lighthouse keepers, help me shape the concept and pillars"),
    ("lead-game-designer", "Напиши GDD для новой игры про пиратов"),
    ("level-designer", "Block out a greybox level with a clear critical path and sightlines"),
    ("level-designer", "Сделай дизайн уровней для головоломки три в ряд: 20 уровней с ростом сложности"),
    ("liveops-manager", "Plan a Halloween live event with segments and rewards for the next month"),
    ("liveops-manager", "Составь календарь ивентов на сезон и правила компенсации"),
    ("marketing-manager", "How do we grow Steam wishlists before launch and pick influencers?"),
    ("marketing-manager", "Нужен план продвижения и ASO для нашей мобилки"),
    ("multiplayer-network-engineer", "Our players desync in co-op, add client side prediction and lag compensation"),
    ("multiplayer-network-engineer", "Добавь матчмейкинг и мультиплеер на выделенных серверах"),
    ("narrative-designer", "Write branching dialogue for the blacksmith quest"),
    ("narrative-designer", "Придумай сюжет и лор мира, и пару квестов"),
    ("producer", "Estimate how long the vertical slice will take and set milestones"),
    ("producer", "Составь план разработки с вехами и реестр рисков"),
    ("product-manager", "Write a PRD for friend referrals and prioritize the backlog with RICE"),
    ("product-manager", "Помоги с приоритизацией фич на следующий квартал и OKR"),
    ("qa-engineer", "Write test cases for the new shop screen and a smoke test checklist"),
    ("qa-engineer", "Напиши тест-кейсы и баг-репорт по крашу при сохранении"),
    ("qa-lead", "Do we have a go/no-go for the release? Define exit criteria and a test strategy"),
    ("qa-lead", "Составь стратегию тестирования и план тестирования на бету"),
    ("release-platform-manager", "Prepare the App Store submission and the age rating questionnaire"),
    ("release-platform-manager", "Подготовь сабмит в Google Play и поэтапную раскатку"),
    ("rust-engine-developer", "Add a fixed timestep physics system to our Rust engine with a headless cargo test"),
    ("gmod-mapper", "Build a Garry's Mod map of a police station for our DarkRP server"),
    ("gmod-mapper", "Сделай карту для DarkRP: полицейский участок с камерами и магазины"),
    ("gmod-mapper", "vvis не заканчивается на моей карте в хаммере"),
    ("rust-engine-developer", "Сделай в нашем движке на Rust вывод теней через wgpu"),
    ("security-engineer", "Do a threat model for the wallet service and look for vulnerabilities"),
    ("security-engineer", "Как защититься от читеров? Нужен античит для PvP"),
    ("system-analyst", "Write the OpenAPI contract and a sequence diagram for the tournament service"),
    ("system-analyst", "Опиши модель данных и контракт API для турниров"),
    ("team-coach", "The agents keep making the same mistake with scene saving, run a retro"),
    ("team-coach", "Агенты постоянно ошибаются с путями, проведи ретро и обнови плейбуки"),
    ("team-recruiter", "We need a new role for a localization specialist, none of the current roles fit"),
    ("team-recruiter", "Нужна новая роль в студии: специалист по озвучке"),
    ("tech-lead-architect", "Write an ADR on choosing between Photon and Netcode for GameObjects, with NFRs"),
    ("tech-lead-architect", "Какую архитектуру системы выбрать для бэкенда, и как гасить техдолг?"),
    ("technical-artist", "Write a URP shader for a dissolve effect and a VFX graph for sparks"),
    ("technical-artist", "Сделай шейдер воды и партиклы для взрыва"),
    ("technical-writer", "Write release notes and update the CHANGELOG for version 1.4"),
    ("technical-writer", "Напиши README для сервиса и патч-ноуты"),
    ("tripo-creature-artist", "Turn these approved creature views into a 3D model with Tripo"),
    ("tripo-creature-artist", "Сгенерируй модель существа в Трипо из картинки"),
    ("unity-developer", "Implement a save system with PlayerPrefs fallback and a ScriptableObject config in Unity"),
    ("unity-developer", "Сделай контроллер персонажа и прыжок в Юнити"),
    ("unity-ui-developer", "Build the pause menu and the settings screen with UI Toolkit"),
    ("unity-ui-developer", "Сверстай главное меню и HUD в Unity по макету"),
    ("ux-ui-designer", "Design the user flow and wireframes for the onboarding / FTUE"),
    ("ux-ui-designer", "Нарисуй вайрфреймы экрана магазина и пользовательский путь"),
    # audio: "sound" and "music" are everyday words, they need a request or a game thing beside them (HELPERS)
    ("audio-designer", "Make a short win jingle for the slot machine"),
    ("audio-designer", "Write battle music, 140 bpm, for the final boss"),
    ("audio-designer", "The shotgun needs more punch in its sound"),
    ("audio-designer", "The loop clicks at the seam, fix the music file"),
    ("audio-designer", "Write relaxing music for our video game"),
    ("audio-designer", "Give me five variations of a coin pickup sound"),
    ("audio-designer", "Сделай звук удара по железной бочке"),
    ("audio-designer", "Напиши спокойную мелодию для меню"),
    ("audio-designer", "Звук шагов слишком громкий, сделай тише"),
    ("audio-designer", "Музыка обрывается на стыке лупа"),
    ("audio-designer", "Переделай скрип двери, сейчас похоже на камень"),
    ("audio-designer", "Сделай музыку для видеоигры"),
]

# Generic dev and general questions: the hook must stay silent.
NEGATIVE = [
    "What is the difference between a list and a tuple in Python?",
    "Write a bash one-liner to count lines in all .txt files",
    "How do I undo the last git commit but keep the changes?",
    "What is 17 * 23?",
    'Translate "good morning" into German',
    'Fix the typo in this sentence: "teh quick brown fox"',
    "What is the capital of Australia?",
    "Чем отличается список от кортежа в Python?",
    "Напиши однострочник на bash чтобы найти большие файлы",
    "Как отменить последний коммит в git?",
    "Сколько будет 128 разделить на 4?",
    "Переведи на английский: доброе утро",
    'Исправь опечатку в слове "превет"',
    "Какая столица Канады?",
    "Fix this bug in my code",
    "Write a test for this function",
    "Refactor this function to be shorter",
    "What does this file do?",
    "Почему падает этот тест?",
    "Найди баг в этой функции",
    "Explain how async/await works in JavaScript",
    "Write a Python function that parses a CSV file",
    "Как работает сборщик мусора в Java?",
    "Summarize this article for me",
    "Напиши письмо коллеге о переносе встречи",
    "How do I install numpy?",
    "Объясни рекурсию на примере",
    "Rename this variable everywhere in the file",
    "Write a regex for email validation",
    "Сделай функцию сортировки пузырьком",
    "Что там тебе осталось сделать?",
    "Запусти тесты и сделай коммит",
    "Почему падает validate_pack.py?",
    "Release the new version of the plugin",
    "Recommend a good RPG to play this weekend",
    "How many players are on a football team?",
    "Play some relaxing music",
    "Explain the difference between TCP and UDP",
    "Write a SQL query that joins two tables",
    "How do I center a div in CSS?",
    "Explain Big O complexity of quicksort",
    "Explain this error: NullReferenceException at line 42",
    "Write unit tests for the parser module",
    "Docker vs virtual machine, what is the difference?",
    "Как в Python прочитать json файл?",
    "Какие есть уровни логирования в log4j?",
    "Почему у меня скачет баланс на карте?",
    "Load balancing between two nginx servers",
    "Explain linear regression",
    "Write a CLI in Rust that parses CSV files",
    "Почему cargo build ругается на borrow checker?",
    "Write a haiku about autumn",
    # everyday sound and music talk, and dev words that look like audio words
    "Make this paragraph sound more professional",
    "Write a loop for the list of users",
    "My headphones have no sound on Windows",
    "Build a music player widget for my home page",
    "Write a SQL query for the music store database",
    "Make a sound financial plan",
    "That sounds good, create the branch",
    "Create a chord diagram in D3",
    "Какая музыка играет в кафе?",
    "Нет звука в наушниках, что делать",
    "Напиши шаги для воспроизведения бага",
    "Сделай план из пяти шагов",
    "Сделай аккордеон для FAQ",
    "Сделай трекер для задач",
    "Клиент озвучил пожелания, сделай список",
    "Нужно выключить звук уведомлений в телеграме",
]


def run(payload, env_extra=None, raw=None):
    env = dict(os.environ)
    env.pop("STUDIO_ROUTE_HINT", None)
    env["PYTHONUTF8"] = "1"
    env.update(env_extra or {})
    data = raw if raw is not None else json.dumps(payload, ensure_ascii=False)
    p = subprocess.run([sys.executable, "-S", HINT], input=data.encode("utf-8"),
                       capture_output=True, env=env, timeout=30)
    return p.returncode, p.stdout.decode("utf-8").strip()


def roles_for(prompt):
    cands, _ = rh.candidates(prompt)
    return [c[0] for c in cands]


def test_positive_routes():
    fails, top1 = [], 0
    for role, prompt in POSITIVE:
        got = roles_for(prompt)
        top1 += bool(got) and got[0] == role
        if role not in got:
            fails.append(f"{role}: {prompt!r} -> {got}")
    assert not fails, "\n".join(fails)
    assert top1 >= 0.9 * len(POSITIVE), f"top-1 {top1}/{len(POSITIVE)}"


def test_negative_silent():
    fails = []
    for prompt in NEGATIVE:
        got = rh.decide({"prompt": prompt})
        if got:
            fails.append(f"{prompt!r} -> {roles_for(prompt)}")
    assert not fails, "\n".join(fails)


def test_generic_words_alone_silent():
    words = ["code", "file", "bug", "test", "function", "class", "script", "error", "fix", "review",
             "код", "файл", "баг", "тест", "функция", "ошибка", "скрипт", "исправь"]
    fails = [w for w in words if rh.decide({"prompt": f"{w} {w}"}) or rh.decide({"prompt": f"please {w} this"})]
    assert not fails, f"generic words trigger the hint: {fails}"


def test_output_format():
    rc, out = run({"hook_event_name": "UserPromptSubmit", "prompt": POSITIVE[0][1], "cwd": HERE})
    assert rc == 0 and out, f"rc={rc} out={out!r}"
    j = json.loads(out)["hookSpecificOutput"]
    assert j["hookEventName"] == "UserPromptSubmit"
    ctx = j["additionalContext"]
    lines = ctx.splitlines()
    assert 3 <= len(lines) <= 6, ctx
    assert "studio:art-director" in ctx and "Route: delegate" in ctx and "not studio work" in ctx, ctx
    assert len(ctx) < 1500, len(ctx)
    for role, prompt in POSITIVE:  # every hint stays 3-6 lines
        n = len(rh.build_hint(prompt).splitlines())
        assert 3 <= n <= 6, (prompt, n)


def test_skips_and_fail_open():
    p = POSITIVE[0][1]
    cases = [
        ("kill switch", {"prompt": p}, {"STUDIO_ROUTE_HINT": "0"}, None),
        ("kill switch off", {"prompt": p}, {"STUDIO_ROUTE_HINT": "off"}, None),
        ("slash command", {"prompt": "/studio:orchestrator " + p}, None, None),
        ("slash command 2", {"prompt": "  /review " + p}, None, None),
        ("explicit studio agent", {"prompt": "Ask studio:game-designer to balance the weapons"}, None, None),
        ("system tag", {"prompt": "<task-notification>shader done</task-notification>"}, None, None),
        ("empty", {"prompt": ""}, None, None),
        ("no prompt", {"cwd": HERE}, None, None),
        ("prompt not str", {"prompt": ["shader"]}, None, None),
        ("bad json", None, None, "{not json"),
        ("empty stdin", None, None, ""),
    ]
    fails = []
    for name, pl, env, raw in cases:
        rc, out = run(pl, env, raw)
        if rc != 0 or out:
            fails.append(f"{name}: rc={rc} out={out!r}")
    assert not fails, "\n".join(fails)


def test_table_sanity():
    agents = {f[:-3] for f in os.listdir(os.path.join(PLUGIN, "agents")) if f.endswith(".md")}
    fails = []
    roles = set(rh.ROLES)
    fails += [f"unknown role in table: {r}" for r in roles - agents]
    fails += [f"agent without table rows: {a}" for a in agents - roles]
    for lead in rh.LEADS | set(rh.DEPT_LEAD):
        if lead not in agents:
            fails.append(f"unknown lead/member: {lead}")
    for role, terms in rh.ROLES.items():
        for term, weight in terms:
            for w, pre in term:
                if pre and len(w) < 3:
                    fails.append(f"{role}: stem '{w}*' shorter than 3 chars")
                if w != w.lower() or "\u0451" in w:
                    fails.append(f"{role}: term '{w}' not normalised")
            if weight not in (1, 2, 3):
                fails.append(f"{role}: weight {weight}")
    for role, lists in rh.HELPERS.items():
        if role not in roles:
            fails.append(f"helper words for an unknown role: {role}")
        for term in (t for terms in lists for t in terms):
            for w, pre in term:
                if (pre and len(w) < 3) or w != w.lower() or "\u0451" in w:
                    fails.append(f"{role}: helper word '{w}' too short or not normalised")
    with open(HINT, "rb") as f:
        raw = f.read()
    try:
        raw.decode("ascii")
    except UnicodeDecodeError:
        fails.append("route_hint.py must be ASCII (no Cyrillic in plugins/studio): store RU as \\u escapes")
    if b"\r" in raw:
        fails.append("route_hint.py has CR line endings")
    n = sum(len(t) for t in rh.ROLES.values())
    assert n >= 500, f"table too small: {n}"
    assert not fails, "\n".join(fails)


def test_latency():
    long_prompt = " ".join(p for _, p in POSITIVE)[:rh.MAX_CHARS] * 3  # head is capped at MAX_CHARS
    t0 = time.perf_counter()
    for _ in range(20):
        rh.decide({"prompt": long_prompt})
    per_call = (time.perf_counter() - t0) / 20 * 1000
    assert per_call < 20, f"in-process match {per_call:.1f} ms on a {rh.MAX_CHARS}-char prompt"
    walls = []
    for role, prompt in POSITIVE[:7]:
        t0 = time.perf_counter()
        rc, out = run({"prompt": prompt})
        walls.append((time.perf_counter() - t0) * 1000)
        assert rc == 0 and out
    med = statistics.median(walls)
    print(f"    latency: match {per_call:.1f} ms (4k chars), python -S process median {med:.0f} ms")
    assert med < 250, f"subprocess median {med:.0f} ms"


def test_via_shim():
    if not find_shell():
        _skip("no Git Bash / sh to run shell-form hooks")
    fails = []
    rc, out, err = run_hook_command(ROUTE_CMD, {"prompt": "Сделай шейдер воды и партиклы для взрыва"})
    if rc != 0 or "studio:technical-artist" not in out:
        fails.append(f"via shim: rc={rc} out={out!r} err={err!r}")
    rc, out, err = run_hook_command(ROUTE_CMD, {"prompt": "What is 17 * 23?"})
    if rc != 0 or out:
        fails.append(f"via shim, negative: rc={rc} out={out!r} err={err!r}")
    rc, out, err = run_hook_command(ROUTE_CMD, {"prompt": POSITIVE[0][1]}, {"PATH": "/nonexistent"})
    if rc != 0 or out:
        fails.append(f"shim without Python: rc={rc} out={out!r} err={err!r}")
    assert not fails, "\n".join(fails)


TESTS = [test_positive_routes, test_negative_silent, test_generic_words_alone_silent, test_output_format,
         test_skips_and_fail_open, test_table_sanity, test_latency, test_via_shim]


def main():
    failed = 0
    for t in TESTS:
        try:
            t()
            print("PASS", t.__name__)
        except _Skip as e:
            print("SKIP", t.__name__, e)
        except AssertionError as e:
            failed += 1
            print("FAIL", t.__name__)
            print("   ", str(e).replace("\n", "\n    "))
    print(f"{len(TESTS) - failed}/{len(TESTS)} test groups passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
