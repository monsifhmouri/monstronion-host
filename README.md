<p align="center">
  <img src="pc.png" alt="logo" width="600">
</p>

 **[Explore MONSTRONION HOST — Official Website & Usage Guide](https://monsifhmouri.github.io/monstronion-host/)**
# MONSTRONION HOST

[![Telegram](https://img.shields.io/badge/Telegram-Contact-blue?style=flat-square&logo=telegram)](http://t.me/monstr_m1nd)
[![Instagram](https://img.shields.io/badge/Instagram-Follow-purple?style=flat-square&logo=instagram)](https://www.instagram.com/httpx.mrmonsif/)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Connect-0A66C2?style=flat-square&logo=linkedin)](https://www.linkedin.com/in/monsifhmouri/)
![License](https://img.shields.io/badge/license-MIT-green?style=flat-square)
![Python](https://img.shields.io/badge/python-3.8%2B-blue?style=flat-square)

**Publish a website as a Tor onion service from your Linux terminal, in one command.**
Put your files in a folder, run one command, get a `.onion` address. No config files, no pip packages, no root needed to run it.

## Features

- **One-command hosting**: `monstronion new blog --from ./my-site` then `monstronion start blog`
- **Auto-setup**: detects a missing Tor and installs it for you (apt, dnf, yum, pacman, apk, zypper)
- **Interactive control panel**: run `monstronion` with no arguments for a menu
- **Isolated sites**: every site gets its own Tor instance, its own keys and its own local web server
- **Timed or permanent**: `start blog --for 2h` auto-stops, or `enable blog` keeps it running 24/7 across reboots (systemd)
- **Start/stop any time**, from a local terminal or over SSH on a VPS
- **Key management**: backup and restore your onion address, or rotate to a brand-new one
- **Hardened web server**: bound to `127.0.0.1` only, no directory listings, no server fingerprint, security headers, no access logs
- **Zero dependencies**: pure Python standard library

## Install

```bash
git clone https://github.com/monsifhmouri/monstronion-host.git
cd monstronion-host
bash install.sh
```

Requires Python 3.8+ and Linux. Tor is installed on demand.

## Usage

```bash
monstronion                       # interactive control panel
monstronion new blog --from ./site   # create a site from a folder (omit --from for a starter page)
monstronion start blog            # go live, prints your .onion address
monstronion start blog --for 90m  # go live for 90 minutes, then stop automatically
monstronion list                  # all sites, state, time left, address
monstronion url blog              # print the address
monstronion stop blog
monstronion enable blog           # 24/7 + start on boot (systemd user service)
monstronion disable blog
monstronion backup blog -o keys.tar.gz
monstronion restore blog keys.tar.gz
monstronion rotate blog           # destroy keys, get a new address
monstronion logs blog
monstronion doctor                # check / install requirements
```

On a VPS, allow user services to run after you log out:

```bash
sudo loginctl enable-linger $USER
```

## Where things live

```
~/.monstronion/sites/<name>/
  www/        your website files
  hs/         onion keys + hostname (keep private!)
  torrc       generated Tor config
  tor.log     Tor log
```

Set `MONSTRONION_HOME` to use a different location.

## Security notes

- Your `hs/` folder **is** your onion identity. Whoever has it can impersonate you. Back it up safely.
- Static sites only. Do not put secrets inside your web root.
- Tor hides your server's IP from visitors, but your own content, metadata and mistakes can still identify you.
- Use this tool lawfully and responsibly.

## License

MIT, Copyright (c) 2026 Monsif Hmouri
