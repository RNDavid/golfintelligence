# Ready-built packages

For people who'd rather not build the app on their own computer: a zip with
the Docker image already built, plus double-click start and stop files.
Videos still stay on their computer.

| Package | For | Image platform |
|---|---|---|
| `GolfAnalyzer-mac.zip` | Macs with Apple chips (M1 and later) | `linux/arm64` |
| `GolfAnalyzer-windows.zip` | Windows 10/11, 64-bit | `linux/amd64` |

Each zip holds one folder with the files from `mac/` or `windows/` here,
plus `golf-analyzer-image.tar.xz`. The start file loads the image into
Docker the first time, then runs it like `docker compose` does (port 8081 on
this computer only, results in a `data` folder next to the files).

## Making them

From the project folder, with Docker (and, for the other platform,
emulation) available:

```bash
docker buildx build --platform linux/arm64 -t golf-analyzer:latest --load .
docker save golf-analyzer:latest | xz -T0 -6 > golf-analyzer-image.tar.xz   # goes in the Mac folder
docker buildx build --platform linux/amd64 -t golf-analyzer:latest --load .
docker save golf-analyzer:latest | xz -T0 -6 > golf-analyzer-image.tar.xz   # goes in the Windows folder
```

The image must be tagged `golf-analyzer:latest`; that's the name the start
files look for. Keep each zip under 400 MB (xz gets them to about 290 MB for
the Mac and 330 MB for Windows). The Windows files need Windows line endings
(see `.gitattributes`).
