# Install the Lidar boot chain

Download **echo-plus-2-bootchain-v0.2.1.zip** from [the release page](https://github.com/davidwatters/echo-plus-2-unlock/releases/tag/v0.2.1) and extract it. Don't use the automatic “Source code” download.

This installs the RAM-map-fixed Kaeru, the paired Koboreru TEE1 loader, and the 2019 preloader when needed. It does not set up the rest of the Echo.

## Windows

You need 64-bit Windows and:

1. [Python for Windows](https://www.python.org/downloads/windows/) — choose the **64-bit Python 3.14 installer** and enable “Add Python to PATH.” Not 32-bit or ARM64.
2. [UsbDk 1.0.22, 64-bit](https://github.com/daynix/UsbDk/releases/download/v1.00-22/UsbDk_1.0.22_x64.msi) — install it and restart Windows if requested.
3. [Android Platform-Tools](https://developer.android.com/tools/releases/platform-tools) — download the Windows ZIP. Extract it so `C:\platform-tools\fastboot.exe` exists. You don't need Android Studio.

Extract our ZIP somewhere writable. These examples use `C:\echo-plus-2-unlock` for its inner folder. Open PowerShell there:

```powershell
cd C:\echo-plus-2-unlock
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-windows.txt
.\.venv\Scripts\python.exe tools/install_lidar_bootchain.py
```

The last command only checks the included files. It should finish with `OFFLINE VALIDATION PASSED`.

Start the installer:

```powershell
.\.venv\Scripts\python.exe tools/install_lidar_bootchain.py --mode install
```

Connect **only the intended Lidar** in BROM using your established hardware entry method. The expected USB device is `0e8d:0003`. The script cannot put a normally running Echo into BROM. If you used a temporary short, remove it when prompted, then press Enter. Don't leave the short attached while flashing.

If it stays at “Waiting for device,” check that Windows sees the BROM device, your cable carries data, and UsbDk is installed. BROM is a different USB mode from fastboot. Don't replace unrelated USB drivers or disable Windows security to make it work.

## Linux

Use a native Linux host with direct USB access. These commands are for Debian/Ubuntu; other distributions need equivalent packages. WSL/VM USB forwarding is not covered here.

```bash
sudo apt update
sudo apt install python3 python3-venv libusb-1.0-0 fastboot unzip
```

Extract the release ZIP, open a terminal in its inner folder, then:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-linux.txt
.venv/bin/python tools/install_lidar_bootchain.py
```

It should finish with `OFFLINE VALIDATION PASSED`. Before connecting BROM, check whether ModemManager is running:

```bash
systemctl is-active ModemManager
```

If it says `active`, temporarily stop it so it doesn't grab the USB device:

```bash
sudo systemctl stop ModemManager
```

Now run the installer with USB permissions:

```bash
sudo .venv/bin/python tools/install_lidar_bootchain.py --mode install
```

Connect only the intended Lidar in BROM using your established hardware entry method. `lsusb -d 0e8d:0003` can check whether it is present. If you used a temporary short, remove it at the script's prompt, then press Enter.

After the whole session, restart ModemManager **only if you stopped it earlier**:

```bash
sudo systemctl start ModemManager
```

## What happens next?

The script checks GPT and reads BOOT0. It recognizes the exact saved 2019 image and two reviewed 2023 images (June and November). If 2019 is already installed, unchanged BOOT0 sectors are skipped.

It saves full BOOT0 (4 MiB), `expdb` (10 MiB), and `tee1` (5 MiB) backups under a new `backups/lidar-...` folder. **Keep that folder.** These backups belong to this Echo; don't replace them with another Echo's backup.

For an unknown BOOT0, it warns you and asks you to type:

```text
APPROVE UNKNOWN BOOT0 <the full hash shown by the script>
```

Use the actual hash, without angle brackets. This approves only that backed-up image for this run. It does not add it to a permanent allowlist. Continuing replaces the full 4 MiB BOOT0 with the 2019 reference and may make the Echo fail to boot. If you're unsure, cancel. Invalid headers, wrong layouts, and damaged payloads cannot be overridden.

Then, for every install, it asks:

```text
INSTALL LIDAR BOOTCHAIN
```

Anything else cancels without writing eMMC. It writes Kaeru into `expdb`, the compact loader into `tee1`, then BOOT0. It verifies each changed sector and rereads each complete target. Only the loader's prefix of `tee1` is replaced, not the whole partition. No MISC flag, BOOT1, RPMB, LK, or operating-system partition is written.

Wait for `ALL THREE TARGETS VERIFIED`. The script does **not** reboot the Echo. `SUCCESS.json` means storage readback passed; the fastboot checks below prove the next stage actually runs.

## Check fastboot

Remove any temporary short before normal power-up. Enter fastboot using the method established for your Lidar. This kit does not change the boot-mode flag or provide a universal button sequence.

On Windows:

```powershell
C:\platform-tools\fastboot.exe devices
C:\platform-tools\fastboot.exe getvar unlock_status
C:\platform-tools\fastboot.exe oem kaeru-version
```

On Linux:

```bash
sudo fastboot devices
sudo fastboot getvar unlock_status
sudo fastboot oem kaeru-version
```

You should see a serial number followed by `fastboot`, then:

```text
unlock_status: true
(bootloader) kaeru v2.0.0-g8d24a1a-dirty
```

Fastboot often prints replies to stderr; that alone isn't a failure. These checks don't erase anything. Don't run `fastboot flashing unlock` or erase partitions just to test it.

If Windows sees fastboot but the command finds nothing, check Device Manager for a working fastboot/Android Bootloader Interface driver. UsbDk is for BROM; installing it doesn't guarantee the separate fastboot driver is set up.

### Windows: Zadig, only if fastboot isn't detected

Skip this if `fastboot devices` already lists your Echo. Zadig is **not required for the UsbDk BROM setup above**.

1. Download [Zadig from its official site](https://zadig.akeo.ie/) and run it as administrator.
2. Keep the Echo in **fastboot**, not BROM. Disconnect other unnecessary USB devices.
3. Open **Options → List All Devices**. Leave **Ignore Hubs or Composite Parents** enabled.
4. Select the Echo's fastboot interface. To identify it, watch which entry disappears when you unplug the Echo and returns when you reconnect it in fastboot. Match its USB ID to **Device Manager → Properties → Details → Hardware Ids**. Don't guess from the name alone.
5. Choose **WinUSB** on the right, then click **Install Driver** or **Replace Driver**. Wait for it to finish.
6. Close Zadig and retry:

```powershell
C:\platform-tools\fastboot.exe devices
C:\platform-tools\fastboot.exe getvar unlock_status
C:\platform-tools\fastboot.exe oem kaeru-version
```

Don't select MediaTek BROM `0e8d:0003`, a USB hub, a composite parent, or your keyboard/mouse. If you can't identify the fastboot interface confidently, stop. These are generic Windows driver steps, not a fresh hardware test on this release. [Zadig's own guide](https://github.com/pbatard/libwdi/wiki/Zadig) explains driver selection.

## If something fails

If a write or readback fails, don't immediately unplug or reboot. Keep BROM access and the backup folder. There is no automatic rollback, and a partial install may need those exact backups restored with recovery tooling.

For a backup-only session, use `--mode check` instead of `--mode install`. It loads temporary code into RAM but writes no eMMC data. Each run makes a fresh backup folder; the script won't overwrite an old one. The full backups are intentional, even though only some sectors change.

## Check the kit without a device

```text
python tools/install_lidar_bootchain.py
python tools/test_install_lidar_bootchain.py
```

On Linux use `python3`, or the Python in your virtual environment. Neither command above accesses USB.
