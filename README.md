# Krutoi BeamDesk

Приложение Windows для настройки сервера BeamMP и подключения к нему. Поддерживает выбор карт и машин, наборы модов, импорт ZIP и проверку файлов.

[Скачать публичную версию 0.1 для Windows x64](https://github.com/officialkrutoi/Krutoi-BeamDesk/releases/download/v0.1/Krutoi.BeamDesk.0.1.exe)

Запустите EXE. Проверьте автоматически найденные папки в настройках. Для игры нужны отдельно установленные BeamNG.drive и BeamMP Launcher. Для хостинга нужен BeamMP Server.

Актуальные исходники находятся в ветке main. Для обновления локальной копии выполните git pull --ff-only. Рабочие версии выходят обычными коммитами без тегов и релизов.

Начиная с 0.1.2 кнопка обновления в настройках скачивает EXE последней успешной рабочей сборки GitHub Actions. Нужны Git for Windows и вход через Git Credential Manager. Артефакты хранятся до 90 дней. Перед распаковкой проверяются размер и SHA-256. Файлы сохраняются в %LOCALAPPDATA%\BeamDesk\Updates.

В версиях 0.1 и 0.1.1 старый механизм обновлений. Для перехода один раз скачайте артефакт из [успешной сборки](https://github.com/officialkrutoi/Krutoi-BeamDesk/actions/workflows/windows.yml) после входа в GitHub и распакуйте ZIP.

## Сборка

Windows x64, Python 3.11, Pillow и PyInstaller 6. Установите зависимости командой python -m pip install Pillow pyinstaller. Запустите .\build.ps1 из PowerShell. Результат появится в папке outputs двумя уровнями выше проекта.
