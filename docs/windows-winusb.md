# Windows service USB setup

Version 0.2.15 includes **Install WinUSB** on the Camera tab and in driver help.
Connect one awake GM1, GM1S or GM5 in service mode, click the button and approve
the separate Windows administrator prompt. The main updater stays unelevated.
Reconnect after installation and click **Read camera**. The owner confirmed successful WinUSB setup and the Windows GM1S UPD
workflow on November 29. New automated tests were skipped at the owner's request.

The approach comes from
[LumiMod/Lumix_Tool](https://github.com/LumiMod/Lumix_Tool/tree/aeb7598b465e30aab913601963938fd6a36bd2cb/app/driver),
credited in [CREDITS.md](../CREDITS.md). Our independently implemented helper
checks exactly one present non-composite `04DA:2370` service device and its
reported GM model, generates a locally signed INF/catalog using Windows'
existing WinUSB driver, and installs it through PnPUtil. If Windows keeps a
higher-ranked driver, the helper uses
[UpdateDriverForPlugAndPlayDevicesW](https://learn.microsoft.com/en-us/windows/win32/api/newdev/nf-newdev-updatedriverforplugandplaydevicesw)
to bind that hardware ID. Success requires an active WinUSB service, no PnP
problem and a registered device-interface GUID; adding a package alone is
not reported as success.

The helper removes its temporary signing key and keeps the public certificate
needed for the installed catalog. A failed package stage removes its new
trust. It sends no camera memory command and writes no SD card. Windows policy
can reject installation; the app reports the failing stage and Windows output.

## Manual alternative

The Camera tab also has **Windows USB driver setup…**, with installation steps,
the official download page and a launcher for a separately downloaded Zadig.
The main updater runs without administrator permissions. Only the external
driver installer requests elevation; the updater never installs a driver in
the background. The automatic button above needs no Zadig download.

1. Connect one awake GM1, GM1S or GM5 in service mode.
2. Download Zadig from its [official site](https://zadig.akeo.ie/).
3. Use **Open downloaded Zadig…** in the app, or start Zadig manually. Allow
   its Windows administrator prompt.
4. In Zadig, select **Options → List All Devices**. Select the camera service
   entry and check **USB ID 04DA:2370**.
5. Select **WinUSB**, then **Install Driver** or **Replace Driver** for that
   camera entry.
6. Close Zadig, reconnect the awake camera in service mode, and use **Read
   camera** in the updater.

The built-in launcher recognizes the pinned official Zadig 2.9 executable
(SHA-256 `4ecaa95df3da3621486a043aef8b3050b8bafe7c901402871e816229ef82039b`).
Other versions can be installed manually using the same steps. Zadig is not
bundled with the updater. Its official executable is signed by Akeo Consulting;
the project’s retained Windows signature check accepted that exact download.
See the [official Zadig guide](https://github.com/pbatard/libwdi/wiki/Zadig)
for device selection and installation details.

If WinUSB is already installed, close other camera applications and reconnect
the awake service camera. The new app explains driver setup on the matching
Windows USB-open/driver failure instead of suggesting that the whole updater
must run as administrator.
