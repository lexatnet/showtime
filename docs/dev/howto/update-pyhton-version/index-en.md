[Select Language](index.md)
[Разработка](../../index-en.md) >
[How-to](../index-en.md) >
[Update Python version](index-en.md)


# Update Python version

In the repository working directory:

```bash
cd repo-dir
```

When using `pipenv` from a global environment:

```bash
pipenv --rm
```

Or when using `venv` in the repository:

```bash
rm -rf ./.venv
```

Delete the lock file:

```bash
rm ./Pipfile.lock
```

Install the new Python version:

```bash
asdf install python 3.14.3
```

Update the `python` version in [`Pipfile`](../../../../Pipfile):

```bash
sed -i "s/python_version = \".*\"/python_version = \"3.14.5\"/" Pipfile
```

```bash
#!/bin/bash
NEW_VERSION="3.11"
pipenv --python "$NEW_VERSION"
pipenv lock
```

Or:

```bash
#!/bin/bash
NEW_VERSION="3.12"

sed -i "s/python_version = \".*\"/python_version = \"$NEW_VERSION\"/" Pipfile
pipenv lock
```

Update the `python` version in [`.tool-versions`](../../../../.tool-versions):

```bash
sed -i 's/python [0-9.]*/python 3.14.5/' .tool-versions
```

```bash
pipenv install
```

Or use:

[Setting up the environment for local development](../../environment/index-en.md)