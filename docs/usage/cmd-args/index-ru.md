[Select Language](index.md)
[Руководство пользователя](../index-ru.md) >
[Аргументы командной строки](index-ru.md)


# Аргументы командной строки

`-h`, `--help`:  
показать справку и выйти

`--version`:  
показать версию приложения и выйти  
(в собранном файле — версия сборки, в исходниках — `git describe --tags --match=v*`)

`-c CONFIG_FILE_PATH`,  
`--config CONFIG_FILE_PATH`:  
> (значение по умолчанию: `<папка-приложения>/showtime-config.json`)  
> путь к файлу конфигурации

`-m METADATA`,  
`--metadata METADATA`:  
> (значение по умолчанию: `<папка-приложения>/showtime-metadata.json`)  
> путь к `json`-файлу для хранения/загрузки метаданных слайдов

`--log {error,warning,info,debug}`:  
> (значение по умолчанию: `error`)  
> уровень логирования:  
>> `error` - только ошибки,  
>> `warning` - ошибки и предупреждения,  
>> `info` - общая информация,  
>> `debug` - подробная информация для отладки приложения  

`-ng`, `--no-gui`:  
> запустить приложение без графического интерфейса

`-e`, `--edit`:  
> открыть редактор схемы конфигурации вместо запуска приложения  
> (см. [Редактор схемы](../config-editor/index-ru.md))

`--calibrate`:  
> измерить задержку захвата аудио клик-лупбэком и сохранить профиль рядом
> с конфигом, не открывая окно
> (см. [audio_stream: калибровка задержки захвата](../configuration/components/audio_stream/index-ru.md))

## Завершение приложения

Приложение завершается по `Ctrl+C` в терминале (SIGINT) в любой момент: во время воспроизведения, на паузе, при открытом модальном диалоге (теги, оценка) и в редакторе схемы (`--edit`).

## Поток запуска

```mermaid
flowchart LR
    CLI["Командная строка"]
    ARGS["parse_args()<br/>--version, --config, --metadata, --log, --no-gui, --edit, --calibrate"]
    EDIT["Редактор схемы<br/>(--edit)"]
    CFG["config.json<br/>(--config)"]
    APP["QCoreApplication /<br/>QApplication (--gui/--no-gui)"]
    H["Host"]
    LOG["setup_logger()<br/>(--log)"]
    PID["save_pid()"]

    CLI --> ARGS
    ARGS --> LOG
    ARGS --> PID
    ARGS --> EDIT
    ARGS --> CFG --> H
    ARGS --> APP --> H
    H --> RUN["host.run()<br/>(линковка компонентов)"]
```