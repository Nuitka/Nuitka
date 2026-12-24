#!/usr/bin/env python3
#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Check all pinned external tool checksums without modifying the registry."""

import sys
from functools import lru_cache
from urllib.parse import quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from nuitka.utils.Download import getToolDownloadHashesFilename
from nuitka.utils.Hashing import HashSHA256
from nuitka.utils.Json import loadJsonFromContents, loadJsonFromFilename


class HttpsOnlyRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("Non-HTTPS redirect: %s" % newurl)

        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _openUrl(url):
    if urlsplit(url).scheme != "https":
        raise ValueError("Only HTTPS URLs are allowed")

    return build_opener(HttpsOnlyRedirectHandler()).open(
        Request(url, headers={"User-Agent": "Nuitka tool checksum maintenance"}),
        timeout=30,
    )


@lru_cache(maxsize=None)
def _loadJson(url):
    with _openUrl(url) as response:
        return loadJsonFromContents(response.read())


def _getReleaseAssets(release, asset_name, url):
    for asset in release["assets"]:
        if asset["name"] == asset_name or asset.get("browser_download_url") == url:
            return asset

    page = 1

    while True:
        assets = _loadJson("%s?per_page=100&page=%d" % (release["assets_url"], page))

        for asset in assets:
            if asset["name"] == asset_name or asset.get("browser_download_url") == url:
                return asset

        if len(assets) < 100:
            raise ValueError("No release asset '%s' found at '%s'" % (asset_name, url))

        page += 1


def getUpstreamDigest(url):
    parsed = urlsplit(url)

    if parsed.scheme != "https":
        raise ValueError("Only HTTPS URLs are allowed")

    if parsed.netloc == "github.com":
        parts = parsed.path.split("/", 5)

        if len(parts) == 6 and parts[3:5] == ["releases", "download"]:
            tag, asset_name = parts[5].rsplit("/", 1)
            asset_name = unquote(asset_name)

            endpoint = "https://api.github.com/repos/%s/%s/releases/tags/%s" % (
                parts[1],
                parts[2],
                quote(unquote(tag), safe=""),
            )

            asset = _getReleaseAssets(_loadJson(endpoint), asset_name, url)
            digest = asset.get("digest")

            if digest and digest.startswith("sha256:"):
                digest = digest[7:].lower()
                if len(digest) != 64 or not all(
                    c in "0123456789abcdef" for c in digest
                ):
                    raise ValueError("Invalid upstream SHA256 digest for '%s'" % url)

                return digest

    return None


def getDownloadedDigest(url):
    digest = HashSHA256()
    copied_size = 0

    with _openUrl(url) as response:
        total_size = response.headers.get("Content-Length")

        while True:
            chunk = response.read(1024 * 1024)

            if not chunk:
                break

            digest.updateFromBytes(chunk)
            copied_size += len(chunk)

    if not copied_size or (total_size is not None and copied_size != int(total_size)):
        raise IOError("Incomplete tool download from '%s'" % url)

    return digest.asHexDigest()


def main():
    pins = loadJsonFromFilename(getToolDownloadHashesFilename())

    failed = False

    for url, expected in sorted(pins.items()):
        try:
            actual = getUpstreamDigest(url) or getDownloadedDigest(url)
        except Exception as e:  # pylint: disable=broad-exception-caught
            print("FAILED %s: %s" % (url, e), file=sys.stderr)
            failed = True
            continue

        if actual != expected:
            print(
                "CHANGED %s: expected %s, got %s" % (url, expected, actual),
                file=sys.stderr,
            )
            failed = True
        else:
            print("OK %s" % url)

    return int(failed)


if __name__ == "__main__":
    sys.exit(main())

#     Part of "Nuitka", an optimizing Python compiler that is compatible and
#     integrates with CPython, but also works on its own.
#
#     Licensed under the GNU Affero General Public License, Version 3 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#        https://www.gnu.org/licenses/agpl-3.0.txt
#
#     See also: "Nuitka Runtime Library Exception, Version 1.0" in file
#     "LICENSE-RUNTIME.txt" for additional permissions granted under Section 7.
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
