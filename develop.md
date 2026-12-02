# Разработка: flow feature → main

Версия сервиса хранится в [`.bumpversion.cfg`](.bumpversion.cfg) (`current_version`).
CI **не** вычисляет и не поднимает версию сам: workflow сборки образа читает
`current_version` из файла и публикует образ с этим тегом. Поэтому корректность
версии зависит от того, подняли ли вы её через `bumpversion` до мержа.

## Flow

1. Старт от свежего `main`:

   ```sh
   git checkout main
   git pull --ff-only
   git checkout -b feature/<TASK>
   ```

2. Разработка — обычные коммиты (`feat:`, `fix:`).

3. **Поднимите версию перед MR** (обязательно, если меняется публичное поведение
   — API, схемы fitness functions, Dockerfile/зависимости):

   ```sh
   bumpversion patch   # 1.4.4 → 1.4.5
   # bumpversion minor  # 1.4.4 → 1.5.0
   # bumpversion major  # 1.4.4 → 2.0.0
   git push
   git push --tags
   ```

   `bumpversion` настроен с `commit = True` и `tag = True`: создаёт коммит
   `chore: Bump version …` и тег с новой версией. Если несколько MR готовятся
   параллельно — согласуйте версии, иначе после мержа в `main` останется только
   одна из них.

4. Держите ветку свежей — периодически и обязательно перед мержем вливайте `main`:

   ```sh
   git checkout main && git pull --ff-only
   git checkout feature/<TASK>
   git merge main
   git push
   ```

5. Push и MR в `main` (только через MR, без прямого push и force-push).

6. CI на мерже/пуше в `main` собирает и публикует Docker-образ (см. ниже).

7. После мержа удалите feature-ветку и обновите локальный `main`.

## CI (фактическое состояние репозитория)

В репозитории **нет** `.gitlab-ci.yml`. Автоматизация описана в
[`.github/workflows/`](.github/workflows/):

| Workflow | Триггер | Что делает |
|----------|---------|------------|
| [`compose-smoke.yml`](.github/workflows/compose-smoke.yml) | `pull_request` в `main`/`master` | Собирает образ, поднимает `docker compose up --wait`, сохраняет логи как artifact. |
| [`image.yml`](.github/workflows/image.yml) | `push` в `main`, `workflow_dispatch`, `workflow_run` после успешного Smoke test | Читает `current_version` из [`.bumpversion.cfg`](.bumpversion.cfg), собирает multi-arch образ (`linux/amd64`, `linux/arm64`) и публикует в `ghcr.io/<repository>` с тегами `<version>` и `latest`. |

Отдельного job для `pytest` в workflows нет — тесты запускаются локально (или
добавляются в CI отдельным job: `pip install -r requirements/dev.txt` →
`python -m pytest`).

## Запрещено

- ветвиться не от `main` (или от устаревшего коммита);
- `force-push`/`rebase` по `main` и релизным тегам;
- пушить в `main` напрямую (только MR).

## Почему версия может «слетать»

- **Забыли `bumpversion` перед мержем.** Версия в `.bumpversion.cfg` не
  изменилась — CI перезаписывает образ с тем же тегом, нового релиза нет.
- **Тег не запушен.** `bumpversion` создаёт тег локально; без `git push --tags`
  его не видно в удалённом репозитории.
- **Правка `current_version` вручную в обход `bumpversion`.** Коммит и тег
  расходятся; CI берёт версию из файла, а в git остаётся старый тег.
- **Несколько параллельных MR с одной и той же версией.** После мержа
  сохраняется версия последнего; остальные изменения уезжают под чужим тегом.
- **Прямой push в `main`.** Merge request и smoke-проверка пропускаются;
  версия и образ обновляются без ревью.
