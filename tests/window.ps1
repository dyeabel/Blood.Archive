# Runs the real window and works with it. Only messages to its own window, never the mouse of the user. Coordinates are those of the pictures.
param([string]$Exe, [string]$Out, [string]$Do = '', [string]$With = '')
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System; using System.Text; using System.Drawing; using System.Runtime.InteropServices; using System.Collections.Generic;
public static class W {
  delegate bool E(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(E e, IntPtr l);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint p);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out R r);
  [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr c);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h, int x, int y, int w, int t, bool r);
  [DllImport("user32.dll")] public static extern IntPtr GetDlgItem(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr h, E e, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessageTimeout(IntPtr h, uint m, IntPtr w, string l, uint f, uint t, out IntPtr r);
  public static IntPtr Edit(IntPtr h) { IntPtr o = IntPtr.Zero; EnumChildWindows(h, (c, l) => { var s = new StringBuilder(99); GetClassName(c, s, 99); if (s.ToString() == "Edit" && IsWindowVisible(c)) { if (o == IntPtr.Zero) o = c; } return true; }, IntPtr.Zero); return o; }
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref Pt p);
  [DllImport("kernel32.dll")] static extern IntPtr GlobalAlloc(uint f, UIntPtr n);
  [DllImport("kernel32.dll")] static extern IntPtr GlobalLock(IntPtr h);
  [DllImport("kernel32.dll")] static extern bool GlobalUnlock(IntPtr h);
  public static void Drop(IntPtr h, string file) { var b = Encoding.Unicode.GetBytes(file + "\0\0"); var m = GlobalAlloc(0x42, (UIntPtr)(uint)(20 + b.Length)); var p = GlobalLock(m); Marshal.WriteInt32(p, 20); Marshal.WriteInt32(p, 16, 1); Marshal.Copy(b, 0, p + 20, b.Length); GlobalUnlock(m); PostMessage(h, 0x233, m, IntPtr.Zero); }
  public struct Pt { public int X, Y; }
  public struct R { public int L, T, Rt, B; }
  public static List<string> All(uint pid) { var o = new List<string>(); EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid) { var t = new StringBuilder(200); var c = new StringBuilder(200); GetWindowText(h, t, 200); GetClassName(h, c, 200); R r; GetWindowRect(h, out r); o.Add(h + "|" + IsWindowVisible(h) + "|" + c + "|" + t + "|" + r.L + "," + r.T + "," + (r.Rt - r.L) + "x" + (r.B - r.T)); } return true; }, IntPtr.Zero); return o; }
  public static void Shot(IntPtr h, string f) { R r; GetWindowRect(h, out r); int w = r.Rt - r.L, t = r.B - r.T; if (w < 1 || t < 1) return; using (var b = new Bitmap(w, t)) { using (var g = Graphics.FromImage(b)) { var dc = g.GetHdc(); PrintWindow(h, dc, 2); g.ReleaseHdc(dc); } b.Save(f); } }
  public static IntPtr P(int x, int y) { return (IntPtr)((y << 16) | (x & 0xffff)); }
}
'@
[void][W]::SetProcessDpiAwarenessContext([IntPtr](-4))
$more = @{}; if ($With) { $more.ArgumentList = $With }
$p = Start-Process $Exe -PassThru -RedirectStandardError "$Out-err.txt" @more
$null = $p.Handle
Start-Sleep -Milliseconds 2500
function Main { foreach ($l in [W]::All([uint32]$p.Id)) { $a = $l.Split('|'); if ($a[1] -eq 'True' -and $a[2] -eq 'BloodUiWindowClass') { return [IntPtr][long]$a[0] } }; [IntPtr]::Zero }
if ($p.HasExited) { "exited at once: $($p.ExitCode)"; return }
[W]::All([uint32]$p.Id)
$h = Main; $d = [W]::GetDpiForWindow($h) / 96.0; "dpi $d"
[W]::Shot($h, "$Out-0.png")
function Dialog { foreach ($l in [W]::All([uint32]$p.Id)) { $a = $l.Split('|'); if ($a[1] -eq 'True' -and $a[2] -eq '#32770') { return [IntPtr][long]$a[0] } }; [IntPtr]::Zero }
$o = New-Object W+Pt; [void][W]::ClientToScreen($h, [ref]$o); $r = New-Object W+R; [void][W]::GetWindowRect($h, [ref]$r); $dx = $o.X - $r.L; $dy = $o.Y - $r.T
$n = 1
foreach ($step in ($Do -split ';' | ? { $_ })) {
  $a = $step.Trim() -split ' '
  switch ($a[0]) {
    'click' { $q = [W]::P([int]$a[1] - $dx, [int]$a[2] - $dy); foreach ($m in 0x200, 0x201, 0x202) { [void][W]::PostMessage($h, $m, [IntPtr]$(if ($m -eq 0x201) {1} else {0}), $q) } }
    'double' { $q = [W]::P([int]$a[1] - $dx, [int]$a[2] - $dy); foreach ($m in 0x200, 0x201, 0x202, 0x201, 0x202) { [void][W]::PostMessage($h, $m, [IntPtr]$(if ($m -in 0x201, 0x203) {1} else {0}), $q) } }
    'right' { $q = [W]::P([int]$a[1] - $dx, [int]$a[2] - $dy); foreach ($m in 0x200, 0x204, 0x205) { [void][W]::PostMessage($h, $m, [IntPtr]$(if ($m -eq 0x204) {2} else {0}), $q) } }
    'key' { [void][W]::PostMessage($h, 0x100, [IntPtr][int]$a[1], [IntPtr]1); Start-Sleep -Milliseconds 40; [void][W]::PostMessage($h, 0x101, [IntPtr][int]$a[1], [IntPtr]0xC0000001L) }
    'text' { foreach ($c in $a[1].ToCharArray()) { [void][W]::PostMessage($h, 0x102, [IntPtr][int]$c, [IntPtr]1); Start-Sleep -Milliseconds 20 } }
    'size' { $r = New-Object W+R; [void][W]::GetWindowRect($h, [ref]$r); [void][W]::MoveWindow($h, $r.L, $r.T, [int]$a[1], [int]$a[2], $true) }
    'show' { [void][W]::ShowWindow($h, [int]$a[1]) }
    'wheel' { $r = New-Object W+R; [void][W]::GetWindowRect($h, [ref]$r); $q = [W]::P($r.L + 300, $r.T + 400); foreach ($i in 1..[int]$a[2]) { [void][W]::PostMessage($h, 0x20A, [IntPtr]([long]([int]$a[1]) * 65536), $q); Start-Sleep -Milliseconds 30 } }
    'dialog' { Start-Sleep -Milliseconds 1200; $g = Dialog; if ($g -eq [IntPtr]::Zero) { "NO DIALOG" } else { [W]::Shot($g, "$Out-dialog$n.png"); $l = [W]::All([uint32]$p.Id) | ? { $_ -like "$g|*" }; "dialog: $l"
        if ($a[1] -eq 'cancel') { [void][W]::PostMessage($g, 0x111, [IntPtr]2, [IntPtr]0) } else { $v = ($step.Trim() -split ' ', 2)[1]; $o = [IntPtr]::Zero; $e = [W]::Edit($g); [void][W]::SendMessageTimeout($e, 0xC, [IntPtr]0, $v, 2, 2000, [ref]$o); Start-Sleep -Milliseconds 300; $b = [W]::GetDlgItem($g, 1); [void][W]::PostMessage($b, 0xF5, [IntPtr]0, [IntPtr]0) }
        Start-Sleep -Milliseconds 900 } }
    'drop' { $v = ($step.Trim() -split ' ', 2)[1]; [W]::Drop($h, $v) }
    'wait' { Start-Sleep -Milliseconds ([int]$a[1]) }
  }
  Start-Sleep -Milliseconds 700
  if ($p.HasExited) { "ended after '$step' with $($p.ExitCode)"; return }
  if ($a[0] -ne 'wait') { [W]::Shot($h, "$Out-$n.png"); "$n $step"; $n++ }
}
[W]::All([uint32]$p.Id) | ? { $_ -match '\|True\|' }
[void][W]::PostMessage($h, 0x10, [IntPtr]0, [IntPtr]0)
if ($p.WaitForExit(6000)) { "closed with $($p.ExitCode)" } else { [W]::Shot($h, "$Out-99.png"); "does not close; stopping $($p.Id)"; $p.Kill() }
