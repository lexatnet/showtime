[Select Language](index.md)
[Разработка](../index-en.md) >
[Release process description](index-en.md)


# Release process description

1. create tag
```bash
git tag -a v0.0.1-alpha -m "First Release Version - Alpha version"
```
2. push tag to repository
```bash
git push origin v0.0.1-alpha
```

3. build linux version docs [here](../build/index-en.md)
4. build windows version docs [here](../build/index-en.md)

5. create new release with description

6. attach files executables to release
attachments naming convention:
for windows - `showtime-<tag>.windows.x64.exe`
for linux - `showtime-<tag>.linux.x64.bin`

7. publish release
