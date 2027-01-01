# Helpers for install.ps1. ASCII only: Windows PowerShell 5.1 reads scripts without a BOM in the system code page.
$Curl = (Get-Command curl.exe, curl -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source

function Say($text, $color = 'Gray') { Write-Host $text -ForegroundColor $color }

function Test-Hash($path, $sha) { (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -eq $sha }

function Get-Download {
    # Resumes a partial file, and accepts the result only when its SHA-256 matches.
    param([string]$Url, [string]$Dest, [string]$Sha, [string]$Label)
    if (Test-Path -LiteralPath $Dest) {
        if (Test-Hash $Dest $Sha) { Say "  $Label is already here."; return }
        Say "  $Label differs from the expected file and is downloaded again." Yellow
        Move-Item -LiteralPath $Dest "$Dest.old" -Force
    }
    New-Item -ItemType Directory -Force (Split-Path $Dest) | Out-Null
    Say "  Downloading $Label"
    $part = "$Dest.part"
    for ($i = 1; $i -le 2; $i++) {
        if ((Test-Path -LiteralPath $part) -and (Test-Hash $part $Sha)) { break }
        & $Curl -L --fail --retry 5 --retry-delay 3 --connect-timeout 30 -C - --progress-bar -o $part $Url
        $code = $LASTEXITCODE
        if ((Test-Path -LiteralPath $part) -and (Test-Hash $part $Sha)) { break }
        if ($code -ne 0 -and $code -ne 33 -and $code -ne 22) { throw "Downloading $Label stopped (curl code $code). Run Install.bat again and it continues where it stopped." }
        if (Test-Path -LiteralPath $part) { Remove-Item -LiteralPath $part }   # complete but wrong: start over once
        if ($i -eq 2) { throw "$Label could not be downloaded correctly from $Url" }
    }
    Move-Item -LiteralPath $part $Dest -Force
}

function Expand-Tool {
    # Unpacks into a fresh folder and swaps it in only when the needed program is inside.
    param([string]$Zip, [string]$Dest, [string]$Needs)
    $tmp = "$Dest.new"
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
    Expand-Archive -LiteralPath $Zip -DestinationPath $tmp -Force
    if (-not (Get-ChildItem -LiteralPath $tmp -Recurse -Filter $Needs | Select-Object -First 1)) { throw "$Needs was not found inside $Zip" }
    if (Test-Path -LiteralPath $Dest) { Remove-Item -LiteralPath $Dest -Recurse -Force }
    Move-Item -LiteralPath $tmp $Dest
}

function Get-RemoteHash($ListUrl, $Name) {
    $line = (& $Curl -sSL --fail --retry 3 $ListUrl) | Where-Object { $_ -match ('\s\*?' + [regex]::Escape($Name) + '$') } | Select-Object -First 1
    if (-not $line) { throw "The checksum list at $ListUrl does not mention $Name" }
    ($line -split '\s+')[0]
}

# WScript.Shell stores paths in the system code page and fails on a Hebrew folder name when Windows is set to
# another language, so the shortcut is written and read through the Unicode interface.
function Import-ShellLink {
    if ('ClipFarm.Link' -as [type]) { return }
    Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
namespace ClipFarm {
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")] class ShellLink { }
    [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder f, int n, IntPtr fd, uint flags);
        void GetIDList(out IntPtr p);
        void SetIDList(IntPtr p);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetHotkey(out short k);
        void SetHotkey(short k);
        void GetShowCmd(out int c);
        void SetShowCmd(int c);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n, out int i);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, uint r);
        void Resolve(IntPtr w, uint flags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
    }
    public static class Link {
        public static void Write(string file, string target, string folder, string icon, string text) {
            var l = (IShellLinkW)new ShellLink();
            l.SetPath(target); l.SetWorkingDirectory(folder); l.SetIconLocation(icon, 0); l.SetDescription(text);
            ((IPersistFile)l).Save(file, true);
        }
        public static string Target(string file) {
            var l = (IShellLinkW)new ShellLink();
            ((IPersistFile)l).Load(file, 0);
            var s = new StringBuilder(1024);
            l.GetPath(s, s.Capacity, IntPtr.Zero, 4);
            return s.ToString();
        }
    }
}
'@
}
