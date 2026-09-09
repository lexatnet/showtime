[Select Language](index.md)
[Разработка](../index-ru.md) >
[Процесс релиза](index-ru.md)


# Описание процесса релиза

1. создать тег
```bash
git tag -a v0.0.1-alpha -m "First Release Version - Alpha version"
```
2. отправить тег в репозиторий
```bash
git push origin v0.0.1-alpha
```

3. собрать linux-версию — см. [сборку](../build/index-ru.md)
4. собрать windows-версию — см. [сборку](../build/index-ru.md)

5. создать новый релиз с описанием

6. приложить исполняемые файлы к релизу
конвенция имён вложений:
для windows - `showtime-<tag>.windows.x64.exe`
для linux - `showtime-<tag>.linux.x64.bin`

7. опубликовать релиз
