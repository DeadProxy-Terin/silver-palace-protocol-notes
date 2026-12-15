# Silver Palace (Global v1.0.1.x) — Linux Compatibility, UE5.4 Polaris (`Wave64`) Analysis & Runtime Notes

Technical documentation and troubleshooting log for running **Silver Palace** (`UE 5.4.1`, DX12) on **Arch Linux** with legacy **AMD Polaris (`RX 580`, Wave64-only)** and **Intel Haswell (`i7-4790`)** hardware.

Covers standalone launcher failures, `ntfs3` prefix constraints, `dwproton` vs `Proton-CachyOS` shader behavior, `PipelineStateCache.cpp:858` fatal crashes, Flatpak `MangoHud` + `steamrt4` isolation quirks, and `amdgpu` SMU lockup diagnostics under `LACT`.

---

![Silver Palace Performance Report](images/SilverPalaceClient-Win64-Shipping_2026-12-15_13-07-47_report_1.png)

![Silver Palace Performance Report_2](images/SilverPalaceClient-Win64-Shipping_2026-12-15_13-46-33_report_2.png)

---

## 1. Test Environment & Hardware Baseline

- **OS / Kernel:** Arch Linux x86_64 (`Linux 7.3.8-arch1-1`)
- **Compositor / Shell:** `Hyprland 0.57.2` (Wayland + XWayland), `zsh 5.9.2`
- **CPU:** Intel Core i7-4790 (4C/8T Haswell-DT, Gigabyte `GA-H81M-H`, package power capped/throttled to `~28–30 W` sustained)
- **RAM / Swap:** 16 GB DDR3-1600 (`15.54 GiB` usable) + `4 GiB zram0`
- **Storage:** `WD Blue SA510 500GB` SATA SSD (`sda2` `/` on `ext4`; `sda7` `/mnt/data_ntfs` on `ntfs3` with `uid=1000,gid=1000,dmask=0022,fmask=0133,windows_names`)
- **GPU:** Sapphire NITRO+ Radeon RX 580 8GB (`1002:67DF`, Subsystem `1DA2:E366`, Polaris 10 / `36 CUs`, `8192 MiB GDDR5`, `BAR=256M`)
  - **Host Vulkan:** Mesa RADV `26.3.1` (`Vulkan 1.4.363`)
  - **Flatpak Runtime Vulkan:** Mesa RADV `26.2.8` (`org.freedesktop.Platform/x86_64/26.08`)
  - *(Note: On Polaris 10 `1002:67DF`, Mesa `26.2.8` / DXVK reports `Radeon (TM) RX 480 Graphics` while `amdgpu` / host Mesa `26.3.1` reports `AMD Radeon RX 580 Series`. Hardware silicon is known-good for `1500/2250 MHz` short 3DMark runs on Windows, tested here under underclocked/power-capped LACT profiles for daily thermals).*
- **Display:** `1366×768 @ 60 Hz` (`HDMI-A-2`)
- **Launchers / Runners Tested:**
  - `Heroic Games Launcher` (`/usr/bin/heroic`) + `Proton-CachyOS-latest`
  - `Nadare` (`io.github.frostlinuxdev.Nadare`, `v0.1.0b37`, Flatpak `--user`) using `umu-launcher 1.4.4` + `steamrt4` + `dwproton-11.0-17` / `Proton-CachyOS-latest` (`cachyos-11.0-20261015-slr`)

---

## 2. Installer & Storage Findings (`Official Launcher` vs `Nadare` on `ntfs3`)

