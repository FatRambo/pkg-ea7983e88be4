# Launcher dependency feed

This local repository builds the runtime components that the launcher can retrieve independently. A launcher release carries the trusted package index. A component update requires reviewing its pins and shipping the corresponding index with a launcher update.

## Build a feed

Use Python 3.11 or later. Run these commands from the repository root.

```powershell
python feed.py build --out dist --bundle
python feed.py check dist
python -m unittest discover -s tests -v
```

The output includes content-addressed SDL and AMD FidelityFX ZIPs, `dependency-packages.json`, the publisher pin catalog and a combined `dependencies-offline.zip`. The builder checks every source member, retains existing verified packages, and replaces individual output files atomically. Extract the combined ZIP before using it as a flat feed.

Copy the exact `dist/dependency-packages.json` into the release's `runtime` directory next to `provision.json` before sealing the launcher. For a local test, set `HARBOR_DEPENDENCY_FEED` to the absolute extracted directory. An HTTPS release-download directory that serves each named asset directly can use the same layout. The launcher checks each mirrored ZIP against the index it shipped and checks the extracted files against its component pins. Existing verified component files can be reused.

Independently test one downloadable asset against a trusted local copy of the index:

```powershell
python feed.py fetch sdl dist sample-cache --trusted dist/dependency-packages.json
```

## Review or update components

The checked-in `dependency-pins.json` records the VODKA and LARP versions, archive URLs where available, original member paths, install paths and member SHA-256s. Regenerate it from the matching launcher revision and its exact provision manifest:

```powershell
python tools/sync_pins.py ../NigLauncherVI-source ../NigLauncherVI-source/artifacts/runtime-3.0.0-v063/provision.json dependency-pins.json
```

Check the diff and the applicable upstream terms for the particular binary version. Refresh `sources/<id>` with the reviewed publisher components and their required notices, verify source hashes, build, and update the launcher's trusted index. For a different AMD release, review `ThirdPartyNotices.md` and update its extra pin in `feed.py`. The launcher catalog is authoritative for install-relative paths and runtime file hashes.

| Component | Acquisition |
| --- | --- |
| SDL | Mirrored with its original license. [SDL license](https://github.com/libsdl-org/SDL/blob/release-3.4.20/LICENSE.txt) |
| AMD FidelityFX | Mirrored with its license and third-party notices. [FidelityFX license](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/7539ae8b6568ad29ed78a753404351daf3b5cca7/Kits/FidelityFX/docs/license.md) |
| DirectX Agility, NVIDIA DLSS, DLSS Ray Reconstruction, DLSS INT8, Intel XeSS, NVIDIA Streamline, VODKA MFG and XeMFG | The launcher uses its pinned publisher sources or supported local import. The catalog describes their inputs so operators can audit exact versions. |

## Windows prerequisites

The separate `windows-prerequisites.json` records publisher URLs, lengths and SHA-256s for the two reviewed Microsoft x64 installers. The Microsoft WebView2 Evergreen Standalone Installer can also be staged as a flat EXE from an operator-supplied directory:

```powershell
python feed.py build --out dist --windows C:\path\to\reviewed-installers --bundle
```

The builder checks the supplied WebView2 installer against the pin. The launcher installs prerequisites separately from GPU packages. The Visual C++ redistributable uses Microsoft's publisher download. Refresh the signed installers and hash pins when Microsoft updates the binaries behind those URLs. [WebView2 distribution guide](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution)
