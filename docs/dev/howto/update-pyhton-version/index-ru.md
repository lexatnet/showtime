[Select Language](index.md)
[Разработка](../../index-ru.md) >
[How-to](../index-ru.md) >
[Обновление версии Python](index-ru.md)

# Обновление версии Python

в рабочей директории репозитория

```bash
cd repo-dir
```

при использовании `pipenv` из глобального окружения 

```bash
pipenv --rm
```

или при использовании `venv` в репозитории

```bash
rm -rf ./.venv
```

удалите `lock` файл

```bash
rm ./Pipfile.lock
```

установитке новую версию питона 

```bash
asdf install python 3.14.3
```

обновите версию `python` в [`Pipfile`](../../../../Pipfile)

```bash
# Replaces the version following 'python' in Pipfile
sed -i "s/python_version = \".*\"/python_version = \"3.14.5\"/" Pipfile
```

```bash
#!/bin/bash
NEW_VERSION="3.11"

# Reconfigure the environment to use the new version
pipenv --python "$NEW_VERSION"

# Optional: Regnerate the lock file to reflect changes
pipenv lock
```

или 

```bash
#!/bin/bash
NEW_VERSION="3.12"

# Use sed to replace the python_version string
# This assumes your Pipfile has a line like: python_version = "3.x"
sed -i "s/python_version = \".*\"/python_version = \"$NEW_VERSION\"/" Pipfile

# After updating the file, you should update the lock file
pipenv lock
```

обновите версию `python` в [`.tool-versions`](../../../../.tool-versions)

```bash
# Replaces the version following 'python' in .tool-versions
sed -i 's/python [0-9.]*/python 3.14.5/' .tool-versions
```

```bash
pipenv install
```

или используйте

[Настройка окружения для локальной разработки](../../environment/index-ru.md)