### A. Official Standalone Launcher (`1.2.8.2345`) Extraction Failure (`Error -5`)
1. **Wine `Z:\` Space Misreporting:**
   - The official launcher checks for `>= 115 GB` free space before downloading/unpacking the `~41.66 GB` package. Because Wine maps `Z:\` to `/` (`ext4`, `~37 GiB` free), an explicit **`D:` -> `/mnt/data_ntfs`** drive mapping in `winecfg` was required for the installer to see `146.83 GB` available.
2. **Unpacking Abort at `100% Verifying` (`Error -5`):**
   - After `7z.exe` finished extracting at `~164 MiB/s` read / `~208 MiB/s` write, the launcher stalled at `100 Verifying` and failed with:
     `An error occurred during the installation.(-5)`
   - Launcher logs under `AppData/Roaming/SilverPalaceLauncherGlobal/Logs/MainApp/*.log` are encrypted/obfuscated.
   - Inspecting the target directory (`42 GiB`) revealed `41 GiB` of extracted `.pak`/`.ucas` assets under `SilverPalace/Saved/PersistentDownloadDir/Paks/` (`BaseSpecial-1.0.0.1`, `Normal-1.0.0.1`, `DLC-1.0.0.1`) and `605 MiB` in `Engine/`, **while `SilverPalaceClient.exe` and `SilverPalaceClient-Win64-Shipping.exe` were completely absent** (only `VC_redist.x64.exe`, `ACE-Service64.exe`, and `ACE-Setup64.exe` existed).
   - Because `Current game version` remained unset, restarting the launcher restarted a fresh `44.10 GB` (`_1.0.1.0`) download from `0%`.

### B. Resolution via `Nadare v0.1.0b37` + `ntfs3` Prefix Symlink + Asset Recovery
1. **`ntfs3` (`windows_names`) Prefix Failure:**
   - Placing a Nadare library directly on `/mnt/data_ntfs/games` caused Proton prefix creation to fail:
     ```text
     OSError: [Errno 22] Invalid argument: '../drive_c' -> '/mnt/data_ntfs/games/Nadare/Silver Palace/prefix/pfx//dosdevices/c:'
     ```
   - **Cause:** Mounting `ntfs3` with `windows_names` forbids `:` in filenames (`dosdevices/c:`), and omitting `nocase` enforces case-sensitivity (`Games` vs `games`).
   - **Fix:** Keep `install/` on NTFS while symlinking `prefix` to `ext4` inside `~/Games` (already permitted in Nadare's Flatpak manifest via `~/Games:create`):
     ```zsh
     mkdir -p "$HOME/Games/nadare-prefixes/silverpalace"
     rm -rf "/mnt/data_ntfs/games/Nadare/Silver Palace/prefix"
     ln -s "$HOME/Games/nadare-prefixes/silverpalace" "/mnt/data_ntfs/games/Nadare/Silver Palace/prefix"
     ```
2. **Recovering 28 GiB of Previously Extracted Assets:**
   - Moving `SilverPalace/` (`41 GiB`) and `Installer/` (`25 MiB`) from the aborted official installation into `/mnt/data_ntfs/games/Nadare/Silver Palace/install/` triggered Nadare's per-file manifest check:
     ```text
     Checking the files already on disk: 2,016 of 2,016
     download: 105 MiB / 14 GiB
     ```
   - Nadare skipped `~28 GiB` of matching `.pak`/`.ucas` assets and fetched only the missing `14 GiB` (`1.0.1.0` delta files, `Engine/`, and `SilverPalaceClient*.exe`), bypassing `7z.exe` entirely.
   - *(Quirk after in-game hotfixes `1.0.1.1` -> `1.0.1.5`: Nadare warns `75 game files are missing (Audio-1.0.0.20-English-001/...)` on launch because the in-game updater replaces/removes files relative to the `1.0.1.0` manifest. Do **not** run Nadare's `Repair files`, as it may revert hotpatched assets).*

---

## 3. Graphics Pipeline Analysis: `vkCreateComputePipelines`, `WaveSize`, & `PipelineStateCache.cpp:858`

### A. Runner Comparison (`dwproton-11.0-17` vs `Proton-CachyOS-latest`)

| Runner | Behavior | Root Cause / Notes |
| :--- | :--- | :--- |
| **`dwproton-11.0-17`** (Nadare default) | Immediate crash at client start (`06e0:err:vulkan:vkCreateComputePipelines Exception 0xc0000005 in Unix call.`) | `vkd3d-proton` / Vulkan compute pipeline creation segfaults on Polaris `1002:67df` before shader compilation. `RADV_DEBUG=noaco`, `VKD3D_CONFIG=no_upload_hvv`, and RT extension disables did not bypass it. |
| **`Proton-CachyOS-latest`** (`cachyos-11.0-20261015-slr`) | Boots cleanly, compiles shaders (`1.0.1.1` / `1.0.1.5`), playable in open world | Gracefully logs and rejects unsupported Wave32 meta calls instead of segfaulting on `vkCreateComputePipelines`. *(Must be copied into `~/.var/app/io.github.frostlinuxdev.Nadare/data/nadare/runners/` rather than symlinked to `~/.config/heroic`, which is outside Flatpak sandbox access).* |

### B. Quest-Specific UE5.4 Fatal Error (`PipelineStateCache.cpp:858`)
During normal gameplay under `Proton-CachyOS-latest` (`SecondsSinceStart: 1703`, ~28 minutes), entering a specific quest triggered a fatal Unreal Engine 5.4 (`5.4.1-0+UE5`) assertion in `Saved/Crashes/UECC-.../CrashContext.runtime-xml`:

```xml
<ErrorMessage>Fatal error: [File:E:\PC_1.0_official_Weekly_Global_Game\Engine\Engine\Source\Runtime\RHI\Private\PipelineStateCache.cpp] [Line: 858]
Shader compilation failures are Fatal.
</ErrorMessage>
<RHI.RHIName>D3D12</RHI.RHIName>
<RHI.FeatureLevel>SM6</RHI.FeatureLevel>
<RHI.DeviceId>67DF</RHI.DeviceId>
```

Cross-referencing with `vkd3d-proton` debug logs (`VKD3D_DEBUG=info`) right before crashes pinpointed the exact cause:
```text
err:vkd3d-proton:d3d12_pipeline_state_init_compute: Required WaveSize range [32, 32], but supported range is [64, 64].
```
- **Root Cause:** AMD Polaris (GCN4) hardware strictly supports **Wave64 (`[64, 64]`)**, whereas UE 5.4 Shader Model 6.6+ shaders requesting **`WaveSize [32, 32]`** fail PSO compilation. Because the Shipping client enforces `PipelineStateCache.cpp:858` as fatal, any single PSO failure terminates the game.
- **Note on DX11:** Passing `-dx11` is ignored (`Silver Palace: launch arguments are ignored while the publisher's launcher starts the game`); the client runs exclusively on `D3D12` (`SM6`).

### C. Working Fix & Visual Artifact Mitigation (`Black Foliage`)
1. **Fix for Fatal Crash:** Adding `VKD3D_SHADER_MODEL=6_5` forces UE5 onto the **SM 6.5** shader path, eliminating all `Required WaveSize range [32, 32]` errors and completely resolving `PipelineStateCache.cpp:858`.
   - **Tradeoff:** **FSR 3 & Frame Generation** are disabled/hidden in-game (they require SM 6.6 WaveOps), automatically falling back to **TSR** (`Super Resolution: Quality / Super High Quality`).
2. **Black Foliage Artifact under SM 6.5 + High/Very High Preset:**
   - With `Scene Quality: Very High`, `Shadow Quality: High`, and `Global Illumination Quality: High` under `VKD3D_SHADER_MODEL=6_5`, shaded tree canopies and flower patches rendered pitch-black while characters, buildings, and sky rendered normally.
   - Combining **`RADV_DEBUG=nodcc`** + **`Scene Quality: Low`** completely eliminated the black foliage artifacts while allowing high visual settings on all other sliders.

**Final Stable Environment & In-Game Settings:**
```ini
MANGOHUD=1
RADV_DEBUG=nodcc
VKD3D_CONFIG=no_upload_hvv
VKD3D_SHADER_MODEL=6_5
```
- **Graphics Preset (`1366×768`):** `Scene Quality: Low`, `Texture: High`, `Shadow: Very High`, `Global Illumination: High`, `Special Effects: Very High`, `Post-Processing: High`, `Reflection: Very High`, `Volumetric Lighting: High`, `Volumetric Fog: Off`, `Crowd Density: Very Low`, `Anti-Aliasing: TSR`, `Super Resolution: Super High Quality`, `Frame Generation: Off`.

---

## 4. Measured Performance & Thermals (RX 580 + i7-4790)

### 14-Minute MangoHud Benchmark Summary (`log_interval=100`, `8,677` samples)
From `SilverPalaceClient-Win64-Shipping_2026-12-15_12-34-04_summary.csv` & raw log rows:

| Metric | Average | Peak / Percentile | Notes |
| :--- | :--- | :--- | :--- |
| **FPS / Frametime** | **`47.2 FPS`** (`21.2 ms`) | `97%`: `74.0 FPS` / `1% Low`: `18.9` / `0.1%`: `4.4` | Open-world city & exploration (`51 FPS` live observed at `TSR Super High Quality`) |
| **GPU (`RX 580`)** | `63.0%` load / **`56.0°C`** | `100%` load / **`60°C`** | `~84–95 W`, `1366 MHz` core / `1950 MHz` mem |
| **CPU (`i7-4790`)** | `64.4%` load / **`62.0°C`** | `93.8%` load / **`68°C`** | **`28 W`** package power (RAPL), `3591 MHz` |
| **VRAM / RAM / Swap** | `4.4 GiB` / `8.7 GiB` / `1.2 GiB` | `5.3 GiB` / `9.5 GiB` / `2.6 GiB` (`zram0`) | Ran stably across an ~8-hour continuous play session |

---

## 5. Flatpak `MangoHud` + `steamrt4` + CEF Launcher Quirks

1. **Flatpak `MangoHud 26.08` Not Detected by Nadare:**
   - Although `org.freedesktop.Platform.VulkanLayer.MangoHud//26.08` was installed (`user`), Nadare's Flatpak environment defaulted to `PATH=/app/bin:/usr/bin` and `XDG_DATA_DIRS=/app/share:/usr/share:...`, missing `/usr/lib/extensions/vulkan/MangoHud/bin` and `/usr/lib/extensions/vulkan/share/vulkan/implicit_layer.d`.
   - **Fix:**
     ```zsh
     flatpak override --user \
       --env=PATH=/app/bin:/usr/bin:/usr/lib/extensions/vulkan/MangoHud/bin \
       --env=VK_ADD_IMPLICIT_LAYER_PATH=/usr/lib/extensions/vulkan/share/vulkan/implicit_layer.d \
       --filesystem=xdg-config/MangoHud:ro \
       io.github.frostlinuxdev.Nadare
     ```
2. **CEF `Launcher.exe` Crash with MangoHud Injection:**
   - When MangoHud hooked `Launcher.exe` (Chromium/CEF3), the launcher crashed after 9 seconds following `GnuTLS error`:
     ```text
     double free or corruption (!prev)
     0210:err:seh:call_seh_handlers invalid frame ...
     The launcher closed after 9 seconds
     ```
   - **Fix:** Blacklist the launcher processes in `MangoHud.conf` (`blacklist=Launcher.exe,xalia.exe`) so MangoHud only hooks `SilverPalaceClient-Win64-Shipping.exe`.
3. **`MANGOHUD_CONFIG` Comma Parsing & Sandbox Log Output:**
   - Passing `fps_metrics=avg,0.01` inside the `MANGOHUD_CONFIG` env var fails with `[overlay_params.cpp:839] Unknown option '0.01'` (comma delimiter conflict). Using `MangoHud.conf` directly (with Nadare's built-in overlay dropdown set to `Off`) avoids this.
   - Logging without `output_folder` failed silently because MangoHud attempted to write `/home/zeta/*.csv` outside Flatpak write permissions; setting `output_folder=/home/zeta/Games/mangohud-logs` uses the allowed `~/Games:create` mount.
   - CPU package wattage (`28W`) requires readable Intel RAPL sysfs nodes (`/sys/class/powercap/intel-rapl*/energy_uj`), otherwise `cpu.cpp:794` fails (`0.0W`).
   - Note: `mangoplot` rejects `log_interval=100` logs (`simulation isn't long enough for precise statistics`), requiring `log_interval=0` or custom plotting via `matplotlib`/`numpy`.

