#Requires -Version 5.1
# Запуск Pawn с нужной вкладкой и скриншот окна (для проверок)
param(
    [string]$Tab = "plan",
    [string]$Out = "shot.png",
    [int]$WaitSec = 25
)
$root = Split-Path $PSScriptRoot -Parent
Remove-Item Env:\PAWN_TAB -ErrorAction SilentlyContinue
$proc = Start-Process powershell -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $root "Pawn2.ps1"), '-StartTab', $Tab -WindowStyle Hidden -PassThru
try { $proc.WaitForInputIdle(15000) | Out-Null } catch { }
Start-Sleep -Seconds $WaitSec

Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
[StructLayout(LayoutKind.Sequential)]
public struct RCAP { public int Left, Top, Right, Bottom; }
public class CapWin {
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc cb, IntPtr l);
  public delegate bool EnumWindowsProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder t, int c);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RCAP r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint f);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  public static IntPtr Find(string title) { IntPtr f = IntPtr.Zero; EnumWindows((h, l) => { var sb = new StringBuilder(256); GetWindowText(h, sb, 256); if (sb.ToString() == title) { f = h; return false; } return true; }, IntPtr.Zero); return f; }
  public static uint PidOf(IntPtr h) { uint p; GetWindowThreadProcessId(h, out p); return p; }
}
"@
$h = $proc.MainWindowHandle
if ($h -eq [IntPtr]::Zero) { $h = [CapWin]::Find("PoE2Pawn") }
if ($h -eq [IntPtr]::Zero) { "ОКНО НЕ НАЙДЕНО"; exit 1 }
"pid=" + [CapWin]::PidOf($h)
$r = New-Object RCAP
[CapWin]::GetWindowRect($h, [ref]$r) | Out-Null
$w = $r.Right - $r.Left; $hh = $r.Bottom - $r.Top
"size=${w}x${hh}"
$bmp = New-Object System.Drawing.Bitmap($w, $hh)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc()
[CapWin]::PrintWindow($h, $hdc, 2) | Out-Null
$g.ReleaseHdc($hdc)
$g.Dispose()
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
"SAVED $Out"
