#!/usr/bin/env python3
"""
Put the `/_private/` block of `deploy/nginx-xpredict.conf` into the live site's file.

The live file cannot simply be copied over: certbot has written the certificate lines into it. This
adds the one block, before `location /media/`, and changes nothing else. A copy of the file as it
was is kept beside it. Run again, it does nothing.

    sudo python3 /srv/xpredict/deploy/add-private-files-to-nginx.py
    sudo nginx -t && sudo systemctl reload nginx
"""

import pathlib
import re
import shutil
import sys

SOURCE = pathlib.Path(__file__).with_name("nginx-xpredict.conf")
LIVE = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/etc/nginx/sites-available/xpredict")
BLOCK = re.compile(r"(?:^    #[^\n]*\n)+^    location /_private/ \{\n.*?^    \}\n", re.M | re.S)
MEDIA = re.compile(r"(?:^[ \t]*#[^\n]*\n)*^[ \t]*location (?:\^~ )?/media/ \{", re.M)

live = LIVE.read_text(encoding="utf-8")
if "location /_private/" in live:
    sys.exit(print(f"{LIVE} already has it. Nothing changed."))
block, places = BLOCK.search(SOURCE.read_text(encoding="utf-8")), list(MEDIA.finditer(live))
if block is None or len(places) != 1:
    sys.exit(f"Nothing changed: expected one `location /media/` in {LIVE}, found {len(places)}.")
# Beside sites-available, never in sites-enabled, where Nginx would read it too.
kept = LIVE.with_name(LIVE.name + ".before-private-files")
shutil.copy2(LIVE, kept)
at = places[0].start()
LIVE.write_text(live[:at] + block.group(0) + "\n" + live[at:], encoding="utf-8")
print(f"Added to {LIVE}. The file as it was: {kept}")