---

## 6. `amdgpu` + `LACT` Polaris Stability Diagnostics

Two separate GPU/display incidents were captured in `journalctl` and `Hyprland` crash reports:

### Incident A: Live `Lowest Clock` -> `Automatic` Switch Under 3D Load
- **Trigger:** Polaris 10 idles at `40–50 W` under Wayland `auto` due to aggressive `MCLK` ramp-up; switching `LACT` from `low` (`~31 W`) to `auto` *after* Silver Palace began rendering caused full-screen artifacts, a DRM hotplug/GPU reset (`udev: DRM device card1 changed`), and crashed `Hyprland 0.57.2` into Safe Mode:
  ```text
  ERR from aquamarine ]: [EGL] Command eglDupNativeFenceFDANDROID errored out with EGL_BAD_PARAMETER (0x12300)
  Render::GL::CHyprOpenGLImpl::begin(...) -> SIGABRT
  ```
- **Mitigation:** Always switch DPM profiles *before* launching 3D workloads (or bind LACT auto-profile switching to `Launcher.exe`).

### Incident B: `ring gfx timeout` + SMU Lockup (`response is 65535`) Under Aggressive Undervolt
- **Symptoms:** Sudden black screen (`no signal`), fans spinning, system still responsive to ACPI short power-key shutdown.
- **Kernel Log (`journalctl -b -1`):**
  ```text
  amdgpu 0000:01:00.0: ring gfx timeout, signaled seq=2523978, emitted seq=2523980
  amdgpu 0000:01:00.0:  Process GameThread pid 2468 thread dxvk-submit pid 2628
  amdgpu 0000:01:00.0: GPU reset begin!. Source: 1
  amdgpu 0000:01:00.0: SMU message 0x261 failed: response is 65535
  amdgpu: Failed to disable AVFS!
  lact_daemon::server::gpu_controller::amd: could not get temperature sensor edge from 0 sensors
  amdgpu 0000:01:00.0: [drm] *ERROR* [CRTC:85:crtc-0] flip_done timed out
  ```
