# py-qr-gen

Pure Python QR code generator (standard library only).

## Developer Metadata

- Name: Sheldon Chang
- Module: `qrgen.py`
- Version: `0.1.0`
- License: MIT

## Project Structure

```text
py-qr-gen/
├── qrgen.py             # Core library + CLI entrypoint
├── tests/               # Unit tests
├── examples/            # Sample PNG/SVG outputs
└── README.md
```

## Requirements

- Python 3.13+
- No third-party dependencies

## Run as CLI

Text QR:

```sh
python3 qrgen.py text "hello" -o hello.png --svg hello.svg
```

Wi-Fi QR:

```sh
python3 qrgen.py wifi --ssid "MyWiFi" --password "secret" -o wifi.png --svg wifi.svg
```

Open-network Wi-Fi QR:

```sh
python3 qrgen.py wifi --ssid "Guest" --security nopass -o guest.png
```

Interactive mode:

```sh
python3 qrgen.py
```

Check version:

```sh
python3 qrgen.py --version
```

## Use as a Library (Import into Other Projects)

### 1. Generate a text QR and write PNG/SVG

```python
import qrgen

code = qrgen.encode_text("https://example.com")
qrgen.write_png("out.png", code.matrix, scale=10, border=4)
qrgen.write_svg("out.svg", code.matrix, scale=10, border=4)
```

### 2. Generate a Wi-Fi QR payload

```python
import qrgen

payload = qrgen.make_wifi_payload(
    ssid="OfficeWiFi",
    password="secret123",
    security="WPA",
    hidden=False,
)

code = qrgen.encode_text(payload)
qrgen.write_png("wifi.png", code.matrix, scale=10, border=4)
```

### 3. Generate a Wi-Fi QR as SVG

```python
import qrgen

payload = qrgen.make_wifi_payload(
    ssid="Guest",
    password="",
    security="nopass",
    hidden=False,
)

code = qrgen.encode_text(payload)
qrgen.write_svg("wifi.svg", code.matrix, scale=10, border=4)
```

### 4. In-memory bytes/string rendering (for APIs)

```python
import qrgen

code = qrgen.encode_text("hello")
png_bytes = qrgen.render_png(code.matrix, scale=6, border=2)
svg_text = qrgen.render_svg(code.matrix, scale=6, border=2)
```

## Public API

- `encode_text(text: str) -> QrCode`
- `encode_bytes(data: bytes) -> QrCode`
- `make_wifi_payload(ssid, password, security="WPA", hidden=False) -> str`
- `render_png(matrix, scale=10, border=4) -> bytes`
- `render_svg(matrix, scale=10, border=4) -> str`
- `write_png(path, matrix, scale, border) -> None`
- `write_svg(path, matrix, scale, border) -> None`

## Tests

```sh
python3 -m unittest discover -s tests -t .
```
