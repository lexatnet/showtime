[Select Language](index.md)

# Command line arguments

`-h`, `--help`:  
show help message and exit

`-c CONFIG_FILE_PATH`,  
`--config CONFIG_FILE_PATH`:  
> (default value: `<application-folder>/showtime-config.json`)  
> path to configuration file

`-m METADATA`,  
`--metadata METADATA`:  
> (default value: `<application-folder>/showtime-metadata.json`)  
> path to json file to store/load slides metadata

`--log {error,warning,info,debug}`:  
> (default value: `error`)  
> logging level:  
>> `error` - logging errors only,  
>> `warning` - logging errors and warnings only,  
>> `info` - logging general information,  
>> `debug` - logging detailed information for debug application  

`-ng`, `--no-gui`:  
> run application without GUI