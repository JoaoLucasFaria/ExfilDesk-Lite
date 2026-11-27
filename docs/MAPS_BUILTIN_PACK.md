# Built-in Maps package

The Windows build can include a maintainer-supplied map pack. Only use files
with permission for redistribution in ExfilDesk. Keep the pack outside the
repository and record the authorization with the release materials.

Set `EXFILDESK_BUILTIN_MAPS` to the absolute path of the reviewed pack root
when invoking `python -m tools.build_windows_internal` for an authorized build.
An unset variable produces a build without built-in maps. The Windows
packager includes the manifest and its referenced images and license documents
in `_internal/app/resources/builtin_maps/` within the ZIP. Unlisted files are
excluded.

## Manifest

Create a UTF-8 `manifest.json` in the pack root. Use catalog location names
and edition IDs from `app/models/maps_catalog.py`. Each ID must be unique and
stable across releases. Set `default` to true for at most one image per
location. With no explicit default, the app selects the first catalog edition
with an available image. The paths are relative to the pack root and use
forward slashes. Each image needs its own attribution and a bundled license
document. Entries may share a document when their terms match.

```json
{
  "version": 1,
  "maps": [
    {
      "id": "customs-overview",
      "location": "Customs",
      "edition_id": "customs",
      "title": "Overview",
      "image": "images/customs.png",
      "author": "Example author",
      "source_url": "https://example.test/maps/customs",
      "license_name": "Example license",
      "license_url": "https://example.test/license",
      "license_file": "licenses/customs.txt",
      "default": true
    }
  ]
}
```

Replace all example attribution and URLs with the approved values. Supply
PNG, JPEG or WebP assets and UTF-8 TXT or Markdown license documents. Record
any attribution details or conditions required by the grant in the bundled
license document.

The desktop app reads assets directly from the packaged resource directory
and can display them offline. Personal imports still use the per-user profile
and can coexist with images from the pack. **Open Source** for a built-in
image opens the original page named in its manifest entry.
