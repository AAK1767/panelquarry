# PanelQuarry

An independent manga and comic extension pack for VyseTV. Its Nuvio-style scraper list, `manifest.json`, adds 22 sources with English content to **Manga**. [VyseTV](https://gitlab.com/ayman707-ux/vysetv)

## Install

Paste this URL into **Settings → Addons**.

```text
https://raw.githubusercontent.com/AAK1767/panelquarry-nuvio-providers/main/manifest.json
```

In **Manga**, open **See all** on a source's shelf to search that source. Use **Settings → Addons → Catalogs to browse** to choose which sources appear. Updates use the same manifest URL.

## Sources

- Read Comics Online (.lol)
- XOXO Comics
- ComicHubFree
- OceComic
- Internet Archive Comics
- ComicFury
- Comics Kingdom
- The Duck Webcomics
- Tapas
- Comic Studio
- xkcd
- Cyanide & Happiness
- Saturday Morning Breakfast Cereal
- The Oatmeal
- Loading Artist
- Dark Legacy Comics
- Existential Comics
- El Goonish Shive
- Extra Fabulous Comics
- Extra Ordinary Comics
- Real Life Comics
- Swords

VyseTV contacts the providers directly when you browse a catalog, search for a title, or read an issue. The repository contains extension code and a manifest. Availability can vary by site and network.

## Local launcher with Amazing Spider-Man #1000–#1006

To use the same pack with the ASM shelf included, run `start-local.cmd` on Windows or `python asm-legacy/serve.py --bundle .` from this folder. The launcher requires Python 3.9 or later. Install `http://127.0.0.1:8774/manifest.json` on the computer running the launcher and keep it open while reading.

The launcher reads the GetComics ZIP index and requests the bytes for each page as you open it. To use it from another device on your home network, pass `--host 0.0.0.0 --public-host YOUR_PC_LAN_IP` and install the URL the launcher prints.

## License

GPL-3.0. See [LICENSE](LICENSE).
