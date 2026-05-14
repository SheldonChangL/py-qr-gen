# Pure Python QR Generator

Generate QR codes with Python 3.13 and the standard library only. No third-party
packages are required.

## Requirements

- Python 3.13
- Verified locally with `/opt/homebrew/bin/python3.13`

## Usage

Generate a text QR code:

```sh
/opt/homebrew/bin/python3.13 qrgen.py text "hello" -o hello.png --svg hello.svg
```

Generate a Wi-Fi sharing QR code:

```sh
/opt/homebrew/bin/python3.13 qrgen.py wifi --ssid "MyWiFi" --password "secret" -o wifi.png --svg wifi.svg
```

Generate an open-network Wi-Fi QR code:

```sh
/opt/homebrew/bin/python3.13 qrgen.py wifi --ssid "Guest" --security nopass -o guest.png
```

Run interactively:

```sh
/opt/homebrew/bin/python3.13 qrgen.py
```

## Tests

```sh
/opt/homebrew/bin/python3.13 -m unittest discover -s tests -t .
```