- **Root Cause:** Although the card passes short `1500/2250 MHz` 3DMark runs at `1.225–1.256 V`, sustained DX12/VKD3D UE5 transient loads under the `stable underclock` profile (`SCLK P7: 1366 MHz @ 1040 mV`, `MCLK P2: 1950 MHz @ 900 mV`, `power_cap: 120W`, zero-RPM fan `< 50°C`) caused core/memory-controller undervolt instability (`VDDCI 900 mV` below `950 mV` stock) and locked the Polaris SMU (`0xFFFF`).
- **Adjusted Safe Profile (`daily gaming safe`):** `SCLK P7: 1300 MHz @ 1055 mV`, `MCLK P2: 1950 MHz @ 950 mV`, `power_cap: 125W`, `30%` fan floor at `40°C` for continuous VRM/VRAM airflow.

---

## 7. Open Technical Questions

1. **Can `VKD3D-Proton` expose Wave32-compatible fallbacks or suppress `PipelineStateCache.cpp:858` without dropping to `SM 6.5`?**
   - Losing SM 6.6 disables FSR 3 and Frame Generation in UE 5.4 even though Polaris still benefits from SM 6.5 stability.
2. **Which exact UE 5.4 shader pass causes black foliage under `VKD3D_SHADER_MODEL=6_5` when `Scene Quality > Low`?**
   - Likely tied to Nanite/Virtual Shadow Maps/Two-Sided Foliage indirect lighting shaders gated behind SM 6.6 WaveOps or DCC compression bugs on Polaris 10.
3. **Will Elementa add an official `-dx11` fallback or Wave64-safe PSO handling in future `1.0.x` patches?**
