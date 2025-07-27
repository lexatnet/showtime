# Command line arguments

`-h`, `--help`:<br>
show help message and exit

`-c CONFIG_FILE_PATH`,<br>
`--config CONFIG_FILE_PATH`:<br>
>(default value: src/showtime-config.json)<br>
>path to configuration file<br>


`-m METADATA`,<br>
`--metadata METADATA`:<br>
>(default value: src/showtime-metadata.json)<br>
>path to json file to store/load slides metadata<br>


`--log {error,info,debug}`:<br>
>(default value: `error`)<br>
>logging level:<br>
>>`error` - logging errors only,<br>
>>`info` - logging general information<br>
>>`debug` - logging detailed information for debug application<br>