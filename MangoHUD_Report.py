#!/usr/bin/env python3
import csv
import glob
import os
import subprocess
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from matplotlib.patches import FancyBboxPatch


def load_mangohud_csv(filepath):
    meta = {}
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        reader = csv.reader(f)
        line1 = next(reader, [])
        line2 = next(reader, [])
        if line1 and 'os' in line1[0].lower():
            meta = dict(zip(line1, line2))
            headers = next(reader, [])
        else:
            headers = line1
        rows = {h: [] for h in headers}
        for row in reader:
            if len(row) != len(headers):
                continue
            for h, val in zip(headers, row):
                try:
                    rows[h].append(float(val))
                except ValueError:
                    rows[h].append(np.nan)
    return meta, {k: np.array(v, dtype=np.float64) for k, v in rows.items()}


def smooth_series(y, target_points=400):
    n = len(y)
    if n <= target_points:
        return np.arange(n), y
    edges = np.linspace(0, n, target_points + 1, dtype=int)
    idx, vals = [], []
    for a, b in zip(edges[:-1], edges[1:]):
        if b > a:
            idx.append((a + b) // 2)
            vals.append(np.nanmean(y[a:b]))
    return np.array(idx), np.array(vals)


def safe_stat(arr, fn=np.nanmean, default=0.0):
    valid = arr[np.isfinite(arr)]
    return float(fn(valid)) if len(valid) > 0 else default


def generate_report(filepath):
    meta, d = load_mangohud_csv(filepath)
    if 'fps' not in d or len(d['fps']) < 10:
        raise ValueError("CSV file does not contain enough FPS data.")

    fps = d['fps']
    ft = d.get('frametime', 1000.0 / np.maximum(fps, 0.1))
    n = len(fps)

    if 'elapsed' in d and safe_stat(d['elapsed'], np.nanmax) > 0:
        t_sec = (d['elapsed'] - d['elapsed'][0]) / 1e9
        if safe_stat(t_sec, np.nanmax) <= 0:
            t_sec = np.cumsum(ft) / 1000.0
    else:
        t_sec = np.cumsum(ft) / 1000.0

    t_min = t_sec / 60.0
    total_min = float(t_min[-1])
    use_hours = total_min >= 120
    t_axis = (t_min / 60.0) if use_hours else t_min
    t_unit = "Hours" if use_hours else "Minutes"

    valid_fps = fps[np.isfinite(fps) & (fps > 0)]
    avg_fps = float(np.mean(valid_fps))
    p1_low = float(np.percentile(valid_fps, 1))
    p01_low = float(np.percentile(valid_fps, 0.1))
    p97_fps = float(np.percentile(valid_fps, 97))
    avg_ft = safe_stat(ft)

    n_blocks = min(20, max(5, int(np.ceil(total_min)))) if total_min >= 5 else min(10, max(2, n // 20))
    block_edges = np.linspace(0, n, n_blocks + 1, dtype=int)
    block_avg, block_1p = [], []
    for a, b in zip(block_edges[:-1], block_edges[1:]):
        seg = fps[a:b]
        seg = seg[np.isfinite(seg) & (seg > 0)]
        block_avg.append(float(np.mean(seg)) if len(seg) > 0 else 0.0)
        block_1p.append(float(np.percentile(seg, 1)) if len(seg) > 0 else 0.0)

    best_block = max(block_avg)
    low_block = min(block_avg)
    best_idx = int(np.argmax(block_avg))
    low_idx = int(np.argmin(block_avg))
    stability_pct = (low_block / best_block * 100.0) if best_block > 0 else 0.0

    gpu_temp = d.get('gpu_temp', np.array([np.nan]))
    cpu_temp = d.get('cpu_temp', np.array([np.nan]))
    gpu_pwr = d.get('gpu_power', np.array([np.nan]))
    cpu_pwr = d.get('cpu_power', np.array([np.nan]))
    gpu_load = d.get('gpu_load', np.array([np.nan]))
    cpu_load = d.get('cpu_load', np.array([np.nan]))
    vram = d.get('gpu_vram_used', np.array([np.nan]))
    ram = d.get('ram_used', np.array([np.nan]))
    swap = d.get('swap_used', np.array([np.nan]))
    gpu_clk = d.get('gpu_core_clock', np.array([np.nan]))
    mem_clk = d.get('gpu_mem_clock', np.array([np.nan]))
    cpu_clk = d.get('cpu_mhz', np.array([np.nan]))

    bg, card_bg, border_col = '#0f172a', '#1e293b', '#334155'
    txt_main, txt_sub = '#f8fafc', '#94a3b8'
    c_green, c_amber, c_red = '#22c55e', '#f59e0b', '#ef4444'
    c_blue, c_purple, c_pink = '#38bdf8', '#a78bfa', '#f472b6'

    plt.rcParams.update({
        'font.family': 'sans-serif',
        'text.color': txt_main,
        'axes.labelcolor': txt_sub,
        'xtick.color': txt_sub,
        'ytick.color': txt_sub,
    })

    fig = plt.figure(figsize=(16, 13), dpi=130, facecolor=bg)
    gs = gridspec.GridSpec(
        4, 2, height_ratios=[0.65, 1.0, 1.15, 1.15],
        hspace=0.42, wspace=0.26, left=0.055, right=0.965, top=0.90, bottom=0.05
    )

    base_name = os.path.basename(filepath)
    game_name = base_name.split('_')[0].replace('-Win64-Shipping', '')
    dur_str = (
        f"{int(total_min // 60)}h {int(total_min % 60)}m {int(t_sec[-1] % 60)}s"
        if total_min >= 60 else f"{int(total_min)}m {int(t_sec[-1] % 60)}s"
    )

    fig.text(0.055, 0.962, f"{game_name} — Performance & Stability Report", fontsize=20, fontweight='bold', color=txt_main)
    fig.text(
        0.055, 0.933,
        f"{meta.get('gpu','GPU')}  |  {meta.get('cpu','CPU')}  |  Kernel {meta.get('kernel','')}  |  Duration: {dur_str} ({n:,} samples)",
        fontsize=10.5, color=txt_sub
    )

    ax_kpi = fig.add_subplot(gs[0, :])
    ax_kpi.set_axis_off()
    ax_kpi.set_xlim(0, 1)
    ax_kpi.set_ylim(0, 1)

    stab_col = c_green if stability_pct >= 80 else (c_amber if stability_pct >= 65 else c_red)
    stab_label = "Very Stable" if stability_pct >= 80 else ("Moderately Stable" if stability_pct >= 65 else "Fluctuating")

    cards = [
        ("STABILITY (PER BLOCK)", f"{stability_pct:.1f}%", f"{stab_label}\nBest: {best_block:.1f}  |  Low: {low_block:.1f} FPS", stab_col),
        ("AVERAGE FPS", f"{avg_fps:.1f} FPS", f"1% Low: {p1_low:.1f}  |  0.1%: {p01_low:.1f}\n97%: {p97_fps:.1f}  |  FT: {avg_ft:.1f} ms", c_blue),
        ("GPU (TEMP & POWER)", f"{safe_stat(gpu_temp):.1f}°C  ({safe_stat(gpu_pwr):.0f}W)", f"Peak: {safe_stat(gpu_temp, np.nanmax):.0f}°C  |  Load: {safe_stat(gpu_load):.0f}%\nClock: {safe_stat(gpu_clk):.0f} / {safe_stat(mem_clk):.0f} MHz", c_green),
        ("CPU (TEMP & POWER)", f"{safe_stat(cpu_temp):.1f}°C  ({safe_stat(cpu_pwr):.0f}W)", f"Peak: {safe_stat(cpu_temp, np.nanmax):.0f}°C  |  Load: {safe_stat(cpu_load):.0f}%\nClock: {safe_stat(cpu_clk):.0f} MHz", c_amber),
        ("MEMORY (VRAM / RAM)", f"{safe_stat(vram):.1f} / {safe_stat(ram):.1f} GiB", f"Peak VRAM: {safe_stat(vram, np.nanmax):.1f} GiB\nPeak RAM: {safe_stat(ram, np.nanmax):.1f}  |  Swap: {safe_stat(swap, np.nanmax):.1f}", c_purple),
    ]

    w_card = 0.188
    gap = (1.0 - 5 * w_card) / 4.0
    for idx_c, (title, val, sub, col) in enumerate(cards):
        x0 = idx_c * (w_card + gap)
        rect = FancyBboxPatch((x0, 0.04), w_card, 0.90, boxstyle="round,pad=0.01,rounding_size=0.02",
                              facecolor=card_bg, edgecolor=border_col, linewidth=1.2)
        ax_kpi.add_patch(rect)
        ax_kpi.text(x0 + 0.011, 0.80, title, fontsize=8.5, fontweight='bold', color=txt_sub)
        ax_kpi.text(x0 + 0.011, 0.50, val, fontsize=15, fontweight='bold', color=col)
        ax_kpi.text(x0 + 0.011, 0.12, sub, fontsize=8.0, color=txt_sub, linespacing=1.45)

    def style_ax(ax, title, ylabel, xlabel=None):
        ax.set_facecolor(card_bg)
        for sp in ax.spines.values():
            sp.set_color(border_col)
        ax.grid(True, linestyle='--', alpha=0.22, color='#64748b')
        ax.set_title(title, loc='left', fontsize=11.5, fontweight='bold', color=txt_main, pad=8)
        ax.set_ylabel(ylabel, fontsize=9.5)
        if xlabel:
            ax.set_xlabel(xlabel, fontsize=9.5)

    ax_stress = fig.add_subplot(gs[1, :])
    x_blk = np.arange(len(block_avg))
    bar_colors = [c_green if i == best_idx else (c_red if i == low_idx else c_blue) for i in range(len(block_avg))]
    ax_stress.bar(x_blk, block_avg, width=0.58, color=bar_colors, alpha=0.82, label='Avg FPS per Block')
    ax_stress.plot(x_blk, block_1p, color=c_amber, marker='o', markersize=4.5, linewidth=2.0, label='1% Low FPS per Block')
    ax_stress.axhline(avg_fps, color=txt_sub, linestyle=':', linewidth=1.3, label=f'Session Average ({avg_fps:.1f} FPS)')
    for i, v in enumerate(block_avg):
        ax_stress.text(i, v + max(block_avg) * 0.02, f"{v:.0f}", ha='center', va='bottom', fontsize=8.5, fontweight='bold',
                       color=(c_green if i == best_idx else (c_red if i == low_idx else txt_main)))
    ax_stress.set_xticks(x_blk)
    block_dur = total_min / n_blocks
    ax_stress.set_xticklabels([f"Block {i+1}\n(~{(i+1)*block_dur:.0f}m)" for i in range(n_blocks)], fontsize=8)
    ax_stress.set_ylim(0, max(block_avg) * 1.25)
    style_ax(ax_stress, f"Stress Test Stability ({n_blocks} Time Blocks — Green: Best, Red: Lowest)", "FPS")
    ax_stress.legend(loc='upper right', frameon=True, facecolor=bg, edgecolor=border_col, fontsize=8.5, ncol=3)

    s_idx, s_fps = smooth_series(fps, 350)
    ax_fps = fig.add_subplot(gs[2, 0])
    ax_fps.plot(t_axis[s_idx], s_fps, color=c_blue, linewidth=1.7, label='FPS (Moving Average)')
    ax_fps.axhline(avg_fps, color=c_green, linestyle='--', linewidth=1.2, label=f'Avg: {avg_fps:.1f} FPS')
    ax_fps.axhline(p1_low, color=c_amber, linestyle=':', linewidth=1.3, label=f'1% Low: {p1_low:.1f} FPS')
    ax_fps.fill_between(t_axis[s_idx], s_fps, alpha=0.14, color=c_blue)
    ax_fps.set_ylim(0, max(safe_stat(s_fps, np.nanmax), avg_fps) * 1.28)
    style_ax(ax_fps, "Frame Rate Over Time", "FPS", f"Time ({t_unit})")
    ax_fps.legend(loc='upper right', frameon=True, facecolor=bg, edgecolor=border_col, fontsize=8.5)

    ax_ft = fig.add_subplot(gs[2, 1])
    _, s_ft = smooth_series(ft, 350)
    ax_ft.plot(t_axis[s_idx], s_ft, color=c_pink, linewidth=1.5, label='Frame Time (ms)')
    ax_ft.axhline(16.67, color=c_green, linestyle='--', linewidth=1.1, alpha=0.8, label='60 FPS (16.7 ms)')
    ax_ft.axhline(33.33, color=c_red, linestyle='--', linewidth=1.1, alpha=0.8, label='30 FPS (33.3 ms)')
    ax_ft.set_ylim(0, max(safe_stat(s_ft, np.nanmax), 35.0) * 1.28)
    style_ax(ax_ft, "Frame Time Stability (Flatter & Lower = Smoother)", "ms", f"Time ({t_unit})")
    ax_ft.legend(loc='upper right', frameon=True, facecolor=bg, edgecolor=border_col, fontsize=8.5)

    ax_tmp = fig.add_subplot(gs[3, 0])
    _, s_gt = smooth_series(gpu_temp, 350)
    _, s_ct = smooth_series(cpu_temp, 350)
    _, s_gp = smooth_series(gpu_pwr, 350)
    _, s_cp = smooth_series(cpu_pwr, 350)
    l1 = ax_tmp.plot(t_axis[s_idx], s_gt, color=c_green, linewidth=1.7, label=f'GPU Temp ({safe_stat(gpu_temp):.1f}°C)')
    l2 = ax_tmp.plot(t_axis[s_idx], s_ct, color=c_amber, linewidth=1.7, label=f'CPU Temp ({safe_stat(cpu_temp):.1f}°C)')
    ax_tmp.set_ylim(20, max(safe_stat(s_gt, np.nanmax), safe_stat(s_ct, np.nanmax), 75) * 1.28)
    style_ax(ax_tmp, "Temperature (°C) & Power (Watt) Monitoring", "Temp (°C)", f"Time ({t_unit})")

    ax_pwr = ax_tmp.twinx()
    l3 = ax_pwr.plot(t_axis[s_idx], s_gp, color=c_blue, linewidth=1.2, alpha=0.75, linestyle='--', label=f'GPU Power ({safe_stat(gpu_pwr):.0f}W)')
    l4 = ax_pwr.plot(t_axis[s_idx], s_cp, color=c_purple, linewidth=1.2, alpha=0.75, linestyle='--', label=f'CPU Power ({safe_stat(cpu_pwr):.0f}W)')
    ax_pwr.set_ylim(0, max(safe_stat(s_gp, np.nanmax), safe_stat(s_cp, np.nanmax), 100) * 1.35)
    ax_pwr.set_ylabel("Power (Watt)", fontsize=9.5, color=txt_sub)
    ax_pwr.tick_params(axis='y', colors=txt_sub)
    ax_pwr.spines['top'].set_color(border_col)
    ax_pwr.spines['right'].set_color(border_col)
    lines = l1 + l2 + l3 + l4
    ax_tmp.legend(lines, [l.get_label() for l in lines], loc='upper left', frameon=True, facecolor=bg, edgecolor=border_col, fontsize=7.8, ncol=2)

    ax_mem = fig.add_subplot(gs[3, 1])
    _, s_vr = smooth_series(vram, 350)
    _, s_rm = smooth_series(ram, 350)
    _, s_sw = smooth_series(swap, 350)
    ax_mem.plot(t_axis[s_idx], s_rm, color=c_blue, linewidth=1.7, label=f'RAM Used (Peak {safe_stat(ram, np.nanmax):.1f} GiB)')
    ax_mem.plot(t_axis[s_idx], s_vr, color=c_purple, linewidth=1.7, label=f'VRAM Used (Peak {safe_stat(vram, np.nanmax):.1f} GiB)')
    ax_mem.plot(t_axis[s_idx], s_sw, color=c_red, linewidth=1.3, linestyle='--', label=f'Swap/zram (Peak {safe_stat(swap, np.nanmax):.1f} GiB)')
    ax_mem.set_ylim(0, max(safe_stat(s_rm, np.nanmax), safe_stat(s_vr, np.nanmax), 8) * 1.32)
    style_ax(ax_mem, "Memory Usage (Check for Memory Leaks Over Time)", "GiB", f"Time ({t_unit})")
    ax_mem.legend(loc='upper left', frameon=True, facecolor=bg, edgecolor=border_col, fontsize=8.3, ncol=2)

    out_png = os.path.splitext(filepath)[0] + "_report.png"
    fig.savefig(out_png, dpi=130, facecolor=bg)
    plt.close(fig)
    return out_png, dur_str, avg_fps, p1_low, stability_pct


def find_latest_csv(folder):
    files = [f for f in glob.glob(os.path.join(folder, "*.csv")) if not f.endswith("_summary.csv")]
    if not files:
        return None
    return max(files, key=os.path.getmtime)


if __name__ == "__main__":
    default_dir = os.path.expanduser("~/Games/mangohud-logs")
    target = sys.argv[1] if len(sys.argv) > 1 else default_dir
    csv_path = find_latest_csv(target) if os.path.isdir(target) else target

    if not csv_path or not os.path.exists(csv_path):
        print("MangoHud CSV file not found at:", target)
        sys.exit(1)

    out_png, dur, avg, p1, stab = generate_report(csv_path)
    print(f"Report generated: {out_png}")
    print(f"Duration: {dur} | Avg FPS: {avg:.1f} | 1% Low: {p1:.1f} | Stability: {stab:.1f}%")
    try:
        subprocess.Popen(["xdg-open", out_png], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
