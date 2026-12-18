# Ready-built packages

For people who'd rather not build the app on their own computer: a zip with
the Docker image already built, plus double-click start and stop files.
Videos still stay on their computer.

| Package | For | Image platform |
|---|---|---|
| `GolfAnalyzer-mac.zip` | Macs with Apple chips (M1 and later) | `linux/arm64` |
| `GolfAnalyzer-windows.zip` | Windows 10/11, 64-bit | `linux/amd64` |

Each zip holds one folder with the files from `mac/` or `windows/` here,
plus `golf-analyzer-image.tar.xz` and `image-version.txt`. The start file
loads the image into Docker the first time, then runs it like
`docker compose` does (port 8081 on this computer only, results in a `data`
folder next to the files).

To update someone, send a new zip: they copy its files over the old ones and
double-click Start. The start file compares `image-version.txt` with the
image's `golf_analyzer_version` label, loads the newer image, and replaces a
container still running an older one. Saved swings in `data` stay.

## Making them

From the project folder, with Docker (and, for the other platform,
emulation) available:

```bash
V=$(git rev-parse --short HEAD)
docker buildx build --platform linux/arm64 --build-arg VERSION=$V -t golf-analyzer:latest --load .
docker save golf-analyzer:latest | xz -T0 -6 > golf-analyzer-image.tar.xz   # goes in the Mac folder
docker buildx build --platform linux/amd64 --build-arg VERSION=$V -t golf-analyzer:latest --load .
docker save golf-analyzer:latest | xz -T0 -6 > golf-analyzer-image.tar.xz   # goes in the Windows folder
printf %s "$V" > image-version.txt                                          # goes in both folders
```

The image must be tagged `golf-analyzer:latest`; that's the name the start
files look for. Keep each zip under 400 MB (xz gets them to about 290 MB for
the Mac and 330 MB for Windows). The Windows files need Windows line endings
(see `.gitattributes`).
