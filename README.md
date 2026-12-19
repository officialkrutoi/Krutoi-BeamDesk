# Krutoi BeamDesk

Приложение Windows для настройки сервера BeamMP и подключения к нему. Поддерживает выбор карт и машин, наборы модов, импорт ZIP и проверку файлов.

[Скачать публичную версию 0.1 для Windows x64](https://github.com/officialkrutoi/Krutoi-BeamDesk/releases/download/v0.1/Krutoi.BeamDesk.0.1.exe)

Запустите EXE. Проверьте автоматически найденные папки в настройках. Для игры нужны отдельно установленные BeamNG.drive и BeamMP Launcher. Для хостинга нужен BeamMP Server.

В настройках доступна кнопка обновления до рабочей версии. Она требует Git for Windows, входа через Git Credential Manager и доступа к закрытому репозиторию Krutoi-BeamDesk-dev. Скачанные файлы сохраняются в %LOCALAPPDATA%\BeamDesk\Updates. Проверка размера и SHA-256 выполняется до запуска.

## Сборка

Windows x64, Python 3.11, Pillow и PyInstaller 6. Установите зависимости командой python -m pip install Pillow pyinstaller. Запустите .\build.ps1 из PowerShell. Результат появится в папке outputs двумя уровнями выше проекта.
