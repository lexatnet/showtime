[Select Language](index.md)
[Руководство пользователя](../index-ru.md) >
[Аргументы командной строки](index-ru.md)


# Аргументы командной строки

`-h`, `--help`:  
показать справку и выйти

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

## Поток запуска

```mermaid
flowchart LR
    CLI["Командная строка"]
    ARGS["parse_args()<br/>--config, --metadata, --log, --no-gui, --edit"]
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