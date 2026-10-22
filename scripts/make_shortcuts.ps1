# Creates the "Letter Center" Desktop shortcut. It gets its own AppUserModelID so Windows
# pins it as its own taskbar icon (not a generic "Python" button).
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File scripts\make_shortcuts.ps1 [-Repo <folder>]
param([string]$Repo = (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)))
$repo    = $Repo
$desktop = [Environment]::GetFolderPath('Desktop')
$pythonw = Join-Path $repo '.venv\Scripts\pythonw.exe'
$icon    = Join-Path $repo 'src\lettercenter\app_ui\icon.ico'
if (-not (Test-Path $pythonw)) { throw "No virtual environment at $pythonw. Run: python -m venv .venv; .venv\Scripts\pip install -e "".[app]""" }

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class LcAumid {
    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    public struct PROPERTYKEY { public Guid fmtid; public uint pid; }
    [StructLayout(LayoutKind.Explicit)]
    public struct PROPVARIANT { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; }
    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        void GetCount(out uint c); void GetAt(uint i, out PROPERTYKEY k);
        void GetValue(ref PROPERTYKEY k, out PROPVARIANT v);
        void SetValue(ref PROPERTYKEY k, ref PROPVARIANT v); void Commit();
    }
    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    static extern void SHGetPropertyStoreFromParsingName(string path, IntPtr bc, int flags, ref Guid riid,
        [MarshalAs(UnmanagedType.Interface)] out IPropertyStore store);
    public static void Set(string lnk, string id) {
        Guid iid = new Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99");
        IPropertyStore s;
        SHGetPropertyStoreFromParsingName(lnk, IntPtr.Zero, 2 /* GPS_READWRITE */, ref iid, out s);
        PROPERTYKEY k = new PROPERTYKEY { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
        PROPVARIANT v = new PROPVARIANT { vt = 31 /* VT_LPWSTR */, p = Marshal.StringToCoTaskMemUni(id) };
        s.SetValue(ref k, ref v);
        s.Commit();
        Marshal.FreeCoTaskMem(v.p);
        Marshal.ReleaseComObject(s);
    }
}
'@

$lnk = Join-Path $desktop 'Letter Center.lnk'
$sc = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$sc.TargetPath       = $pythonw
$sc.Arguments        = '-m lettercenter.desktop'
$sc.WorkingDirectory = $repo
$sc.IconLocation     = "$icon,0"
$sc.Description      = 'Open Letter Center'
$sc.Save()
[LcAumid]::Set($lnk, 'Lee.LetterCenter')
"made $lnk"
