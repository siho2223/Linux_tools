# Nebula Games

> Графічний менеджер додавання ігор у Steam через Vapor Forge, Lua-маніфести та публічне API `steamtools.games`.

![Nebula Games](assets/nebula-games.png)

Nebula Games автоматизує процес додавання ігор до бібліотеки Steam на Linux:
- Шукає ігри за назвою або AppID у каталозі Steam.
- Автоматично генерує та підтягує ключі депо (depots) і маніфести (`.lua` файли).
- Додає записи ін'єкції `[[apps.inject]]` у конфіг **Vapor Forge** (`~/.config/vapor-forge/config.toml`).
- Дозволяє перезапустити Steam із перехоплювачем `LD_AUDIT` в один клік, після чого ігри завантажуються безпосередньо з серверів Valve через офіційний клієнт Steam.

---

## Вимоги та залежності

### 1. Системні бібліотеки (Arch Linux)
```bash
sudo pacman -S python-gobject gtk4 libadwaita
```

### 2. Vapor Forge
Потрібна зібрана бібліотека `libvapor_forge.so` у вашій системі:
- `~/.local/share/vapor-forge/x86_64/libvapor_forge.so`
- `~/.local/share/vapor-forge/i686/libvapor_forge.so`
- Конфігураційний файл: `~/.config/vapor-forge/config.toml`

---

## Встановлення

Склонуйте репозиторій або завантажте файли і запустіть інсталятор:

```bash
chmod +x install.sh
./install.sh
```

Інсталятор:
- Скопіює скрипти у `~/.local/share/nebula-games/`
- Створить системний ярлик у меню додатків `~/.local/share/applications/nebula-games.desktop`
- Встановить векторну та растраві іконки у `~/.local/share/icons/`
- Створить команду швидкого запуску `nebula-games` у `~/.local/bin/`

---

## Запуск

- **Через меню програм:** знайдіть у списку **Nebula Games**.
- **Через термінал:**
  ```bash
  nebula-games
  ```
  або безпосередньо:
  ```bash
  python3 app.py
  ```

---

## Як це працює

1. **Пошук:** Введіть назву або AppID гри у вкладці «Каталог» і натисніть `Enter`.
2. **Додавання:** Натисніть кнопку **«Додати»**. Застосунок:
   - Відправить запит до `steamtools.games/api/generate`.
   - Завантажить маніфести та збереже lua-скрипт у `~/.local/share/Steam/config/lua/<appid>_<branch>.lua`.
   - Додасть блок `[[apps.inject]]` у конфіг Vapor Forge.
   - Завантажить капсуль-обкладинку для бібліотеки.
3. **Перезапуск Steam:** Натисніть кнопку **«Перезапустити Steam»** угорі праворуч. Клієнт перезапуститься з перехоплювачем `LD_AUDIT`.
4. **Завантаження гри:** Увійдіть у клієнт Steam, гра з'явиться у вашій бібліотеці. Натисніть **«Встановити»** — Steam завантажить гру безпосередньо з серверів Steam.

---

## Структура проєкту

- `app.py` — головне вікно застосунку (GTK4 + Libadwaita).
- `stg.py` — клієнт для взаємодії з API `steamtools.games`.
- `vf.py` — модуль керування конфігурацією Vapor Forge, Steam і перехоплювачем.
- `install.sh` — скрипт автоматичного встановлення в систему.
- `nebula-games.desktop` — шаблон ярлика для робочого столу/меню.
- `assets/` — іконки проєкту (SVG та PNG).

---

## Як завантажити репозиторій на GitHub (тільки для себе)

1. Створіть новий **Private** репозиторій на GitHub (наприклад, `nebula-games`).
2. У цій папці виконайте:
   ```bash
   git init
   git add .
   git commit -m "Initial commit of Nebula Games"
   git branch -M main
   git remote add origin https://github.com/<ваш-нікнейм>/<назва-репозиторію>.git
   git push -u origin main
   ```
