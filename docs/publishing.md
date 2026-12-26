# Making a release

Kodi reads `zips/addons.xml` and downloads the ZIP it names. Both are built by
`tools/build.py`; nothing in `zips/` is edited by hand.

## A new version of an add-on

1. Change the source in `addons/<id>/` and raise the version in its `addon.xml`.
2. Build and check:

   ```bash
   python3 tools/build.py <id>
   python3 tools/build.py --check
   ```

3. Commit the source together with `zips/` and the `addons*.xml` files, then push.

The build tool refuses to pack a version again that is already published with other contents.
It keeps the newest two versions of every add-on; older ones are in the git history.
Tests stay in the source folder and are left out of the package.

## Add-ons with their own repository

ParkStream is developed in
[plugin.video.parkstream](https://github.com/Kodi-Allen/plugin.video.parkstream). Put its finished
ZIP into `zips/plugin.video.parkstream/`, delete the oldest one and run `python3 tools/build.py`.

## Skins

Their packages are larger than GitHub allows in a repository, so they are assets of a GitHub
Release. Kodi builds the address from the add-on id, therefore the **release tag must be the
add-on id** and the file `<id>-<version>.zip`:

1. Upload the ZIP to the existing release `skin.aeon.tajo` or `skin.aeon.tajo.tweaked`.
2. Replace `zips/<id>/addon.xml` with the one from the package.
3. Run `python3 tools/build.py`, commit and push.

## Feeds

| File | Read by |
|---|---|
| `zips/addons.xml`, `zips/addons-releases.xml` | repository add-on 1.1.0 and later |
| `addons.xml`, `addons-releases.xml` | repository add-on 1.0.x, until it has updated itself |

Kodi reports an error for the whole repository when one feed is missing, so all of them stay.
