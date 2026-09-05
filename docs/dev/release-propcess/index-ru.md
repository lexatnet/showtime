[Select Language](index.md)

# Releas process description

1. create tag
```bash
git tag -a v0.0.1-alpha -m "First Release Version - Alpha version"
```
2. push tag to repository
```bash
git push origin v0.0.1-alpha
```

3. build linux version docs [here](../build/index-ru.md)
4. build windows version docs [here](../build/index-ru.md)

5. create new release with description

6. attach files executables to release
attachments naming convension:
for windows - `showtime-<tag>.windows10.x64.exe`
for linux - `showtime-<tag>.linux.x64.bin`

1. publish release
